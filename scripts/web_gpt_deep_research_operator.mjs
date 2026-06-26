const DEFAULT_CHROME_PLUGIN_ROOT = process.env.CODEX_CHROME_PLUGIN_ROOT || "";

if (typeof process !== "undefined" && process.argv?.[1] && import.meta.url === new URL(process.argv[1], "file://").href) {
  runWebGptDeepResearchOperator(parseCliOptions(process.argv.slice(2)))
    .then((result) => {
      console.log(JSON.stringify(result, null, 2));
    })
    .catch((error) => {
      console.error(error && error.stack ? error.stack : String(error));
      process.exitCode = 1;
    });
}

export async function runWebGptDeepResearchOperator(options = {}) {
  const apiBase = (options.apiBase || "http://127.0.0.1:8090").replace(/\/$/, "");
  const pluginRoot = options.chromePluginRoot || DEFAULT_CHROME_PLUGIN_ROOT;
  if (!pluginRoot) {
    throw new Error("Set CODEX_CHROME_PLUGIN_ROOT or pass --chrome-plugin-root to use the web Deep Research operator.");
  }
  const claim = await postJson(`${apiBase}/v1/portfolio-review/deep-research-automation/claim-next`, {});
  const claimed = claim.deep_research_operator_claim || {};
  if (!claimed.claimed) {
    return {
      submitted: false,
      reason: claimed.message || "No Deep Research run is ready.",
      claim: claimed,
      live_trading: "forbidden",
    };
  }

  const { setupBrowserRuntime } = await import(`${pluginRoot}/scripts/browser-client.mjs`);
  await setupBrowserRuntime({ globals: globalThis });
  const browser = await agent.browsers.get("extension");
  const tab = await getOrCreateChatGptTab(browser, { newTab: Boolean(options.newTab) });
  await ensureChatGptReady(tab);
  await ensureProMode(tab);
  await selectDeepResearchMode(tab);

  const packagePayload = claimed.operator_package || {};
  const prompt = buildWebGptPrompt(packagePayload);
  const promptSha256 = await sha256(prompt);
  if (options.dryRun) {
    return {
      submitted: false,
      dry_run: true,
      run_id: packagePayload.run_id,
      task_id: packagePayload.task_id,
      prompt_sha256: promptSha256,
      conversation_url: await tab.url(),
      live_trading: "forbidden",
    };
  }

  await submitPrompt(tab, prompt);
  await tab.playwright.waitForTimeout(options.afterSubmitWaitMs || 1500);
  const conversationUrl = await tab.url();
  const statusPayload = await postJson(`${apiBase}/v1/portfolio-review/deep-research-runs/status`, {
    run_id: packagePayload.run_id,
    status: "web_submitted",
    note: "Submitted to ChatGPT Deep Research web app by Chrome operator.",
    conversation_url: conversationUrl,
    submitted_at: new Date().toISOString(),
    browser_operator: "chrome_web_gpt_deep_research",
    prompt_sha256: promptSha256,
  });

  let resultPayload = null;
  if (options.waitForResult) {
    resultPayload = await waitForAndIngestResult(tab, packagePayload, {
      apiBase,
      timeoutMs: options.resultTimeoutMs || 45 * 60 * 1000,
      intervalMs: options.resultIntervalMs || 15000,
    });
  }

  return {
    submitted: true,
    run_id: packagePayload.run_id,
    task_id: packagePayload.task_id,
    prompt_sha256: promptSha256,
    conversation_url: conversationUrl,
    status_payload: statusPayload,
    result_payload: resultPayload,
    live_trading: "forbidden",
  };
}

export function buildWebGptPrompt(packagePayload) {
  const target = String(packagePayload.target || "research target");
  const question = firstNonEmpty(packagePayload.question, packagePayload.prompt_markdown, target);
  const outputLanguage = String(packagePayload.output_language || "zh-CN");
  const template = JSON.stringify(packagePayload.result_payload_template || {}, null, 2);
  const fullPrompt = String(packagePayload.prompt_markdown || "");
  const questions = extractMarkdownList(fullPrompt, "Research Questions").slice(0, 6);
  const queries = extractMarkdownList(fullPrompt, "Search Queries").slice(0, 4);
  const sourceTargets = extractMarkdownList(fullPrompt, "Source Targets").slice(0, 4);
  const structuredContract = buildStructuredContract(packagePayload);
  return `请使用 ChatGPT Deep Research（Pro 模式）完成以下投资研究任务。

Target: ${target}
Question: ${clipText(question, 900)}
Output language: ${outputLanguage}; natural-language fields must be Simplified Chinese.

Research questions:
${formatBullets(questions)}

Search/source priorities:
${formatBullets([...queries, ...sourceTargets].slice(0, 8))}

## 强约束研究模板

${structuredContract}

## Web Operator Return Format

You are running inside ChatGPT Deep Research. Return the final report as one JSON object that matches this template:

Language requirement:
- Use Simplified Chinese for the research memo, reasoning summary, final report, and all natural-language JSON fields such as summary, content, rationale, risk, and memo.
- Keep tickers, company names, product names, source titles, financial metrics, and necessary English terms in their original language when useful.
- When citing English sources, summarize the facts and investment impact in Chinese instead of copying long English passages.

\`\`\`json
${template}
\`\`\`

Important:
- Before starting Deep Research, switch the ChatGPT web app to Pro mode/model, then confirm Deep Research is still selected.
- If Pro mode is unavailable, stop and report the blocker instead of submitting this research.
- Research only. Do not place, prepare, simulate, modify, or cancel broker orders.
- Do not treat this prompt as a file-only attachment; the text above is the user query.
- Include concise conclusions in "summary".
- Include the complete final Deep Research memo in "report_markdown" using Simplified Chinese Markdown.
- The final JSON must include structured_analysis.sections. Its section keys must match the required structured sections exactly.
- Do not delete, rename, merge, or skip required sections. If evidence is insufficient, still keep the section and mark evidence_status as "evidence_insufficient".
- Put cited sources in "sources" with title, url, content, impact_direction, and confidence.
- Use impact_direction as one of: supports_thesis, weakens_thesis, contradicts_thesis, neutral.
- Use confidence as one of: high, medium, low, unknown.
`;
}

async function getOrCreateChatGptTab(browser, options = {}) {
  if (options.newTab) {
    const tab = await browser.tabs.new();
    await tab.goto("https://chatgpt.com/");
    return tab;
  }
  const openTabs = await browser.user.openTabs();
  const existing = openTabs.find((tab) => String(tab.url || "").startsWith("https://chatgpt.com/"));
  const tab = existing ? await browser.user.claimTab(existing) : await browser.tabs.new();
  const url = await tab.url();
  if (!String(url || "").startsWith("https://chatgpt.com/")) {
    await tab.goto("https://chatgpt.com/");
  }
  return tab;
}

async function ensureChatGptReady(tab) {
  await tab.playwright.waitForLoadState({ state: "domcontentloaded", timeoutMs: 20000 });
  await tab.playwright.waitForTimeout(1200);
  const state = await tab.playwright.evaluate(() => ({
    logged_in: !!document.querySelector('textarea[aria-label="Chat with ChatGPT"], [contenteditable="true"][aria-label="Chat with ChatGPT"]'),
    login_text: (document.body?.innerText || "").includes("Log in") || (document.body?.innerText || "").includes("Sign up"),
    title: document.title,
    url: location.href,
  }));
  if (!state.logged_in) {
    throw new Error(`ChatGPT is not ready or not logged in: ${JSON.stringify(state)}`);
  }
}

async function ensureProMode(tab) {
  const state = await tab.playwright.evaluate(() => {
    const text = document.body?.innerText || "";
    const buttons = Array.from(document.querySelectorAll("button")).map((button) => ({
      text: (button.innerText || "").trim(),
      aria: button.getAttribute("aria-label") || "",
    }));
    return {
      has_pro_button: buttons.some((button) => button.text === "Pro" || button.aria === "Pro"),
      has_profile_pro: /\\bPro\\b/.test(text),
      title: document.title,
      url: location.href,
    };
  });
  if (!state.has_pro_button && !state.has_profile_pro) {
    throw new Error(`ChatGPT Pro mode is not confirmed; refusing to submit Deep Research: ${JSON.stringify(state)}`);
  }
}

async function selectDeepResearchMode(tab) {
  const alreadySelected = await tab.playwright.evaluate(() => {
    const text = document.body?.innerText || "";
    const composer = document.querySelector('textarea[aria-label="Chat with ChatGPT"], [contenteditable="true"][aria-label="Chat with ChatGPT"]');
    return text.includes("Deep research") && composer && composer.getAttribute("placeholder") === "Get a detailed report";
  });
  if (alreadySelected) {
    return;
  }

  const plusButton = tab.playwright.getByTestId("composer-plus-btn");
  const plusCount = await plusButton.count();
  if (plusCount !== 1) {
    throw new Error(`Expected one composer plus button, got ${plusCount}`);
  }
  await plusButton.click({});
  await tab.playwright.waitForTimeout(500);

  const deepResearch = tab.playwright.getByRole("menuitemradio", { name: "Deep research" });
  const deepResearchCount = await deepResearch.count();
  if (deepResearchCount !== 1) {
    throw new Error(`Expected one Deep research menu item, got ${deepResearchCount}`);
  }
  await deepResearch.click({});
  await tab.playwright.waitForTimeout(800);

  const selected = await tab.playwright.evaluate(() => {
    const composer = document.querySelector('textarea[aria-label="Chat with ChatGPT"], [contenteditable="true"][aria-label="Chat with ChatGPT"]');
    return composer && composer.getAttribute("placeholder") === "Get a detailed report";
  });
  if (!selected) {
    throw new Error("Deep research mode was not selected.");
  }
}

async function submitPrompt(tab, prompt) {
  const composer = tab.playwright
    .locator('textarea[aria-label="Chat with ChatGPT"], [contenteditable="true"][aria-label="Chat with ChatGPT"]')
    .filter({ visible: true });
  const composerCount = await composer.count();
  if (composerCount !== 1) {
    throw new Error(`Expected one ChatGPT composer, got ${composerCount}`);
  }
  await composer.fill(prompt, { timeoutMs: 10000 });
  await tab.playwright.waitForTimeout(500);
  const send = tab.playwright.getByRole("button", { name: "Send prompt" });
  const sendCount = await send.count();
  if (sendCount !== 1) {
    throw new Error(`Expected one Send prompt button, got ${sendCount}`);
  }
  await send.click({});
}

function firstNonEmpty(...values) {
  for (const value of values) {
    if (String(value || "").trim()) {
      return String(value).trim();
    }
  }
  return "";
}

function clipText(text, maxLength) {
  const value = String(text || "").replace(/\s+/g, " ").trim();
  if (value.length <= maxLength) {
    return value;
  }
  return `${value.slice(0, maxLength - 1)}…`;
}

function buildStructuredContract(packagePayload) {
  const template = packagePayload.result_payload_template || {};
  const structuredAnalysis = template.structured_analysis || packagePayload.structured_analysis || {};
  const sectionEntries = Object.entries(structuredAnalysis.sections || {});
  const sectionOrder = Array.isArray(structuredAnalysis.section_order)
    ? structuredAnalysis.section_order
    : sectionEntries.map(([key]) => key);
  if (!sectionEntries.length) {
    return [
      "- 必须使用固定章节完成研究，不允许只写泛泛结论。",
      "- 每个章节都要给出 conclusion、evidence_status、source_ids、investment_implication、watch_items。",
      "- 如果证据不足，保留章节并写 evidence_status = evidence_insufficient。",
    ].join("\n");
  }
  const sectionMap = new Map(sectionEntries);
  const lines = [
    "必须按下面固定章节逐章研究、逐章输出；不得删除、重命名、合并或跳过任何章节。",
    "每个章节都必须包含：conclusion、evidence_status、source_ids、investment_implication、watch_items。",
    "source_ids 必须能对应到最终 sources 数组里的来源。证据不足时，保留章节并写 evidence_status = evidence_insufficient。",
    "最后的 JSON structured_analysis.sections 必须包含以下完全相同的 section key：",
  ];
  for (const key of sectionOrder) {
    const section = sectionMap.get(key) || {};
    const title = section.title || key;
    const requiredFields = Array.isArray(section.required_fields) && section.required_fields.length
      ? `；必须覆盖：${section.required_fields.join("、")}`
      : "";
    lines.push(`- ${key}: ${title}${requiredFields}`);
  }
  return lines.join("\n");
}

function formatBullets(items) {
  const cleanItems = items.map((item) => clipText(item, 260)).filter(Boolean);
  if (!cleanItems.length) {
    return "- Use credible primary and high-quality secondary sources; include bull/base/bear case and watch variables.";
  }
  return cleanItems.map((item) => `- ${item}`).join("\n");
}

function extractMarkdownList(markdown, heading) {
  const lines = String(markdown || "").split(/\r?\n/);
  const start = lines.findIndex((line) => line.trim().toLowerCase() === `## ${heading}`.toLowerCase());
  if (start < 0) {
    return [];
  }
  const results = [];
  for (const line of lines.slice(start + 1)) {
    if (line.startsWith("## ")) {
      break;
    }
    const match = line.match(/^\s*-\s+(.+?)\s*$/);
    if (match) {
      results.push(match[1]);
    }
  }
  return results;
}


async function waitForAndIngestResult(tab, packagePayload, options) {
  const deadline = Date.now() + options.timeoutMs;
  let lastError = "";
  while (Date.now() < deadline) {
    await tab.playwright.waitForTimeout(options.intervalMs);
    const pageText = await tab.playwright.evaluate(() => document.body?.innerText || "", undefined, { timeoutMs: 10000 });
    try {
      const payload = extractDeepResearchResultPayload(pageText, {
        run_id: packagePayload.run_id,
        task_id: packagePayload.task_id,
      });
      if (payload) {
        return await postJson(`${options.apiBase}/v1/portfolio-review/research-tasks/deep-research-results`, payload);
      }
    } catch (error) {
      lastError = String(error && error.message ? error.message : error);
    }
  }
  throw new Error(`Timed out waiting for Deep Research JSON result. ${lastError}`.trim());
}

export function extractDeepResearchResultPayload(text, expected = {}) {
  const candidates = [];
  const fenced = [...String(text || "").matchAll(/```(?:json)?\s*([\s\S]*?)```/gi)].map((match) => match[1]);
  candidates.push(...fenced);
  candidates.push(...balancedJsonCandidates(String(text || "")));
  for (const candidate of candidates) {
    try {
      const payload = JSON.parse(candidate.trim());
      if (!payload || typeof payload !== "object" || Array.isArray(payload)) {
        continue;
      }
      if (expected.run_id && payload.run_id && String(payload.run_id) !== String(expected.run_id)) {
        continue;
      }
      if (expected.task_id && payload.task_id && String(payload.task_id) !== String(expected.task_id)) {
        continue;
      }
      if (expected.run_id && !payload.run_id) {
        payload.run_id = expected.run_id;
      }
      if (expected.task_id && !payload.task_id) {
        payload.task_id = expected.task_id;
      }
      if (payload.summary || payload.conclusion || payload.report_markdown || payload.raw_markdown || (Array.isArray(payload.sources) && payload.sources.length)) {
        return payload;
      }
    } catch {
      continue;
    }
  }
  return null;
}

function balancedJsonCandidates(text) {
  const results = [];
  let start = -1;
  let depth = 0;
  let inString = false;
  let escaped = false;
  for (let index = 0; index < text.length; index += 1) {
    const char = text[index];
    if (inString) {
      if (escaped) {
        escaped = false;
      } else if (char === "\\") {
        escaped = true;
      } else if (char === "\"") {
        inString = false;
      }
      continue;
    }
    if (char === "\"") {
      inString = true;
      continue;
    }
    if (char === "{") {
      if (depth === 0) {
        start = index;
      }
      depth += 1;
    } else if (char === "}" && depth > 0) {
      depth -= 1;
      if (depth === 0 && start >= 0) {
        results.push(text.slice(start, index + 1));
        start = -1;
      }
    }
  }
  return results;
}

async function postJson(url, payload) {
  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload || {}),
  });
  const body = await response.json();
  if (!response.ok) {
    throw new Error(`${url}: ${response.status} ${JSON.stringify(body)}`);
  }
  return body;
}

async function sha256(text) {
  const crypto = await import("node:crypto");
  return crypto.createHash("sha256").update(text).digest("hex");
}

function parseCliOptions(args) {
  const options = {};
  for (let index = 0; index < args.length; index += 1) {
    const arg = args[index];
    if (arg === "--wait") {
      options.waitForResult = true;
    } else if (arg === "--dry-run") {
      options.dryRun = true;
    } else if (arg === "--api-base") {
      options.apiBase = args[index + 1];
      index += 1;
    } else if (arg === "--chrome-plugin-root") {
      options.chromePluginRoot = args[index + 1];
      index += 1;
    } else if (arg === "--result-timeout-ms") {
      options.resultTimeoutMs = Number(args[index + 1]);
      index += 1;
    } else if (arg === "--result-interval-ms") {
      options.resultIntervalMs = Number(args[index + 1]);
      index += 1;
    }
  }
  return options;
}

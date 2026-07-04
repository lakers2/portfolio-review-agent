import { readFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { Agent } from "@earendil-works/pi-agent-core";
import { createModels, Type } from "@earendil-works/pi-ai";
import { moonshotaiProvider } from "@earendil-works/pi-ai/providers/moonshotai";
import { moonshotaiCnProvider } from "@earendil-works/pi-ai/providers/moonshotai-cn";

const here = fileURLToPath(new URL(".", import.meta.url));
const root = join(here, "..");

function readStdin() {
  return new Promise((resolve, reject) => {
    let data = "";
    process.stdin.setEncoding("utf8");
    process.stdin.on("data", (chunk) => {
      data += chunk;
    });
    process.stdin.on("end", () => resolve(data));
    process.stdin.on("error", reject);
  });
}

function loadSkillText() {
  const names = [
    "portfolio-safety",
    "thesis-review",
    "risk-review",
    "research-next-steps",
    "news-research",
    "options-strategy",
    "memory-writing",
    "deep-research-operator",
  ];
  return names
    .map((name) => readFileSync(join(root, "skills", name, "SKILL.md"), "utf8"))
    .join("\n\n");
}

function modelForKimi() {
  const providerName = process.env.KIMI_PROVIDER || "moonshotai-cn";
  const modelName = process.env.KIMI_MODEL || "kimi-k2.6";
  const models = createModels();
  if (providerName === "moonshotai-cn") {
    models.setProvider(moonshotaiCnProvider());
  } else if (providerName === "moonshotai") {
    models.setProvider(moonshotaiProvider());
  } else {
    throw new Error(`Unsupported KIMI_PROVIDER: ${providerName}`);
  }
  const model = models.getModel(providerName, modelName);
  if (!model) throw new Error(`Model not found: ${providerName}/${modelName}`);
  return { models, model, providerName, modelName };
}

function textResult(value, details = {}) {
  return {
    content: [{ type: "text", text: JSON.stringify(value, null, 2) }],
    details,
  };
}

function normalizeSymbol(symbol) {
  const text = String(symbol || "").trim().toUpperCase();
  if (!text) return "";
  return text.startsWith("US.") ? text : `US.${text}`;
}

function createTools(payload) {
  const context = payload.context || {};
  return [
    {
      name: "get_portfolio_context",
      label: "Get Portfolio Context",
      description: "Read the full read-only portfolio chat context prepared by the Python app.",
      parameters: Type.Object({
        focus: Type.Optional(Type.String({ description: "Optional symbol or theme focus." })),
      }),
      execute: async (_toolCallId, params) => {
        const focus = String((params || {}).focus || "").trim();
        return textResult(
          {
            question: payload.question,
            review: context.review || {},
            positions: context.positions || [],
            evidence: context.evidence || [],
            sources: context.sources || [],
            company_summaries: context.company_summaries || [],
            theme_summaries: context.theme_summaries || [],
            live_trading: "forbidden",
          },
          { focus },
        );
      },
      executionMode: "sequential",
    },
    {
      name: "list_risk_checks",
      label: "List Risk Checks",
      description: "Read risk checks from the latest portfolio review.",
      parameters: Type.Object({
        status: Type.Optional(Type.Union([Type.Literal("OK"), Type.Literal("WARN"), Type.Literal("FAIL")])),
        symbol: Type.Optional(Type.String({ description: "Optional symbol filter." })),
      }),
      execute: async (_toolCallId, params) => {
        const status = (params || {}).status;
        const symbol = normalizeSymbol((params || {}).symbol);
        const checks = ((context.review || {}).risk_checks || []).filter((check) => {
          if (status && check.status !== status) return false;
          if (symbol && check.affected_symbol !== symbol) return false;
          return true;
        });
        return textResult({ risk_checks: checks, live_trading: "forbidden" }, { count: checks.length });
      },
      executionMode: "sequential",
    },
    {
      name: "get_company_memory",
      label: "Get Company Memory",
      description: "Read company thesis memory for one symbol.",
      parameters: Type.Object({
        symbol: Type.String({ description: "Symbol such as NVDA or US.NVDA." }),
      }),
      execute: async (_toolCallId, params) => {
        const symbol = normalizeSymbol((params || {}).symbol);
        const memory = (context.company_summaries || []).find((item) => item.symbol === symbol);
        if (!memory) throw new Error(`No company memory for ${symbol}`);
        return textResult(memory, { symbol });
      },
      executionMode: "sequential",
    },
    {
      name: "get_theme_memory",
      label: "Get Theme Memory",
      description: "Read theme memory for an industry or theme.",
      parameters: Type.Object({
        theme: Type.String({ description: "Theme name such as semiconductors_ai." }),
      }),
      execute: async (_toolCallId, params) => {
        const theme = String((params || {}).theme || "");
        const memory = (context.theme_summaries || []).find((item) => item.theme === theme);
        if (!memory) throw new Error(`No theme memory for ${theme}`);
        return textResult(memory, { theme });
      },
      executionMode: "sequential",
    },
    {
      name: "list_evidence",
      label: "List Evidence",
      description: "Read recent evidence rows already ingested by the portfolio review app.",
      parameters: Type.Object({
        symbol: Type.Optional(Type.String({ description: "Optional symbol filter." })),
      }),
      execute: async (_toolCallId, params) => {
        const symbol = normalizeSymbol((params || {}).symbol);
        const rows = (context.evidence || []).filter((item) => !symbol || item.symbol === symbol);
        return textResult({ evidence: rows, live_trading: "forbidden" }, { count: rows.length });
      },
      executionMode: "sequential",
    },
    {
      name: "list_news_sources",
      label: "List News Sources",
      description: "Read fetched URL/news sources from this chat and related stored sources.",
      parameters: Type.Object({
        limit: Type.Optional(Type.Number({ description: "Maximum rows to return." })),
      }),
      execute: async (_toolCallId, params) => {
        const limit = Number((params || {}).limit || 8);
        const rows = (context.sources || []).slice(0, Math.max(1, limit));
        return textResult({ sources: rows, live_trading: "forbidden" }, { count: rows.length });
      },
      executionMode: "sequential",
    },
    {
      name: "list_option_positions",
      label: "List Option Positions",
      description: "Read current option positions, underlyings, DTE, and premium exposure from the portfolio review context.",
      parameters: Type.Object({
        underlying: Type.Optional(Type.String({ description: "Optional underlying such as MU or US.MU." })),
      }),
      execute: async (_toolCallId, params) => {
        const underlying = normalizeSymbol((params || {}).underlying);
        const rows = (context.options || []).filter((item) => {
          if (!underlying) return true;
          const option = item.option || {};
          return item.symbol === underlying || option.underlying === underlying;
        });
        return textResult({ options: rows, live_trading: "forbidden" }, { count: rows.length });
      },
      executionMode: "sequential",
    },
    {
      name: "get_trading_profile",
      label: "Get Trading Profile",
      description: "Read the user's current trading style preferences for this chat request.",
      parameters: Type.Object({}),
      execute: async () => {
        return textResult({ trading_profile: context.trading_profile || {}, live_trading: "forbidden" });
      },
      executionMode: "sequential",
    },
    {
      name: "list_agent_actions",
      label: "List Agent Actions",
      description: "Read actions already performed by the Python app for this chat, such as source fetch, memory writes, and Deep Research run creation.",
      parameters: Type.Object({
        type: Type.Optional(Type.String({ description: "Optional action type filter." })),
      }),
      execute: async (_toolCallId, params) => {
        const type = String((params || {}).type || "");
        const rows = (context.actions || []).filter((item) => !type || item.type === type);
        return textResult({ actions: rows, live_trading: "forbidden" }, { count: rows.length });
      },
      executionMode: "sequential",
    },
    {
      name: "get_chat_history",
      label: "Get Chat History",
      description: "Read recent persisted chat turns for conversational continuity.",
      parameters: Type.Object({}),
      execute: async () => {
        return textResult({ history: context.history || [], live_trading: "forbidden" }, { count: (context.history || []).length });
      },
      executionMode: "sequential",
    },
  ];
}

function textFromMessage(message) {
  if (!message || message.role !== "assistant") return "";
  return (message.content || [])
    .filter((block) => block.type === "text")
    .map((block) => block.text || "")
    .join("");
}

async function main() {
  const raw = await readStdin();
  const payload = JSON.parse(raw || "{}");
  const question = String(payload.question || "").trim();
  if (!question) throw new Error("question is required");
  if (!process.env.MOONSHOT_API_KEY) throw new Error("MOONSHOT_API_KEY is required");

  const { models, model, providerName, modelName } = modelForKimi();
  const toolCalls = [];
  let streamedAnswer = "";
  const agent = new Agent({
    initialState: {
      systemPrompt: [
        "You are the Portfolio Review Agent AI chat sidecar.",
        "Use the provided read-only tools before answering portfolio-specific, URL, options, memory, or Deep Research questions.",
        "When actions are present, report what was actually created or written; do not imply external Deep Research is complete until results are ingested.",
        "When options are discussed, use list_option_positions and get_trading_profile. If chain/IV/Greeks are missing, say so.",
        "Answer in concise Chinese.",
        loadSkillText(),
      ].join("\n\n"),
      model,
      thinkingLevel: "off",
      tools: createTools(payload),
      messages: [],
    },
    streamFn: models.streamSimple.bind(models),
    toolExecution: "sequential",
    maxRetryDelayMs: 3000,
  });

  agent.subscribe((event) => {
    if (event.type === "message_update" && event.assistantMessageEvent.type === "text_delta") {
      streamedAnswer += event.assistantMessageEvent.delta;
    }
    if (event.type === "tool_execution_start") {
      toolCalls.push({ name: event.toolName, args: event.args });
    }
    if (event.type === "tool_execution_end") {
      const latest = [...toolCalls].reverse().find((item) => item.name === event.toolName && item.is_error === undefined);
      if (latest) latest.is_error = event.isError;
    }
  });

  await agent.prompt(question);
  const latestAssistant = [...agent.state.messages].reverse().find((message) => message.role === "assistant");
  const answer = streamedAnswer.trim() || textFromMessage(latestAssistant).trim();
  process.stdout.write(
    JSON.stringify(
      {
        answer,
        tool_calls: toolCalls,
        provider: providerName,
        model: modelName,
        live_trading: "forbidden",
      },
      null,
      2,
    ),
  );
}

main().catch((error) => {
  process.stderr.write(`${error instanceof Error ? error.message : String(error)}\n`);
  process.exitCode = 1;
});

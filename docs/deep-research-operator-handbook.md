# Deep Research Operator Handbook

Date: 2026-06-14

Purpose: define how external Deep Research work is submitted, reviewed, and returned to Portfolio Review Agent.

## Core Rules

- Use the ChatGPT web app for Deep Research runs.
- Before selecting or submitting Deep Research, switch the ChatGPT web app to Pro mode/model.
- After switching to Pro mode, confirm Deep Research is still selected.
- If Pro mode is unavailable or cannot be confirmed, stop and report the blocker instead of submitting the research.
- Output research notes, conclusions, and natural-language JSON fields in Simplified Chinese.
- Keep tickers, company names, product names, source titles, financial metrics, and necessary English terms in their original language when useful.
- Do not paste private portfolio/account data into ChatGPT unless the user explicitly authorizes that exact data transfer.
- Do not place, prepare, simulate, modify, or cancel broker orders. Deep Research is research-only.

## Industry Research Behavior

- Define the industry boundary, value chain, and investable universe before judging the thesis.
- Map first-order winners, second-order beneficiaries, bottlenecks, losers, valuation crowding, and key risks.
- Include representative public companies and ETFs when useful.
- Look for disconfirming evidence such as adoption friction, pricing pressure, policy changes, cyclicality, and valuation overreach.
- Return a theme stance, confidence, bull case, bear case, key variables to watch, and portfolio review implications.

## Company Research Behavior

- Define the company, ticker, business model, current controversy, and research boundary before searching.
- Separate raw facts from conclusions.
- Cover business narrative, products, revenue engine, margins, cash flow, balance sheet, valuation expectations, competition, moat, risks, and catalysts.
- Actively search for thesis-breaking evidence and credible bear cases.
- Return current stance, confidence, updated company narrative, bull case, bear case, key variables to watch, valuation notes, and reviewable action implications.

## Result Handoff

- Each run has a generated package under `runs/deep_research_operator_packages/<run_id>/`.
- Use `prompt.md` as the submission prompt.
- Use `computer_use_handoff.md` as the execution checklist.
- For ChatGPT web submission, prefer a concise user query that summarizes the target, key research scope, Chinese output requirement, and read-only safety rule. Keep the full generated package locally as the audit/source-of-truth artifact.
- If ChatGPT converts a long pasted prompt into a `Pasted text.txt` attachment and the Deep Research plan shows `<No user query>`, stop that run and resubmit with a concise visible query.
- When submitted, mark the run as `web_submitted` and record the ChatGPT conversation URL.
- When complete, return the result through `/v1/portfolio-review/research-tasks/deep-research-results` or save a result JSON into `runs/deep_research_results_inbox/`.
- Include `report_markdown` with the complete final Deep Research memo in Simplified Chinese Markdown; the UI uses this as the expandable original-report area.
- The app converts valid results into source records, company/theme memory updates, and Investment Suggestions.

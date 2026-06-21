# Product Simplification TODOs

Date: 2026-06-13

Goal: turn Portfolio Review Agent from an engineering dashboard into a daily investment workspace.

Core principle: keep the backend audit trail and historical records, but hide engineering details from the main user interface. The primary UI should revolve around account review, industry narratives, company narratives, AI suggestions, and trade rationale.

## Current Implementation Status

Implemented in this pass:

- Investment Suggestions data model, JSON storage, API endpoints, status transitions, and conversion to Trade Journal drafts.
- Trade Journal data model, JSON storage, API endpoints, status transitions, and manual rationale capture.
- Strategy ideas and local research memos now also create Investment Suggestions.
- Main UI navigation now uses Account Overview, Industry Research, Company Research, Investment Suggestions, Trade Journal, and Advanced.
- Account Overview shows pending suggestions; Industry and Company pages show related suggestions; Advanced holds market data, evidence internals, strategy internals, decision log, review trends, and debug payload.
- Chinese toggle includes the new main navigation and new suggestion/journal controls.
- Tests cover suggestion creation/status, strategy-to-suggestion generation, suggestion-to-journal conversion, trade journal status updates, UI smoke checks, compile checks, and live-trading safety grep.
- Account, Industry, and Company pages now have narrative-first cards for asset mix, theme exposure, option exposure, risk summary, company bull/bear cases, and industry bull/bear cases.
- Investment Suggestions and Trade Journal no longer expose suggestion_id / journal_id as primary table columns; the main UI uses Select buttons and keeps IDs behind interaction state/detail exports.
- Research tasks now support a `deep_research` mode with `deep_research_brief` and requested tool placeholders for Computer Use + GPT Deep Research.
- Investment Suggestions list responses now include rank and duplicate metadata so pending/high-priority items sort ahead of lower-value or repeated advice without deleting audit history.
- Manual information/source intake now routes AI-generated advice into Investment Suggestions, linked back to evidence plus company/theme summaries.
- Company summaries now track key variables, valuation notes, and latest information; theme summaries now track key variables and latest information.
- Company and Industry narrative cards now show key variables, valuation notes, and latest information in the main UI.
- Investment Suggestions now include review groups by symbol/theme, stale flags, conflict flags, review buckets, and account-level group summaries for faster review.
- Main Industry/Company tables hide source_id and research_task_id from first-level views; research tasks now use Select buttons with hidden IDs for run/load workflows.
- Suggestion groups now include holding-aware context from the latest account review, including held/watch status, position weight, market value, and position risk flags.
- Company and theme dossiers now include a readable Change Timeline derived from summary versions, showing stance changes, direction, evidence, and key variables.
- Deep Research tasks now create a structured research package with research questions, search queries, source targets, evaluation checklist, decision framework, requested tools, and a read-only safety marker.
- Change Timeline entries now resolve source titles/URLs when the source exists, so narrative changes can be traced back to human-readable source material.
- Account review suggested actions now route into the unified Investment Suggestions inbox with `source_origin=account_review`, preserving the original review as the source.
- Deep Research results can now be ingested through a dedicated endpoint/UI path, then routed through sources, information analysis, evidence, company/theme memory, local memo generation, and Investment Suggestions.
- Deep Research tasks can now create traceable external run records with execution instructions, status history, result payload template, result endpoint, status controls, and read-only safety marker. Result ingestion can bind back to a run and mark it `results_ingested`.
- Deep Research run creation now writes an operator package under `runs/deep_research_operator_packages/<run_id>/`, including `prompt.md`, `result_payload_template.json`, and `package.json`; the CLI can list/show/export these packages and ingest a returned result JSON for later Computer Use automation.
- Deep Research result automation can now use `runs/deep_research_results_inbox/`: external tools can drop a result JSON into the inbox, and `scripts/process_deep_research_results_inbox.py` will ingest it, update memory/suggestions, mark the run as `results_ingested`, and move the file to processed/failed.
- Deep Research automation bridge can now run once from API/UI/CLI or loop from `scripts/run_deep_research_automation_bridge.py --watch`; it creates missing runs/operator packages for queued deep research tasks and processes the result inbox.
- External Deep Research operators now have a claim-next protocol: `POST /v1/portfolio-review/deep-research-automation/claim-next` or `scripts/portfolio_review_cli.py deep-research claim-next` creates any missing run, marks the next ready run as `external_running`, and returns the operator package.
- Investment Suggestion detail now shows the full route from original information/source, analysis/evidence, company or industry narrative update, research/strategy context, AI suggestion, user decision status, and Trade Journal conversion.
- Investment Suggestions summary cards now separate AI Advice, Decisioned, Journaled, and Suggestion Groups so AI advice is visually distinct from accepted decisions and journaled trade logic.
- Deep Research operator packages now include a `computer_use_handoff.md` file, and the app exposes an operator-state API/UI panel showing ready runs, running runs, inbox pending files, package count, and ingested results.
- Investment Suggestions now show an explicit route bar and review filter for AI Advice, Reviewed Advice, Journaled Decisions, Conflicts, Stale Advice, and All Suggestions; suggestion details start with a readable "why am I seeing this?" panel.
- Web GPT Deep Research is now wired through `scripts/web_gpt_deep_research_operator.mjs` for Codex Chrome automation: it claims the next run, opens the logged-in ChatGPT web app, selects Deep Research, submits the operator prompt, records `web_submitted` plus the ChatGPT conversation URL back onto the run, and can optionally wait for a JSON result to POST back into the app. It can be run directly with `node scripts/web_gpt_deep_research_operator.mjs --wait`.
- Deep Research now has separate company and industry templates. Each package includes target-specific research questions, source targets, analysis sections, output requirements, agent behavior, and dynamic expansion rules so the agent can add company/industry-specific modules before submitting to ChatGPT Deep Research. The templates also borrow a repeatable research-system pattern: fixed question banks, explicit context controls, separated raw facts versus conclusions, source tagging, and per-target artifact plans such as Narrative, Product, Business Model, Competition, Risk, Moat, Ceiling, and Disagreement files.
- Deep Research output language is now fixed to Simplified Chinese (`zh-CN`) for research notes, conclusions, and natural-language JSON fields, while tickers, company names, source titles, and necessary English terms can remain in English.

Still to do:

- Replace the remaining visible engineering IDs in Advanced/detail drawers with friendlier copy/detail affordances where useful.
- Make the AI advice flow more explicit in the product: every AI recommendation should first enter Investment Suggestions, then move through user review, accepted/rejected/deferred status, and optionally convert into Trade Journal as the user's own investment rationale.
- Harden automatic extraction against non-JSON Deep Research reports. The web operator now has a JSON result parser and ingest path, but the prompt still relies on ChatGPT returning the requested JSON contract.
- Continue improving Industry and Company pages with richer visual timeline layouts and clickable source drilldowns.
- Improve account-level suggestion grouping with direct links to the newest company/theme narrative changes.
- Extend explicit AI advice routing so future external deep-research outputs use the same traceable suggestion flow.
- Browser plugin verification was blocked by the in-app Browser URL policy, so validation used tests, compile checks, safety grep, and local HTTP HTML checks instead.

## Target Main Navigation

- [x] Account Overview
- [x] Industry Research
- [x] Company Research
- [x] Investment Suggestions
- [x] Trade Journal
- [x] Advanced

Pass:

- The main navigation answers how the user actually invests.
- Engineering pages like raw sources, evidence IDs, strategy IDs, review IDs, and debug payloads are not first-level user experiences.

## P0 - Investment Suggestions Inbox

Problem:

- Today, AI-generated investment advice is scattered across Suggested Actions, Strategy Ideas, Decision Needed, Evidence Queue, and Memory.
- When the user asks "where did AI's advice go?", the product needs a single, obvious answer.

Build:

- [x] Add a unified Investment Suggestions model.
- [x] Each suggestion should include source information, affected objects, suggestion type, recommendation, rationale, risk, linked evidence, linked company/theme summary, and status.
- [x] Route every AI-generated recommendation from user-provided information, company research, industry research, account review, or strategy research into Investment Suggestions.
- [x] Keep the original information and analysis trail linked to each suggestion, so the user can see what caused the recommendation.
- [x] Show where a suggestion came from: direct user note, company update, industry update, account risk review, strategy idea, or deep research.
- [x] Supported statuses: pending_review, accepted, rejected, deferred, converted_to_trade_journal, archived.
- [x] Supported suggestion types: buy, sell, add, trim, hold, watch, protective_put, covered_call, cash_secured_put, hedge, update_thesis, research_more, no_action.
- [x] Create API endpoints for listing, creating, updating status, and linking suggestions.
- [x] Add a main UI page called Investment Suggestions.
- [x] Show pending suggestions in Account Overview.
- [x] Show company-related suggestions on Company Research pages.
- [x] Show industry/theme-related suggestions on Industry Research pages.
- [x] Allow accepted suggestions to be converted into Trade Journal entries.
- [x] Add clearer first-level routing behavior: selecting a suggestion opens traceable detail, while Trade Journal remains the user's recorded decision and rationale.
- [x] Add suggestion detail views that make the full route visible: original information -> analysis/evidence -> company or industry narrative change -> AI suggestion -> user decision -> trade journal entry.

Pass:

- When the user gives AI a new piece of information and AI generates advice, the user can always find that advice in one place.
- Every suggestion is reviewable, traceable, and connected to source information.
- The suggestion is not treated as a trade decision until it is accepted or converted into a Trade Journal entry.
- The user can tell whether a recommendation is only AI advice, an accepted decision, or already recorded as personal trade logic.

Tests:

- Unit tests for suggestion creation and status transitions.
- API tests for suggestion list/detail/status endpoints.
- UI smoke tests for Investment Suggestions page and Account Overview pending queue.
- Workflow test: submit one company-level information item, confirm company memory is updated, an Investment Suggestion is created, and the linked evidence/source can be traced from the suggestion detail.
- Workflow test: accept one suggestion and convert it into a Trade Journal draft while preserving the original recommendation and rationale.

## P0.5 - AI Advice Flow Clarity

Problem:

- If the user gives AI a piece of information and AI returns investment advice, the product must make the advice destination obvious.
- AI advice is not the same thing as the user's final decision, and it should not be mixed with broker execution.

Build:

- [x] Treat Investment Suggestions as the canonical inbox for all AI-generated advice.
- [x] Keep linked source information, evidence, company or industry memory changes, and generated rationale attached to every suggestion.
- [x] Let the user mark each suggestion as pending_review, accepted, rejected, deferred, archived, or converted_to_trade_journal.
- [x] Convert accepted suggestions into Trade Journal drafts when the user wants to record a real investment rationale.
- [x] Improve UI copy so the user always sees this route clearly: Raw Information -> Research/Analysis -> Investment Suggestion -> User Decision -> Trade Journal.
- [x] Add clearer filters and tabs for AI Advice, Reviewed Advice, Journaled Decisions, Conflicts, and Stale Advice.
- [x] Add a compact "why am I seeing this?" panel on suggestion detail pages, using readable source titles instead of IDs.

Pass:

- The user can always answer: "AI gave me this advice; where is it now, what caused it, and have I personally accepted it?"
- The system never treats AI advice as a final trade decision until the user records or accepts it.

## P1 - Account Overview

Build:

- [x] Merge Today, Portfolio, Risk, Review Diff, Suggested Actions, and Action Status into Account Overview.
- [x] Show total assets, cash, market value, positions, asset mix, and option exposure.
- [x] Show current holdings as readable investment cards.
- [x] Show risk summary: concentration, theme exposure, ETF overlap, option exposure, missing thesis, stale thesis.
- [x] Show account-level AI suggestions from the Investment Suggestions Inbox.
- [x] Hide review_id, source_id, evidence_id, strategy_id, raw JSON, and low-level diff tables by default.
- [x] Keep detailed tables available under an Advanced/Audit toggle.

Pass:

- The user can answer "what is going on with my account?" without reading engineering IDs.

## P2 - Industry Research

Build:

- [x] Create an Industry Research page for themes/sectors.
- [x] Each industry/theme should have current stance, confidence, narrative, bull case, bear case, key variables, related companies/ETFs, latest information, and change history.
- [x] Add information input for industry-level notes, URLs, advisor summaries, and hypotheses.
- [x] Add a Deep Research intake path that creates a structured external run package for Computer Use + GPT Deep Research.
- [x] Add actual Browser/Computer Use automation that operates GPT Deep Research submission without manual copy/paste.
- [x] Add automatic extraction of the completed ChatGPT Deep Research report and post the result JSON back without manual copy/paste when the report contains the requested JSON contract.
- [ ] Harden fallback extraction for narrative-only Deep Research reports that do not follow the JSON contract.
- [x] Show whether new information changes the industry narrative.
- [x] Show industry-related AI suggestions.

Pass:

- The user can maintain a long-lived view on a sector/theme and see how new information changes that view.

## P3 - Company Research

Build:

- [x] Create a Company Research page for company-level memory.
- [x] Each company should have current stance, confidence, business story, why bullish, why bearish, key risks, valuation notes, key watch variables, and latest information.
- [x] Add information input for company notes, URLs, advisor summaries, and hypotheses.
- [x] Add a Deep Research intake path that creates a structured external run package for Computer Use + GPT Deep Research.
- [x] Add actual Browser/Computer Use automation that operates GPT Deep Research submission without manual copy/paste.
- [x] Add automatic extraction of the completed ChatGPT Deep Research report and post the result JSON back without manual copy/paste when the report contains the requested JSON contract.
- [ ] Harden fallback extraction for narrative-only Deep Research reports that do not follow the JSON contract.
- [x] Show whether new information changes the company narrative.
- [x] Show company-related AI suggestions.
- [x] Link company pages to current holdings when the symbol is held.

Pass:

- The user can understand why the system is positive/negative/neutral on a company and what changed over time.

## P4 - Trade Journal

Build:

- [x] Add a Trade Journal page.
- [x] Record every buy, sell, add, trim, option hedge, income strategy, or no-action decision.
- [x] Each entry should include symbol, action, date, price, quantity, position impact, user rationale, linked company view, linked industry view, expected outcome, risk, invalidation condition, review date, and post-trade review.
- [x] Allow manual entry of the user's own investment thought.
- [x] Allow accepted AI suggestions to become draft trade journal entries.
- [x] Keep this journal separate from broker execution. It records logic; it does not place orders.

Pass:

- Future review can answer: "What was I thinking when I made this trade?"

## P5 - Advanced / Audit Trail

Move these out of the main UI:

- [x] Raw JSON payloads.
- [x] Review IDs, source IDs, evidence IDs, strategy IDs, analysis IDs.
- [x] Detailed source tables.
- [x] Evidence Queue internals.
- [x] Strategy lifecycle internals.
- [x] Review trends tables.
- [x] Export/debug controls.

Pass:

- Daily use stays clean, but nothing important is lost for debugging or audit.

## P6 - Suggested Deletion / Deprioritization Review

Do not delete immediately. First hide from main UI, then observe usage.

Candidates to remove from first-level UI:

- [x] Market Data standalone page.
- [x] Evidence Queue standalone page.
- [x] Sources standalone page.
- [x] Strategy Desk standalone page.
- [x] Action Status standalone page.
- [x] Review Trends standalone page.
- [x] Debug Payload on Today.

Candidates to keep as backend/internal:

- [x] Source records.
- [x] Evidence classification.
- [x] Company/theme summary versioning.
- [x] Decision log.
- [x] Strategy idea lifecycle.
- [x] Risk policy.
- [x] Review snapshots.

Pass:

- UI becomes simpler without losing traceability.

## P7 - Implementation Order

- [x] Create Investment Suggestions data model and APIs.
- [x] Add Trade Journal data model and APIs.
- [x] Redesign navigation to Account Overview, Industry Research, Company Research, Investment Suggestions, Trade Journal, Advanced.
- [x] Move existing pages into the new structure without deleting data.
- [x] Replace first-level visible engineering IDs with human-readable titles and "Details" drawers.
- [x] Add Deep Research intake placeholders behind industry/company workflows.
- [x] Add Deep Research external run records, status tracking, status controls, result templates, operator packages, claim-next handoff, CLI export/result ingest, result-file inbox processor, automation bridge, API endpoints, and UI review tables.
- [x] Run full test suite, compile check, safety grep, restart, and local HTTP verification.

Pass:

- The product feels like an investment assistant rather than an engineering dashboard.

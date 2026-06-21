# Portfolio Review Agent Next TODOs

Date: 2026-06-12

This roadmap keeps the real-account review system separate from the paper-trading system. It remains read-only: no order placement, no order modification, and no broker trading unlock.

## Current Baseline

- Real Moomoo account read-only sync.
- Manual refresh dashboard at `/review`.
- Portfolio review artifacts, risk checks, trend summaries, and dossiers.
- Source ingestion, evidence queue, company/theme memory, research tasks, research memos, strategy ideas, decision log.
- Strategy ideas include lifecycle state, latest portfolio impact, target-weight risk simulation, and read-only status.

## Product Simplification Track

See `docs/product-simplification-todos.md`.

Goal:

- Turn the UI from an engineering dashboard into an investment workspace.
- Main surfaces should become Account Overview, Industry Research, Company Research, Investment Suggestions, Trade Journal, and Advanced.
- Add a unified Investment Suggestions Inbox so AI-generated advice is no longer scattered across Suggested Actions, Strategy Ideas, Evidence Queue, and Memory.
- Hide engineering IDs and raw/debug records from the main workflow while preserving them in Advanced/Audit Trail.

## P0 - Make Daily Review Comfortable

- [ ] Improve dashboard layout for sustained daily use.
- [x] Add filters/search for symbols, themes, evidence status, research task status, and strategy lifecycle.
- [x] Add better empty/loading/error states for manual refresh and manual review trigger.
- [x] Add detail drawers for company, theme, research task, and strategy idea dossiers.
- [x] Add export buttons for review report, company dossier, and strategy dossier.

Pass:

- User can complete a daily review from the dashboard without opening JSON files.
- Manual refresh is obvious and does not auto-run in the background.
- Every recommendation shows source, reason, current status, and next review action.

Tests:

- HTML smoke tests assert key controls and read-only warnings.
- API smoke tests verify dashboard data endpoints.
- Browser/manual smoke test opens `http://127.0.0.1:8090/review` and confirms the main sections render.

## P1 - Richer Position And Risk Review

- [x] Add review diffs between latest and previous portfolio review.
- [x] Show position changes, weight changes, cash changes, new/closed positions, and option contract changes.
- [x] Add richer ETF overlap logic for QQQ/SPY/sector ETFs and held single stocks.
- [x] Add configurable risk policy file for max position weight, max theme weight, cash floor, and option exposure limits.
- Add option max-loss simulation once strike, premium, expiry, multiplier, and contract side are reliably available.

Pass:

- A new review explains what changed since the last review and why it matters.
- Each risk warning links to affected holdings and the policy threshold.
- Strategy target-weight simulation and portfolio review risk checks use the same policy source.

Tests:

- Unit tests for diff generation.
- Fixture tests for ETF overlap and QQQ proxy exposure.
- Policy tests for configurable thresholds.
- Option risk fixture tests when option detail data exists.

## P2 - Information Intake To Company Memory

- Keep immutable raw source records for advisor notes, tweets, blogs, URLs, and manual notes.
- [x] Add source deduplication by URL/content hash.
- [x] Add information-to-company/theme impact classification with confidence and contradiction tags.
- Maintain latest company summary while preserving every prior summary version.
- [x] Add explicit "what changed in the summary" field when new evidence updates a company or theme.

Pass:

- New information updates company/theme judgment without overwriting original evidence.
- The company page shows latest view, version history, supporting evidence, contradicting evidence, and open questions.
- The user can trace every summary change back to raw source material.

Tests:

- Source dedupe tests.
- Summary versioning tests.
- Contradiction classification fixture tests.
- Dossier aggregation tests.

## P3 - Deep Research Workflow

- [x] Add external source retrieval for research tasks.
- [x] Support research tasks for a company, peer group, industry/theme, ETF, or portfolio-level question.
- [x] Compare user hypotheses against stored/retrieved sources, including independent-source counts.
- [x] Generate research memo sections: bull case, bear case, base case, evidence quality, open questions, portfolio impact, strategy implications.
- [x] Add citations/source refs to memo claims and findings.

Pass:

- A user can submit an idea like "AI capex cycle may be slowing" and receive a structured research memo.
- The memo identifies affected holdings and candidate related symbols beyond QQQ.
- Strategy drafts created from research are linked to evidence and remain non-executable.

Tests:

- Mocked source retrieval tests.
- Memo schema tests.
- Company/theme/portfolio research task fixture tests.
- Strategy idea generation tests.

## P4 - Strategy Idea System

- [x] Add strategy review checklist by type: buy stock, trim stock, protective put, covered call, cash-secured put, hedge, hold/watch.
- [x] Add lifecycle actions: reviewing, accepted, rejected, deferred, superseded, expired, archived.
- [x] Add target-weight and target-date fields to strategy ideas.
- [x] Add "decision needed" queue sorted by priority and expiry.
- [x] Add strategy conflict detection, such as "buy more" and "trim" ideas for the same symbol.

Pass:

- Every strategy idea shows why it exists, what would invalidate it, what data is missing, and how it affects portfolio risk.
- Conflicting strategy ideas are visible instead of silently coexisting.
- Accepted/rejected/deferred decisions are journaled.

Tests:

- Lifecycle transition tests.
- Checklist-by-type tests.
- Conflict detection tests.
- Decision log tests.

## P5 - Account Review Cadence

- Keep manual trigger as the default operating mode.
- Add optional generated daily/weekly checklist artifacts without enabling automatic launch by default.
- Add review snapshots for account value, cash, positions, open option exposures, risk checks, and suggested actions.
- [x] Add "review complete" decision entries so the system knows which warnings were acknowledged.

Pass:

- User can manually run a review, review warnings, record decisions, and mark the review complete.
- Historical reviews show what was known and what was decided at the time.

Tests:

- [x] Review-complete API tests.
- Historical trend tests.
- Decision acknowledgment tests.

## P6 - Data Sources And Integrations

- Keep Moomoo as the primary broker/account source for now.
- [x] Add optional market data adapters behind interfaces, not hard-coded provider dependencies.
- Defer paid or unavailable option data sources until access is confirmed.
- Add import paths for user-provided advisor notes or exported course notes.
- Add URL ingestion and later authenticated browser-assisted fetch where needed.

Pass:

- The system can operate with Moomoo-only account data.
- Missing external data is shown as "data unavailable" rather than blocking the review.
- New data providers can be added without changing the core review model.

Tests:

- [x] Adapter interface tests.
- [x] Missing-data degradation tests.
- [x] URL ingestion tests.

## P7 - Safety And Separation

- Preserve project separation from `/Users/welcome/Documents/trading agent`.
- Keep all APIs under `/v1/portfolio-review/*`.
- Keep all artifacts under this project's `runs/` and `data/`.
- Continue safety grep in verification for forbidden trading calls.
- [x] Add tests that assert no execution endpoints exist.

Pass:

- The project remains real-account read-only.
- There are no execution imports, no broker unlock calls, and no order submit/cancel/modify APIs.

Tests:

- Safety grep.
- [x] API route inventory tests.
- Import boundary tests.

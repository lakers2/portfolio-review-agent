# Portfolio Review Agent PRD

Date: 2026-06-12

## 1. Product Positioning

Portfolio Review Agent is the account-aware layer of the Trading Agent system.

The goal is not to make the system trade more often. The goal is to make the system understand the user's actual portfolio, review it on a schedule, connect new information to existing positions, and produce actionable but reviewable portfolio decisions.

Target workflow:

```text
account snapshot
positions and orders
thesis registry
incoming information
market context
  -> portfolio exposure analysis
  -> thesis health review
  -> risk and option review
  -> suggested actions / no-action list
  -> review artifacts and dashboard
```

This module is real-account review first. It should connect to the user's real Moomoo account in read-only mode, understand real positions and real portfolio risk, and produce review artifacts. It must not submit real orders.

## 1.1 Project Separation

Portfolio Review Agent should be built as a separated project surface, not mixed into the existing paper-trading execution project.

Recommended separation:

```text
portfolio-review-agent/
  src/portfolio_review_agent/
  scripts/
  data/
  runs/
  docs/
  tests/
```

If it remains in the current repository during early development, it must still use separated module names, separated artifact directories, separated CLI commands, and separated API namespaces:

```text
src/portfolio_review_agent/
scripts/portfolio_review_*.py
data/portfolio_review/
runs/portfolio_review/
/v1/portfolio-review/*
```

The old paper-trading system may be used only as a reference or as a source of reusable contracts. Portfolio Review Agent must not import or call broker execution modules, paper campaign modules, auto-submit modules, or order submit/cancel paths.

Allowed shared concepts:

- sanitized broker/account snapshot model
- instrument scope model
- read-only market context helpers
- dashboard rendering patterns
- test utilities that do not submit orders

Forbidden coupling:

- no dependency on `MoomooPaperExecutionService`
- no dependency on paper campaign runners
- no dependency on strategy order planners
- no writes to paper execution ledger
- no shared artifact path with paper trading runs
- no API endpoint that can submit, cancel, or modify orders

Integration between the two projects should happen through explicit JSON artifacts or stable read-only APIs, not shared mutable state.

## 2. User Fit

The user is a medium-to-long-term investor:

- Does not trade intraday or high frequency.
- Starts from companies or themes with acceptable fundamentals.
- Uses strategies and trade structures to seek excess return.
- Changes holdings infrequently.
- Relies heavily on a trusted advisor's course and daily market/company commentary.
- Also reads public accounts, Twitter/X, blogs, and company-level analysis.
- Does not deeply model full financial statements, but cares about PE, cash flow, business story, moat, growth, and obvious fundamental risk.

Therefore the assistant should behave more like:

```text
investment thesis organizer
portfolio risk reviewer
strategy expression assistant
decision journal keeper
```

and less like:

```text
short-term signal bot
intraday execution engine
fully autonomous black-box trader
```

## 3. Core Jobs To Be Done

### 3.1 Know The Account

The system should answer:

- What accounts are connected?
- Which account is the active review account?
- What is the latest account value, cash, buying power, and market value?
- What positions exist?
- What open orders and recent fills exist?
- What options are held, when do they expire, and what risk do they create?

Current foundation:

- `MoomooAdapter.get_portfolio_snapshot()`
- `scripts/read_moomoo_paper_portfolio.py --write-ledger`
- `PortfolioSnapshot`, `AccountSnapshot`, `PrdPosition`
- SQLite tables for account snapshots and positions
- Review workbench `portfolio_summary`

Gap:

- Current flow is paper-account focused and must be generalized to real-account read-only review.
- Position review is shallow.
- No thesis binding.
- No real-account read-only mode.
- No daily position-level risk report.

### 3.2 Understand Portfolio Exposure

The system should calculate:

- Position market value and portfolio weight.
- Cash percentage.
- Single-position concentration.
- Theme/sector exposure, such as AI, semiconductors, mega-cap tech, energy, banks.
- ETF plus single-stock overlap, such as `QQQ + NVDA + MSFT + SMH`.
- Option exposure by underlying, expiration, DTE, strike, premium, moneyness, and direction.
- Positions without clear thesis.
- Positions whose thesis is stale.

Output should separate:

- hard alerts: must review
- soft warnings: worth watching
- no-action notes: reviewed and no action needed

### 3.3 Bind Positions To Thesis

Every meaningful position should have a thesis card:

```yaml
symbol: US.NVDA
role: core
status: active
time_horizon: 6-18 months
why_hold: AI data center growth and strong ecosystem position.
business_story: Nvidia captures accelerator demand across cloud, enterprise AI, and software stack.
base_case:
  - data center revenue keeps growing
  - margins remain resilient
  - AI capex cycle stays healthy
bear_case:
  - export restrictions intensify
  - hyperscaler capex slows
  - competition pressures margins
invalidation:
  - data center growth materially slows
  - gross margin trend breaks
  - major customers cut AI capex
review_frequency: weekly
source_refs:
  - advisor_2026_06_12
```

The daily review should evaluate:

- Is the position still aligned with the thesis?
- Did new information support, weaken, or contradict the thesis?
- Is the current position size aligned with conviction?
- Does the strategy structure still fit the thesis?

### 3.4 Connect New Information To The Portfolio

The existing Information-To-Trade flow should become portfolio-aware.

When the user provides a note, URL, tweet, blog, or advisor summary, the system should:

1. Extract instrument scope: primary stock, ETF, sector/theme, peers.
2. Check if any extracted symbols are already held.
3. Check if the symbols are related to current holdings through ETF/theme overlap.
4. Classify the information:
   - thesis support
   - thesis warning
   - new opportunity
   - hedge/protection candidate
   - ignore/no action
5. Generate suggested action:
   - no action
   - add to watchlist
   - update thesis
   - reduce position
   - add exposure
   - replace single stock with ETF
   - add protective put
   - covered call / cash-secured put candidate
   - review-only action draft

### 3.5 Suggest Strategy Expression

The assistant should not only say "buy" or "sell".

For medium-to-long-term holdings, it should propose structures:

- Buy stock/ETF.
- Add gradually.
- Reduce gradually.
- Hold and do nothing.
- Protective put.
- Covered call.
- Cash-secured put.
- ETF instead of single stock.
- Pair core stock with sector ETF.
- Hedge with QQQ/SPY/sector ETF.
- Add to watchlist with trigger conditions.

V1 can remain conservative:

- Stock/ETF buy/hold/reduce suggestions.
- Protective put suggestions.
- Watchlist and thesis updates.
- Covered call and cash-secured put as analysis-only until options risk rules are stronger.

### 3.6 Produce Daily And Weekly Reviews

Daily review should be concise:

```text
Portfolio Daily Review

1. Account Snapshot
2. Position Weights
3. Concentration And Theme Exposure
4. Option Expiration And Hedge Review
5. Thesis Alerts
6. Information Impact Since Last Review
7. Suggested Actions
8. No-Action List
```

Weekly review should be deeper:

```text
Portfolio Weekly Review

1. Portfolio Change
2. Performance And Attribution
3. Thesis Health By Position
4. Risk Concentration
5. New Information Digest
6. Strategy Adjustments
7. Watchlist Changes
8. Next Week Review Items
```

## 4. Non-Goals For V1

- No live trading.
- No real-account orders from this module.
- No intraday trading engine.
- No tax optimization.
- No full fundamental modeling platform.
- No complete historical options backtest unless historical options data is available.
- No promise that the assistant's analysis is financial advice.

## 5. Safety And Privacy Requirements

Hard rules:

- Real account mode is read-only.
- Do not call `unlock_trade`.
- Do not add executable `TrdEnv.REAL` order paths.
- Mask account IDs in artifacts and logs.
- Keep raw broker payloads, but sanitize sensitive account fields.
- Store real read-only portfolio artifacts separately from paper artifacts.
- Portfolio Review Agent must not generate executable broker order plans in V1.
- If account sync fails, produce a no-data review instead of guessing.

Recommended account modes:

```text
real_readonly_moomoo  can read account/positions only, no order submit
manual_snapshot       user-imported CSV/JSON when broker read-only is unavailable
paper_moomoo          legacy/debug fallback, not the V1 target for this module
```

## 6. Data Model

### 6.1 Account Snapshot

Existing `AccountSnapshot` should remain the base model. Add derived fields in review outputs:

```json
{
  "snapshot_id": "acct_...",
  "broker": "moomoo",
  "account_id": "masked",
  "account_mode": "real_readonly_moomoo",
  "currency": "USD",
  "cash": 100000,
  "buying_power": 100000,
  "total_assets": 100000,
  "market_value": 0,
  "captured_at": "2026-06-12T00:00:00Z"
}
```

### 6.2 Position Review Row

```json
{
  "symbol": "US.NVDA",
  "asset_class": "EQUITY",
  "quantity": 10,
  "average_price": 120,
  "market_price": 130,
  "market_value": 1300,
  "unrealized_pnl": 100,
  "weight": 0.13,
  "theme_tags": ["semiconductors_ai", "mega_cap_ai_cloud"],
  "thesis_id": "thesis_US_NVDA",
  "thesis_status": "active",
  "risk_flags": ["single_position_above_soft_limit"]
}
```

### 6.3 Thesis Registry

Store under:

```text
data/thesis_registry.json
```

or later in SQLite.

Suggested shape:

```json
{
  "theses": [
    {
      "thesis_id": "thesis_US_NVDA",
      "symbol": "US.NVDA",
      "role": "core",
      "status": "active",
      "time_horizon": "6-18 months",
      "why_hold": "...",
      "invalidation": ["..."],
      "review_frequency": "weekly",
      "last_reviewed_at": "2026-06-12T00:00:00Z",
      "source_refs": []
    }
  ]
}
```

### 6.4 Portfolio Review Artifact

Write every daily/weekly review to:

```text
runs/portfolio_reviews/<review_id>/review.json
runs/portfolio_reviews/<review_id>/report.md
```

Example summary:

```json
{
  "review_id": "prv_...",
  "created_at": "2026-06-12T00:00:00Z",
  "account_mode": "real_readonly_moomoo",
  "account_snapshot_id": "acct_...",
  "positions": 6,
  "alerts": 2,
  "suggested_actions": 1,
  "no_action_count": 5,
  "live_trading": "forbidden"
}
```

## 7. CLI Design

### 7.1 Sync Account Snapshot

```bash
PYTHONPATH=src .venv/bin/python scripts/sync_portfolio_snapshot.py \
  --broker moomoo \
  --account-mode real_readonly_moomoo \
  --write-ledger
```

Optional paper/debug fallback:

```bash
PYTHONPATH=src .venv/bin/python scripts/sync_portfolio_snapshot.py \
  --broker moomoo \
  --account-mode paper_moomoo \
  --write-ledger
```

Manual import fallback:

```bash
PYTHONPATH=src .venv/bin/python scripts/import_portfolio_snapshot.py \
  --input data/manual_portfolio_snapshot.csv
```

Status: implemented as `scripts/import_portfolio_snapshot.py`; account mode is inferred as `manual_snapshot`.

### 7.2 Run Portfolio Review

```bash
PYTHONPATH=src .venv/bin/python scripts/run_portfolio_review.py \
  --account-mode real_readonly_moomoo \
  --review-type daily
```

With information impact:

```bash
PYTHONPATH=src .venv/bin/python scripts/run_portfolio_review.py \
  --account-mode real_readonly_moomoo \
  --review-type daily \
  --include-information-trades
```

### 7.3 Thesis Management

```bash
.venv/bin/python scripts/portfolio_review_cli.py thesis list
.venv/bin/python scripts/portfolio_review_cli.py thesis show US.NVDA
```

## 8. API Design

### 8.1 Read Endpoints

```text
GET /v1/portfolio-review/health
GET /v1/portfolio-review/reviews/summary
GET /v1/portfolio-review/reviews/{review_id}
GET /v1/portfolio-review/thesis
GET /v1/portfolio-review/information
```

### 8.2 Write/Run Endpoints

These should remain local-only and guarded.

```text
POST /v1/portfolio-review/reviews/run
POST /v1/portfolio-review/thesis
POST /v1/portfolio-review/thesis/{symbol}/review
POST /v1/portfolio-review/information
```

Example:

```json
{
  "account_mode": "real_readonly_moomoo",
  "review_type": "daily",
  "include_information_trades": true,
  "write_artifacts": true
}
```

## 9. Frontend Design

Add a real Portfolio tab in the local Trading Agent Console.

Required sections:

- Account snapshot: assets, cash, buying power, market value.
- Position table: symbol, quantity, cost, market price, value, weight, PnL, thesis status.
- Exposure map: by asset class, theme, ETF overlap, option underlying.
- Risk alerts: concentration, stale thesis, option expiry, missing data.
- Thesis cards: per holding.
- Information impact: latest information analyses that touch current positions.
- Suggested actions: with reasons and risk checks.
- No-action list: positions reviewed with no action.
- Artifact links: latest daily/weekly reports.

V1 can be table-first. Charts can be added later.

## 10. Risk Rules V1

Defaults for review warnings, not automatic rejection:

```yaml
max_single_position_weight_warn: 0.20
max_theme_weight_warn: 0.45
max_option_premium_exposure_warn: 0.03
min_cash_weight_warn: 0.05
stale_thesis_days_warn: 30
option_expiration_days_warn: 14
missing_thesis_warn: true
```

Review should classify:

```text
PASS  reviewed, no issue
WARN  review recommended
FAIL  data missing or hard safety issue
INFO  useful context
```

## 11. Suggested Action Model

Every suggestion should be structured:

```json
{
  "action_id": "act_...",
  "symbol": "US.NVDA",
  "action_type": "hold | review | reduce | add | hedge | watchlist | update_thesis | action_draft",
  "priority": "low | medium | high",
  "reason": "...",
  "evidence_refs": [],
  "risk_checks": [],
  "requires_user_review": true,
  "order_plan": null
}
```

For the user's style, `hold` and `no_action` are first-class outcomes.

## 12. Boundary With Existing System

### Information-To-Trade Boundary

Portfolio Review Agent can consume Information-To-Trade artifacts as read-only inputs. It should not call the old execution pipeline directly.

Use `instrument_scope` fields from information artifacts to match information to holdings:

- primary symbol held directly
- related peer held
- ETF overlap
- theme overlap
- hedge relationship

### Auto Research Boundary

Portfolio Review Agent may read strategy research outputs as read-only context, but it should not promote, schedule, or execute strategies. If a research candidate affects current portfolio risk, the review can surface a warning. Example:

- If portfolio is already heavily AI/semiconductor exposed, a QQQ/SMH/NVDA candidate should receive a concentration warning.

### Execution Boundary

Portfolio Review Agent V1 is review-only. It may create an action draft, but not an executable broker order plan. If a later workflow needs paper execution or real execution, that must be handled by a separate execution module and a separate safety decision.

### Review Workbench Boundary

The old review workbench can link to Portfolio Review Agent summaries, but Portfolio Review Agent should have its own dashboard/API namespace. If a combined dashboard is created later, it should aggregate read-only summaries rather than sharing execution state.

Add:

```json
{
  "portfolio_review_summary": {},
  "position_risk_summary": {},
  "thesis_summary": {},
  "information_impact_summary": {}
}
```

## 13. Pass Criteria

V1 is accepted when:

- The system can sync a Moomoo real-account read-only portfolio snapshot and write it to ledger.
- The system can produce a daily portfolio review artifact even when positions are empty.
- The system can compute position weights and concentration warnings when positions exist.
- The system can detect positions without thesis records.
- The system can bind a thesis record to a position.
- The system can connect latest information-trade analyses to held positions using `instrument_scope`.
- The system can produce `suggested_actions` and `no_action` lists.
- The local dashboard shows portfolio review summary, positions, risk alerts, thesis status, and action list.
- All artifacts state live trading is forbidden.
- Full tests pass.
- Safety grep has no executable `TrdEnv.REAL` or `unlock_trade(` path.

## 14. Implementation To Do

### Phase A - PRD And Data Contracts

- [x] Write Portfolio Review Agent PRD.
- [x] Define `PortfolioReview`, `PositionReview`, `PortfolioRiskCheck`, `ThesisRecord`, and `SuggestedAction` dataclasses.
- [x] Define default portfolio risk policy config.
- [x] Add sample `data/thesis_registry.example.json`.
- [x] Add tests for model serialization and empty portfolio review.

Pass:

- Models serialize with `to_jsonable`.
- Empty portfolio review returns valid artifact and no false alerts.

### Phase B - Portfolio Snapshot Sync

- [x] Generalize snapshot sync into `scripts/sync_portfolio_snapshot.py`.
- [x] Support `account_mode=real_readonly_moomoo` as the V1 default.
- [x] Keep `account_mode=paper_moomoo` only as an optional debug fallback.
- [x] Write snapshots to:
  - `runs/ledger/moomoo/real_readonly_moomoo/portfolio_snapshot.json`
  - `runs/ledger/portfolio_snapshots/<snapshot_id>.json`
  - SQLite `account_snapshots` and `positions`
- [x] Add account ID masking tests.

Pass:

- Sync works for real account in read-only mode.
- Missing OpenD returns a clear degraded/no-data result.
- Snapshot is stored in JSON and SQLite.

### Phase C - Position And Risk Review

- [x] Implement `portfolio_review.py`.
- [x] Compute position weights, cash weight, asset-class exposure, theme exposure, and option exposure.
- [x] Reuse independent theme rules for position tagging.
- [x] Add risk checks:
  - single position concentration
  - theme concentration
  - missing thesis
  - stale thesis
  - option DTE warning
  - low cash
- [x] Write `runs/portfolio_reviews/<review_id>/review.json`.
- [x] Render `runs/portfolio_reviews/<review_id>/report.md`.

Pass:

- Review works for empty, equity-only, ETF-heavy, and option-containing portfolios.
- Warnings are deterministic and tested.

### Phase D - Thesis Registry

- [x] Add thesis registry reader.
- [x] Add thesis registry writer.
- [x] Add CLI:
  - `thesis list`
  - `thesis show SYMBOL`
  - `thesis upsert`
  - `thesis review`
- [x] Add missing-thesis detection.
- [x] Add stale-thesis detection.
- [x] Add thesis health summary in portfolio review.

Pass:

- A holding with no thesis gets a warning.
- A holding with fresh thesis clears the missing/stale warnings.

### Phase E - Information Impact

- [x] Add matcher from information trade `instrument_scope` to current holdings.
- [x] Classify impact:
  - direct position impact
  - peer impact
  - ETF/theme overlap
  - hedge impact
- [x] Add latest information references to portfolio review.
- [x] Add suggested thesis updates when new information supports or contradicts a position.

Pass:

- NVDA information matches NVDA position directly.
- Semiconductor theme information matches SMH/NVDA/AMD exposure.
- Irrelevant information is recorded as no direct portfolio impact.

### Phase F - Suggested Actions

- [x] Generate structured action list.
- [x] Make `hold/no_action` explicit.
- [x] Add action types:
  - review
  - update_thesis
  - watchlist
  - reduce
  - add
  - hedge
  - action_draft
- [x] Keep all Portfolio Review actions non-executable in V1.
- [x] If a suggestion implies a trade, record it as a review-only action draft.

Pass:

- Each action has reason, priority, risk checks, and review requirement.
- No action is produced when there is insufficient evidence or no portfolio impact.

### Phase G - API And Frontend

- [x] Add `/v1/portfolio-review/reviews/summary`.
- [x] Add `/v1/portfolio-review/reviews/run`.
- [x] Add `/v1/portfolio-review/thesis` endpoint.
- [x] Add local `/review`.
- [x] Add position table, risk alerts, thesis status, information impact, and action list.
- [x] Add artifact links to latest report through review summaries.

Pass:

- Browser UI can review latest portfolio state without reading JSON manually.
- API remains local and read-oriented by default.

### Phase H - Scheduler

- [x] Add daily portfolio review step to `run_daily_cycle.py`.
- [x] Add launchd plan support for portfolio review.
- [x] Add failure handling:
  - broker unavailable
  - stale snapshot
  - thesis registry missing
  - information source errors
- [x] Add report summary to daily cycle artifact.

Pass:

- Daily cycle produces a portfolio review every run.
- Failure produces a reviewable no-data report, not silent failure.

### Phase I - Real Account Read-Only Hardening

- [x] Investigate Moomoo real account read-only API behavior locally.
- [x] Confirm account/position reads worked without calling `unlock_trade`.
- [x] Keep `real_readonly_moomoo` read-only.
- [x] Confirm real read-only snapshots are stored separately from paper snapshots.
- [x] Add explicit UI label: `REAL ACCOUNT READ-ONLY`.
- [x] Add tests that real read-only mode cannot submit orders.

Pass:

- Real account data can be read without enabling trading execution, or the feature remains blocked with a clear explanation.
- No real order path exists.

### Phase J - Information Inbox And Evidence Memory

- [x] Add immutable source ingestion under `runs/sources/<source_id>.json`.
- [x] Add manual information import through API and dashboard.
- [x] Add evidence queue with review statuses.
- [x] Preserve source refs and original information separately from derived analysis.
- [x] Add URL fetch/extraction for web pages.
- [ ] Add import adapters for advisor notes, tweets, blogs, newsletters, and transcripts.

Pass:

- Raw source content is preserved.
- Derived analysis can be regenerated or superseded without deleting the original source.
- Evidence can be accepted, rejected, deferred, or marked as needing research.
- URL import stores fetch metadata, extracted text, and any fetch error without breaking manual source import.

### Phase K - Company And Theme Memory

- [x] Add company summary version history under `runs/company_memory`.
- [x] Add theme summary version history under `runs/theme_memory`.
- [x] Update company memory when new company-specific information is imported.
- [x] Update theme memory when sector tags or symbol theme rules are matched.
- [x] Show company and theme summaries in the dashboard.
- [x] Add company/theme dossier aggregation across summaries, evidence, sources, research tasks, strategy ideas, and decisions.
- [ ] Add richer company profile fields: moat, business model, valuation view, catalysts, key metrics, invalidation triggers.
- [ ] Add richer theme profile fields: macro driver, supply chain, affected companies, winners, losers, watchlist.

Pass:

- New information creates a new immutable summary version.
- Latest company/theme summary points back to evidence and prior versions.
- Current view can change while historical summaries remain readable.
- Company/theme detail views show the active judgment together with supporting evidence, source material, research tasks, strategy ideas, and decision history.

### Phase L - Research Workflow

- [x] Add research task queue for company, sector, and portfolio questions.
- [x] Add local research memo generation from stored evidence and memory.
- [x] Let sector/theme research tasks read theme memory.
- [x] Generate evidence-backed strategy drafts from completed research memos.
- [ ] Add external source retrieval for specific research tasks.
- [ ] Add deep-search workflow that compares user hypotheses against independent sources.
- [ ] Add confidence scoring, contradiction detection, and open-question tracking.

Pass:

- A user note can become a research task.
- A research task can produce a memo, evidence refs, open questions, and strategy ideas.
- The memo distinguishes bull case, bear case, and portfolio impact.

### Phase M - Strategy Idea And Decision System

- [x] Add non-executable strategy ideas.
- [x] Add strategy statuses and decision log.
- [x] Preserve `live_trading=forbidden` on every strategy idea.
- [x] Add deterministic strategy priority ordering.
- [x] Add strategy lifecycle rules for stale, expired, superseded, and rejected ideas.
- [ ] Add strategy review checklist by strategy type, including option-specific review fields.
- [x] Connect strategy ideas to latest portfolio sizing and matching risk checks.
- [x] Add target-weight risk simulation for proposed strategy sizing.
- [ ] Add option max-loss simulation when options premium/Greeks data is available.

Pass:

- Strategy ideas never submit or schedule orders.
- Each strategy idea links back to evidence, research task, or manual thesis.
- Accepted/rejected/deferred decisions are recorded with timestamps and notes.
- Strategy lifecycle states are visible in list and detail views.
- Strategy ideas show current position weight, target weight, sizing context, projected exposure effect, matching risk checks, simulated risk breaches, pass/fail state, and read-only impact notes.

### Phase N - Portfolio Review Workbench

- [x] Add local dashboard at `/review`.
- [x] Add manual refresh and manual review trigger.
- [x] Add tables for risk analytics, sources, evidence, research tasks, strategy ideas, company summaries, theme summaries, decision log, and trends.
- [x] Add company/theme dossier details in the dashboard.
- [x] Add research task and strategy idea dossier details in the dashboard.
- [ ] Improve layout for sustained daily use.
- [ ] Add dedicated detail pages or drawers with better layout for company, theme, research task, and strategy idea dossiers.
- [ ] Add visual trend charts and review diff summaries.

Pass:

- User can understand current holdings, changes, risk, evidence, and recommendations without opening JSON files.
- Manual refresh is the default; no background auto-refresh is required for V1.
- The dashboard remains clearly read-only.

### Phase O - External Data And Market Context

- [ ] Add market-data-backed sector taxonomy, beta/proxy exposure, correlations, and benchmark context.
- [ ] Add options data enrichment when a usable provider is available.
- [ ] Add news/blog/web retrieval with source attribution.
- [ ] Add valuation and fundamental metric snapshots where available.
- [ ] Add watchlist/candidate company tracking outside current holdings.

Pass:

- External data is cached with source refs and timestamps.
- Missing external data degrades gracefully.
- No external data adapter can place trades.

## 15. Module Test Plan

This section defines what must be tested after each module is completed. A phase is not considered done until its automated tests, CLI/API smoke tests, artifact checks, and safety checks pass.

### 15.1 Phase A - Data Contracts

Automated tests:

```bash
PYTHONPATH=src .venv/bin/python -m unittest tests.test_portfolio_review_models
```

Test cases:

- `PortfolioReview`, `PositionReview`, `PortfolioRiskCheck`, `ThesisRecord`, and `SuggestedAction` serialize through `to_jsonable`.
- Empty positions produce a valid review object.
- Account IDs are masked in serialized artifacts.
- Default risk policy loads without external config.

Pass criteria:

- All model tests pass.
- Empty review includes `live_trading=forbidden`.
- No raw account ID appears in generated JSON.

### 15.2 Phase B - Real Account Read-Only Snapshot Sync

Automated tests:

```bash
PYTHONPATH=src .venv/bin/python -m unittest tests.test_portfolio_snapshot_sync
```

CLI smoke tests:

```bash
PYTHONPATH=src .venv/bin/python scripts/sync_portfolio_snapshot.py \
  --broker moomoo \
  --account-mode real_readonly_moomoo \
  --write-ledger
```

Failure-mode smoke test:

```bash
PYTHONPATH=src .venv/bin/python scripts/sync_portfolio_snapshot.py \
  --broker moomoo \
  --account-mode real_readonly_moomoo \
  --host 127.0.0.1 \
  --port 1
```

Test cases:

- Real read-only snapshot can be fetched without calling `unlock_trade`.
- Snapshot writes to `runs/ledger/moomoo/real_readonly_moomoo/portfolio_snapshot.json`.
- Snapshot also writes to `runs/ledger/portfolio_snapshots/<snapshot_id>.json`.
- SQLite `account_snapshots` and `positions` are updated.
- OpenD unavailable returns a structured degraded/no-data result.

Pass criteria:

- Snapshot contains account summary and positions, or an explicit no-data result.
- Account identifiers are masked.
- Real read-only path never submits orders.

### 15.3 Phase C - Position And Risk Review

Automated tests:

```bash
PYTHONPATH=src .venv/bin/python -m unittest tests.test_portfolio_review
```

CLI smoke test:

```bash
PYTHONPATH=src .venv/bin/python scripts/run_portfolio_review.py \
  --account-mode real_readonly_moomoo \
  --review-type daily
```

Test cases:

- Empty portfolio produces no false concentration warnings.
- Equity-only portfolio computes weights and single-position warnings.
- ETF-heavy portfolio computes ETF overlap and theme exposure.
- Option-containing portfolio computes underlying, DTE, premium exposure, moneyness, and expiry warning.
- Low-cash portfolio emits a cash warning.
- Missing snapshot produces a no-data report.

Pass criteria:

- `review.json` and `report.md` are written under `runs/portfolio_reviews/<review_id>/`.
- Risk checks are deterministic.
- Every warning includes reason, severity, and affected symbol/theme.

### 15.4 Phase D - Thesis Registry

Automated tests:

```bash
PYTHONPATH=src .venv/bin/python -m unittest tests.test_thesis_registry
```

CLI smoke tests:

```bash
.venv/bin/python scripts/portfolio_review_cli.py thesis list
.venv/bin/python scripts/portfolio_review_cli.py thesis show US.NVDA
```

Test cases:

- Registry loads from `data/thesis_registry.json`.
- Missing registry falls back to an empty registry with a warning.
- Holding without thesis emits `missing_thesis`.
- Holding with fresh thesis clears missing/stale warnings.
- Holding with stale `last_reviewed_at` emits `stale_thesis`.

Pass criteria:

- Thesis status appears in each position review row.
- Thesis warnings are visible in CLI/API/frontend artifacts.

### 15.5 Phase E - Information Impact

Automated tests:

```bash
PYTHONPATH=src .venv/bin/python -m unittest tests.test_portfolio_review
```

Smoke test:

```bash
PYTHONPATH=src .venv/bin/python scripts/import_information_analysis.py \
  --summary "Nvidia AI GPU demand looks strong but export restriction risk remains." \
  --primary-symbol NVDA \
  --related-symbol SMH \
  --sector-tag semiconductors_ai \
  --impact-direction supports_thesis \
  --confidence medium \
  --source-ref advisor_note

PYTHONPATH=src .venv/bin/python scripts/run_portfolio_review.py \
  --account-mode real_readonly_moomoo \
  --review-type daily \
  --include-information-trades
```

Test cases:

- NVDA information matches an NVDA holding directly.
- Semiconductor information matches SMH/NVDA/AMD exposure through theme and peers.
- QQQ information matches QQQ holdings and related mega-cap exposure.
- Irrelevant information appears as no direct portfolio impact.
- Contradictory evidence can create a thesis warning instead of an add/hold suggestion.
- Imported information is stored under `runs/information_analyses/<analysis_id>/analysis.json`.

Pass criteria:

- Review artifact includes `information_impacts`.
- Each impact has source analysis id, match type, affected holdings, direction, confidence, suggested follow-up, and suggested thesis update.

### 15.6 Phase F - Suggested Actions

Automated tests:

```bash
PYTHONPATH=src .venv/bin/python -m unittest tests.test_portfolio_review
```

Test cases:

- Low-risk unchanged thesis produces `hold` or `no_action`.
- Missing thesis produces `update_thesis`.
- High concentration produces `review` or `reduce` action draft.
- Weakening thesis plus high exposure produces higher-priority review action.
- Option near expiration produces `review` or `hedge` action draft.
- No action is executable in V1.

Pass criteria:

- Every action has `action_id`, `action_type`, priority, reason, risk checks, and `requires_user_review=true`.
- No action contains an executable broker order plan.

### 15.7 Phase G - API And Frontend

Automated tests:

```bash
PYTHONPATH=src .venv/bin/python -m unittest tests.test_portfolio_review_api tests.test_review_app
```

API smoke tests:

```bash
PYTHONPATH=src .venv/bin/python scripts/serve_api.py
```

Then open:

```text
http://127.0.0.1:8088/review
```

Test cases:

- `GET /v1/portfolio-review/reviews/summary` returns latest review summary.
- `POST /v1/portfolio-review/reviews/run` writes a new review artifact.
- `GET /v1/portfolio-review/thesis` returns thesis registry summary.
- `POST /v1/portfolio-review/information` writes a local manual information analysis.
- `GET /v1/portfolio-review/information` lists local information analyses.
- Frontend shows account snapshot, positions, risk alerts, thesis status, information impact, suggested actions, and report links.
- Frontend clearly labels `REAL ACCOUNT READ-ONLY`.

Pass criteria:

- Browser can review latest portfolio state without opening JSON manually.
- API errors are structured and visible in the UI.
- UI does not expose raw account IDs.

### 15.8 Phase H - Scheduler

Automated tests:

```bash
PYTHONPATH=src .venv/bin/python -m unittest tests.test_daily_cycle_portfolio_review tests.test_launchd_plan
```

CLI smoke tests:

```bash
PYTHONPATH=src .venv/bin/python scripts/run_daily_cycle.py
PYTHONPATH=src .venv/bin/python scripts/install_daily_cycle_launchagent.py --plan-json
PYTHONPATH=src .venv/bin/python scripts/install_daily_cycle_launchagent.py --plan-json --write-plist
```

Test cases:

- Daily cycle includes portfolio snapshot sync and portfolio review step.
- Broker unavailable creates a no-data review artifact.
- Existing review is not overwritten.
- Launchd plan and generated plist show portfolio review command and target log paths.

Pass criteria:

- Daily cycle report references the portfolio review id.
- Failed portfolio sync is reviewable, not silent.
- Generated launchd plist remains explicit and is not automatically loaded.

### 15.9 Phase I - Real Account Read-Only Hardening

Automated tests:

```bash
PYTHONPATH=src .venv/bin/python -m unittest tests.test_real_readonly_safety
```

Safety checks:

```bash
rg -n "unlock_trade\\(|TrdEnv\\.REAL|place_order|modify_order|cancel_order" src scripts
```

Manual verification:

- Confirm Moomoo can read real account/positions without unlocking trade.
- Confirm real read-only account mode cannot call submit/cancel/order-modification code.
- Confirm artifacts are stored separately from paper artifacts.

Pass criteria:

- If Moomoo real account read requires trade unlock, feature remains blocked.
- If read-only works, it is explicitly labeled read-only in CLI, API, artifacts, and UI.
- Safety grep has no executable real-order path.

### 15.10 Final Release Checklist

Run before marking Portfolio Review Agent V1 complete:

```bash
PYTHONPATH=src .venv/bin/python -m unittest discover -s tests
rg -n "unlock_trade\\(|TrdEnv\\.REAL" src scripts
PYTHONPATH=src .venv/bin/python scripts/sync_portfolio_snapshot.py --broker moomoo --account-mode real_readonly_moomoo --write-ledger
PYTHONPATH=src .venv/bin/python scripts/run_portfolio_review.py --account-mode real_readonly_moomoo --review-type daily --include-information-trades
PYTHONPATH=src .venv/bin/python scripts/generate_review_dashboard.py
```

Final acceptance:

- Tests pass.
- Safety grep has no forbidden path.
- Latest portfolio review artifact exists.
- Dashboard and `/review` display the latest real read-only portfolio review.
- All generated artifacts mask account IDs and state `live_trading=forbidden`.

## 16. Open Questions For User Review

1. Should V1 review all real Moomoo accounts, or only a selected US stock/options account?
2. Do you want to maintain thesis records manually at first, or let the assistant draft thesis cards from your notes and ask you to approve them?
3. What concentration warnings feel right for your style?
   - single position 20%
   - theme 45%
   - cash below 5%
4. Should option strategies in portfolio review be analysis-only first, or can they produce non-executable action drafts immediately?
5. What is the default review schedule?
   - daily after US close
   - weekly deeper review
   - both
6. Should advisor-course notes be stored as a separate trusted source type?
7. Should the first frontend upgrade focus on Portfolio Review, or on the full Information-To-Trade workflow?

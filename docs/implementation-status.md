# Portfolio Review Agent Implementation Status

Last updated: 2026-06-12

## Working Capabilities

- Standalone project under `/Users/welcome/Documents/portfolio review agent`.
- Real Moomoo account snapshot sync through OpenD, read-only.
- Manual CSV/JSON snapshot import fallback.
- Portfolio review artifacts:
  - `runs/portfolio_reviews/<review_id>/review.json`
  - `runs/portfolio_reviews/<review_id>/report.md`
- Review diff summary for account metrics, cash weight, position changes, and option contract changes.
- Configurable JSON risk policy loader with defaults and CLI/API/daily-cycle review integration.
- Position review for equities, ETFs, and options.
- Risk checks for concentration, cash, option premium exposure, option expiry, missing thesis, stale thesis, and theme concentration.
- Risk analytics for concentration, ETF overlap, QQQ/SPY proxy exposure, ETF-implied theme exposure, duplicate ETF/single-stock exposure, and option expiration buckets.
- Market-data adapter boundary with explicit data-unavailable degradation for unconfigured quote and option-chain data.
- Thesis registry read/write/review through CLI and API.
- Source ingestion for immutable raw notes, URL fetch/extraction, and source metadata.
- Source deduplication by canonical URL or normalized content hash.
- Manual information analysis import through CLI and API.
- Information impact classification with deterministic tags, contradiction flag, confidence, and review priority.
- Dashboard information import and thesis edit forms.
- Dashboard filters for symbol, theme, evidence status, research status, and strategy lifecycle.
- Dashboard UI shell with left navigation, sticky top controls, Today attention summary, status cards, and scroll-safe tables.
- Dashboard JSON export buttons for the latest review, loaded company dossier, and loaded strategy dossier.
- Dashboard empty/loading/error states for manual review workflows.
- Dashboard section navigation and right-side dossier drawer for company, theme, research task, and strategy idea details.
- Evidence queue with accepted/rejected/deferred/needs_research statuses.
- Suggested action status tracking with accepted/rejected/deferred/conversion states.
- Research task queue for company, sector, portfolio, peer-group, and ETF questions.
- Research task source ingestion that fetches URLs or stores pasted source text, then updates evidence, memory, memo, and linked strategy drafts.
- Local research memo generation from stored evidence plus company/theme memory, with hypothesis checks, base case, evidence quality, citations, portfolio impact, and strategy implications.
- Strategy idea drafts with type-specific non-executable review checklists, lifecycle states, target dates, latest portfolio-impact context, target-weight risk simulation, conflict detection, and decision-needed queue.
- Decision log entries tying evidence, actions, research tasks, and strategy ideas to user/system decisions.
- Review-complete decision entries and dashboard history for manually acknowledging a completed account review.
- Review trend endpoint generated from historical review artifacts.
- Company summary memory with immutable version history under `runs/company_memory`.
- Theme summary memory with immutable version history under `runs/theme_memory`.
- Company and theme memory include change explanations and structured summary deltas for each new version.
- Company, theme, research task, and strategy idea dossier endpoints that aggregate summaries, sources, evidence, research tasks, strategy ideas, and decisions.
- Information impact matching by direct symbol, related symbol, and theme overlap.
- Thesis update suggestions when new information supports, weakens, or contradicts a holding.
- Local API and dashboard at `/review`.
- Daily cycle runner and auditable launchd plist generation.

## Safety Boundary

- Live trading is forbidden in this project.
- Suggested actions are non-executable drafts.
- The Moomoo adapter does not expose submit, cancel, or modify order methods.
- The code path does not call `unlock_trade`.
- API route tests assert execution-style routes remain unavailable.

## Verification Commands

```bash
PYTHONPATH=src .venv/bin/python -m unittest discover -s tests
PYTHONPATH=src .venv/bin/python -m py_compile src/portfolio_review_agent/*.py scripts/*.py
rg -n "unlock_trade\\(|TrdEnv\\.REAL|place_order|modify_order|cancel_order|MoomooPaperExecutionService|paper_campaign|PaperExecution" src scripts || true
```

Latest result:

```text
74 tests OK
compile OK
safety grep: no hits
```

## Useful Smoke Tests

```bash
.venv/bin/python scripts/portfolio_review_cli.py thesis upsert NVDA \
  --why-hold "AI data center growth and ecosystem strength." \
  --role core \
  --time-horizon "6-18 months" \
  --base-case "Data center demand remains resilient." \
  --bear-case "Export controls tighten." \
  --invalidation "Data center growth slows materially." \
  --source-ref advisor_note

.venv/bin/python scripts/portfolio_review_cli.py thesis review NVDA
.venv/bin/python scripts/import_information_analysis.py \
  --summary "AI demand remains strong." \
  --primary-symbol NVDA \
  --impact-direction supports_thesis
.venv/bin/python scripts/run_daily_cycle.py --no-information-trades
.venv/bin/python scripts/install_daily_cycle_launchagent.py --plan-json --write-plist
.venv/bin/python scripts/serve_api.py
```

Then open:

```text
http://127.0.0.1:8090/review
```

## Remaining Work

- Improve dashboard layout and validation for larger daily usage.
- Add market-data-backed risk analytics, including richer sector taxonomy, beta/proxy exposure, correlations, and options Greeks when data becomes available.
- Add option max-loss simulation when options premium, strike, expiry, and contract multiplier data are available.
- Add automated fetchers for advisor notes, tweets, blogs, news, transcripts, and broader web research workflows.
- Add full research workflows that fetch external sources, synthesize sector/company memos, and create evidence-backed strategy drafts.
- Add richer theme-level research pages that connect industry views to affected holdings and candidate companies.
- Add richer historical review charts and alert diffs between daily cycles.
- Add automatic strategy idea generation from fetched research, beyond manual and memo-provided ideas.
- Decide whether to install the generated launchd plist into `~/Library/LaunchAgents` after manual review.

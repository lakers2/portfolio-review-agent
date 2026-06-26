# Portfolio Review Agent

Real-account read-only portfolio review agent.

This project is intentionally separated from the paper-trading / execution prototype in `/Users/welcome/Documents/trading agent`.

Core boundary:

- reads real account and portfolio state
- reviews positions, thesis, risk, information impact, and suggested actions
- does not submit, cancel, or modify broker orders
- does not import paper trading execution modules
- stores its own data, runs, docs, and tests under this folder

Start with:

```text
docs/portfolio-review-agent-prd.md
docs/next-todos.md
```

## Quick Start

From a fresh machine:

```bash
git clone <your-repo-url>
cd portfolio-review-agent
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -e .
.venv/bin/python -m unittest discover -s tests
.venv/bin/python scripts/serve_api.py --reload
```

Then open:

```text
http://127.0.0.1:8090/review
```

Local account data, generated reviews, Deep Research results, virtualenvs, and browser/test artifacts are intentionally ignored by git. They stay on each machine under `runs/`, `.venv/`, `.playwright-cli/`, `build/`, and `output/`.

```bash
.venv/bin/python -m unittest discover -s tests
.venv/bin/python scripts/sync_portfolio_snapshot.py --broker moomoo --account-mode real_readonly_moomoo --write-ledger
.venv/bin/python scripts/run_portfolio_review.py --account-mode real_readonly_moomoo --review-type daily --include-information-trades
.venv/bin/python scripts/import_information_analysis.py --summary "AI demand remains strong." --primary-symbol NVDA --impact-direction supports_thesis
.venv/bin/python scripts/portfolio_review_cli.py review summary
.venv/bin/python scripts/install_daily_cycle_launchagent.py --plan-json --write-plist
.venv/bin/python scripts/import_portfolio_snapshot.py --input data/manual_portfolio_snapshot.example.csv
.venv/bin/python scripts/run_portfolio_review.py --risk-policy data/risk_policy.example.json
.venv/bin/python scripts/serve_api.py --reload
```

Open:

```text
http://127.0.0.1:8090/review
```

Latest generated artifacts live under:

```text
runs/ledger/moomoo/real_readonly_moomoo/portfolio_snapshot.json
runs/sources/<source_id>.json
runs/information_analyses/<analysis_id>/analysis.json
runs/evidence_queue/<analysis_id>.json
runs/action_statuses/<action_id>.json
runs/company_memory/<symbol>/latest.json
runs/company_memory/<symbol>/versions/<version>_<summary_id>.json
runs/theme_memory/<theme>/latest.json
runs/theme_memory/<theme>/versions/<version>_<summary_id>.json
runs/research_tasks/<task_id>.json
runs/strategy_ideas/<strategy_id>.json
runs/decision_log/<decision_id>.json
runs/portfolio_reviews/<review_id>/review.json
runs/portfolio_reviews/<review_id>/report.md
```

## Current Status

- Real-account read-only Moomoo snapshot sync works locally.
- Daily portfolio review artifacts are generated.
- Thesis registry, source ingestion with URL fetch/extraction and deduplication, manual information import with impact classification, evidence queue, action statuses, research task queue for company/sector/portfolio/peer-group/ETF questions, research task source ingestion, research memos with hypothesis checks/evidence quality/citations, strategy ideas with type-specific checklists/lifecycle/conflict detection/decision-needed queue, latest portfolio-impact evaluation, target-weight risk simulation, configurable risk policy, market-data adapter boundary with explicit unavailable states, decision log, review-complete acknowledgements, company/theme/research/strategy dossier aggregation, company summary versioning with change explanations, theme summary versioning with change explanations, review trends, ETF/proxy risk analytics, risk checks, information impact matching, thesis update suggestions, suggested action drafts, API, dashboard, and daily cycle are implemented.
- Manual CSV/JSON snapshot import fallback is implemented.
- Current automated baseline: `98 tests OK`.
- All actions are non-executable drafts.
- Live trading remains forbidden.

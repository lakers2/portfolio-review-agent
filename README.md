# Portfolio Review Agent

Portfolio Review Agent is a local-first, read-only portfolio review workspace. It helps you combine portfolio snapshots, thesis notes, external information, research evidence, and AI-generated review suggestions into one auditable workflow.

The project is designed for personal portfolio review and research hygiene. It does not place, modify, simulate, or cancel broker orders.

## What It Does

- Imports a manual portfolio snapshot from JSON or CSV.
- Optionally reads a Moomoo account through OpenD in read-only mode.
- Builds portfolio review artifacts under `runs/`.
- Tracks thesis records, evidence, information impacts, research tasks, strategy ideas, decision logs, and trade journal notes.
- Builds a local user memory profile for trading style, risk preferences, focus areas, guardrails, and post-trade lessons.
- Runs a once-daily AutoDream reflection pass to consolidate memory and flag context clutter.
- Serves a local dashboard at `http://127.0.0.1:8090/review`.
- Keeps generated account data and local review artifacts out of git by default.

## Safety Boundary

- Live trading is forbidden.
- Broker execution routes are intentionally absent.
- The Moomoo adapter does not call `unlock_trade`.
- Generated data stays local under `runs/`.
- Do not commit real account snapshots, source PDFs, screenshots, broker payloads, tokens, or private notes.

This repository is not financial advice. The output is for research and review support only.

## Quick Start: Demo Mode

Demo mode uses the included example snapshot and does not require a broker account.

```bash
git clone https://github.com/lakers2/portfolio-review-agent.git
cd portfolio-review-agent
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -e .
.venv/bin/python -m unittest discover -s tests
```

Generate a demo review:

```bash
PYTHONPATH=src .venv/bin/python scripts/run_portfolio_review.py \
  --snapshot-json data/manual_portfolio_snapshot.example.json \
  --account-mode manual_snapshot \
  --thesis-registry data/thesis_registry.example.json \
  --risk-policy data/risk_policy.example.json
```

Start the local dashboard with auto-reload:

```bash
PYTHONPATH=src .venv/bin/python scripts/serve_api.py --reload
```

Open:

```text
http://127.0.0.1:8090/review
```

## Manual Snapshot Import

You can import a CSV or JSON snapshot into the local ledger:

```bash
PYTHONPATH=src .venv/bin/python scripts/import_portfolio_snapshot.py \
  --input data/manual_portfolio_snapshot.example.csv
```

Generated files are written to `runs/`, which is ignored by git.

## Optional: Moomoo Read-Only Snapshot

If you already run Moomoo OpenD locally, you can sync a read-only snapshot:

```bash
PYTHONPATH=src .venv/bin/python scripts/sync_portfolio_snapshot.py \
  --broker moomoo \
  --account-mode real_readonly_moomoo \
  --write-ledger
```

Then run a review:

```bash
PYTHONPATH=src .venv/bin/python scripts/run_portfolio_review.py \
  --account-mode real_readonly_moomoo \
  --review-type daily \
  --include-information-trades
```

Use this only on your own machine. Review generated files before sharing logs or screenshots.

## Local Data Layout

Generated artifacts live under:

```text
runs/ledger/
runs/sources/
runs/information_analyses/
runs/evidence_queue/
runs/investment_suggestions/
runs/portfolio_reviews/
runs/company_memory/
runs/theme_memory/
runs/user_memory/
runs/auto_dream/
runs/research_tasks/
runs/strategy_ideas/
runs/decision_log/
runs/trade_journal/
```

These directories are ignored by git.

## Development

Run tests:

```bash
PYTHONPATH=src .venv/bin/python -m unittest discover -s tests
```

Run the dashboard in reload mode:

```bash
PYTHONPATH=src .venv/bin/python scripts/serve_api.py --reload
```

Run AutoDream manually without refreshing the broker/account snapshot:

```bash
PYTHONPATH=src .venv/bin/python scripts/run_auto_dream.py
```

AutoDream is designed as a 03:00 local-time system organizer. It runs at most once per date unless you pass `--force`:

```bash
PYTHONPATH=src .venv/bin/python scripts/run_auto_dream.py --force
```

Plan a macOS launchd job for AutoDream:

```bash
PYTHONPATH=src .venv/bin/python scripts/install_daily_cycle_launchagent.py \
  --job auto-dream \
  --plan-json
```

The daily account review does not run AutoDream by default. Use `scripts/run_daily_cycle.py --include-auto-dream` only when you intentionally want both in one manual run.

Run safety grep:

```bash
rg -n "unlock_trade\\(|place_order|modify_order|cancel_order" src scripts tests || true
```

## Public Project Checklist

Before publishing changes:

- Keep `runs/`, `.venv/`, local databases, and private JSON files untracked.
- Do not commit broker account data, screenshots, PDFs, or copied research notes that you cannot redistribute.
- Run the test suite.
- Review `git diff --stat` and `git status --short`.

## License

MIT. See [LICENSE](LICENSE).

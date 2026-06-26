# Contributing

Thanks for helping improve Portfolio Review Agent.

## Development Setup

```bash
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -e .
PYTHONPATH=src .venv/bin/python -m unittest discover -s tests
```

## Local Dashboard

```bash
PYTHONPATH=src .venv/bin/python scripts/serve_api.py --reload
```

Open `http://127.0.0.1:8090/review`.

## Pull Request Expectations

- Keep changes scoped.
- Add or update tests for behavior changes.
- Do not commit generated files under `runs/`.
- Do not commit real account data, screenshots, PDFs, or credentials.
- Preserve the read-only safety boundary.

## Safety Checks

```bash
PYTHONPATH=src .venv/bin/python -m unittest discover -s tests
rg -n "unlock_trade\\(|place_order|modify_order|cancel_order" src scripts tests || true
```

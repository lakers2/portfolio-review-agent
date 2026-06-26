# Security Policy

## Data Handling

Portfolio Review Agent is local-first. Generated review artifacts are written to `runs/`, which is ignored by git.

Do not commit:

- real broker account snapshots
- raw broker payloads
- screenshots, PDFs, or copied source material you cannot redistribute
- API keys, tokens, cookies, or credentials
- private thesis notes or trade journal entries
- local databases such as `*.db`, `*.sqlite`, or `*.sqlite3`

## Broker Safety

The project is intended for read-only portfolio review. It does not expose broker order placement, order modification, or order cancellation routes.

If you find a path that can submit, modify, cancel, or simulate a broker order from this project, treat it as a security issue.

## Reporting Issues

Please open a private security advisory on GitHub if available. If not, open an issue without including sensitive account data or credentials.

## Before Publishing Your Fork

Run:

```bash
git status --short
git ls-files runs .venv '*.db' '*.sqlite' '*.sqlite3'
rg -n "token|secret|password|api[_-]?key|unlock_trade|place_order|modify_order|cancel_order" .
```

Review the output before making a repository public.

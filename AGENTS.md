# Project Agent Bootstrap

This project uses the universal agent rules repository.

Universal rules repo:

`/Users/welcome/Documents/codex-rules`

## Startup

Before starting non-trivial project work:

1. Read `/Users/welcome/Documents/codex-rules/rules.manifest.md`.
2. Load the manifest required files.
3. If project-local `.ai/` artifacts do not exist, generate:
   - `.ai/agent-rules.snapshot.md`
   - `.ai/project-contract.md`
   - `.ai/progress.md`
   - `.ai/loop-log.md`
   - `.ai/lessons.inbox.md`
   - `.ai/rules-trace.md`
4. If `.ai/agent-rules.snapshot.md` already exists, use it as the frozen project rules baseline. Do not regenerate it unless the human explicitly asks.
5. Treat `.ai/project-contract.md` as the completion contract.
6. Write execution state to `.ai/progress.md` and `.ai/loop-log.md`.
7. Write project lessons to `.ai/lessons.inbox.md`.

## During Work

- Follow the frozen project snapshot and `protocols/execution-loop.md`.
- Do not silently weaken `.ai/project-contract.md` to make work pass.
- Do not modify `.ai/agent-rules.snapshot.md` during project execution.
- If rules conflict, apply the conflict priority from the project snapshot and universal rules.
- If a restart would delete or overwrite user-authored work, data, configuration, secrets, production resources, or uncommitted human changes, request human review first.

## Project Context

- This is a local-first, read-only portfolio review workspace.
- Live trading is forbidden.
- Generated account data and review artifacts belong under `runs/` and must stay out of git.
- Do not commit real broker account snapshots, raw broker payloads, screenshots, PDFs, tokens, credentials, private notes, or local databases.
- Preserve the safety boundary documented in `README.md`, `SECURITY.md`, and `CONTRIBUTING.md`.

## Local Demo Track

This repository also has a local demo track documented in:

- `docs/product/prd.local-demo.md`
- `docs/tech/architecture.local-demo.md`
- `docs/agents/agent-work-pack.local-demo.md`
- `docs/project-structure.local-demo.md`

For local demo work:

- Treat `data/demo/` as committed mock data only.
- Do not place real account data, private notes, screenshots, PDFs, broker payloads, tokens, credentials, or local databases in `data/demo/`.
- Prefer a single Pi Agent controller plus local tool functions.
- Do not build a complex multi-agent runtime for the demo.
- Do not connect demo P0 work to real broker, real trading, real market-data, or real news-fetching systems.
- If Pi SDK integration blocks progress, add a clear adapter and local mock fallback before continuing the demo.
- Keep current Python read-only portfolio review behavior intact unless the human explicitly asks to replace it.

## Rule Evolution

- Do not update the universal rules repo from project experience without explicit human approval.
- If a project lesson might become a universal rule, write it to `.ai/lessons.inbox.md` first.
- At closeout, prepare `.ai/rule-proposal.md` and `.ai/human-review-request.md` when needed.

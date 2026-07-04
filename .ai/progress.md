# Progress

Current status: completed
Last updated: 2026-07-04 14:53 CST
Prepared by: Codex

## Current Goal

Execute the A0 Demo Architect Agent task by adding local demo scaffolding, mock data, and minimal type boundaries.

## Plan

- [x] Confirm target repository and rules repository context.
- [x] Read the rules manifest, required rule files, and templates.
- [x] Add `AGENTS.md`.
- [x] Add required `.ai/` startup artifacts.
- [x] Verify the repository still passes tests and safety checks.
- [x] Summarize resulting integration.

## Done

- Added `AGENTS.md`.
- Added frozen `.ai/agent-rules.snapshot.md`.
- Added `.ai/project-contract.md`, `.ai/progress.md`, `.ai/loop-log.md`, `.ai/lessons.inbox.md`, and `.ai/rules-trace.md`.
- Preserved project-local read-only trading and private-data safeguards in the snapshot.
- Removed the visible Jiuge observation dashboard module.
- Replaced separate Industry Research and Company Research navigation with one Research route.
- Moved industry and company research sections onto the merged Research page.
- Removed the visible Advanced navigation module and routed stale advanced hashes back to Account Overview.
- Updated UI tests for the new dashboard module contract.
- Added `docs/product/prd.local-demo.md`.
- Added `docs/tech/architecture.local-demo.md`.
- Added `docs/agents/agent-work-pack.local-demo.md`.
- Added `docs/project-structure.local-demo.md`.
- Updated `AGENTS.md` with the local demo track scope and constraints.
- Added initial mock data under `data/demo/`.
- Added minimal Python demo type definitions in `src/portfolio_review_agent/demo_types.py`.

## In Progress

- None.

## Blocked

- None.

## Next Step

- A0 scaffolding is complete. Next implementation step is A1/A2/A4: Pi Agent adapter, portfolio demo tools, and research/notification/blind-box mock tools.

## Contract Coverage

Track progress against `.ai/project-contract.md`.

### MUST

- [x] Add project root `AGENTS.md` that points Codex to `/Users/welcome/Documents/codex-rules`.
- [x] Add `.ai/agent-rules.snapshot.md` and mark it frozen.
- [x] Add `.ai/project-contract.md`.
- [x] Add `.ai/progress.md`.
- [x] Add `.ai/loop-log.md`.
- [x] Add `.ai/lessons.inbox.md`.
- [x] Add `.ai/rules-trace.md`.
- [x] Include required universal rule IDs from `rules.manifest.md` in the snapshot.
- [x] Record rules source, commit, files read, included rules, assumptions, output path, and frozen status in `.ai/rules-trace.md`.
- [x] Preserve read-only portfolio safety as a project-local rule.

### SHOULD

- [x] Keep the bootstrap concise enough for future agents to use without excessive overhead.
- [x] Run the repository test suite after adding artifacts.
- [x] Run safety-oriented grep or equivalent inspection for broker execution and secrets.

### MAY

- [ ] Add closeout artifacts later when a project phase ends or when lessons need to become rule proposals.

# Project Contract

Created at: 2026-07-04 11:34 CST
Last amended at: 2026-07-04 14:44 CST
Prepared by: Codex
Status: active

This file defines what done means for this integration task. It may be amended when the human changes the request, new project facts are discovered, or human review approves a change. Do not weaken this contract silently to make work pass.

## Source Request

User original request:

> 把codex-rules融合到这个项目

## Goal

Integrate `/Users/welcome/Documents/codex-rules` into `portfolio-review-agent` so future Codex work in this repository can discover the universal rules, use a frozen project-local snapshot, and maintain durable runtime state in `.ai/`.

## Non-Goals

- Do not change portfolio review business logic.
- Do not modify the universal rules repository.
- Do not add generated portfolio/account data.
- Do not create or recommend universal rule changes as part of this bootstrap.

## Assumptions

- The target project is `/Users/welcome/Documents/rockflow/portfolio-review-agent`.
- The universal rules source is `/Users/welcome/Documents/codex-rules` at commit `cce6609`.
- The project has no existing `AGENTS.md` or `.ai/` artifacts, so startup bootstrap is required.
- This request is a non-trivial project setup task, so the default project artifacts should be created.

## Constraints

Technical constraints:

- Keep changes scoped to rule/bootstrap artifacts unless verification reveals a necessary related fix.
- Use existing project docs and tests as local authoritative context.
- Preserve ASCII text for new project files.

Project constraints:

- Preserve the local-first, read-only portfolio review purpose.
- Keep generated account/review artifacts under `runs/` and out of git.
- Respect existing Python packaging and `unittest` workflow.

Safety / permission constraints:

- Live trading remains forbidden.
- Do not commit secrets, broker payloads, private account data, screenshots, PDFs, private notes, local databases, or generated run artifacts.
- Do not perform destructive git operations or modify unrelated user work.

## Acceptance Criteria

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

## Verification Plan

- Tests / commands:
  - `PYTHONPATH=src python3 -m unittest discover -s tests`
  - `rg -n "unlock_trade\\(|TrdEnv\\.REAL|place_order|modify_order|cancel_order|MoomooPaperExecutionService|paper_campaign|PaperExecution" src scripts tests || true`
  - `rg -n "(?i)(api[_-]?key|secret|password|bearer|private[_-]?key|access[_-]?token|refresh[_-]?token)" .`
  - `find . -maxdepth 2 -type f | sort`
- Files to inspect:
  - `AGENTS.md`
  - `.ai/agent-rules.snapshot.md`
  - `.ai/project-contract.md`
  - `.ai/progress.md`
  - `.ai/loop-log.md`
  - `.ai/lessons.inbox.md`
  - `.ai/rules-trace.md`
- Manual checks:
  - Confirm snapshot is frozen.
  - Confirm trace references the correct rules source and commit.
  - Confirm no business code changed.
- Human confirmation required:
  - Only if universal rules should be changed, project safety boundaries should change, or a destructive operation is needed.

## Subjective Rubric

- Functionality: New Codex sessions can discover and use project-local rules.
- Craft: Artifacts are readable, scoped, and auditable.
- Maintainability: Future work can update progress/logs without regenerating the snapshot.
- UX / Taste: The bootstrap files help rather than burying future agents in noise.
- Simplicity: No unnecessary business code or universal rule edits.

## Human Review Triggers

This project must pause for human review when:

- A proposed change would weaken the read-only trading boundary.
- A proposed change would modify universal rules.
- A proposed change would delete or overwrite user-authored work or private data.
- A proposed contract amendment changes user intent, risk level, or acceptance criteria meaning.

## Amendments

```markdown
## Amendment

Date:
Source:
Change:
Reason:
Impact on acceptance criteria:
Human approval:
```

## Amendment

Date: 2026-07-04 14:05 CST
Source: Human requested dashboard simplification: delete the "韭哥观察" module, merge industry and company research, and remove the "Advanced" module.
Change: Add a UI-focused task to simplify the review dashboard navigation and page routing.
Reason: The current dashboard has separate sidebar modules that should be consolidated or hidden.
Impact on acceptance criteria: Adds the following acceptance criteria for this work:
- [x] Remove the visible "韭哥观察" dashboard module and route.
- [x] Replace separate Industry Research and Company Research navigation with one Research route.
- [x] Show both industry and company research sections on the merged Research page.
- [x] Remove the visible Advanced navigation module and make stale advanced hashes route to a remaining page.
- [x] Update affected UI tests and verify the review app still renders.
Human approval: Direct request in thread.

## Amendment

Date: 2026-07-04 14:44 CST
Source: Human asked Codex to take A0 Demo Architect Agent responsibility and execute it.
Change: Add A0 scaffolding task for local demo architecture.
Reason: The local demo docs are in place; the project now needs initial demo data, rule entrypoint updates, and minimal type boundaries.
Impact on acceptance criteria: Adds the following acceptance criteria for this work:
- [x] Update `AGENTS.md` with the local demo track scope and constraints.
- [x] Add `data/demo/holdings.json`.
- [x] Add `data/demo/news.json`.
- [x] Add `data/demo/research_tasks.json`.
- [x] Add `data/demo/notifications.json`.
- [x] Add `data/demo/blind_box_candidates.json`.
- [x] Add `data/demo/memories.json`.
- [x] Add minimal demo type definitions for the current Python baseline.
- [x] Validate JSON files and Python syntax.
Human approval: Direct request in thread.

## Amendment

Date: 2026-07-04 14:27 CST
Source: Human provided a local demo simplification plan and requested PRD, technical plan, and a new project structure.
Change: Add a documentation task for the Pi Agent local demo track.
Reason: The repository needs clear product and engineering direction before implementation work starts.
Impact on acceptance criteria: Adds the following acceptance criteria for this work:
- [x] Add a local demo PRD under `docs/product/`.
- [x] Add a local demo technical architecture under `docs/tech/`.
- [x] Add an agent work pack under `docs/agents/`.
- [x] Add a project structure document that maps target structure to the current Python baseline.
- [x] Preserve the read-only safety boundary and keep generated/private data out of git.
Human approval: Direct request in thread.

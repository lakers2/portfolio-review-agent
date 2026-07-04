# Project Contract

Created at: 2026-07-04 11:34 CST
Last amended at: 2026-07-04 11:34 CST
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

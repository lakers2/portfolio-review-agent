# Project Contract

Created at: 2026-07-01 23:43 CST
Last amended at: 2026-07-02 09:55 CST
Prepared by: Codex
Status: active

This file defines what done means for the current task. It may be amended when the human changes the request, new project facts are discovered, or human review approves a change. Do not weaken this contract silently to make work pass.

## Source Request

User original request:

> 去看下/Users/welcome/projects/codex-rules下的内容，按照里边的要求做

Current request:

> 把 /Users/welcome/Documents/pi-agent 中实现的 mvp 版本的 agent 接入进来，作为 AI 对话入口使用的 AI。并且测试各项功能是否完成，比如读取的用户仓位信息是否准确，是否能读某只股票/期权的信息，是否可以可视化的表达，是否能够给出建议，是否能够记住用户偏好和习惯，是否有自进化，自迭代的功能

## Goal

What this project must accomplish:

Connect the MVP PI agent implementation as the backend for the AI Chat tab, preserve read-only portfolio safety, and verify portfolio context, symbol/option context, visual context, advice, preference/history memory, and self-iteration hooks where supported.

## Non-Goals

What this project explicitly does not include:

- Do not add live trading or broker order execution.
- Do not modify `/Users/welcome/projects/codex-rules`.
- Do not regenerate the frozen snapshot after creation unless the human explicitly asks.

## Assumptions

- The target project is the current workspace root: `/Users/welcome/.codex/worktrees/93c2/portfolio-review-agent-conversation-entry`.
- The universal rules repository requested by the human is `/Users/welcome/projects/codex-rules`, even though its Codex adapter contains an older path pointing at `/Users/welcome/Documents/codex-rules`.
- Existing source changes in this workspace are user/project state and must be preserved.
- `/Users/welcome/Documents/pi-agent` is currently an empty Git repo with no commits and no working files.
- The available MVP PI agent implementation appears to be `/Users/welcome/projects/trading-agent/portfolio-review-agent-pi-agent-embed/pi_agent` plus its Python bridge files; use it as the source for this integration.

## Constraints

Technical constraints:

- Use existing repository conventions and tooling.
- Use `.ai/` files as durable state for this workflow.
- Keep integration surgical and compatible with existing stdlib API server and generated HTML app.

Project constraints:

- Preserve real-account read-only posture.
- Keep startup artifacts stable after generation.

Safety / permission constraints:

- Do not overwrite or revert user work.
- Do not store secrets, credentials, account identifiers, or private user data in `.ai/lessons.inbox.md`.
- Do not perform destructive operations without human review.

## Acceptance Criteria

### MUST

- [ ] Use the PI agent implementation as the AI Chat backend when configured and available.
- [ ] Keep a deterministic fallback when the external model/API key/node dependencies are unavailable.
- [ ] Include accurate latest-review account and position context in AI Chat responses.
- [ ] Include symbol-specific and option-position context when the question targets a stock or option.
- [ ] Expose enough structured context for visual UI rendering.
- [ ] Return research/advice style responses without order execution.
- [ ] Persist chat history and user trading preference fields for conversational continuity.
- [ ] Support safe self-iteration hooks through saved actions such as memory writes and Deep Research run creation.
- [ ] Do not modify the universal rules repository.

### SHOULD

- [ ] Record source path mismatch and implementation source used.
- [ ] Add focused unit tests for PI agent handoff, fallback, positions, options, memory/history, and actions.
- [ ] Run the relevant test suite.

### MAY

- [ ] Prepare closeout artifacts if the human asks to close this work phase.

## Verification Plan

- Tests / commands:
  - Focused unittest tests for AI Chat API and rendered UI.
  - Full test suite if focused tests pass and runtime is reasonable.
- Files to inspect:
  - `/Users/welcome/Documents/pi-agent`
  - `/Users/welcome/projects/trading-agent/portfolio-review-agent-pi-agent-embed/pi_agent`
  - Existing and source-branch `ai_conversation`, `pi_agent_bridge`, `ai_chat_history`, `ai_chat_actions`, API, UI, and tests
- Manual checks:
  - Confirm `Documents/pi-agent` source availability facts.
  - Confirm response metadata reports `pi_agent` when mocked and `fallback` when unavailable.
- Human confirmation required:
  - Required if the user insists only `/Users/welcome/Documents/pi-agent` may be used despite it being empty.

## Subjective Rubric

- Functionality: AI Chat routes through PI agent when available and otherwise keeps useful fallback behavior.
- Craft: context is structured, concise, and read-only.
- Maintainability: future agents can resume from `.ai/progress.md` and `.ai/loop-log.md`.
- UX / Taste: the tab clearly feels like a conversation entry and shows portfolio context used.
- Simplicity: no unnecessary trading or model-provider abstractions beyond the MVP bridge.

## Human Review Triggers

This project must pause for human review when:

- The target project root is not the current workspace.
- The human wants to modify `/Users/welcome/projects/codex-rules`.
- A contract amendment would change scope, risk, or acceptance criteria.
- Any destructive operation would affect user-authored work, data, configuration, secrets, production resources, or uncommitted changes.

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

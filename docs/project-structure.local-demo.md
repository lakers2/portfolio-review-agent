# 本地 Demo 项目结构

Date: 2026-07-04
Status: draft

## 1. 结构目标

本地 demo track 的项目结构目标是：

- 让产品文档、技术方案、agent 分工、demo 数据和 demo 代码边界清楚。
- 保留当前 Python 真实账户只读复盘系统。
- 新增 Pi Agent 本地 demo 能力时，优先小步落地，不一次性重写全项目。
- 所有 demo 数据使用 `data/demo/`，不要写入 `runs/`。
- 所有真实/生成数据仍然留在 `runs/`，并保持不入 git。

## 2. 推荐目标结构

这是最终更像 Web demo 的目标结构：

```text
portfolio-review-agent/
  AGENTS.md

  docs/
    product/
      prd.local-demo.md
    tech/
      architecture.local-demo.md
    agents/
      agent-work-pack.local-demo.md
    project-structure.local-demo.md

  data/
    demo/
      holdings.json
      news.json
      research_tasks.json
      notifications.json
      blind_box_candidates.json
      memories.json

  src/
    app/
      dashboard/
      chat/

    components/
      DesktopPet.tsx
      NotificationBubble.tsx
      HoldingExposureChart.tsx
      ResearchTaskList.tsx
      BlindBoxCard.tsx

    agent/
      piAgent.ts
      tools.ts
      prompts.ts
      types.ts

    tools/
      portfolio.ts
      ingestion.ts
      research.ts
      notification.ts
      blindBox.ts
      memory.ts

    demo/
      loadDemoData.ts
      saveDemoData.ts
      resetDemoData.ts

    types/
      portfolio.ts
      research.ts
      notification.ts
      blindBox.ts
      memory.ts
```

## 3. 当前 Python 基线下的落地结构

当前仓库不是 TS/Next 项目，而是 Python package + local dashboard。为了减少重写，第一阶段可以用 Python 等价结构承载 demo：

```text
portfolio-review-agent/
  docs/
    product/
      prd.local-demo.md
    tech/
      architecture.local-demo.md
    agents/
      agent-work-pack.local-demo.md
    project-structure.local-demo.md

  data/
    demo/
      holdings.json
      news.json
      research_tasks.json
      notifications.json
      blind_box_candidates.json
      memories.json

  src/
    portfolio_review_agent/
      demo_data.py              # load/save/reset demo JSON
      demo_tools.py             # local portfolio/research/notification/blind-box tools
      pi_agent_adapter.py       # Pi Agent adapter with local mock fallback
      pi_agent_prompts.py       # local demo system prompt
      review_app.py             # current dashboard shell; can host demo UI first
      api_server.py             # current local API; can expose demo endpoints first

  scripts/
    reset_demo_data.py
```

这不是最终形态，只是最小迁移路径。等 demo 跑通后，再决定是否引入 TS/Web app 结构。

## 4. 目录职责

### `docs/product/`

产品定义。当前包含：

- `prd.local-demo.md`: 本地 demo PRD。

### `docs/tech/`

技术设计。当前包含：

- `architecture.local-demo.md`: 本地 demo 技术方案。

### `docs/agents/`

开发 agent 分工与首条任务消息。当前包含：

- `agent-work-pack.local-demo.md`: A0-A5 agent work pack。

### `data/demo/`

本地 demo 的可提交 mock 数据。第一阶段包括：

- `holdings.json`: demo 持仓。
- `news.json`: demo 链接/新闻素材。
- `research_tasks.json`: demo research task。
- `notifications.json`: demo 主动提醒。
- `blind_box_candidates.json`: demo 股票盲盒候选。
- `memories.json`: demo memory。

这些文件必须使用 mock 数据，不要放真实账户、真实私有笔记、截图、PDF 或 token。

### `src/agent/` 或 `src/portfolio_review_agent/pi_agent_adapter.py`

Pi Agent 主控适配层。

职责：

- 封装 Pi Agent SDK/CLI 调用。
- 注册本地工具。
- 注入 system prompt。
- 提供 local mock fallback。
- 对 Chat UI 暴露统一 `askAgent` / `runPiAgent` 接口。

### `src/tools/` 或 `src/portfolio_review_agent/demo_tools.py`

本地工具函数层。

第一批工具：

- `portfolio.getHoldings`
- `portfolio.getSummary`
- `portfolio.analyzeOverlap`
- `ingestion.analyzeLink`
- `research.createTask`
- `research.listTasks`
- `notification.listEvents`
- `notification.getTopEvent`
- `blindBox.drawCandidate`
- `memory.search`

### `src/demo/` 或 `src/portfolio_review_agent/demo_data.py`

Demo JSON 读写层。

职责：

- 读取 `data/demo/*.json`。
- 保存允许变更的 demo 数据，如 research tasks 和 memories。
- reset demo data。

### `src/app/` 和 `src/components/`

如果引入 Web app 框架，则用于承载：

- Dashboard。
- Chat。
- Desktop Pet。
- Notification bubble。
- Blind box card。

当前 Python 基线可以先把这些能力放进 `review_app.py`，等体验确认后再拆。

## 5. 迁移顺序

### Phase 0: 文档和数据

- 添加 PRD、技术方案、agent work pack、项目结构文档。
- 添加 `data/demo/*.json`。
- 不改主业务代码。

### Phase 1: 本地工具

- 添加 demo data loader。
- 添加 portfolio、notification、research、blind-box 本地工具。
- 写最小测试。

### Phase 2: Pi Agent Adapter

- 添加 Pi Agent prompt。
- 添加 tool registry。
- 添加 `askAgent` adapter。
- 如果真实 Pi SDK 接入受阻，先用 local mock fallback 跑通。

### Phase 3: UI Demo

- 添加 Desktop Pet。
- 添加 Chat 入口。
- Dashboard 展示同一批 demo 数据。
- 打通“分析持仓 / 分析链接 / 创建 task / 提醒 / 股票盲盒”。

### Phase 4: QA 和重置

- 添加 reset demo data。
- 添加 demo checklist。
- 跑通完整本地演示。

## 6. 与现有项目的关系

现有项目继续保留：

- Real-account read-only review。
- Moomoo read-only snapshot。
- `runs/` review artifacts。
- Existing `/review` dashboard。
- Existing tests and safety boundary。

本地 demo 新增：

- Product prototype layer。
- Pi Agent single-controller demo。
- Local JSON mock data。
- Desktop Pet / Chat / Dashboard demo UX。

两者共享原则：

- 不做 live trading。
- 不提交私有生成数据。
- 输出只用于研究和复盘支持，不作为财务建议。

## 7. 命名约定

文档：

```text
*.local-demo.md
```

分支：

```text
agent/demo-architect
agent/pi-runtime
agent/portfolio-tools
agent/ui-demo
agent/research-notification
agent/demo-qa
```

Demo 数据：

```text
data/demo/*.json
```

Python 过渡模块：

```text
demo_*.py
pi_agent_*.py
```

## 8. 禁止事项

- 不把 demo 数据放入 `runs/`。
- 不把真实账户数据复制进 `data/demo/`。
- 不把真实券商、真实行情、真实网页抓取接进 demo P0。
- 不新增交易执行 API。
- 不把 Pi demo 做成复杂 agent swarm。
- 不为了目标 TS 结构一次性重写当前 Python 项目。

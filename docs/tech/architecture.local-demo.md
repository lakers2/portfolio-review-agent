# 投研 Copilot 本地 Demo 技术方案

Date: 2026-07-04
Status: draft
Owner: Demo Architect Agent

## 1. 技术原则

当前阶段只做本地 demo，不做正式上线系统。

技术原则：

1. 能跑通优先。
2. 本地 JSON 优先。
3. Mock 优先。
4. 单个 Pi Agent 主控优先。
5. 工具函数清晰优先。
6. 不做复杂后端。
7. 不做复杂数据库。
8. 不做复杂多 agent runtime。
9. 不接真实交易系统。
10. 不为上线做过度工程化。

## 2. 当前基线和目标方向

当前仓库基线：

- Python package: `src/portfolio_review_agent/`
- Local API: `scripts/serve_api.py`
- Dashboard: `http://127.0.0.1:8090/review`
- Generated/local artifacts: `runs/`
- Safety boundary: real-account read-only, no trading execution

本地 demo 目标方向：

- Demo UI 更偏产品原型：Desktop Pet + Chat + Dashboard。
- Demo agent 由单个 Pi Agent 主控。
- Demo 数据优先使用 `data/demo/*.json`。
- Demo 工具优先使用本地函数，不接真实 API。

这两个方向可以并行存在：当前真实账户只读复盘系统保留；本地 demo track 作为新的轻量产品验证路径逐步接入。

## 3. 总体架构

```text
Local Web App
  ├── Desktop Pet
  ├── Chat UI
  └── Dashboard UI

Pi Agent Runtime
  ├── intent understanding
  ├── tool selection
  ├── response synthesis
  └── local state

Local Tool Layer
  ├── portfolio tools
  ├── ingestion tools
  ├── research tools
  ├── notification tools
  ├── blind box tools
  └── memory tools

Local Demo Data
  ├── holdings.json
  ├── news.json
  ├── research_tasks.json
  ├── notifications.json
  ├── blind_box_candidates.json
  └── memories.json
```

## 4. Pi Agent 使用方式

### 4.1 开发阶段

开发阶段可以用多个独立 Pi session，在独立 git worktree 中工作。

推荐分工：

```text
agent/demo-architect
agent/pi-runtime
agent/portfolio-tools
agent/ui-demo
agent/research-notification
agent/demo-qa
```

Pi 默认不是一个内置多 sub-agent 调度系统。开发阶段不要让一个 Pi 进程自动派生复杂子 agent；更简单的方式是多个 Pi session 分别工作，由人类或 Demo Architect 合并。

### 4.2 Demo 运行阶段

Demo 运行时只需要一个主控 Pi Agent。

它负责：

1. 理解用户输入。
2. 判断 intent。
3. 调用本地工具函数。
4. 汇总工具结果。
5. 生成自然语言回答。
6. 返回给 Chat UI。

不要在 demo 运行时做多 agent 编排。

## 5. 主控 Prompt

建议的主控 prompt：

```text
你是一个本地投研 Copilot demo 的主控 agent。
你需要根据用户输入选择合适的本地工具。
你只能基于本地 demo 数据和工具结果回答。
你不能假装访问了真实行情或真实新闻。
你必须区分事实、推断和建议。
你不能给出确定性买入/卖出指令。
```

## 6. Local Tool Layer

第一批工具：

```text
portfolio.getHoldings
portfolio.getSummary
portfolio.analyzeOverlap
ingestion.analyzeLink
research.createTask
research.listTasks
notification.listEvents
notification.getTopEvent
blindBox.drawCandidate
memory.search
```

工具要求：

- 所有工具都是本地函数。
- 工具输入输出必须结构化。
- 工具不得假装访问真实行情、真实新闻或真实券商。
- 工具输出必须保留事实来源字段，便于 Chat 区分事实和推断。

## 7. Demo Data Layer

第一阶段使用 JSON 文件作为数据源。

读取：

```text
loadDemoData("holdings")
loadDemoData("notifications")
loadDemoData("research_tasks")
```

写入：

```text
saveDemoData("research_tasks", tasks)
saveDemoData("memories", memories)
```

如果继续沿用当前 Python 后端，可以先把这些能力落在：

```text
src/portfolio_review_agent/demo_data.py
src/portfolio_review_agent/demo_tools.py
src/portfolio_review_agent/pi_agent_adapter.py
```

如果切到 TS/Web app 结构，再迁移到目标结构中的 `src/demo`、`src/tools`、`src/agent`。

## 8. 数据结构

### 8.1 Holding

```ts
export type Holding = {
  id: string
  symbol: string
  name: string
  assetType: 'stock' | 'etf' | 'fund' | 'option' | 'cash'
  market: 'US' | 'HK' | 'CN'
  theme: string[]
  sector: string
  marketValue: number
  costBasis?: number
  notes?: string
}
```

### 8.2 PortfolioSummary

```ts
export type PortfolioSummary = {
  totalMarketValue: number
  holdings: Holding[]
  sectorExposure: ExposureItem[]
  themeExposure: ExposureItem[]
  concentrationRisks: RiskItem[]
  overlapRisks: OverlapRisk[]
  watchpoints: string[]
}
```

### 8.3 NotificationEvent

```ts
export type NotificationEvent = {
  id: string
  type: 'portfolio_risk' | 'news_event' | 'research_update' | 'blind_box'
  priority: 'low' | 'medium' | 'high'
  title: string
  message: string
  relatedSymbols: string[]
  relatedThemes: string[]
  action: {
    type: 'open_chat' | 'open_dashboard' | 'create_research_task'
    payload?: Record<string, unknown>
  }
  createdAt: string
}
```

### 8.4 ResearchTask

```ts
export type ResearchTask = {
  id: string
  title: string
  question: string
  status: 'created' | 'mock_running' | 'mock_completed'
  relatedSymbols: string[]
  relatedThemes: string[]
  summary?: string
  createdAt: string
  updatedAt: string
}
```

### 8.5 BlindBoxCandidate

```ts
export type BlindBoxCandidate = {
  id: string
  symbol: string
  name: string
  theme: string
  whySelected: string
  catalysts: string[]
  risks: string[]
  relationToPortfolio: string
  suggestedNextAction: 'create_research_task' | 'add_to_watchlist' | 'ignore'
}
```

## 9. 关键工具行为

### 9.1 `portfolio.getSummary`

输入：

```ts
{}
```

输出：`PortfolioSummary`

行为：

1. 读取 `holdings.json`。
2. 汇总总市值。
3. 按 sector 聚合。
4. 按 theme 聚合。
5. 检查集中度。
6. 检查主题重叠。
7. 输出 watchpoints。

### 9.2 `ingestion.analyzeLink`

输入：

```ts
{ url: string }
```

输出：

```ts
{
  url: string
  title: string
  source: string
  summary: string
  relatedSymbols: string[]
  relatedThemes: string[]
  importance: 'low' | 'medium' | 'high'
  relationToPortfolio: string
}
```

行为：

1. 不真实抓网页。
2. 根据 URL 字符串和 demo news 数据做 mock 匹配。
3. 返回结构化摘要。
4. 无法匹配时返回通用 mock 摘要，并说明这是 demo mock。

### 9.3 `research.createTask`

输入：

```ts
{
  title: string
  question: string
  relatedSymbols?: string[]
  relatedThemes?: string[]
}
```

输出：`ResearchTask`

行为：

1. 创建本地 task。
2. 写入 `research_tasks.json` 或内存。
3. 返回创建结果。

### 9.4 `notification.getTopEvent`

输入：

```ts
{}
```

输出：`NotificationEvent | null`

行为：

1. 读取 `notifications.json`。
2. 按 priority 排序。
3. 返回最高优先级提醒。

### 9.5 `blindBox.drawCandidate`

输入：

```ts
{ preferredTheme?: string }
```

输出：`BlindBoxCandidate`

行为：

1. 读取 `blind_box_candidates.json`。
2. 可根据 preferredTheme 过滤。
3. 随机或按分数返回一个候选。
4. 强制附带风险说明。
5. 不输出买入建议。

## 10. Demo 页面

### 10.1 `/dashboard`

展示：

- Portfolio summary。
- Sector exposure。
- Theme exposure。
- Risk watchpoints。
- Research task list。
- Notification list。
- Blind box card。

### 10.2 `/chat`

展示：

- 对话历史。
- 输入框。
- 工具调用结果。
- 快捷 prompt。

快捷 prompt：

```text
分析我的持仓
看看今天的风险
抽一个股票盲盒
列出 research tasks
分析这个链接
```

## 11. 本地运行命令

如果保留当前 Python 项目形态，优先继续使用：

```bash
PYTHONPATH=src .venv/bin/python scripts/serve_api.py --reload
```

如果新增 TS/Web app demo 形态，可以统一成：

```bash
pnpm install
pnpm dev
```

可选命令：

```bash
pnpm demo:seed
pnpm demo:reset
pnpm test
```

Pi 相关依赖根据实际接入方式选择。若 SDK 接入成本较高，先保留 Pi adapter 和 local mock fallback，不要卡住 demo。

## 12. 验收脚本

Demo 最小验收：

```text
1. 启动本地项目。
2. 打开 dashboard。
3. 看到 Desktop Pet。
4. 点击 Desktop Pet 打开 Chat。
5. 输入“分析我的持仓”。
6. 返回持仓分析。
7. 输入一个 URL。
8. 返回链接 mock 分析。
9. 输入“创建 research task”。
10. Dashboard 能看到 task。
11. 输入“抽一个股票盲盒”。
12. 返回候选和风险说明。
```

## 13. 安全边界

- Live trading remains forbidden.
- 不接真实券商。
- 不接真实行情。
- 不真实抓网页。
- 不输出确定性买卖指令。
- 不把 `runs/`、本地数据库、真实账户数据、截图、PDF、token 或私人笔记提交到 git。

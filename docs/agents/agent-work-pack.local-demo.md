# 本地 Demo Agent Work Pack

Date: 2026-07-04
Status: draft

## 1. 总体规则

当前项目目标是本地跑通 demo，不是上线产品。

所有 agent 必须遵守：

1. 优先跑通 demo。
2. 优先使用本地 JSON mock 数据。
3. 优先小改动。
4. 不做云端部署。
5. 不做用户系统。
6. 不接真实交易。
7. 不接真实券商。
8. 不做复杂多 agent runtime。
9. Pi Agent 是 demo 主控 agent。
10. 开发阶段多个 agent 使用独立 worktree 和独立 Pi session。

## 2. 推荐 Worktree

如果需要并行开发，可以创建：

```bash
mkdir -p ../portfolio-demo-agents

git worktree add ../portfolio-demo-agents/demo-architect -b agent/demo-architect main
git worktree add ../portfolio-demo-agents/pi-runtime -b agent/pi-runtime main
git worktree add ../portfolio-demo-agents/portfolio-tools -b agent/portfolio-tools main
git worktree add ../portfolio-demo-agents/ui-demo -b agent/ui-demo main
git worktree add ../portfolio-demo-agents/research-notification -b agent/research-notification main
git worktree add ../portfolio-demo-agents/demo-qa -b agent/demo-qa main
```

如果当前默认分支不是 `main`，先用 `git branch --show-current` 和 `git branch -a` 确认基准分支。

## 3. A0 Demo Architect Agent

### 角色

负责把项目收敛成本地 demo 结构，建立文档、目录、mock 数据和模块边界。

### 负责范围

可以修改：

```text
AGENTS.md
docs/product/prd.local-demo.md
docs/tech/architecture.local-demo.md
docs/agents/agent-work-pack.local-demo.md
docs/project-structure.local-demo.md
data/demo/*
src/types/* 或当前项目等价类型文件
```

不负责：

```text
复杂 UI
复杂工具实现
真实数据接入
真实 agent runtime 深度集成
```

### 交付物

```text
AGENTS.md 更新建议
docs/product/prd.local-demo.md
docs/tech/architecture.local-demo.md
docs/agents/agent-work-pack.local-demo.md
docs/project-structure.local-demo.md
data/demo/holdings.json
data/demo/news.json
data/demo/research_tasks.json
data/demo/notifications.json
data/demo/blind_box_candidates.json
data/demo/memories.json
```

### 第一句消息

```text
你是这个项目的 Demo Architect Agent。

当前项目不需要上线，只需要本地跑通 demo。项目方向是“桌面宠物入口 + Pi Agent Chat + 本地投研工具 + Dashboard”。请不要按正式产品做复杂架构，也不要引入云端服务、用户系统、真实交易、真实爬虫或复杂数据库。

请你先阅读：
- 当前 README
- 当前项目配置
- 当前目录结构
- AGENTS.md
- docs 目录

你的任务：
1. 创建或更新 AGENTS.md，明确这是本地 demo track。
2. 创建 docs/product/prd.local-demo.md。
3. 创建 docs/tech/architecture.local-demo.md。
4. 创建 docs/agents/agent-work-pack.local-demo.md。
5. 创建 docs/project-structure.local-demo.md。
6. 创建 data/demo 初始 JSON 数据。
7. 如果项目已有类型目录，补充 demo 所需类型；否则创建最小类型定义。
8. 输出一份说明：本地 demo 如何启动、每个后续 agent 应该做什么。

严格限制：
- 不要实现复杂业务代码。
- 不要接真实 API。
- 不要做部署配置。
- 不要大规模重构现有项目。
- 不要把项目设计成线上 SaaS。
```

## 4. A1 Pi Runtime Agent

### 角色

负责把 Pi Agent 作为本地 demo 的主控 agent 接进项目。

### 负责范围

可以修改：

```text
src/agent/* 或当前 Python 项目中的等价 adapter
src/tools/*
与 Chat 调用 agent 相关的轻量 API / action
项目配置中的 Pi 依赖
```

不负责：

```text
Dashboard UI
Desktop Pet UI
复杂持仓算法
真实网页抓取
```

### 交付物

```text
Pi Agent adapter
Agent prompt
Tool registry
Chat 调用示例
local mock fallback
```

### 第一句消息

```text
你是这个项目的 Pi Runtime Agent。

当前目标是本地 demo：用 Pi Agent 作为主控 agent，根据用户输入调用本地 tools，然后返回自然语言回答。不要实现复杂多 agent runtime。不要做上线部署。

请你先阅读：
- AGENTS.md
- docs/product/prd.local-demo.md
- docs/tech/architecture.local-demo.md
- data/demo/*
- 当前 Chat / API / server action 结构
- 当前项目配置

你的任务：
1. 判断当前项目最适合在哪里接入 Pi Agent。
2. 创建或更新 Pi Agent adapter，封装 runPiAgent 或 askAgent 方法。
3. 创建 prompts，写本地投研 Copilot 的 system prompt。
4. 创建工具注册表。
5. 先接入 mock tool，不要求一步完成真实 Pi SDK 深度集成。
6. 支持：分析我的持仓、分析链接、创建 research task、今天有什么提醒、抽一个股票盲盒。
7. 输出结果必须说明哪些来自本地 demo 数据，哪些是推断。
8. 更新文档中 Pi Runtime 的接入说明。

严格限制：
- 不要接真实交易。
- 不要接真实行情。
- 不要做复杂 sub-agent 编排。
- 不要重写 UI。
- 如果 Pi SDK 接入有问题，先保留清晰 adapter，不要卡住 demo。
```

## 5. A2 Portfolio Tools Agent

### 角色

负责本地持仓数据、组合分析、风险暴露和重合度分析。

### 负责范围

可以修改：

```text
src/tools/portfolio.*
src/types/portfolio.* 或 Python 等价模型
data/demo/holdings.json
相关测试
```

不负责：

```text
Chat UI
Pi Agent 核心接入
Dashboard 大改
真实券商接口
```

### 交付物

```text
portfolio.getHoldings
portfolio.getSummary
portfolio.analyzeOverlap
portfolio.analyzeRisk
holdings demo data
tests
```

### 第一句消息

```text
你是这个项目的 Portfolio Tools Agent。

当前目标是本地 demo，不接真实券商账户。你只需要基于 data/demo/holdings.json 做持仓分析，让 Pi Agent 和 Dashboard 可以调用。

请你先阅读：
- AGENTS.md
- docs/product/prd.local-demo.md 中持仓分析部分
- docs/tech/architecture.local-demo.md 中 Local Tool Layer 和 portfolio tools 部分
- data/demo/holdings.json
- 当前 src/tools 和 src/types 目录

你的任务：
1. 完善 data/demo/holdings.json，覆盖 stock、ETF、fund、option mock。
2. 实现 portfolio.getHoldings。
3. 实现 portfolio.getSummary。
4. 计算 sector exposure。
5. 计算 theme exposure。
6. 检测集中度风险。
7. 检测高同质化风险，例如 MU、SOXL、DRAM 这种存储/半导体重叠。
8. 输出 watchpoints，供 Pi Agent 解释。
9. 写最小测试或可运行验证脚本。
10. 不输出确定性买入/卖出建议。

严格限制：
- 不要接真实券商。
- 不要接真实行情。
- 不要修改 Pi Agent 主体逻辑，最多提供调用示例。
- 不要大规模重构 UI。
```

## 6. A3 UI Demo Agent

### 角色

负责本地 demo 的可视化体验：Desktop Pet、Chat 页面、Dashboard 页面。

### 负责范围

可以修改：

```text
src/app/chat/*
src/app/dashboard/*
src/components/DesktopPet.*
src/components/NotificationBubble.*
src/components/*
当前 Python dashboard 的等价 UI 文件
```

不负责：

```text
Pi Agent 深度实现
持仓算法
research task 核心逻辑
```

### 交付物

```text
DesktopPet floating widget
Chat page
Dashboard overview
Portfolio cards
Notification list
Research task list
Blind box card
```

### 第一句消息

```text
你是这个项目的 UI Demo Agent。

当前项目只需要本地跑通 demo，不需要完整上线产品。你的目标是让用户打开本地页面后，能直观看到“桌面宠物入口 + AI Chat + Dashboard”的产品感觉。

请你先阅读：
- AGENTS.md
- docs/product/prd.local-demo.md
- docs/tech/architecture.local-demo.md
- 当前 app/pages/routes 结构
- 当前 components 结构
- data/demo/* 的数据结构
- Pi Agent adapter 如果已经存在

你的任务：
1. 实现或完善 Dashboard overview。
2. 实现 DesktopPet floating widget。
3. DesktopPet 点击后打开 Chat 或跳转 Chat。
4. DesktopPet 显示最高优先级 mock notification。
5. 实现 Chat 页面，支持输入和展示回答。
6. Chat 页面调用已有 Pi Agent adapter；如果还没接好，可以先接 mock response。
7. Dashboard 展示 holdings summary、notifications、research tasks、blind box candidate。
8. 保持 UI 简洁，不要过度追求动画。
9. 确保本地 dev 命令启动后能完成 demo 主链路。

严格限制：
- 不要实现复杂业务算法。
- 不要接真实 API。
- 不要引入大型 UI 框架，除非项目已有。
- 不要为了视觉效果牺牲 demo 可跑通性。
```

## 7. A4 Research & Notification Mock Agent

### 角色

负责本地链接分析 mock、research task mock、notification mock、股票盲盒 mock。

### 负责范围

可以修改：

```text
src/tools/ingestion.*
src/tools/research.*
src/tools/notification.*
src/tools/blindBox.*
src/types/research.*
src/types/notification.*
src/types/blindBox.*
data/demo/news.json
data/demo/research_tasks.json
data/demo/notifications.json
data/demo/blind_box_candidates.json
```

不负责：

```text
真实爬虫
真实新闻 API
真实 research agent
真实推送系统
```

### 交付物

```text
ingestion.analyzeLink
research.createTask
research.listTasks
notification.listEvents
notification.getTopEvent
blindBox.drawCandidate
mock data
tests 或验证脚本
```

### 第一句消息

```text
你是这个项目的 Research & Notification Mock Agent。

当前项目只需要本地 demo。链接分析、research task、主动提醒、股票盲盒都可以先用 mock 数据跑通，不需要真实爬虫、真实新闻 API 或复杂任务队列。

请你先阅读：
- AGENTS.md
- docs/product/prd.local-demo.md
- docs/tech/architecture.local-demo.md
- data/demo/news.json
- data/demo/research_tasks.json
- data/demo/notifications.json
- data/demo/blind_box_candidates.json
- 当前 src/tools 和 src/types 结构

你的任务：
1. 实现 ingestion.analyzeLink。
2. 实现 research.createTask。
3. 实现 research.listTasks。
4. 实现 notification.listEvents。
5. 实现 notification.getTopEvent。
6. 实现 blindBox.drawCandidate。
7. 准备几条高质量 mock 数据，覆盖半导体、存储、光模块、M7、中国互联网、新消费或红利资产。
8. 所有输出必须强调这是研究线索，不是确定性买卖建议。
9. 写最小测试或验证脚本。

严格限制：
- 不要真实抓网页。
- 不要接行情 API。
- 不要接推送服务。
- 不要做复杂异步任务队列。
- 不要修改 UI，最多提供调用示例。
```

## 8. A5 Demo QA Agent

### 角色

负责把本地 demo 跑通，检查主链路是否断裂。

### 负责范围

可以修改：

```text
scripts/*
tests/*
docs/demo-checklist.md
必要的小修复
```

不负责：

```text
大规模重构
产品方向修改
复杂功能开发
```

### 交付物

```text
docs/demo-checklist.md
scripts/reset-demo-data.*
tests/demo-flow.*
本地验收报告
```

### 第一句消息

```text
你是这个项目的 Demo QA Agent。

当前目标是确保本地 demo 能稳定跑通。你不负责做大功能，而是检查从启动、Dashboard、Desktop Pet、Chat、Pi Agent、本地 tools 到 demo 数据的主链路是否连通。

请你先阅读：
- AGENTS.md
- docs/product/prd.local-demo.md
- docs/tech/architecture.local-demo.md
- 当前项目配置
- data/demo/*
- agent adapter
- local tools
- app 或 dashboard 目录

你的任务：
1. 找到本地启动命令并验证。
2. 创建 docs/demo-checklist.md。
3. 检查 Dashboard 是否能打开。
4. 检查 Desktop Pet 是否出现。
5. 检查 Chat 是否能输入问题。
6. 检查“分析我的持仓”是否能返回 portfolio summary。
7. 检查“分析链接”是否能返回 mock link analysis。
8. 检查“创建 research task”后 Dashboard 是否能看到 task。
9. 检查“今天有什么提醒”是否能返回 notification。
10. 检查“抽一个股票盲盒”是否能返回候选。
11. 创建 reset demo data 脚本或说明。
12. 输出本地 demo 验收报告。

严格限制：
- 不要重写核心功能。
- 不要改产品方向。
- 不要接真实 API。
- 只做必要的小修复和验收。
```

## 9. 推荐启动顺序

第一步：只启动 A0，先收敛项目结构和 demo 数据。

第二步：并行启动 A1、A2、A4。

第三步：等工具接口大致稳定后启动 A3 UI Demo Agent。

第四步：最后启动 A5 QA Agent，把主链路跑一遍。

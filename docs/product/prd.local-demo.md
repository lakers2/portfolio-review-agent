# 投研 Copilot 本地 Demo PRD

Date: 2026-07-04
Status: draft
Owner: Demo Architect Agent

## 1. 项目定位

本地 demo 阶段的目标不是正式上线产品，也不是替换当前真实账户只读复盘系统。

本阶段要验证一个更轻、更像产品原型的体验闭环：

```text
本地页面
  -> Desktop Pet 入口
  -> Pi Agent Chat
  -> 本地投研工具函数
  -> 本地 JSON demo 数据
  -> Dashboard 同步展示结果
```

Demo 的成功标准是让用户直观看到“投研宠物 Copilot”的感觉，而不是把长期投研系统一次性做完整。

## 2. 核心目标

本地 demo 只验证五件事：

1. 用户可以通过 Desktop Pet 进入 AI Chat。
2. AI Chat 由一个 Pi Agent 主控。
3. Pi Agent 可以调用本地工具函数。
4. 本地工具函数可以读取 demo 数据并返回结构化投研结果。
5. Dashboard 和 Chat 使用同一批本地 demo 数据。

## 3. 用户体验目标

用户打开本地页面后，应看到一个常驻 Desktop Pet 入口。点击宠物后进入 Chat 或打开 Chat 面板。

用户可以问：

- 分析一下我的持仓。
- 我的半导体仓位是不是太集中？
- MU、SOXL、DRAM 这几个重合度高吗？
- 帮我分析这个链接。
- 创建一个关于国产存储的 research task。
- 今天有什么需要注意的提醒？
- 给我抽一个股票盲盒。

系统应该用自然语言回答，并展示结构化结果。回答必须区分事实、推断和建议。

## 4. Demo 范围

### 4.1 必须包含

- 本地 Web 页面。
- Desktop Pet floating widget。
- AI Chat 页面或面板。
- Pi Agent 主控接入。
- 本地工具调用层。
- 本地 JSON demo 数据。
- 持仓分析工具。
- 链接分析 mock 工具。
- Research task mock 工具。
- Notification mock 工具。
- 股票盲盒 mock 工具。
- Dashboard overview 页面。
- Demo reset 能力。

### 4.2 明确不包含

- 不做正式上线部署。
- 不做登录注册。
- 不做云端数据库。
- 不接真实券商账户。
- 不接真实交易系统。
- 不接真实行情 API。
- 不做真实新闻爬虫。
- 不做复杂权限系统。
- 不做多用户。
- 不做完整桌面原生 App。
- 不做复杂长期记忆系统。
- 不做复杂多 agent runtime。

## 5. 功能需求

### FR-001 本地启动

用户可以通过一条本地命令启动 demo。

验收标准：

- 支持项目当前已有 dev 命令，或新增清晰的 demo 启动命令。
- 启动后可以打开本地页面。
- 页面中能看到 Dashboard、Chat 和 Desktop Pet。

### FR-002 Desktop Pet 入口

页面中有一个常驻 Desktop Pet。

验收标准：

- 页面右下角或其他固定位置展示宠物入口。
- 点击宠物后打开 Chat 面板或跳转 Chat 页面。
- 宠物可以展示一条 mock 主动提醒。
- 点击提醒后进入对应 Chat 上下文或 Dashboard 区块。

### FR-003 Pi Agent Chat

Chat 页面由 Pi Agent 作为主体 agent 框架。

验收标准：

- 用户可以输入自然语言问题。
- Pi Agent 可以识别意图。
- Pi Agent 可以调用本地工具。
- 工具结果可以被组织成自然语言回答。
- 回答中区分事实、推断和建议。
- 回答不输出确定性买入或卖出指令。

### FR-004 本地持仓分析

系统可以基于本地 demo holdings 数据做组合分析。

验收标准：

- 读取 `data/demo/holdings.json`。
- 展示持仓列表。
- 计算行业暴露。
- 计算主题暴露。
- 识别集中度风险。
- 分析标的重合度。
- 输出组合风险 watchpoints。

### FR-005 链接分析 Mock

用户可以输入一个链接，系统返回 mock 分析结果。

验收标准：

- 识别用户输入中的 URL。
- 不要求真实抓网页。
- 可以基于 URL 和 `data/demo/news.json` 生成 mock 摘要。
- 返回相关公司、行业、主题、重要性和是否与持仓相关。
- 支持一键或一问创建 research task。

### FR-006 Research Task

系统支持本地 research task。

验收标准：

- 可以创建 research task。
- 可以列出 research task。
- 可以查看 task 状态。
- task 数据保存在本地 JSON 或内存中。
- 第一阶段不要求真正执行 deep research。

### FR-007 主动提醒 Mock

系统支持本地提醒。

验收标准：

- 从 `data/demo/notifications.json` 读取提醒。
- Desktop Pet 可以展示最新或最高优先级提醒。
- Dashboard 可以展示提醒列表。
- Chat 可以回答“今天有什么提醒”。

### FR-008 Dashboard Overview

系统提供本地 Dashboard。

验收标准：

- 展示持仓概览。
- 展示风险暴露。
- 展示 research tasks。
- 展示 notifications。
- 展示股票盲盒入口。
- Dashboard 和 Chat 使用同一份 demo 数据。

### FR-009 股票盲盒

系统支持一个本地股票盲盒玩法。

验收标准：

- 从 `data/demo/blind_box_candidates.json` 抽取候选。
- 展示标的、主题、入选原因、催化因素、风险和下一步建议。
- 可以创建 research task。
- 不允许表达成确定性买入建议。

### FR-010 Demo 重置

系统支持重置 demo 数据。

验收标准：

- 提供 reset demo data 的脚本或命令。
- 可以恢复初始 holdings、tasks、notifications、memories。
- 方便反复演示。

## 6. Demo 主链路

### 6.1 持仓分析

```text
用户点击宠物
  -> 进入 Chat
  -> 输入“分析一下我的持仓”
  -> Pi Agent 调用 portfolio.getSummary
  -> 读取 data/demo/holdings.json
  -> 返回行业暴露、主题暴露、集中度风险、重合度
  -> Chat 展示分析结果
```

### 6.2 链接分析

```text
用户输入 URL
  -> Pi Agent 识别 link_analysis intent
  -> 调用 ingestion.analyzeLink
  -> 返回 mock 链接摘要
  -> 判断和持仓关系
  -> 用户选择是否创建 research task
```

### 6.3 主动提醒

```text
Dashboard 加载 notifications
  -> Desktop Pet 展示最高优先级提醒
  -> 用户点击提醒
  -> 进入 Chat
  -> Pi Agent 解释提醒原因和相关持仓
```

### 6.4 股票盲盒

```text
用户点击股票盲盒
  -> Pi Agent 调用 blindBox.drawCandidate
  -> 返回一个候选标的
  -> 展示为什么值得研究
  -> 用户可以创建 research task
```

## 7. Demo 数据

第一阶段所有 demo 数据都来自本地 JSON：

```text
data/demo/holdings.json
data/demo/news.json
data/demo/research_tasks.json
data/demo/notifications.json
data/demo/blind_box_candidates.json
data/demo/memories.json
```

数据应覆盖：

- 美股科技大盘。
- 半导体。
- 存储。
- 光模块。
- ETF。
- LEAP call 或 option mock。
- 高同质化仓位。
- 若干新闻和提醒 mock。

## 8. 优先级

P0：

- 本地启动。
- Pi Agent Chat。
- 本地 tools。
- holdings demo 数据。
- `portfolio.getSummary`。
- Dashboard overview。

P1：

- Desktop Pet floating widget。
- notifications mock。
- research task mock。
- link analysis mock。

P2：

- 股票盲盒。
- memory mock。
- 更拟人化的提醒文案。
- demo reset script。

## 9. 风险边界

- 不提供真实交易建议。
- 不接真实券商账户。
- 不承诺收益。
- 不输出确定性买卖指令。
- 所有行情、新闻和持仓均可使用 mock 数据。
- 输出中必须区分事实、推断和建议。

## 10. 成功标准

本地 demo 成功的标准不是功能完整，而是完整展示产品感觉：

1. 用户能通过宠物进入 Chat。
2. Chat 能调用至少 4 个本地工具。
3. Dashboard 和 Chat 数据一致。
4. 持仓分析结果能体现用户投资风格。
5. 提醒有拟人化表达。
6. 股票盲盒能体现“机会发现”玩法。
7. 整个 demo 可以在本地稳定跑起来。

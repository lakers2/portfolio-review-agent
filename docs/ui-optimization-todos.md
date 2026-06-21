# Portfolio Review Agent UI Optimization TODOs

Date: 2026-06-13

Goal: turn the current engineering dashboard into a daily investment review workspace for medium/long-term portfolio review, research intake, memory maintenance, and strategy decisions.

## UX Principles

- Prioritize decisions over raw data.
- Make Today the first stop: what changed, what is risky, what needs a decision.
- Organize around portfolio holdings, company/theme memory, research intake, and strategy review.
- Preserve raw/debug data, but move it behind progressive disclosure.
- Keep real-account read-only status visible at all times.
- Keep dense tables available, but add cards and queues for scanning.

## P0 - Shell And Navigation

- [x] Add left navigation for Today, Portfolio, Risk, Market Data, Information, Research, Strategies, Memory, Decisions.
- [x] Add sticky top controls for refresh, manual review, export, and filters.
- [x] Add read-only status badge in persistent navigation.
- [x] Use a calmer professional visual system: spacing, cards, tables, badges, and focus states.
- [x] Add scroll-safe table containers and sticky table headers.

Pass:

- User can immediately see where to go for daily review, portfolio, research, strategies, memory, and decisions.
- Long tables do not break the layout.

## P1 - Today Workspace

- [x] Add Today section above the old tables.
- [x] Show key metrics: review status, mode, total assets, cash, positions, suggested actions.
- [x] Show attention summary: risk flags, decision needed, strategy conflicts, research follow-up.
- [x] Show workflow status: review loaded, market data status, sources, memory count.
- [x] Add short actionable lists under Today for top risks, top changes, and next decisions.

Pass:

- User can answer "what needs attention today?" without reading raw tables.

## P2 - Portfolio Page

- [x] Add position cards for held stocks/ETFs/options before the raw positions table.
- [x] Show symbol, asset class, weight, market value, thesis status, themes, and risk flags on each card.
- [x] Add one-click company dossier load from position/company cards.
- [x] Keep the detailed positions table as a secondary view.

Pass:

- User can scan holdings as investment objects, not just table rows.

## P3 - Research Inbox

- [x] Rename/reframe the research area as Research Inbox.
- [x] Separate "paste information/source" from "create research task".
- [x] Keep source ingestion, information import, and research task creation available in one workflow area.
- [x] Show recent sources/evidence/research tasks close to the input area.

Pass:

- User can paste a URL/note/hypothesis and see where the resulting source/evidence/research task appears.

## P4 - Strategy Desk

- [x] Rename/reframe the strategy area as Strategy Desk.
- [x] Prioritize Decision Needed and Strategy Conflicts before the full strategy table.
- [x] Show strategy drafts as review cards with type, symbol, thesis, status, target date, and checklist context.
- [x] Keep full strategy table available for audit/detail.

Pass:

- User can see which strategy ideas require action before browsing all drafts.

## P5 - Memory/Dossier-First Views

- [x] Reframe Company/Theme summaries as Memory.
- [x] Add company memory cards with stance, confidence, thesis view, change explanation, and evidence count.
- [x] Add theme memory cards with stance, confidence, related symbols, change explanation, and evidence count.
- [x] Add one-click dossier load from memory cards.
- [x] Keep version/history tables available after the cards.

Pass:

- User can understand the latest maintained judgment for each company/theme without reading every version row.

## P6 - Debug And Advanced Data

- [x] Move raw JSON into a collapsed Debug Payload section.
- [x] Keep export buttons and raw data available for troubleshooting.
- [x] Avoid making debug output the main user experience.

Pass:

- Normal review does not start or end with raw JSON, but debugging remains possible.

## P7 - Responsive And Visual QA

- [x] Verify desktop render in the in-app browser.
- [x] Verify mobile/narrow layout does not overlap.
- [x] Confirm text does not overflow buttons/cards in common viewport widths.
- [x] Run unit tests, compile, safety grep, install package, restart server.

Pass:

- Browser checks show the dashboard is Ready and core UI sections render.

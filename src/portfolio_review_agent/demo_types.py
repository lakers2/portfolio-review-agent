from __future__ import annotations

from typing import Literal, NotRequired, TypedDict


DemoAssetType = Literal["stock", "etf", "fund", "option", "cash"]
DemoMarket = Literal["US", "HK", "CN"]
DemoPriority = Literal["low", "medium", "high"]
DemoResearchStatus = Literal["created", "mock_running", "mock_completed"]
DemoNotificationType = Literal["portfolio_risk", "news_event", "research_update", "blind_box"]
DemoActionType = Literal["open_chat", "open_dashboard", "create_research_task"]
DemoSuggestionAction = Literal["create_research_task", "add_to_watchlist", "ignore"]


class DemoHolding(TypedDict):
    id: str
    symbol: str
    name: str
    assetType: DemoAssetType
    market: DemoMarket
    sector: str
    theme: list[str]
    marketValue: float
    costBasis: NotRequired[float]
    quantity: NotRequired[float]
    notes: NotRequired[str]
    underlying: NotRequired[str]
    expiry: NotRequired[str]
    strike: NotRequired[float]
    optionType: NotRequired[Literal["call", "put"]]


class DemoExposureItem(TypedDict):
    name: str
    marketValue: float
    weight: float
    symbols: list[str]


class DemoRiskItem(TypedDict):
    id: str
    severity: DemoPriority
    title: str
    message: str
    relatedSymbols: list[str]
    relatedThemes: list[str]


class DemoOverlapRisk(TypedDict):
    id: str
    title: str
    symbols: list[str]
    themes: list[str]
    reason: str


class DemoPortfolioSummary(TypedDict):
    totalMarketValue: float
    holdings: list[DemoHolding]
    sectorExposure: list[DemoExposureItem]
    themeExposure: list[DemoExposureItem]
    concentrationRisks: list[DemoRiskItem]
    overlapRisks: list[DemoOverlapRisk]
    watchpoints: list[str]


class DemoNewsItem(TypedDict):
    id: str
    urlPattern: str
    title: str
    source: str
    publishedAt: str
    summary: str
    relatedSymbols: list[str]
    relatedThemes: list[str]
    importance: DemoPriority
    relationToPortfolio: str


class DemoAction(TypedDict):
    type: DemoActionType
    payload: NotRequired[dict[str, object]]


class DemoNotificationEvent(TypedDict):
    id: str
    type: DemoNotificationType
    priority: DemoPriority
    title: str
    message: str
    relatedSymbols: list[str]
    relatedThemes: list[str]
    action: DemoAction
    createdAt: str


class DemoResearchTask(TypedDict):
    id: str
    title: str
    question: str
    status: DemoResearchStatus
    relatedSymbols: list[str]
    relatedThemes: list[str]
    summary: NotRequired[str]
    createdAt: str
    updatedAt: str


class DemoBlindBoxCandidate(TypedDict):
    id: str
    symbol: str
    name: str
    theme: str
    whySelected: str
    catalysts: list[str]
    risks: list[str]
    relationToPortfolio: str
    suggestedNextAction: DemoSuggestionAction


class DemoMemory(TypedDict):
    id: str
    category: str
    text: str
    confidence: DemoPriority
    source: str
    createdAt: str

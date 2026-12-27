from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Mapping


class Signal(str, Enum):
    BUY = "BUY"
    HOLD = "HOLD"
    SELL = "SELL"

    @property
    def score(self) -> int:
        return {Signal.BUY: 1, Signal.HOLD: 0, Signal.SELL: -1}[self]


@dataclass(frozen=True)
class MarketSnapshot:
    symbol: str
    price: float | None = None
    change_1m_pct: float | None = None
    sma50: float | None = None
    sma200: float | None = None
    rsi14: float | None = None
    volume_ratio: float | None = None
    news_sentiment: float | None = None  # -1 = negative, +1 = positive
    news_items: tuple[str, ...] = ()
    pe: float | None = None
    sector_pe: float | None = None
    revenue_growth_pct: float | None = None
    debt_to_equity: float | None = None
    operating_income_growth_pct: float | None = None
    financial_context: str = ""
    market_context: str = ""


@dataclass(frozen=True)
class AgentOpinion:
    agent: str
    signal: Signal
    confidence: float
    rationale: str
    evidence: tuple[str, ...] = ()
    risks: tuple[str, ...] = ()
    assumptions: tuple[str, ...] = ()
    metrics: Mapping[str, float] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not 0 <= self.confidence <= 1:
            raise ValueError("confidence must be between 0 and 1")


@dataclass(frozen=True)
class Conflict:
    topic: str
    agents: tuple[str, ...]
    description: str
    question: str
    severity: str = "medium"


@dataclass(frozen=True)
class InvestmentConclusion:
    symbol: str
    signal: Signal
    confidence: float
    score: float
    thesis: str
    conflicts: tuple[Conflict, ...]
    required_checks: tuple[str, ...]
    opinions: tuple[AgentOpinion, ...]



@dataclass(frozen=True)
class DebateTurn:
    round_number: int
    side: str
    argument: str
    evidence: tuple[str, ...]
    invalidation: str


@dataclass(frozen=True)
class RiskAssessment:
    severity: str
    rationale: str
    checks: tuple[str, ...]


@dataclass(frozen=True)
class ResearchConclusion(InvestmentConclusion):
    debate: tuple[DebateTurn, ...]
    risk: RiskAssessment | None

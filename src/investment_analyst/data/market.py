from dataclasses import dataclass
from datetime import datetime
from statistics import fmean
from typing import Protocol

from investment_analyst.domain.models import MarketSnapshot


@dataclass(frozen=True)
class Candle:
    time: datetime
    close: float
    volume: int
    high: float | None = None
    low: float | None = None
    open: float | None = None
    volume_delta: int | None = None


@dataclass(frozen=True)
class MarketReport:
    snapshot: MarketSnapshot
    quote_time: datetime
    last_candle: datetime
    sessions: int
    candles: tuple[Candle, ...] = ()


class MarketDataProvider(Protocol):
    def fetch(self, symbol: str, class_code: str) -> MarketReport: ...


def rsi14(prices: list[float]) -> float:
    changes = [b - a for a, b in zip(prices, prices[1:])]
    gain = fmean(max(change, 0) for change in changes[:14])
    loss = fmean(max(-change, 0) for change in changes[:14])
    for change in changes[14:]:
        gain = (13 * gain + max(change, 0)) / 14
        loss = (13 * loss + max(-change, 0)) / 14
    return 100 * gain / (gain + loss) if gain + loss else 50


def build_report(symbol: str, price: float, quote_time: datetime, candles: list[Candle]) -> MarketReport:
    ordered = sorted({c.time: c for c in candles}.values(), key=lambda c: c.time)
    if len(ordered) < 200:
        raise ValueError(f"Для SMA200 нужно 200 завершённых свечей, получено {len(ordered)}")
    closes = [c.close for c in ordered]
    baseline = fmean(c.volume for c in ordered[-21:-1])
    if min(price, *closes) <= 0 or any(c.volume < 0 for c in ordered) or not baseline:
        raise ValueError("Некорректная цена или объём")
    snapshot = MarketSnapshot(
        symbol=symbol, price=price, change_1m_pct=100 * (price / closes[-22] - 1),
        sma50=fmean(closes[-50:]), sma200=fmean(closes[-200:]),
        rsi14=rsi14(closes), volume_ratio=ordered[-1].volume / baseline,
    )
    return MarketReport(snapshot, quote_time, ordered[-1].time, len(ordered), tuple(ordered))

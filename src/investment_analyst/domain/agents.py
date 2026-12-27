from __future__ import annotations

from abc import ABC, abstractmethod

from investment_analyst.domain.models import AgentOpinion, Conflict, MarketSnapshot, Signal


class Analyst(ABC):
    name: str
    weight: float

    @abstractmethod
    def analyze(self, snapshot: MarketSnapshot) -> AgentOpinion:
        raise NotImplementedError


class TechnicalAnalyst(Analyst):
    name = "technical"
    weight = 0.30

    def analyze(self, snapshot: MarketSnapshot) -> AgentOpinion:
        bullish = snapshot.price > snapshot.sma50 > snapshot.sma200 and snapshot.rsi14 < 70
        signal = Signal.BUY if bullish else Signal.SELL
        confidence = 0.72 if bullish else 0.68
        rationale = (
            "Цена выше SMA50, а SMA50 выше SMA200; импульс положительный и RSI ещё не в зоне перекупленности."
            if bullish
            else "Цена и средние не подтверждают устойчивый восходящий тренд."
        )
        return AgentOpinion(
            self.name, signal, confidence, rationale,
            evidence=(f"price={snapshot.price:.2f}", f"SMA50={snapshot.sma50:.2f}", f"SMA200={snapshot.sma200:.2f}", f"RSI14={snapshot.rsi14:.1f}"),
            risks=("Сигнал может быть запаздывающим при резком изменении новостного фона.",),
            metrics={"rsi14": snapshot.rsi14, "volume_ratio": snapshot.volume_ratio},
        )


class NewsAnalyst(Analyst):
    name = "news"
    weight = 0.30

    def analyze(self, snapshot: MarketSnapshot) -> AgentOpinion:
        if snapshot.news_sentiment is None:
            return AgentOpinion(self.name, Signal.HOLD, 0, "Нет новостных данных.")
        signal = Signal.SELL if snapshot.news_sentiment < -0.25 else Signal.BUY if snapshot.news_sentiment > 0.25 else Signal.HOLD
        confidence = min(0.95, 0.55 + abs(snapshot.news_sentiment) * 0.35)
        rationale = {
            Signal.SELL: "Последние сообщения создают устойчивый негативный информационный фон.",
            Signal.BUY: "Новостной фон преимущественно поддерживает актив.",
            Signal.HOLD: "Новостной фон не даёт направленного преимущества.",
        }[signal]
        return AgentOpinion(
            self.name, signal, confidence, rationale,
            evidence=snapshot.news_items,
            risks=("Эффект новости может быстро исчезнуть или усилиться после уточнения фактов.",),
            metrics={"sentiment": snapshot.news_sentiment},
        )


class FundamentalAnalyst(Analyst):
    name = "fundamental"
    weight = 0.30

    def analyze(self, snapshot: MarketSnapshot) -> AgentOpinion:
        if None in (snapshot.pe, snapshot.sector_pe, snapshot.revenue_growth_pct, snapshot.debt_to_equity):
            return AgentOpinion(self.name, Signal.HOLD, 0, "Нет полной отчётности.")
        overvalued = snapshot.pe > snapshot.sector_pe * 1.25 and snapshot.revenue_growth_pct < 15
        signal = Signal.SELL if overvalued else Signal.BUY if snapshot.revenue_growth_pct >= 15 else Signal.HOLD
        confidence = 0.80 if overvalued else 0.64
        rationale = (
            "Мультипликатор P/E заметно выше сектора при умеренном росте выручки; запас прочности ограничен."
            if overvalued
            else "Оценка и темпы роста не указывают на явную переоценённость."
        )
        return AgentOpinion(
            self.name, signal, confidence, rationale,
            evidence=(f"P/E={snapshot.pe:.1f}", f"sector P/E={snapshot.sector_pe:.1f}", f"revenue growth={snapshot.revenue_growth_pct:.1f}%"),
            risks=(f"Debt/equity={snapshot.debt_to_equity:.2f} может усилить просадку при росте ставок.",),
            metrics={"pe": snapshot.pe, "sector_pe": snapshot.sector_pe, "revenue_growth_pct": snapshot.revenue_growth_pct},
        )


class CriticAgent:
    name = "critic"

    def review(self, opinions: tuple[AgentOpinion, ...]) -> tuple[Conflict, ...]:
        by_name = {opinion.agent: opinion for opinion in opinions}
        conflicts: list[Conflict] = []
        if {by_name["technical"].signal, by_name["news"].signal} == {Signal.BUY, Signal.SELL}:
            conflicts.append(Conflict(
                topic="trend_vs_news", agents=("technical", "news"),
                description="Технический тренд положительный, но новости указывают на ухудшение ожиданий.",
                question="Негативная новость уже отражена в цене и объёме торгов или это только начало переоценки?",
                severity="high",
            ))
        if by_name["fundamental"].confidence and by_name["technical"].signal != by_name["fundamental"].signal:
            conflicts.append(Conflict(
                topic="price_vs_value", agents=("technical", "fundamental"),
                description="Рыночный импульс расходится с оценкой справедливой стоимости.",
                question="Какой горизонт анализа используется и что должно произойти, чтобы одна из сторон изменила мнение?",
                severity="medium",
            ))
        return tuple(conflicts)


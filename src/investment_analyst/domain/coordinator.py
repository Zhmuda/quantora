from __future__ import annotations

from investment_analyst.domain.agents import Analyst, CriticAgent
from investment_analyst.domain.models import AgentOpinion, InvestmentConclusion, MarketSnapshot, Signal


class Coordinator:
    def __init__(self, analysts: tuple[Analyst, ...] | None = None, critic: CriticAgent | None = None) -> None:
        self.analysts = analysts or ()
        self.critic = critic or CriticAgent()

    def evaluate(self, snapshot: MarketSnapshot) -> InvestmentConclusion:
        opinions = tuple(analyst.analyze(snapshot) for analyst in self.analysts)
        conflicts = self.critic.review(opinions)
        total_weight = sum(analyst.weight for analyst in self.analysts)
        weights = {analyst.name: analyst.weight for analyst in self.analysts}
        score = sum(weights[opinion.agent] * opinion.confidence * opinion.signal.score for opinion in opinions) / total_weight
        agreement = abs(sum(opinion.signal.score for opinion in opinions)) / len(opinions)
        confidence = max(0.0, min(1.0, 0.45 + agreement * 0.35 - len(conflicts) * 0.10))

        signal = Signal.BUY if score >= 0.25 else Signal.SELL if score <= -0.25 else Signal.HOLD
        if conflicts and abs(score) < 0.45:
            signal = Signal.HOLD

        positive = [op for op in opinions if op.signal is Signal.BUY]
        negative = [op for op in opinions if op.signal is Signal.SELL]
        thesis = self._build_thesis(signal, score, positive, negative, conflicts)
        checks = tuple(conflict.question for conflict in conflicts)
        if not checks:
            checks = ("Проверить свежесть входных данных перед принятием решения.",)
        return InvestmentConclusion(snapshot.symbol, signal, confidence, score, thesis, conflicts, checks, opinions)

    @staticmethod
    def _build_thesis(signal: Signal, score: float, positive: list[AgentOpinion], negative: list[AgentOpinion], conflicts: tuple) -> str:
        names = lambda items: ", ".join(op.agent for op in items) or "нет"
        if signal is Signal.HOLD:
            return (f"Итог HOLD: взвешенный сигнал {score:+.2f}, при этом мнения расходятся. "
                    f"За рост выступает: {names(positive)}; против: {names(negative)}. "
                    "До разрешения ключевых вопросов открывать направленную позицию преждевременно.")
        direction = "рост" if signal is Signal.BUY else "снижение"
        return (f"Итог {signal.value}: совокупный сигнал указывает на {direction} с оценкой {score:+.2f}. "
                f"Поддержка: {names(positive)}; риски: {names(negative)}. "
                + ("Есть нерешённые конфликты, поэтому размер позиции следует ограничить." if conflicts else "Мнения в основном согласованы."))


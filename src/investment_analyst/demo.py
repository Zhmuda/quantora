from investment_analyst.domain.agents import FundamentalAnalyst, NewsAnalyst, TechnicalAnalyst
from investment_analyst.domain.coordinator import Coordinator
from investment_analyst.domain.models import MarketSnapshot


def demo_snapshot() -> MarketSnapshot:
    return MarketSnapshot(
        symbol="DEMO",
        price=118.0, change_1m_pct=8.4, sma50=110.0, sma200=98.0,
        rsi14=61.0, volume_ratio=1.4, news_sentiment=-0.72,
        news_items=("Регулятор начал проверку ключевого продукта.", "Компания снизила прогноз маржи."),
        pe=34.0, sector_pe=21.0, revenue_growth_pct=9.0, debt_to_equity=1.15,
    )


def main() -> None:
    snapshot = demo_snapshot()
    result = Coordinator((TechnicalAnalyst(), NewsAnalyst(), FundamentalAnalyst())).evaluate(snapshot)
    print(f"{result.symbol}: {result.signal.value} (confidence={result.confidence:.2f}, score={result.score:+.2f})")
    print(result.thesis)
    for conflict in result.conflicts:
        print(f"\nКритик [{conflict.severity}]: {conflict.description}")
        print(f"Вопрос: {conflict.question}")
    print("\nМнения агентов:")
    for opinion in result.opinions:
        print(f"- {opinion.agent}: {opinion.signal.value}, confidence={opinion.confidence:.2f}. {opinion.rationale}")


if __name__ == "__main__":
    main()

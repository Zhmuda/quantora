"""Analysis of SPBDMFUT price direction. No contract P&L simulation."""
from dataclasses import replace
import json

from investment_analyst.services import feed
from investment_analyst.analysis import quant
from investment_analyst.data.tinvest import TInvestMarketDataAdapter, quotation


def underlying(symbol):
    return symbol[:-5] if symbol.upper().endswith("PERPA") else symbol


def research(symbol):
    warnings = []
    base = underlying(symbol)
    news, _ = feed.merge(base, [], warnings)
    if not news:
        warnings.append("Нет публикаций по базовому активу. Новостной аналитик пропустит запуск.")
    return dict(symbol=symbol, underlying=base, news=news, report=None, values={}, warnings=warnings)


class SelectionExpired(ValueError):
    pass


def selected_news(symbol, news_ids):
    symbol = underlying(symbol)
    if news_ids is None:
        return research(symbol)["news"]
    if not news_ids:
        return []
    ids = set(news_ids)
    articles = [n for n in feed.recent(symbol) if n["id"] in ids]
    if len(articles) != len(ids):
        raise SelectionExpired()
    return articles


def prepare(symbol, *, news_ids=None):
    provider = TInvestMarketDataAdapter()
    contract = provider.instrument(symbol)
    quote = provider.fetch(symbol)
    news = selected_news(symbol, news_ids)
    context = {
        "type": "SPBDMFUT", "ticker": contract["ticker"], "name": contract["name"],
        "underlying": contract.get("basicAsset") or underlying(symbol), "settlement_currency": contract.get("currency"),
        "price_step": quotation(contract.get("minPriceIncrement") or {}),
        "quote_time": quote.quote_time.isoformat(), "last_bar": quote.last_candle.isoformat(),
        "strategy_votes": quant.diagnostics(quote), "IMOEX_20_sessions": None,
    }
    description = (f'{contract["ticker"]} · {contract["name"]} · фьючерс СПБ Биржи. '
                   f'Котировка {quote.snapshot.price} п. на {quote.quote_time.isoformat()}. '
                   'Оценивается направление котировки. Финансирование, валютная переоценка '
                   'и результат позиции с плечом не рассчитываются.')
    return replace(quote.snapshot, financial_context=description,
                   market_context=json.dumps(context, ensure_ascii=False),
                   news_items=tuple(f'{n["date"]} · {n["source"]} · {n["title"]} · {n["url"]}' for n in news))

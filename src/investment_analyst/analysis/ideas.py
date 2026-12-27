"""Technical watchlist filter. Does not place orders or invoke LLMs."""


def classify(report):
    s = report.snapshot
    if s.price > s.sma50 > s.sma200 and s.change_1m_pct > 0 and s.rsi14 < 70:
        side = "LONG"
    elif s.price < s.sma50 < s.sma200 and s.change_1m_pct < 0 and s.rsi14 > 30:
        side = "SHORT"
    else:
        side = "WAIT"
    return dict(symbol=s.symbol, side=side, price=s.price, change=round(s.change_1m_pct, 2),
                rsi=round(s.rsi14, 1), sma50=round(s.sma50, 2), sma200=round(s.sma200, 2),
                quote_time=report.quote_time, last_candle=report.last_candle)


def liquid(provider, limit=20):
    import json
    import ssl
    from pathlib import Path
    from urllib.request import urlopen

    url = ("https://iss.moex.com/iss/engines/stock/markets/shares/boards/TQBR/securities.json"
           "?iss.meta=off&iss.only=marketdata&marketdata.columns=SECID,VALTODAY,SYSTIME")
    ctx = ssl.create_default_context()
    ctx.load_verify_locations(cafile=str(Path(__file__).resolve().parents[1] / "tinvest-root.pem"))
    with urlopen(url, context=ctx, timeout=15) as response:
        data = json.load(response)["marketdata"]
    if data["columns"] != ["SECID", "VALTODAY", "SYSTIME"]:
        raise ValueError("Unexpected MOEX columns")
    available = {s["ticker"] for s in provider.shares() if s["classCode"] == "TQBR"}
    ranked = sorted((r for r in data["data"] if r[0] in available and r[1] and r[1] > 0),
                    key=lambda r: -r[1])
    if not ranked:
        raise ValueError("Нет данных об обороте")
    return {symbol: {"turnover": volume, "asof": stamp} for symbol, volume, stamp in ranked[:limit]}


def evaluate(report, horizon, *, side=None, width=1.0):
    """Illustrative volatility bands, not a probability or price forecast."""
    from math import sqrt
    from statistics import fmean, stdev

    row = classify(report)
    if side is not None:
        row["side"] = side
    c = report.candles
    n = round(5*horizon/7)
    if len(c) < max(n, 20)+1:
        raise ValueError("Недостаточно свечей")
    price = report.snapshot.price
    returns = [b.close/a.close-1 for a,b in zip(c[-21:-1], c[-20:])]
    sigma = stdev(returns)
    move = price / c[-n-1].close - 1
    row.update(horizon=horizon, momentum=round(100*move, 2))
    if row["side"] == "WAIT":
        return row
    if not sigma or any(x.high is None or x.low is None or not 0 < x.low <= x.close <= x.high for x in c[-14:]):
        row["side"] = "WAIT"
        return row
    atr = fmean(max(b.high, a.close)-min(b.low, a.close) for a,b in zip(c[-15:-1], c[-14:]))
    scale = sigma*sqrt(n)
    direction = 1 if row["side"] == "LONG" else -1
    risk = width*max(1.2*atr/price, .75*scale)
    reward = width*1.5*scale
    if max(risk,reward) >= 1 or min(risk,reward) <= 0:
        row["side"] = "WAIT"
        return row
    ratio = reward/risk
    score = (direction*move/scale + ratio + min(report.snapshot.volume_ratio, 3)*.25)
    row.update(target=round(price*(1+direction*reward), 8), stop=round(price*(1-direction*risk), 8),
               reward_pct=round(100*reward,2), risk_pct=round(100*risk,2),
               ratio=round(ratio,2), score=round(score,3))
    return row

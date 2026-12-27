"""Directional diagnostics on completed bars. No execution or trade credentials."""
from dataclasses import replace
from datetime import timedelta
from statistics import fmean, pstdev
from math import log
from investment_analyst.analysis.ideas import classify
from investment_analyst.analysis.walkforward import index_trend


def ema(values, n):
    out=[values[0]]
    for value in values[1:]:
        out.append(out[-1]+2/(n+1)*(value-out[-1]))
    return out


def crossing(x,y):
    return "LONG" if x<=0<y else "SHORT" if x>=0>y else "WAIT"


def diagnostics(report):
    bars=report.candles
    prices=[c.close for c in bars]
    if len(prices)<201 or any(c.high is None or c.low is None for c in bars[-21:]):
        return {}
    macd=[a-b for a,b in zip(ema(prices,12),ema(prices,26))]
    diff=[a-b for a,b in zip(macd,ema(macd,9))]
    sma=[fmean(p[-50:])-fmean(p[-200:]) for p in (prices[:-1],prices)]
    def zscore(p):
        return (p[-1]-fmean(p[-20:]))/(pstdev(p[-20:]) or 1)
    prev,z=zscore(prices[:-1]),zscore(prices)
    lower=min(c.low for c in bars[-21:-1])
    upper=max(c.high for c in bars[-21:-1])
    atr=fmean(max(b.high,a.close)-min(b.low,a.close) for a,b in zip(bars[-15:-1],bars[-14:]))
    rsi=report.snapshot.rsi14
    return {"SMA 50/200":crossing(*sma),
            "Тренд":classify(replace(report,snapshot=replace(report.snapshot,price=prices[-1],change_1m_pct=100*(prices[-1]/prices[-22]-1))))["side"],
            "MACD":crossing(*diff[-2:]),
            "RSI": "LONG" if rsi<30 else "SHORT" if rsi>70 else "WAIT",
            "Bollinger":"LONG" if prev<=2<z else "SHORT" if prev>=-2>z else "WAIT",
            "Donchian + ATR":"LONG" if prices[-1]>upper+.1*atr else
                              "SHORT" if prices[-1]<lower-.1*atr else "WAIT"}


def index_context(end):
    try:
        trend=index_trend(end-timedelta(days=5),end)
        day=max(trend)
        return dict(day=day,direction=trend[day])
    except Exception:
        return None


def compare(reports):
    if len(reports)<2:
        return []
    rows=[]
    for a,b in zip(reports,reports[1:]):
        p={c.time.date():c.close for c in a.candles}
        q={c.time.date():c.close for c in b.candles}
        days=sorted(p.keys() & q.keys())[-60:]
        if len(days)<60:
            continue
        series=[log(p[d]/q[d]) for d in days]
        sd=pstdev(series)
        if sd:
            rows.append(dict(pair=a.snapshot.symbol+" / "+b.snapshot.symbol,
                             z=round((series[-1]-fmean(series))/sd,2),day=days[-1]))
    return rows

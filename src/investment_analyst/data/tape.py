"""Read-only market snapshots. No order placement or account access."""

import json
import ssl
from pathlib import Path
from urllib.request import urlopen
from datetime import datetime, timedelta, timezone
from statistics import fmean
from investment_analyst.services import feed
from investment_analyst.data.tinvest import quotation, neo


def metrics(book, trades, bars):
    buy = sum(int(r["quantity"]) for r in book.get("bids", []))
    sell = sum(int(r["quantity"]) for r in book.get("asks", []))
    sizes = sorted(int(t["quantity"]) for t in trades)
    threshold = sizes[int(0.95 * len(sizes))] if len(sizes) >= 20 else None
    large = [
        dict(time=t["time"], price=quotation(t["price"]), lots=int(t["quantity"]), side=t["direction"])
        for t in trades
        if threshold and int(t["quantity"]) >= threshold
    ]
    rows = []
    for i in range(20, len(bars)):
        b = bars[i]
        avg = fmean(x.volume for x in bars[i - 20 : i])
        if not avg:
            continue
        volume = b.volume / avg
        move = 100 * (b.close / b.open - 1)
        price = b.close - bars[i - 5].close
        values=[c.volume_delta for c in bars[i-4:i+1]]
        delta=sum(values) if None not in values else None
        flags = []
        if volume >= 2:
            flags.append("Объём ≥ 2×")
            if abs(move) <= 0.15:
                flags.append("Возможное поглощение")
        if delta is not None and price * delta < 0:
            flags.append("Расхождение цены и объёма")
        if flags:
            rows.append(dict(time=b.time, volume=volume, move=move,delta=delta, signal=" · ".join(flags)))
    return dict(
        depth=[dict(side=side,price=quotation(level["price"]),lots=int(level["quantity"]))
               for side in ("bids","asks") for level in book.get(side,[])],
        buy=buy,
        sell=sell,
        imbalance=100 * (buy - sell) / (buy + sell) if buy + sell else None,
        trades=len(trades),
        threshold=threshold,
        large=sorted(large, key=lambda r: -r["lots"])[:10],
        signals=rows[-10:][::-1],
        stamp=book.get("orderbookTs") or book.get("time"),
    )


def futures_interest(provider,symbol,day):
    def futures():
        return provider._post("InstrumentsService/Futures",{"instrumentStatus":"INSTRUMENT_STATUS_BASE"})["instruments"]
    contracts=sorted((r["expirationDate"],r["ticker"]) for r in provider._cached("futures.json",21600,futures)
                     if r.get("classCode")=="SPBFUT" and r.get("basicAsset")==symbol and r.get("expirationDate","")[:10]>day)
    if not contracts:return None
    def load():
        context=ssl.create_default_context()
        context.load_verify_locations(cafile=str(Path(__file__).resolve().parents[1] / "tinvest-root.pem"))
        url=("https://iss.moex.com/iss/engines/futures/markets/forts/securities.json"
             "?iss.meta=off&iss.only=marketdata&marketdata.columns=SECID,OPENPOSITION,SYSTIME")
        with urlopen(url,context=context,timeout=10) as response:
            return json.load(response)["marketdata"]
    data=provider._cached("forts-interest.json",60,load)
    if data["columns"]!=["SECID","OPENPOSITION","SYSTIME"]:raise ValueError()
    quotes={ticker:(value,stamp) for ticker,value,stamp in data["data"] if value is not None}
    return next(((ticker,*quotes[ticker]) for _,ticker in contracts if ticker in quotes),None)


def snapshot(provider, symbol):
    instrument = provider.instrument(symbol)
    if neo(symbol) and instrument.get("assetType") != "TYPE_SECURITY":
        raise ValueError()
    now = datetime.now(timezone.utc)
    warnings = []

    def request(method, **fields):
        try:
            return provider._post(
                "MarketDataService/" + method, dict(instrumentId=instrument["uid"], **fields)
            )
        except Exception:
            warnings.append(method + " недоступен")
            return {}

    book = request("GetOrderBook", depth=10)
    trades = request(
        "GetLastTrades", **{"from": (now - timedelta(minutes=30)).isoformat(), "to": now.isoformat()}
    )
    try:
        bars = provider.history(symbol, now.date() - timedelta(days=4), now.date(), "15_MIN")
    except Exception:
        bars = []
        warnings.append("Нет 15-минутных свечей")
    row = metrics(book, trades.get("trades", []), bars)
    oi = book.get("openInterest")
    if oi is None:
        oi=next((t["openInterest"] for t in sorted(trades.get("trades",[]),key=lambda t:t["time"],reverse=True)
                 if "openInterest" in t),None)
    contract=symbol
    stamp=now.astimezone(feed.MSK).isoformat()
    if not neo(symbol):
        oi=None
        try:
            quote=futures_interest(provider,symbol,stamp[:10])
            if quote:contract,oi,stamp=quote
        except Exception:warnings.append("Открытый интерес Мосбиржи недоступен")
    if oi is not None:
        key="interest-"+contract
        previous=feed.get(key)
        if previous and previous["time"]==stamp:
            previous=previous.get("prior")
        row.update(interest=int(oi),contract=contract,interestTime=stamp,
            delta=int(oi)-previous["value"] if previous else None,previous=previous and previous["time"])
        prior=dict(value=previous["value"],time=previous["time"]) if previous else None
        feed.put(key,dict(time=stamp,value=int(oi),prior=prior))
    return dict(row, warnings=warnings, asof=now.isoformat())

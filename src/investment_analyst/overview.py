"""Local analytics and explicitly requested provider checks."""
import json
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import httpx

from . import feed, paper
from .memory import today
from .tinvest import TInvestMarketDataAdapter


def ranking(memory):
    stats = {}
    for row in memory.db.execute(
        """SELECT price,final_price,report FROM forecasts
           WHERE symbol!='DEMO' AND final_price IS NOT NULL AND observed<=?""",
        (today().isoformat(),),
    ):
        report = json.loads(row["report"])
        models = {e["role"]: e.get("model") for e in report.get("execution", {}).get("events", [])
                  if e.get("state") == "done"}
        votes = {o["agent"]: o["signal"] for o in report.get("opinions", [])}
        votes["coordinator"] = report["signal"]
        for role, signal in votes.items():
            if signal not in ("BUY", "SELL"):
                continue
            model = models.get(role) or "Модель неизвестна"
            horizon = report.get("horizon", 30)
            item = stats.setdefault((role, model, horizon), dict(
                role=role, model=model, horizon=horizon, correct=0, total=0))
            item["total"] += 1
            delta = row["final_price"] - row["price"]
            item["correct"] += int(delta > 0 if signal == "BUY" else delta < 0)
    return list(stats.values())


def experiments():
    with paper.database() as db:
        rows = db.execute("""SELECT outcome FROM trials WHERE state='closed'
                            UNION ALL SELECT outcome FROM manual_items WHERE state='closed'""")
        returns = [json.loads(row["outcome"])["net"] for row in rows]
    return dict(count=len(returns), net=sum(returns)/len(returns) if returns else None,
                profit=round(sum(returns)*100, 2) if returns else None)


def chart(symbol):
    provider = TInvestMarketDataAdapter()
    end = today()
    bars = provider.history(symbol, end-timedelta(days=365), end)
    return dict(name=provider.instrument(symbol).get("name", symbol),
                bars=[dict(day=b.time.date(), open=b.open, high=b.high, low=b.low, close=b.close)
                      for b in bars if b.open and b.high and b.low])


def check(service):
    try:
        if service == "T-Invest":
            data = TInvestMarketDataAdapter()._post("MarketDataService/GetLastPrices",
                                                   {"figi": ["BBG004730N88"]})
            return bool(data.get("lastPrices"))
        if service == "Telegram":
            return bool(feed.telegram(feed.channels()[0]))
        if service == "Gemini":
            with feed.client() as client:
                r = client.get("https://generativelanguage.googleapis.com/v1beta/models",
                               headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"]})
                return bool(r.raise_for_status().json().get("models"))
        proxy = os.getenv("OPENROUTER_PROXY") or None
        if proxy and "://" not in proxy:
            proxy = "http://" + proxy
        with httpx.Client(proxy=proxy, timeout=12, trust_env=False) as client:
            r = client.get("https://openrouter.ai/api/v1/key", headers={
                "Authorization": "Bearer " + os.environ["OPENROUTER_API_KEY"]})
            return bool(r.raise_for_status().json().get("data"))
    except Exception:
        return False


def connections():
    names = ["T-Invest", "OpenRouter", "Telegram", "Gemini"]
    with ThreadPoolExecutor(max_workers=4) as pool:
        return dict(zip(names, pool.map(check, names)))

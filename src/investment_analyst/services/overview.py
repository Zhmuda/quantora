"""Local analytics and explicitly requested provider checks."""
import json
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import httpx

from investment_analyst.services import feed
from investment_analyst.services import paper
from investment_analyst.persistence.memory import today
from investment_analyst.data.tinvest import TInvestMarketDataAdapter


def ranking(memory):
    stats = {}
    for row in memory.db.execute(
        """SELECT price,final_price,report FROM forecasts
           WHERE owner=? AND symbol!='DEMO' AND final_price IS NOT NULL AND observed<=?""",
        (memory.owner, today().isoformat()),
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


def experiments(include_manual=True):
    with paper.database() as db:
        query = "SELECT outcome FROM trials WHERE state='closed'"
        if include_manual:
            query += " UNION ALL SELECT outcome FROM manual_items WHERE state='closed'"
        rows = db.execute(query)
        returns = [json.loads(row["outcome"])["net"] for row in rows]
    return dict(count=len(returns), net=sum(returns)/len(returns) if returns else None,
                profit=round(sum(returns)*100, 2) if returns else None)


def chart(symbol, interval="DAY", include_manual=True):
    provider = TInvestMarketDataAdapter()
    end = today()
    span={"1_MIN":4,"5_MIN":8,"15_MIN":15,"HOUR":45,"4_HOUR":90,"DAY":365,"WEEK":730}[interval]
    bars=provider.history(symbol,end-timedelta(days=span),end,interval)
    intraday=interval not in ("DAY","WEEK")
    with feed.database() as db:
        news=[dict(day=r["published"],title=r["title"]) for r in db.execute(
            "SELECT published,title FROM articles WHERE symbol=? AND published>=? ORDER BY published DESC LIMIT 250",
            (symbol,(end-timedelta(days=span)).isoformat()))]
    trades=[]
    if paper.storage.POSTGRES or paper.PATH.exists():
        field = "candidate::json ->> 'symbol'" if paper.storage.POSTGRES else "json_extract(candidate,'$.symbol')"
        with paper.database() as db:
            sql=f"SELECT outcome FROM trials WHERE {field}=? AND outcome IS NOT NULL"
            rows=list(db.execute(sql,(symbol,)))
            if include_manual:
                rows.extend(db.execute("SELECT outcome FROM manual_items WHERE symbol=? AND outcome IS NOT NULL",(symbol,)))
            for row in rows:
                trade=json.loads(row[0])
                for key,field,label in [("opened","entry","Вход"),("closed","exit","Выход")]:
                    if trade.get(key) and trade.get(field):
                        trades.append(dict(day=trade[key],title=label+" · "+str(round(trade[field],5))))
    return dict(name=provider.instrument(symbol).get("name", symbol),news=news,trades=trades,interval=interval,
                bars=[dict(day=b.time.astimezone(feed.MSK).isoformat()[:16] if intraday else b.time.date(),
                           open=b.open, high=b.high, low=b.low, close=b.close, volume=b.volume)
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

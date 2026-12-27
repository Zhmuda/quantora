from pathlib import Path
"""Opt-in watchlist. Read-only collection is independent of the paper scheduler."""
import asyncio
import os
from datetime import datetime, timedelta
from threading import Lock

from investment_analyst.services import feed
from investment_analyst.data import research
from investment_analyst.data.tinvest import neo

sync_lock=Lock()
DEFAULT = dict(symbols=["SBER","GAZP"], enabled=False, debates=False, notify=False, interval=120)


def settings():
    return feed.get("watch",DEFAULT)


def send_digest(rows):
    token=os.environ["CONTOUR_NOTIFY_TOKEN"]
    lines=[f'{a["symbol"]} · {a["category"]} · {a["title"][:160]}' for a in rows[:8]]
    with feed.client() as http:
        reply=http.post("https://api.telegram.org/bot"+token+"/sendMessage",
                        json={"chat_id":os.environ["CONTOUR_NOTIFY_CHAT"],
                              "text":"Quantora · Новые события\n"+"\n".join(lines)})
        if not reply.raise_for_status().json().get("ok"):
            raise ValueError()


def sync(web, symbols, automatic=False, *, research_only=False):
    if not sync_lock.acquire(False):
        raise ValueError("Идёт сбор новостей")
    try:
        warnings=[]
        fresh=[]
        stamp=feed.now()
        posts=feed.posts(warnings)
        for symbol in symbols:
            smart = []
            if not neo(symbol):
                try:
                    smart=feed.fetch_source("SMART-LAB", lambda: research.headlines(research.fetch("/forum/news/"+symbol+"/"),stamp))
                except Exception:
                    warnings.append(symbol+" · нет доступа к SMART-LAB")
            rows,ids=feed.merge(symbol,smart,warnings,posts)
            fresh.extend(r for r in rows if r["id"] in ids and r["category"] not in ("Макро","Прочее")
                         and feed.matches(r["title"],symbol) and
                         datetime.fromisoformat(r["date"])>=stamp-timedelta(hours=2))
        result=dict(time=stamp.isoformat(),warnings=list(dict.fromkeys(warnings)),
                    events=len(fresh),action="")
        cfg=settings()
        if automatic and fresh and cfg["enabled"] and cfg["symbols"]==symbols:
            if cfg["notify"]:
                try:
                    send_digest(fresh)
                except Exception:
                    result["warnings"].append("Ошибка доставки Telegram")
            key="trigger-"+stamp.date().isoformat()
            if cfg["debates"] and not feed.get(key):
                for row in sorted(fresh,key=lambda r:r["date"],reverse=True):
                    if neo(row["symbol"]):
                        continue
                    try:
                        quote=web.TInvestMarketDataAdapter().fetch(row["symbol"])
                        signal=web.evaluate(quote,7)
                        if "score" not in signal or not web.paper.fresh(quote.quote_time,feed.now()):
                            continue
                        body=web.ManualRun(name="Событие №"+str(row["id"])+" · "+row["category"],
                                           picks=[dict(symbol=row["symbol"])])
                        run=web.launch_experiment(body)
                        feed.put(key,run)
                        result["action"]="Запуск №"+str(run["id"])
                        break
                    except Exception:
                        result["warnings"].append("Не удалось запустить анализ "+row["symbol"])
        if not research_only:
            feed.put("latest",result)
        feed.log("job","Сбор исследований" if research_only else "Мониторинг" if automatic else "Сбор вручную",
                 not warnings,len(fresh),"; ".join(result["warnings"])[:300])
        return result
    except Exception as exc:
        feed.log("job","Сбор новостей",False,detail=type(exc).__name__)
        raise
    finally:
        sync_lock.release()


def tick(web):
    if Path(".local/deploying").exists():
        return
    cfg=settings()
    if not cfg["enabled"]:
        return
    last=feed.get("last_auto")
    if last and feed.now()-datetime.fromisoformat(last)<timedelta(minutes=cfg["interval"]):
        return
    feed.put("last_auto",feed.now().isoformat())
    sync(web,cfg["symbols"],True)


def refresh_issuer(due):
    if Path(".local/deploying").exists():
        return
    cfg = settings()
    symbols = [s for s in cfg["symbols"] if not neo(s)] if cfg["enabled"] else []
    for removed in due.keys() - set(symbols):
        del due[removed]
    now = feed.now()
    for symbol in symbols:
        if symbol in due and due[symbol] > now:
            continue
        due[symbol] = now + timedelta(hours=1)
        try:
            result = research.report(symbol)
            due[symbol] = datetime.fromisoformat(result["report"]["checked"]) + timedelta(hours=6)
        except research.ERRORS as exc:
            feed.log("job", "МСФО " + symbol, False, detail=type(exc).__name__)
        break


async def monitor(web):
    due = {}
    while True:
        try:
            await asyncio.to_thread(tick,web)
            await asyncio.to_thread(research_tick,web)
            from investment_analyst.analysis import discovery
            await asyncio.to_thread(discovery.tick,web)
            await asyncio.to_thread(refresh_issuer, due)
        except Exception:
            web.paper.logger.warning("Не удалось обновить архив")
        await asyncio.sleep(60)


def research_tick(web):
    if Path(".local/deploying").exists():
        return
    from investment_analyst.analysis import anomalies

    cfg = feed.get("collector", {})
    if not cfg.get("enabled"):
        return
    now = feed.now()
    last = feed.get("research_last")
    if last and now - datetime.fromisoformat(last["time"]) < timedelta(minutes=cfg["interval"]):
        return
    state = dict(time=now.isoformat(), warnings=[], added=0)
    symbols = settings()["symbols"]
    try:
        result = sync(web, symbols, research_only=True)
        state["warnings"].extend(result["warnings"])
    except Exception:
        state["warnings"].append("Сбор пропущен")
        feed.put("research_last", state)
        return
    key = "research_calls_" + now.date().isoformat()
    used = feed.get(key, 0)
    if used < cfg["limit"]:
        feed.put(key, used + 1)
        try:
            state["added"] = anomalies.score(symbols)
        except Exception:
            state["warnings"].append("Ошибка оценки Gemini")
    try:
        anomalies.scan(web.TInvestMarketDataAdapter(), symbols, feed.sources().get("crypto", []))
    except Exception:
        state["warnings"].append("Не удалось сохранить снимок")
    feed.put("research_last", state)

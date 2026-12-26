"""Opt-in watchlist. Read-only collection is independent of the paper scheduler."""
import asyncio
import os
from datetime import datetime, timedelta
from threading import Lock

from . import feed, research
from .tinvest import neo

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


def sync(web, symbols, automatic=False):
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
                    page=research.fetch("/forum/news/"+symbol+"/")
                    smart=research.headlines(page,stamp)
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
        feed.put("latest",result)
        return result
    finally:
        sync_lock.release()


def tick(web):
    cfg=settings()
    if not cfg["enabled"]:
        return
    last=feed.get("last_auto")
    if last and feed.now()-datetime.fromisoformat(last)<timedelta(minutes=cfg["interval"]):
        return
    feed.put("last_auto",feed.now().isoformat())
    sync(web,cfg["symbols"],True)


async def monitor(web):
    while True:
        try:
            await asyncio.to_thread(tick,web)
        except Exception:
            web.paper.logger.warning("Не удалось обновить архив")
        await asyncio.sleep(60)

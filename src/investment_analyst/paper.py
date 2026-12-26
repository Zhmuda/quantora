"""Prospective paired experiment. Only public data and read-only market methods."""
import asyncio
import calendar
import json
import logging
import sqlite3
from contextlib import contextmanager, closing
from dataclasses import asdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from statistics import fmean

from .backtest import simulate
from .market import Candle
from .openrouter import OpenRouterClient, OpenRouterModels
from .tinvest import TInvestMarketDataAdapter

PATH = Path(".local/paper.sqlite3")
MSK = timezone(timedelta(hours=3))
COSTS = dict(fee=.05, slippage=.05, borrow=20)
logger = logging.getLogger(__name__)


def now():
    return datetime.now(MSK)


def six_months(start):
    year, month = divmod(start.month-1+6, 12)
    year += start.year
    return date(year,month+1,min(start.day,calendar.monthrange(year,month+1)[1]))


@contextmanager
def database():
    PATH.parent.mkdir(exist_ok=True, parents=True)
    with closing(sqlite3.connect(PATH,timeout=10)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute("""CREATE TABLE IF NOT EXISTS plan(
            id INTEGER PRIMARY KEY, start TEXT, until TEXT, enabled INTEGER, checked TEXT, warning TEXT)""")
        db.execute("""CREATE TABLE IF NOT EXISTS trials(
            day TEXT PRIMARY KEY, state TEXT, message TEXT, updated TEXT,
            candidate TEXT, snapshot TEXT, report TEXT, decided TEXT, outcome TEXT)""")
        yield db


def configure(enabled):
    day = now().date()
    with database() as db:
        if enabled:
            db.execute("INSERT OR IGNORE INTO plan VALUES(1,?,?,1,NULL,'')",
                       (day.isoformat(),six_months(day).isoformat()))
        db.execute("UPDATE plan SET enabled=? WHERE id=1",(int(enabled),))


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, default=str)


def update(day, state, message="", **values):
    fields = dict(state=state, message=message, updated=now().isoformat(), **values)
    with database() as db:
        db.execute("UPDATE trials SET "+",".join(k+"=?" for k in fields)+" WHERE day=?",
                   (*fields.values(), day))


def reserve(stamp):
    day = stamp.date().isoformat()
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        plan = db.execute("SELECT * FROM plan").fetchone()
        if not plan or not plan["enabled"] or not plan["start"] <= day < plan["until"]:
            return False
        if not 14 <= stamp.hour < 19:
            return False
        return bool(db.execute("""INSERT OR IGNORE INTO trials(day,state,updated,message)
                    VALUES(?, 'scan', ?, '')""",(day,stamp.isoformat())).rowcount)


def enabled():
    with database() as db:
        return bool(db.execute("SELECT 1 FROM plan WHERE enabled=1").fetchone())


def fresh(quote, stamp):
    if isinstance(quote,str):
        quote = datetime.fromisoformat(quote)
    return quote.astimezone(MSK).date()==stamp.date() and timedelta(0) <= stamp-quote < timedelta(minutes=30)


def decide(day, web):
    rows = web.ideas(web.Watchlist(automatic=True,horizon=7))
    picks = [r for r in rows if "score" in r and fresh(r["quote_time"],now())
             and r.get("asof","")[:10]==day]
    if not picks:
        if not any(r.get("quote_time") and fresh(r["quote_time"],now()) for r in rows):
            update(day,"unavailable","Нет свежих торговых данных")
        else:
            update(day,"empty","Нет подходящих сигналов")
        return
    for row in picks[:3]:
        if not enabled():
            update(day,"paused","Остановлено до дебатов")
            return
        update(day,"scan","Сбор данных "+row["symbol"])
        try:
            snapshot, idea = web.prepare(web.Candidate(symbol=row["symbol"],side=row["side"]),7)
        except Exception:
            continue
        if fresh(idea["quote_time"],now()) and now().date().isoformat()==day:
            break
    else:
        update(day,"empty","У лидеров нет полного снимка или изменилось направление")
        return
    if not enabled():
        update(day,"paused","Пауза")
        return
    update(day,"debate","Начало дебатов",candidate=encode(idea),snapshot=encode(asdict(snapshot)))
    client = OpenRouterClient(models=OpenRouterModels.balanced())
    job = dict(events=[],state="running")
    def notify(role, attempt, state):
        update(day,"debate",f"{role} · попытка {attempt} · {state}")
    web.execute(job,client,snapshot,web.Run(horizon=7,rounds=2),idea,notify=notify)
    stamp = now()
    if job["state"] != "done":
        update(day,"error",job["message"])
    elif stamp.date().isoformat()!=day:
        update(day,"error","Решение не получено в день сигнала")
    else:
        update(day,"pending",job["message"],decided=stamp.isoformat(),report=encode(job["report"]))


def outcome(idea, decided, bars):
    # Never use any candle from the decision date for entry or exit.
    day = datetime.fromisoformat(decided).astimezone(MSK).date()
    future = [b for b in bars if b.time.date()>day]
    if not future:
        return None
    anchor = Candle(datetime.combine(day,datetime.min.time(),MSK),idea["price"],0)
    trade = simulate(idea,[anchor,*future],0,**COSTS)
    if trade is None:
        return dict(state="gap",opened=future[0].time.date().isoformat())
    if trade["reason"]=="end":
        return dict(state="open",opened=trade["opened"],entry=trade["entry"])
    return dict(state="closed",**trade)


def reconcile(stamp):
    with database() as db:
        pending = db.execute("SELECT * FROM trials WHERE state IN ('pending','open') AND day<?",
                             (stamp.date().isoformat(),)).fetchall()
    if not pending:
        return
    provider = TInvestMarketDataAdapter()
    for row in pending:
        try:
            idea = json.loads(row["candidate"])
            bars = provider.history(idea["symbol"], date.fromisoformat(row["day"])+timedelta(days=1),
                                    stamp.date()-timedelta(days=1))
            result = outcome(idea,row["decided"],bars)
            if result:
                update(row["day"],result["state"],outcome=encode(result))
        except Exception:
            logger.warning("Недоступны свечи для опыта %s",row["day"])
            update(row["day"],row["state"],"Не удалось загрузить свечи. Проверим позже.")


def summary():
    with database() as db:
        plan = db.execute("SELECT * FROM plan").fetchone()
        rows = db.execute("SELECT * FROM trials ORDER BY day DESC").fetchall()
    items, raw, filtered = [], [], []
    for row in rows:
        item = dict(row)
        item.pop("snapshot")
        for key in ("outcome","candidate","report"):
            item[key] = json.loads(item[key]) if item[key] else None
        report = item.pop("report")
        if report:
            item["signal"] = report["signal"]
            item["confirmed"] = report["signal"] == ("BUY" if item["candidate"]["side"]=="LONG" else "SELL")
            if item["state"]=="closed":
                raw.append(item["outcome"]["net"])
                filtered.append(raw[-1] if item["confirmed"] else 0)
        items.append(item)
    return dict(plan=dict(plan) if plan else None, today=now().date(), items=items, costs=COSTS,
                pairs=len(raw), accepted=sum(i.get("confirmed",False) for i in items),
                baseline=fmean(raw) if raw else None, agents=fmean(filtered) if raw else None)


def detail(day):
    with database() as db:
        row = db.execute("SELECT * FROM trials WHERE day=?",(day,)).fetchone()
    if row:
        return {k:json.loads(v) if v and k in ("snapshot","candidate","report","outcome") else v
                for k,v in dict(row).items()}


def tick(web):
    if not enabled():
        return
    stamp = now()
    day = stamp.date().isoformat()
    with database() as db:
        plan = db.execute("SELECT * FROM plan").fetchone()
        db.execute("UPDATE plan SET checked=?,warning='' WHERE id=1",(stamp.isoformat(),))
        # Single-worker server. An interrupted decision never becomes a past trade.
        db.execute("""UPDATE trials SET state='error',message='Запуск прерван до записи решения'
                      WHERE state IN ('scan','debate') AND updated<?""",
                   ((stamp-timedelta(hours=2)).isoformat(),))
    if not plan["checked"] or plan["checked"][:13]!=stamp.isoformat()[:13]:
        reconcile(stamp)
    with web.lock:
        if web.paper_running or any(j["state"]=="running" for j in web.jobs.values()) or not reserve(stamp):
            return
        web.paper_running = True
    try:
        decide(day, web)
    except Exception:
        update(day,"error","Сбой сбора данных или вызова моделей")
    finally:
        with web.lock:
            web.paper_running = False


async def monitor(web):
    from . import manual
    checked = None
    while True:
        hour = now().isoformat()[:13]
        if checked != hour:
            try:
                await asyncio.to_thread(manual.reconcile, now())
                checked = hour
            except Exception:
                logger.warning("Не удалось проверить ручные эксперименты")
        try:
            await asyncio.to_thread(tick,web)
        except Exception:
            logger.warning("Не удалось выполнить проверку бумажного эксперимента")
        await asyncio.sleep(60)

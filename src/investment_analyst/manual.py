"""Independent one-shot paper runs, stored separately from scheduled trials."""
import json
from dataclasses import asdict
from datetime import datetime, timedelta

from . import paper
from .tinvest import TInvestMarketDataAdapter


def setup():
    with paper.database() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS manual_runs (
            id INTEGER PRIMARY KEY, name TEXT, created TEXT, horizon INTEGER, rounds INTEGER)""")
        db.execute("""CREATE TABLE IF NOT EXISTS manual_items (
            id INTEGER PRIMARY KEY, run_id INTEGER, symbol TEXT, requested TEXT,
            state TEXT, message TEXT, updated TEXT, candidate TEXT, snapshot TEXT,
            report TEXT, decided TEXT, outcome TEXT, UNIQUE(run_id, symbol))""")


def interrupted():
    with paper.database() as db:
        db.execute("""UPDATE manual_items SET state='error', message='Остановлено при перезапуске сервера'
                      WHERE state IN ('queued','scan','debate')""")


def create(body):
    stamp = paper.now().isoformat()
    with paper.database() as db:
        key = db.execute("INSERT INTO manual_runs(name,created,horizon,rounds) VALUES(?,?,?,?)",
                         (body.name, stamp, body.horizon, body.rounds)).lastrowid
        db.executemany("""INSERT INTO manual_items(run_id,symbol,requested,state,message,updated)
                          VALUES(?,?,?,'queued','',?)""",
                       [(key, pick.symbol, pick.side, stamp) for pick in body.picks])
        ids = db.execute("SELECT id FROM manual_items WHERE run_id=? ORDER BY id",(key,)).fetchall()
    return key, [row["id"] for row in ids]


def update(key, state, message="", **extra):
    values = dict(state=state,message=message,updated=paper.now().isoformat(),**extra)
    with paper.database() as db:
        db.execute("UPDATE manual_items SET "+",".join(k+"=?" for k in values)+" WHERE id=?",
                   (*values.values(),key))


def run_item(web, key, pick, run, client):
    update(key, "scan", "Загрузка котировки, новостей и МСФО")
    snapshot, idea = web.prepare(pick,run.horizon,manual_run=True)
    if "score" not in idea:
        update(key, "empty", "Нет сигнала или недостаточно данных для расчёта уровней")
        return
    update(key,"debate","Начало анализа",candidate=paper.encode(idea),
           snapshot=paper.encode(asdict(snapshot)))
    job = dict(events=[],state="running")

    def notify(role, attempt, state):
        update(key,"debate",f"{role} · попытка {attempt} · {state}")

    web.execute(job,client,snapshot,run,idea,notify=notify)
    if job["state"]!="done":
        update(key,"error",job["message"])
        return
    update(key,"pending",job["message"],decided=paper.now().isoformat(),
           report=paper.encode(job["report"]))


def worker(web, ids, picks, run, client):
    try:
        for key, pick in zip(ids,picks):
            try:
                run_item(web,key,pick,run,client)
            except Exception as exc:
                reason = ("Нет новостей или МСФО" if str(exc)=="Нет новостей или МСФО"
                          else "Проверьте тикер TQBR и доступность котировок и отчётности")
                update(key,"error",reason)
    finally:
        with web.lock:
            web.paper_running = False


def runs():
    with paper.database() as db:
        records = db.execute("SELECT * FROM manual_runs ORDER BY id DESC").fetchall()
        items = db.execute("""SELECT id,run_id,symbol,requested,state,message,updated,candidate,
                              decided,outcome,json_extract(report,'$.signal') AS signal
                              FROM manual_items ORDER BY id""").fetchall()
    results = {row["id"]:dict(row,items=[]) for row in records}
    for row in items:
        item = dict(row)
        for field in ("candidate","outcome"):
            if item[field]:
                item[field] = json.loads(item[field])
        if item["signal"]:
            item["confirmed"] = item["signal"] == ("BUY" if item["candidate"]["side"]=="LONG" else "SELL")
        results[item["run_id"]]["items"].append(item)
    return list(results.values())


def report(key):
    with paper.database() as db:
        row = db.execute("SELECT report FROM manual_items WHERE id=?", (key,)).fetchone()
    return json.loads(row["report"]) if row and row["report"] else None


def reconcile(stamp):
    with paper.database() as db:
        rows = db.execute("""SELECT id,candidate,decided FROM manual_items
            WHERE state IN ('pending','open') AND decided<?""",(stamp.date().isoformat(),)).fetchall()
    if not rows:
        return
    provider = TInvestMarketDataAdapter()
    for row in rows:
        try:
            idea = json.loads(row["candidate"])
            day = datetime.fromisoformat(row["decided"]).date()
            bars = provider.history(idea["symbol"],day+timedelta(days=1),stamp.date()-timedelta(days=1))
            result = paper.outcome(idea,row["decided"],bars)
            if result:
                update(row["id"],result["state"],outcome=paper.encode(result))
        except Exception:
            paper.logger.warning("Не удалось проверить ручной эксперимент %s", row["id"])

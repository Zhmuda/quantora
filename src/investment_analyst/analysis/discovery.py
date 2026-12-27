"""Prospective research. Never writes a trade or triggers a debate."""

import json
from datetime import date, timedelta
from math import comb
from threading import Lock
from investment_analyst.analysis import laboratory
from investment_analyst.services import feed
from investment_analyst.persistence.memory import today

lock = Lock()


def candidates(rule):
    return [
        rule.model_copy(update=dict(side=side, volume=volume, news=z > 0, z=z))
        for side in ("LONG", "SHORT")
        for volume in (1, 1.5, 2)
        for z in (0, 2)
    ]


def evaluate(provider, rules, universe):
    days = sorted(universe)
    cuts = [0, len(days) // 2, len(days) * 2 // 3, len(days) * 5 // 6, len(days)]
    rows = []
    for rule in rules:
        rows.append(
            dict(side=rule.side, z=rule.z, volume=rule.volume, folds=[], rule=rule.model_dump(mode="json"))
        )
    for j, (a, b) in enumerate(zip(cuts, cuts[1:])):
        sample = {d: universe[d] for d in days[a:b]}
        cache = {}
        end = days[b] - timedelta(days=1) if b < len(days) else today() - timedelta(days=1)
        for row, rule in zip(rows, rules):
            trades = laboratory.compare(provider, rule, sample=sample, cache=cache, until=end)["trades"]
            row["folds"].append(sum(t["net"] for t in trades) / len(trades) if trades else None)
            if j == 3:
                n = len(trades)
                wins = sum(t["net"] > 0 for t in trades)
                p = sum(comb(n, k) for k in range(wins, n + 1)) / 2**n
                row.update(n=n, adjusted=min(1, p * len(rules)))
    for row in rows:
        fit, first, second, test = row.pop("folds")
        row.update(fit=fit, first=first, second=second, test=test)
        row["status"] = (
            "Недостаточно сделок"
            if None in (fit, first, second, test) or row["n"] < 10
            else "Наблюдение"
            if min(fit, first, second, test) > 0 and row["adjusted"] < 0.05
            else "Отклонено"
        )
    return rows


def run(provider, rule):
    if not lock.acquire(False):
        raise ValueError("Уже выполняется проверка")
    try:
        sample = laboratory.observations(rule.start)
        if len(sample) < 24:
            raise ValueError(f"Нужно 24 даты со снимками акций. Сейчас {len(sample)}.")
        rows = evaluate(provider, candidates(rule), sample)
        stamp = feed.now().isoformat()
        with feed.database() as db:
            db.execute(
                "INSERT INTO studies(created,payload) VALUES(?,?)",
                (stamp, json.dumps(dict(days=len(sample), rows=rows))),
            )
        feed.log("job", "Лаборатория", True, len(rows), "Проверено правил")
        return dict(created=stamp, days=len(sample), rows=rows)
    finally:
        lock.release()


def forward(provider, Rule):
    with feed.database() as db:
        history = db.execute("SELECT * FROM studies ORDER BY id DESC").fetchall()
    cache = {}
    for item in history:
        start = date.fromisoformat(item["created"][:10]) + timedelta(days=1)
        if start >= today():
            continue
        payload = json.loads(item["payload"])
        accepted = [r for r in payload["rows"] if r["status"] == "Наблюдение"]
        if not accepted:
            continue
        sample = laboratory.observations(start)
        for row in accepted:
            rule = Rule(**row["rule"]).model_copy(update={"start": start})
            report = laboratory.compare(provider, rule, sample=sample, cache=cache.setdefault(start, {}))
            row["forward"] = report["results"][0]["net"]
            row["checked"] = report["results"][0]["n"]
        with feed.database() as db:
            db.execute("UPDATE studies SET payload=? WHERE id=?", (json.dumps(payload), item["id"]))


def archive():
    with feed.database() as db:
        return [
            dict(id=r["id"], created=r["created"], **json.loads(r["payload"]))
            for r in db.execute("SELECT * FROM studies ORDER BY id DESC LIMIT 30")
        ]


def tick(web):
    cfg = feed.get("autolab", {})
    if not cfg.get("enabled"):
        return
    now = feed.now()
    if now.hour < 21 or feed.get("autolab_day") == now.date().isoformat():
        return
    feed.put("autolab_day", now.date().isoformat())
    try:
        provider = web.TInvestMarketDataAdapter()
        forward(provider, web.Rule)
        run(provider, web.Rule(**cfg["rule"]))
    except Exception as exc:
        feed.log(
            "job",
            "Лаборатория",
            False,
            detail=str(exc)[:100] if type(exc) is ValueError else type(exc).__name__,
        )

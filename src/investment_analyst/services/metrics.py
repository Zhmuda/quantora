"""Daily aggregates. Anonymous visits have no identifier."""
import logging
import os
import time
from datetime import date, timedelta
from statistics import median

from . import accounts, diagnostics


def record(event, login="", channel="", *, elapsed=0, usd=0, missing=0):
    if channel not in ("telegram", "search", "social", "other"):
        channel = ""
    day = accounts.quota_day()
    try:
        with accounts.database() as db:
            db.execute("""INSERT INTO product_activity(day,login,event,channel,first_at,hits,seconds,usd,missing)
                VALUES(?,?,?,?,?,1,?,?,?) ON CONFLICT(day,login,event,channel) DO UPDATE SET
                hits=product_activity.hits+1, seconds=product_activity.seconds+excluded.seconds,
                usd=product_activity.usd+excluded.usd, missing=product_activity.missing+excluded.missing""",
                (day.isoformat(), login, event, channel, int(time.time()), elapsed, usd, missing))
            if event == "register":
                db.execute("DELETE FROM product_activity WHERE day<?", ((day-timedelta(days=60)).isoformat(),))
    except Exception:
        logging.exception("Could not record product metric")


def summary():
    today = accounts.quota_day()
    since = today - timedelta(days=29)
    with accounts.database() as db:
        rows = db.execute("SELECT * FROM product_activity WHERE day>=? ORDER BY day,first_at, CASE WHEN event='register' THEN 0 ELSE 1 END",
                          ((today-timedelta(days=60)).isoformat(),)).fetchall()
    channels, cohorts, registered, opened = {}, {}, {}, set()
    started, ready, active = set(), set(), set()
    delays = []
    counts = {}
    duration = cost = missing = waiting = 0
    for row in rows:
        day, user, event = date.fromisoformat(row["day"]), row["login"], row["event"]
        if event == "register":
            registered[user] = row
            cohorts.setdefault(row["day"], dict(size=0, d1=0, d7=0, d30=0))["size"] += 1
        if user and event in ("visit", "open", "start", "register"):
            active.add((day, user))
        if day < since:
            continue
        counts[event] = counts.get(event, 0) + row["hits"]
        if day == today:
            cost += row["usd"]
            missing += row["missing"]
        if event == "wait":
            waiting += row["seconds"]
        else:
            duration += row["seconds"]
        reg = registered.get(user)
        if event == "demo" or (reg and reg["day"] >= since.isoformat()):
            source = row["channel"] if event == "demo" else reg["channel"]
            group = channels.setdefault(source or "direct", dict(demo=0, register=0, start=0, done=0, open=0))
            if event in ("demo", "register"):
                group[event] += row["hits"]
            for step, seen in (("start", started), ("done", ready), ("open", opened)):
                if event == step and user not in seen:
                    group[step] += 1
                    seen.add(user)
                    if step == "open":
                        delays.append(max(0, row["first_at"] - reg["first_at"]))
    for user, reg in registered.items():
        day = date.fromisoformat(reg["day"])
        for n in (1, 7, 30):
            target = day + timedelta(days=n)
            if target >= today:
                cohorts[reg["day"]]["d"+str(n)] = None
            elif (target, user) in active:
                cohorts[reg["day"]]["d"+str(n)] += 1
    finished = counts.get("done", 0) + counts.get("error", 0)
    daily = sum(r["hits"] for r in rows if r["day"] == today.isoformat() and r["event"] == "done")
    disk = diagnostics.disk_usage()
    try:
        budget = float(os.getenv("QUANTORA_DAILY_ALERT_USD", "0"))
    except ValueError:
        budget = 0
    return dict(channels=channels, cohorts=cohorts, counts=counts,
                active=len({u for d,u in active if d == today}),
                first=median(delays) if delays else None, duration=duration/finished if finished else None,
                wait=waiting/counts["wait"] if counts.get("wait") else None,
                cost=cost, missing=missing, unit=cost/daily if daily and not missing else None,
                budget=budget if 0 < budget < float("inf") else None, budget_alert=0 < budget <= cost, disk_alert=disk.free < disk.total * .15)

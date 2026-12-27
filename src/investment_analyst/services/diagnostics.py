"""Local operational metrics. Store counts and error classes, never credentials or prompts."""

import os
import shutil
import time
from datetime import timedelta
from pathlib import Path

from investment_analyst.services import events
from investment_analyst.services import feed
from investment_analyst.data import research
from investment_analyst.data import sources


def providers():
    config = feed.sources()
    return ["SMART-LAB", "NewsAPI", *("@" + c for c in config["channels"]), *config["rss"]]


def probe(name):
    symbol = events.settings()["symbols"][0]

    def load():
        if name == "SMART-LAB":
            return research.headlines(research.fetch("/forum/news/" + symbol + "/"), feed.now())
        if name == "NewsAPI":
            return feed.newsapi(symbol)
        if name.startswith("@"):
            return feed.telegram(name[1:])
        return sources.read(name)

    return len(feed.fetch_source(name, load))


def disk_usage():
    return shutil.disk_usage(".local" if Path(".local").is_dir() else ".")


def maintain():
    today = feed.now().date().toordinal()
    history = feed.get("disk_history", [])
    if history and history[-1][0] == today:
        return
    cutoff = time.time() - 86400
    for tmp in Path(".cache/tinvest").glob("*/quantora-*.tmp"):
        if tmp.is_file() and tmp.stat().st_mtime < cutoff:
            tmp.unlink(missing_ok=True)
    recent = [row for row in history if today - 30 <= row[0] < today]
    feed.put("disk_history", recent + [[today, disk_usage().free]])


def resources():
    disk = disk_usage()
    history = feed.get("disk_history", [])
    days = None
    if history:
        elapsed = history[-1][0] - history[0][0]
        loss = history[0][1] - history[-1][1]
        if elapsed >= 7 and loss > 0:
            days = disk.free * elapsed // loss
    memory = {}
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            key, _, value = line.partition(":")
            if key in ("MemTotal", "MemAvailable"):
                memory[key] = int(value.split()[0]) * 1024
    except OSError:
        pass
    return dict(total=disk.total, free=disk.free, days=days,
                ram=memory.get("MemTotal"), available=memory.get("MemAvailable"))


def summary():
    now = feed.now()
    day = (now - timedelta(days=1)).isoformat()
    with feed.database() as db:
        logs = [
            dict(r)
            for r in db.execute("SELECT * FROM activity WHERE kind!='model' ORDER BY id DESC LIMIT 60")
        ]
        models = [
            dict(r)
            for r in db.execute(
                """SELECT name,count(*) calls,sum(1-ok) errors,max(stamp) last
           FROM activity WHERE kind='model' AND stamp>=? GROUP BY name ORDER BY calls DESC""",
                (day,),
            )
        ]
        rows = []
        for name in providers():
            last = db.execute(
                "SELECT * FROM activity WHERE kind='source' AND name=? ORDER BY id DESC LIMIT 1", (name,)
            ).fetchone()
            last_ok = db.execute(
                "SELECT max(stamp) FROM activity WHERE kind='source' AND name=? AND ok=1", (name,)
            ).fetchone()[0]
            counts = db.execute(
                """SELECT sum(CASE WHEN stamp>=? THEN amount ELSE 0 END) AS hour,
                sum(CASE WHEN stamp>=? THEN amount ELSE 0 END) AS day,coalesce(sum(amount),0) AS week
                FROM activity WHERE kind='source' AND name=? AND stamp>=?""",
                ((now - timedelta(hours=1)).isoformat(), day, name, (now - timedelta(days=7)).isoformat()),
            ).fetchone()
            unique = db.execute(
                "SELECT count(*) FROM articles WHERE source=? AND seen>=?", (name, day)
            ).fetchone()[0]
            rows.append(
                dict(
                    name=name,
                    ok=last["ok"] if last else None,
                    error=last["detail"] if last else "",
                    last=last_ok,
                    unique=unique,
                    **dict(counts),
                )
            )
        counts = dict(
            db.execute(
                """SELECT count(*) total,count(distinct coalesce(e.root,a.id)) events,
            sum(CASE WHEN a.seen>=? THEN 1 ELSE 0 END) fresh FROM articles a
            LEFT JOIN event_links e ON e.article=a.id""",
                (day,),
            ).fetchone()
        )
        counts["scored"] = db.execute("SELECT count(*) FROM scores").fetchone()[0]
        counts["duplicates"] = db.execute(
            "SELECT coalesce(sum(amount),0) FROM activity WHERE kind='dedup' AND stamp>=?", (day,)
        ).fetchone()[0]
        size = db.execute("SELECT pg_database_size(current_database())").fetchone()[0] if feed.storage.POSTGRES else None
        tables = [dict(row) for row in db.execute(
            "SELECT relname AS name, pg_total_relation_size(relid) AS size "
            "FROM pg_stat_user_tables WHERE schemaname=current_schema() ORDER BY 2 DESC"
        )] if feed.storage.POSTGRES else []
    files = [dict(name="PostgreSQL", size=size)] if size else [
        dict(name=p.name, size=p.stat().st_size)
        for p in sorted(Path(".local").glob("*.sqlite3"))
        if p.is_file()
    ]
    return dict(
        sources=rows,
        models=models,
        logs=logs,
        counts=counts,
        files=files,
        tables=tables,
        resources=resources(),
        newsapi=bool(os.getenv("NEWSAPI_KEY")),
    )


def quota():
    with feed.client() as client:
        data = (
            client.get(
                "https://openrouter.ai/api/v1/key",
                headers={"Authorization": "Bearer " + os.environ["OPENROUTER_API_KEY"]},
            )
            .raise_for_status()
            .json()["data"]
        )
        return {k: data.get(k) for k in ("usage", "usage_daily", "usage_weekly", "usage_monthly",
                                        "limit", "limit_remaining", "limit_reset")}

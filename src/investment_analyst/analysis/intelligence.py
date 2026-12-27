"""Group related headlines without discarding source or arrival timestamps."""

import re
from collections import defaultdict
from datetime import datetime, timedelta
from statistics import fmean

TOPICS = {
    "Дивиденды": r"дивиденд|выплат\w* акционер",
    "Прибыль": r"прибыл|убыт",
    "Выручка": r"выручк",
    "Ставка": r"ключев\w+ ставк",
    "Выкуп": r"байбэк|обратн\w+ выкуп",
    "Санкции": r"санкц",
    "Сделка": r"поглощен|слияни|приобрел|приобретени",
    "Прогноз": r"прогноз|гайденс",
}


def describe(title):
    s = title.lower().replace("ё", "е")
    topic = next((k for k, v in TOPICS.items() if re.search(v, s)), "Прочее")
    down = bool(
        re.search(r"отмен|сниз|сократ|паден|убыт|не (?:будет|рекоменд|выплат)|отказ|без дивиденд", s)
    )
    up = bool(re.search(r"рост|увелич|вырос|повыс|рекорд|рекоменд|выплат|одобр", s))
    direction = -1 if down else 1 if up else 0
    horizon = (
        "Квартал"
        if topic in ("Выручка", "Прибыль", "Прогноз")
        else "Дни"
        if topic != "Прочее"
        else "Неясно"
    )
    tokens = {w[:6] for w in re.findall(r"[а-яa-z]{4,}", s)} - {"компан", "акцион", "сообщи", "сегодн"}
    numbers = set(re.findall(r"\d+(?:[.,]\d+)?%?", s.replace(",", ".")))
    return topic, direction, horizon, tokens, numbers


def link(db, article, symbol, title, published, seen):
    topic, side, horizon, words, nums = describe(title)
    root = article
    conflict = None
    if topic != "Прочее":
        start = (datetime.fromisoformat(published) - timedelta(hours=24)).isoformat()
        end = (datetime.fromisoformat(published) + timedelta(hours=24)).isoformat()
        for r in db.execute(
            """SELECT a.title,e.root,e.side FROM articles a JOIN event_links e ON a.id=e.article
                WHERE a.symbol=? AND e.topic=? AND a.published BETWEEN ? AND ? ORDER BY a.id DESC LIMIT 80""",
            (symbol, topic, start, end),
        ):
            _, _, _, old, values = describe(r["title"])
            if nums and values and not nums & values:
                continue
            similarity = len(words & old) / max(1, len(words | old))
            if similarity < 0.35 and not (topic == "Дивиденды" or nums & values):
                continue
            if side * r["side"] < 0:
                conflict = r["root"]
                continue
            if not (nums and values and nums != values):
                root = r["root"]
                break
    importance = (
        "Высокая"
        if topic != "Прочее" and (nums or conflict)
        else "Средняя"
        if topic != "Прочее"
        else "Неясно"
    )
    db.execute(
        "INSERT INTO event_links VALUES(?,?,?,?,?,?,?,?) ON CONFLICT DO NOTHING",
        (article, root, topic, side, horizon, importance, conflict, seen),
    )


def index_missing(db,symbol,start,stamp):
    # New links must not change a point-in-time score from before the index was built.
    missing=db.execute("""SELECT id,title,published FROM articles a WHERE symbol=? AND published>=?
        AND NOT EXISTS(SELECT 1 FROM event_links e WHERE e.article=a.id) ORDER BY id""",
        (symbol,start)).fetchall()
    for row in missing:
        link(db,row["id"],symbol,row["title"],row["published"],stamp)


def groups(db, symbol, start):
    rows = db.execute(
        """SELECT a.id,a.title,a.source,a.published,a.seen,a.url,coalesce(e.root,a.id) root,
        coalesce(e.topic,a.category) topic,e.horizon,e.importance,e.conflict,
        m.source outlet,m.published released,m.seen received,m.url link
        FROM articles a LEFT JOIN event_links e ON e.article=a.id
        LEFT JOIN mentions m ON m.article=a.id WHERE a.symbol=? AND a.published>=?
        ORDER BY coalesce(m.published,a.published),coalesce(m.seen,a.seen),a.id""",
        (symbol, start),
    )
    result = {}
    for r in rows:
        released = r["released"] or r["published"]
        source = r["outlet"] or r["source"]
        event = result.setdefault(
            r["root"],
            dict(
                id=r["root"],
                title=r["title"],
                topic=r["topic"],
                first=source,
                release=released,
                seen=r["received"] or r["seen"],
                importance=r["importance"],
                horizon=r["horizon"],
                conflict=r["conflict"],
                links=[],
            ),
        )
        event["links"].append(
            dict(source=source, url=r["link"] or r["url"], date=released, seen=r["received"] or r["seen"])
        )
        event["seen"] = min(event["seen"], r["received"] or r["seen"])
        if r["conflict"]:
            event["conflict"] = r["conflict"]
    return list(reversed(result.values()))


def ranking(events, bars):
    # Use completed hourly closes; skip breaks rather than attributing an overnight gap to one hour.
    stats = defaultdict(lambda: dict(events=0, first=0, one=[], day=[]))

    def at(t):
        return next(
            (b.close for b in bars if t <= b.time + timedelta(hours=1) < t + timedelta(hours=1)), None
        )

    for event in events:
        for source in {m["source"] for m in event["links"]}:
            stats[source]["events"] += 1
        item = stats[event["first"]]
        item["first"] += 1
        start = min(datetime.fromisoformat(m["seen"]) for m in event["links"] if m["source"]==event["first"])
        price = at(start)
        if price:
            for key, hours in [("one", 1), ("day", 24)]:
                close = at(start + timedelta(hours=hours))
                if close:
                    item[key].append(100 * (close / price - 1))
    result = []
    for source, s in stats.items():
        result.append(
            dict(
                source=source,
                events=s["events"],
                first=s["first"],
                share=round(100 * s["first"] / s["events"], 1),
                one=fmean(s["one"]) if s["one"] else None,
                day=fmean(s["day"]) if s["day"] else None,
                n1=len(s["one"]),
                n24=len(s["day"]),
            )
        )
    return sorted(result, key=lambda r: -r["first"])

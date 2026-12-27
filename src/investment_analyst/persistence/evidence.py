"""Retrieve public, attributed report excerpts without storing full documents."""
import json
import re

from investment_analyst.services import feed

AMOUNTS = {
    "revenue": "выручка", "net_operating_income": "операционный доход",
    "net_income": "чистая прибыль", "ebitda": "EBITDA", "net_debt": "чистый долг",
    "capital": "капитал", "fcf": "свободный денежный поток FCF",
}
RATIOS = {"div_yield": "дивидендная доходность, %", "roe": "ROE, %", "p_e": "P/E"}


def edit(symbol, year, source, page, body):
    key = (symbol, year, source, page)
    with feed.database() as db:
        if body:
            db.execute("""INSERT INTO report_excerpts VALUES(?,?,?,?,?)
                ON CONFLICT(symbol,year,source,page) DO UPDATE SET body=excluded.body""", (*key, body))
        else:
            db.execute("DELETE FROM report_excerpts WHERE symbol=? AND year=? AND source=? AND page=?", key)


def summary(metrics):
    currency = metrics.get("currency")
    parts = [f"{label}: {metrics[k]} млрд {currency}" for k, label in AMOUNTS.items()
             if currency and metrics.get(k) is not None]
    parts.extend(f"{label}: {metrics[k]}" for k, label in RATIOS.items() if metrics.get(k) is not None)
    return "; ".join(parts)


def search(symbol, query="", *, notes_only=False, question=False):
    # Build at most one summary per year from the latest revision, never store a second copy.
    sql = "SELECT year,source,page,body FROM report_excerpts WHERE symbol=?"
    params = [symbol]
    with feed.database() as db:
        if not notes_only:
            for row in db.execute("""SELECT a.year,i.source,a.payload FROM annual_reports a
                    JOIN issuers i ON i.symbol=a.symbol WHERE a.symbol=? AND NOT EXISTS
                    (SELECT 1 FROM annual_reports b WHERE b.symbol=a.symbol AND b.year=a.year
                     AND b.revision>a.revision) ORDER BY a.year DESC LIMIT 20""", (symbol,)):
                text = summary(json.loads(row["payload"]))
                if text:
                    sql += " UNION ALL SELECT ?,?,?,?"
                    params.extend((row["year"], row["source"], 0, text))
        sql = "SELECT * FROM (" + sql + ") AS docs"
        years = re.findall(r"\b20\d{2}\b", query)[:20]
        if years:
            sql += " WHERE year IN (" + ",".join("?" for _ in years) + ")"
            params.extend(map(int, years))
            query = re.sub(r"\b20\d{2}\b", "", query)
        words = re.findall(r"[a-zа-яё0-9]+", query.lower())[:12]
        order = "year DESC,page,source"
        if words and feed.storage.POSTGRES:
            terms = (" OR " if question else " ").join(words)
            sql = ("SELECT year,source,page,body FROM (SELECT *,to_tsvector('russian',body) AS document "
                   "FROM (" + sql + ") AS candidates) AS ranked "
                   "CROSS JOIN websearch_to_tsquery('russian',?) AS terms WHERE document @@ terms")
            params.append(terms)
            order = "ts_rank(document,terms) DESC," + order
        sql += " ORDER BY " + order
        if notes_only:
            return [dict(row) for row in db.execute(sql, params)]
        if not words or feed.storage.POSTGRES:
            return [dict(row) for row in db.execute(sql + " LIMIT 20", params)]
        match = any if question else all
        results = []
        for row in db.execute(sql, params):
            if match(w in row["body"].lower() for w in words):
                results.append(dict(row))
                if len(results) == 20:
                    break
        return results


def retrieve(symbol, question):
    try:
        matches = search(symbol, question, question=True)
        facts = [r for r in matches if not r["page"]][:2]
        notes = [r for r in matches if r["page"]][:2]
        return facts + notes
    except feed.storage.DatabaseError:
        feed.log("job", "Поиск МСФО", False, detail="DatabaseError")
        return []

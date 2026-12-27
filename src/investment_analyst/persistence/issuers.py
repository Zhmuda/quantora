"""Shared public IFRS data. No user input, raw pages or PDF attachments."""
import json
from datetime import datetime, timedelta

from investment_analyst.services import feed


def cached(symbol):
    with feed.database() as db:
        row = db.execute("SELECT checked,snapshot FROM issuers WHERE symbol=?", (symbol,)).fetchone()
    if row and timedelta(0) <= feed.now() - datetime.fromisoformat(row["checked"]) < timedelta(hours=6):
        return json.loads(row["snapshot"])


def save(symbol, name, source, snapshot, annual):
    stamp = snapshot["report"]["checked"]
    with feed.database() as db:
        # The upsert serializes concurrent writers for the same ticker.
        updated = db.execute(
            """INSERT INTO issuers(symbol,name,source,checked,snapshot) VALUES(?,?,?,?,?)
               ON CONFLICT(symbol) DO UPDATE SET name=excluded.name,source=excluded.source,
               checked=excluded.checked,snapshot=excluded.snapshot WHERE issuers.checked<=excluded.checked""",
            (symbol, name, source, stamp, json.dumps(snapshot, ensure_ascii=False)),
        )
        if not updated.rowcount:
            return
        for year, metrics in annual.items():
            previous = db.execute(
                """SELECT revision,payload FROM annual_reports WHERE symbol=? AND year=?
                   ORDER BY revision DESC LIMIT 1""", (symbol, year)
            ).fetchone()
            if previous and json.loads(previous["payload"]) == metrics:
                continue
            revision = previous["revision"] + 1 if previous else 1
            db.execute("INSERT INTO annual_reports VALUES(?,?,?,?,?)",
                       (symbol, year, revision, stamp, json.dumps(metrics, ensure_ascii=False)))
            if revision > 3:
                db.execute("DELETE FROM annual_reports WHERE symbol=? AND year=? AND revision<=?",
                           (symbol, year, revision - 3))


def directory():
    with feed.database() as db:
        return [dict(row) for row in db.execute("SELECT symbol,name FROM issuers ORDER BY symbol")]


def history(symbol):
    with feed.database() as db:
        issuer = db.execute("SELECT symbol,name,source,checked,snapshot FROM issuers WHERE symbol=?", (symbol,)).fetchone()
        if not issuer:
            return None
        rows = db.execute("""SELECT year,revision,observed,payload FROM annual_reports
                             WHERE symbol=? ORDER BY year DESC,revision DESC""", (symbol,))
        issuer = dict(issuer)
        report = json.loads(issuer.pop("snapshot"))["report"]
        return dict(issuer, bank=report.get("bank", False), reports=[dict(year=r["year"], revision=r["revision"], observed=r["observed"],
                                          metrics=json.loads(r["payload"])) for r in rows])

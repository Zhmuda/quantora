"""Shared schema and one-time import of legacy local databases."""
import os
import re
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

ACCOUNTS = """
CREATE TABLE IF NOT EXISTS product_activity (
    day TEXT NOT NULL, login TEXT NOT NULL, event TEXT NOT NULL, channel TEXT NOT NULL,
    first_at BIGINT NOT NULL, hits INTEGER NOT NULL, seconds REAL NOT NULL,
    usd REAL NOT NULL, missing INTEGER NOT NULL,
    PRIMARY KEY(day, login, event, channel));
CREATE TABLE IF NOT EXISTS accounts (
    login TEXT PRIMARY KEY, salt TEXT NOT NULL, digest TEXT NOT NULL,
    plan TEXT NOT NULL DEFAULT 'free' CHECK(plan IN ('free','pro','admin')));
CREATE TABLE IF NOT EXISTS recovery_codes (
    login TEXT PRIMARY KEY REFERENCES accounts(login), digest TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS support_requests (
    login TEXT PRIMARY KEY REFERENCES accounts(login), ticket TEXT NOT NULL UNIQUE,
    created BIGINT NOT NULL, message TEXT NOT NULL, answer TEXT);
CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY, login TEXT NOT NULL REFERENCES accounts(login), expires BIGINT NOT NULL);
CREATE INDEX IF NOT EXISTS sessions_expiry ON sessions(expires);
CREATE TABLE IF NOT EXISTS daily_analysis (
    login TEXT PRIMARY KEY REFERENCES accounts(login), day TEXT NOT NULL, used INTEGER NOT NULL);
"""

ISSUERS = """
CREATE TABLE IF NOT EXISTS issuers(
    symbol TEXT PRIMARY KEY, name TEXT NOT NULL, source TEXT NOT NULL,
    checked TEXT NOT NULL, snapshot TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS report_excerpts(
    symbol TEXT NOT NULL, year INTEGER NOT NULL, source TEXT NOT NULL,
    page INTEGER NOT NULL, body TEXT NOT NULL,
    PRIMARY KEY(symbol,year,source,page));
CREATE TABLE IF NOT EXISTS annual_reports(
    symbol TEXT REFERENCES issuers(symbol), year INTEGER NOT NULL,
    revision INTEGER NOT NULL, observed TEXT NOT NULL, payload TEXT NOT NULL,
    PRIMARY KEY(symbol, year, revision));
"""

POSTGRES = os.getenv("QUANTORA_POSTGRES") == "1"
SCHEMA = {
    "events": """
CREATE TABLE IF NOT EXISTS articles(
    id INTEGER PRIMARY KEY, symbol TEXT, source TEXT, title TEXT, url TEXT,
    published TEXT, seen TEXT, category TEXT, normalized TEXT,
    UNIQUE(symbol,url), UNIQUE(symbol,normalized));
CREATE INDEX IF NOT EXISTS by_date ON articles(symbol,published);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT);
CREATE TABLE IF NOT EXISTS opinions(
    id INTEGER PRIMARY KEY,symbol TEXT,created TEXT,model TEXT,score REAL,
    reasoning TEXT,article_ids TEXT);
CREATE TABLE IF NOT EXISTS scores(
    article INTEGER PRIMARY KEY, score REAL NOT NULL, model TEXT, version TEXT, assessed TEXT);
CREATE TABLE IF NOT EXISTS studies(id INTEGER PRIMARY KEY,created TEXT,payload TEXT);
CREATE TABLE IF NOT EXISTS expectations(id INTEGER PRIMARY KEY,symbol TEXT,metric TEXT,period TEXT,unit TEXT,source TEXT,estimated REAL,created TEXT,actual REAL,reported TEXT);
CREATE TABLE IF NOT EXISTS activity(
    id INTEGER PRIMARY KEY, stamp TEXT, kind TEXT, name TEXT, ok INTEGER, amount INTEGER, detail TEXT);
CREATE INDEX IF NOT EXISTS activity_by_time ON activity(stamp);
CREATE TABLE IF NOT EXISTS mentions(article INTEGER,source TEXT,url TEXT,published TEXT,seen TEXT,
    PRIMARY KEY(article,source,url));
CREATE TABLE IF NOT EXISTS event_links(article INTEGER PRIMARY KEY,root INTEGER,topic TEXT,side INTEGER,
    horizon TEXT,importance TEXT,conflict INTEGER,created TEXT);
CREATE TABLE IF NOT EXISTS scans(id INTEGER PRIMARY KEY, created TEXT, payload TEXT);
""",
    "forecasts": """
CREATE TABLE IF NOT EXISTS forecasts (
    id INTEGER PRIMARY KEY, symbol TEXT, created TEXT, due TEXT, price REAL,
    signal TEXT, report TEXT, final_price REAL, observed TEXT);
""",
    "paper": """
CREATE TABLE IF NOT EXISTS plan(
    id INTEGER PRIMARY KEY, start TEXT, until TEXT, enabled INTEGER, checked TEXT, warning TEXT);
CREATE TABLE IF NOT EXISTS trials(
    day TEXT PRIMARY KEY, state TEXT, message TEXT, updated TEXT,
    candidate TEXT, snapshot TEXT, report TEXT, decided TEXT, outcome TEXT);
CREATE TABLE IF NOT EXISTS manual_runs (
    id INTEGER PRIMARY KEY, name TEXT, created TEXT, horizon INTEGER, rounds INTEGER);
CREATE TABLE IF NOT EXISTS manual_items (
    id INTEGER PRIMARY KEY, run_id INTEGER, symbol TEXT, requested TEXT,
    state TEXT, message TEXT, updated TEXT, candidate TEXT, snapshot TEXT,
    report TEXT, decided TEXT, outcome TEXT, UNIQUE(run_id, symbol));
""",
}

if POSTGRES:
    import psycopg
    from psycopg import sql

    DatabaseError = psycopg.Error

    class Row(dict):
        def __getitem__(self, key):
            if isinstance(key, int):
                return tuple(self.values())[key]
            return super().__getitem__(key)

    def rows(cursor):
        names = [col.name for col in cursor.description or ()]
        return lambda values: Row(zip(names, values))

    class Connection(psycopg.Connection):
        def execute(self, query, params=None, **kwargs):
            if isinstance(query, str) and params is not None:
                query = query.replace("?", "%s")
                if isinstance(params, dict):
                    query = re.sub(r"(?<!:):(\w+)", r"%(\1)s", query)
            return super().execute(query, params, **kwargs)

        def executemany(self, query, params):
            cur = self.cursor()
            cur.executemany(query.replace("?", "%s"), params)
            return cur
else:
    DatabaseError = sqlite3.Error


def connect(path, group):
    if POSTGRES:
        return Connection.connect(autocommit=True, row_factory=rows, connect_timeout=8)
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=10)
    db.row_factory = sqlite3.Row
    db.executescript(SCHEMA[group])
    if group == "events":
        db.executescript(ISSUERS)
    if group == "forecasts":
        db.executescript(ACCOUNTS)
        if not any(row[1] == "owner" for row in db.execute("PRAGMA table_info(forecasts)")):
            db.execute("ALTER TABLE forecasts ADD COLUMN owner TEXT NOT NULL DEFAULT ''")
    return db


def transaction(db):
    return db.transaction() if POSTGRES else db


@contextmanager
def database(path, group):
    with closing(connect(path, group)) as db, transaction(db):
        yield db


def initialize():
    if not POSTGRES:
        return
    with psycopg.connect() as db:
        db.execute("SELECT pg_advisory_xact_lock(734112)")
        db.execute("CREATE TABLE IF NOT EXISTS migrations (name TEXT PRIMARY KEY)")
        db.execute(ISSUERS)
        db.execute(ACCOUNTS)
        db.execute(SCHEMA["forecasts"].replace("id INTEGER PRIMARY KEY", "id SERIAL PRIMARY KEY")
                   .replace(" REAL", " DOUBLE PRECISION"))
        db.execute("ALTER TABLE forecasts ADD COLUMN IF NOT EXISTS owner TEXT NOT NULL DEFAULT ''")
        db.execute("ALTER TABLE accounts DROP CONSTRAINT IF EXISTS accounts_plan_check")
        db.execute("ALTER TABLE accounts ADD CONSTRAINT accounts_plan_check CHECK(plan IN ('free','pro','admin'))")
        db.execute("CREATE INDEX IF NOT EXISTS forecasts_owner ON forecasts(owner,id)")
        if db.execute("SELECT 1 FROM migrations WHERE name='sqlite-v1'").fetchone():
            return
        for group, ddl in SCHEMA.items():
            db.execute(ddl.replace("id INTEGER PRIMARY KEY", "id SERIAL PRIMARY KEY")
                       .replace(" REAL", " DOUBLE PRECISION"))
            path = Path(".local") / (group + ".sqlite3")
            if not path.exists():
                continue
            with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as source:
                source.execute("BEGIN")
                for table in re.findall(r"CREATE TABLE IF NOT EXISTS (\w+)", ddl):
                    if not source.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                                          (table,)).fetchone():
                        continue
                    records = source.execute(f'SELECT * FROM "{table}"')
                    columns = [col[0] for col in records.description]
                    target = sql.Identifier(table)
                    statement = sql.SQL("COPY {} ({}) FROM STDIN").format(
                        target, sql.SQL(",").join(map(sql.Identifier, columns)))
                    count = 0
                    with db.cursor().copy(statement) as copy:
                        for record in records:
                            copy.write_row(record)
                            count += 1
                    actual = db.execute(sql.SQL("SELECT count(*) FROM {}").format(target)).fetchone()[0]
                    if actual != count:
                        raise RuntimeError(f"Ошибка переноса {table}: {actual} / {count}")
                    if "id" in columns and count:
                        db.execute(sql.SQL("SELECT setval(pg_get_serial_sequence(%s,'id'), max(id)) FROM {}")
                                   .format(target), (table,))
        db.execute("INSERT INTO migrations VALUES ('sqlite-v1')")

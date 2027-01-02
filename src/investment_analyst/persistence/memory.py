"""Local forecast journal. No network access."""
from contextvars import ContextVar
import argparse
import json
import math
from investment_analyst.persistence import storage
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

from investment_analyst.domain.models import InvestmentConclusion


owner = ContextVar("forecast_owner", default="")
HORIZONS = (3, 7, 14, 30, 90)


def today():
    return datetime.now(timezone.utc).date()


def check_price(price):
    if type(price) not in (float, int) or not math.isfinite(price) or price <= 0:
        raise ValueError("Нужна положительная конечная цена")


class ForecastMemory:
    def __init__(self, path=Path(".local/forecasts.sqlite3")):
        self.owner = owner.get()
        self.db = storage.connect(path, "forecasts")

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.db.close()

    def save(self, price: float, result: InvestmentConclusion, *, execution=None, horizon=30):
        check_price(price)
        if horizon not in HORIZONS:
            raise ValueError("Недопустимый горизонт")
        report = dict(asdict(result), horizon=horizon)
        if execution is not None:
            report["execution"] = execution
        start = today()
        with storage.transaction(self.db):
            return self.db.execute(
                "INSERT INTO forecasts(symbol,created,due,price,signal,report,owner) VALUES(?,?,?,?,?,?,?) RETURNING id",
                (result.symbol, start.isoformat(), (start + timedelta(days=horizon)).isoformat(),
                 price, result.signal.value, json.dumps(report, ensure_ascii=False), self.owner)).fetchone()[0]

    def report(self, forecast_id):
        row = self.db.execute("SELECT report FROM forecasts WHERE id=? AND owner=?", (forecast_id, self.owner)).fetchone()
        return json.loads(row[0]) if row else None

    def settle(self, forecast_id, price, *, observed=None, account=None):
        check_price(price)
        day = today().isoformat()
        observed = observed or day
        if observed > day:
            raise ValueError("Будущая дата")
        with storage.transaction(self.db):
            updated = self.db.execute(
                """UPDATE forecasts SET final_price=?, observed=?
                   WHERE id=? AND owner=? AND due<=? AND final_price IS NULL""", (price, observed, forecast_id, self.owner if account is None else account, observed))
            if not updated.rowcount:
                raise ValueError("Прогноз не найден, срок не наступил или результат уже внесён")

    def pending(self):
        return self.db.execute(
            "SELECT id, symbol, due, owner FROM forecasts WHERE final_price IS NULL AND due<=? ORDER BY due",
            (today().isoformat(),)).fetchall()

    def track_record(self, symbol=None, horizon=None):
        """Only numeric outcomes. Never include old prompts, news or free-form model text."""
        stats = {}
        for row in self.db.execute(
                """SELECT price, final_price, report FROM forecasts
                   WHERE final_price IS NOT NULL AND symbol!='DEMO' AND observed<=?
                   AND owner=? AND (CAST(? AS TEXT) IS NULL OR symbol=?) ORDER BY observed DESC, id DESC""",
                (today().isoformat(), self.owner, symbol, symbol)):
            report = json.loads(row["report"])
            if horizon and report.get("horizon", 30) != horizon:
                continue
            signals = {o["agent"]: o["signal"] for o in report.get("opinions", [])}
            signals["coordinator"] = report["signal"]
            for role, signal in signals.items():
                if signal not in ("BUY", "SELL"):
                    continue
                counts = stats.setdefault(role, {}).setdefault(signal, {"total": 0, "errors": 0})
                counts["total"] += 1
                delta = row["final_price"] - row["price"]
                counts["errors"] += int(delta <= 0 if signal == "BUY" else delta >= 0)
        return stats

    def summary(self):
        rows = []
        hits = count = 0
        for row in self.db.execute("SELECT * FROM forecasts WHERE owner=? ORDER BY id DESC", (self.owner,)):
            item = dict(row)
            item.pop("owner")
            report = json.loads(item.pop("report"))
            item["confidence"] = report.get("confidence")
            item["auto_analysis"] = report.get("execution", {}).get("auto_analysis", False)
            item["profile_signals"] = report.get("execution", {}).get("profile_signals", {})
            item["risk_block"] = report.get("execution", {}).get("risk_block")
            item["risk"] = (report.get("risk") or {}).get("severity")
            scenario = report.get("execution", {}).get("scenario") or {}
            item["levels"] = {k: scenario[k] for k in ("side", "target", "stop") if k in scenario}
            item["horizon"] = (datetime.fromisoformat(row["due"]) - datetime.fromisoformat(row["created"])).days
            if row["final_price"] is not None:
                change = row["final_price"] / row["price"] - 1
                item["change_pct"] = round(100 * change, 4)
                if row["signal"] != "HOLD":
                    item["correct"] = change > 0 if row["signal"] == "BUY" else change < 0
                    hits += item["correct"]
                    count += 1
            rows.append(item)
        return {"forecasts": rows, "evaluated": count, "direction_accuracy": hits / count if count else None}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--settle", nargs=2, metavar=("ID", "PRICE"))
    args = parser.parse_args()
    with ForecastMemory() as memory:
        if args.settle:
            try:
                memory.settle(int(args.settle[0]), float(args.settle[1]))
            except ValueError as exc:
                parser.error(str(exc))
        print(json.dumps(memory.summary(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

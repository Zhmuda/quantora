import argparse
import re
import json
import os
import ssl
import time
from datetime import datetime, timedelta, timezone
from http.client import HTTPSConnection, HTTPException
from pathlib import Path
from tempfile import NamedTemporaryFile

from investment_analyst.env import load_sandbox_env
from investment_analyst.domain.agents import TechnicalAnalyst
from investment_analyst.data.market import Candle, MarketDataProvider, MarketReport, build_report


def neo(symbol):
    return bool(re.fullmatch(r"[A-Z0-9_-]{1,15}PERPA", symbol, re.I))


def timestamp(raw):
    # T-Invest can send nanoseconds. Python datetime stores microseconds.
    raw = re.sub(r"\.(\d+)(?=Z|[+-])", lambda m: "." + m[1][:6].ljust(6, "0"), raw)
    return datetime.fromisoformat(raw.replace("Z", "+00:00"))


def quotation(value: dict) -> float:
    return int(value.get("units", 0)) + int(value.get("nano", 0)) / 1_000_000_000


class UnknownTicker(ValueError):
    pass


class TInvestMarketDataAdapter:
    def __init__(self, *, production=False, cache_dir=Path(".cache/tinvest")):
        self.token = os.getenv("TINVEST_TOKEN")
        if not production:
            self.token = os.getenv("T_INVEST_SANDBOX_TOKEN") or self.token
        if not self.token:
            key = "TINVEST_TOKEN" if production else "T_INVEST_SANDBOX_TOKEN"
            raise ValueError(f"Задайте {key} для выбранного контура")
        self.host = ("" if production else "sandbox-") + "invest-public-api.tbank.ru"
        self.cache = cache_dir / self.host

    def _post(self, method: str, body: dict) -> dict:
        context = ssl.create_default_context(cafile=str(Path(__file__).resolve().parents[1] / "tinvest-root.pem"))
        connection = HTTPSConnection(self.host, timeout=20, context=context)
        try:
            connection.request("POST", "/rest/tinkoff.public.invest.api.contract.v1." + method,
                               json.dumps(body), {"Authorization": "Bearer " + self.token,
                                                  "Content-Type": "application/json"})
            response = connection.getresponse()
            if response.status != 200:
                raise ValueError(f"{method} вернул HTTP {response.status}")
            return json.load(response)
        finally:
            connection.close()

    def _cached(self, name, ttl, load):
        path = self.cache / name
        try:
            if 0 <= time.time() - path.stat().st_mtime < ttl:
                return json.loads(path.read_text(encoding="utf-8"))
        except (FileNotFoundError, ValueError):
            pass
        data = load()
        self.cache.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(mode="w", dir=self.cache, prefix="quantora-", suffix=".tmp", delete=False) as tmp:
            json.dump(data, tmp)
        Path(tmp.name).replace(path)
        return data

    def shares(self) -> list[dict]:
        def load():
            return self._post("InstrumentsService/Shares", {
                "instrumentStatus": "INSTRUMENT_STATUS_BASE"
            })["instruments"]
        return self._cached("shares.json", 86400, load)

    def neo_contracts(self):
        def load():
            rows = self._post("InstrumentsService/Futures", {
                "instrumentStatus": "INSTRUMENT_STATUS_ALL"
            })["instruments"]
            return [r for r in rows if r["classCode"] == "SPBDMFUT" and neo(r["ticker"])]
        return self._cached("neo.json", 21600, load)

    def instrument(self, symbol, class_code="TQBR"):
        symbol, class_code = symbol.upper(), class_code.upper()
        if neo(symbol):
            matches = [r for r in self.neo_contracts() if r["ticker"].upper() == symbol]
            if len(matches) != 1:
                raise UnknownTicker("Не найден контракт SPBDMFUT")
            return matches[0]
        matches = [s for s in self.shares()
                   if s["ticker"] == symbol and s["classCode"] == class_code]
        if len(matches) != 1:
            raise UnknownTicker(f"{symbol}@{class_code} — найдено акций: {len(matches)}")
        return matches[0]

    def history(self, symbol, start, end, interval="DAY"):
        """Completed OHLC bars for inclusive UTC dates."""
        uid = self.instrument(symbol)["uid"]
        span={"1_MIN":1,"5_MIN":2,"15_MIN":3,"HOUR":30,"4_HOUR":60,"DAY":365,"WEEK":365}[interval]
        left = datetime.fromisoformat(start.isoformat()).replace(tzinfo=timezone.utc)
        until = min(datetime.fromisoformat(end.isoformat()).replace(tzinfo=timezone.utc) + timedelta(days=1),
                    datetime.now(timezone.utc))
        bars = {}
        while left < until:
            right = min(until, left + timedelta(days=span))

            def load():
                return self._post("MarketDataService/GetCandles", {
                    "instrumentId": uid, "from": left.isoformat(), "to": right.isoformat(),
                    "interval": "CANDLE_INTERVAL_"+interval, "limit": 2400,
                }).get("candles", [])

            name = f"bars-{interval}-{uid}-{left.date()}-{right.date()}.json"
            ttl=60 if right.date()>=datetime.now(timezone.utc).date() else 86400
            for row in self._cached(name, ttl, load):
                if not row.get("isComplete") or int(row["volume"]) <= 0:
                    continue
                t = timestamp(row["time"])
                if not start <= t.date() <= end:
                    continue
                o, h, low, close = (quotation(row[k]) for k in ("open","high","low","close"))
                if not 0 < low <= min(o,close) <= max(o,close) <= h:
                    raise ValueError("Некорректная свеча")
                delta = (int(row["volumeBuy"])-int(row["volumeSell"])
                         if row.get("volumeBuy") is not None and row.get("volumeSell") is not None else None)
                bars[t] = Candle(t, close, int(row["volume"]), h, low, o, delta)
            left = right
        return [bars[t] for t in sorted(bars)]

    def closing_price(self, symbol, due):
        uid = self.instrument(symbol)["uid"]
        now = datetime.now(timezone.utc)
        start = datetime.fromisoformat(due).replace(tzinfo=timezone.utc)
        if start >= now:
            return None
        rows = self._post("MarketDataService/GetCandles", {
            "instrumentId": uid, "from": start.isoformat(),
            "to": min(now, start + timedelta(days=365)).isoformat(),
            "interval": "CANDLE_INTERVAL_DAY", "limit": 400,
        }).get("candles", [])
        for row in sorted(rows, key=lambda c: c["time"]):
            day = row["time"][:10]
            if row.get("isComplete") and row.get("volume", 0) and int(row["volume"]) > 0 and due <= day <= now.date().isoformat():
                return day, quotation(row["close"])
        return None

    def fetch(self, symbol: str, class_code: str = "TQBR") -> MarketReport:
        symbol = symbol.upper()
        uid = self.instrument(symbol, class_code)["uid"]
        now = datetime.now(timezone.utc)
        start = now - timedelta(days=365)

        def load():
            return self._post("MarketDataService/GetCandles", {
                "instrumentId": uid, "from": start.isoformat(), "to": now.isoformat(),
                "interval": "CANDLE_INTERVAL_DAY", "limit": 400,
            }).get("candles", [])

        rows = self._cached(f"day-{uid}.json", 900, load)
        candles = [Candle(timestamp(c["time"]), quotation(c["close"]), int(c["volume"]),
                          quotation(c["high"]) if c.get("high") else None,
                          quotation(c["low"]) if c.get("low") else None)
                   for c in rows if c.get("isComplete")]
        quotes = self._post("MarketDataService/GetLastPrices", {"instrumentId": [uid]})
        quote = next((q for q in quotes.get("lastPrices", []) if q.get("instrumentUid") == uid), None)
        if not quote:
            raise ValueError("Нет последней цены для выбранной акции")
        return build_report(symbol, quotation(quote["price"]), timestamp(quote["time"]), candles)


def analyze(provider: MarketDataProvider, symbol: str, class_code: str) -> None:
    report = provider.fetch(symbol, class_code)
    snapshot = report.snapshot
    opinion = TechnicalAnalyst().analyze(snapshot)
    print(f"{snapshot.symbol} | цена {snapshot.price:g} на {report.quote_time}")
    print(f"Завершённых свечей: {report.sessions}, последняя за {report.last_candle.date()}")
    print(f"Только технический анализ (без новостей и отчётности): {opinion.signal.value}")
    print(", ".join(opinion.evidence))
    print(f"Изменение за месяц {snapshot.change_1m_pct:+.2f}%, объём ×{snapshot.volume_ratio:.2f}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("symbol")
    parser.add_argument("--class-code", default="TQBR")
    parser.add_argument("--production", action="store_true")
    args = parser.parse_args()
    if not args.production:
        load_sandbox_env()
    try:
        analyze(TInvestMarketDataAdapter(production=args.production), args.symbol, args.class_code)
    except (ValueError, OSError, HTTPException, KeyError, TypeError) as error:
        parser.exit(1, f"T-Invest: {error}\n")


if __name__ == "__main__":
    main()

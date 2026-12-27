import os
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from investment_analyst.data.market import rsi14
from investment_analyst.data.tinvest import TInvestMarketDataAdapter


class MarketTests(unittest.TestCase):
    def setUp(self):
        cache = TemporaryDirectory()
        self.addCleanup(cache.cleanup)
        with patch.dict(os.environ, TINVEST_TOKEN="test"):
            self.adapter = TInvestMarketDataAdapter(cache_dir=Path(cache.name))
        start = datetime(2025, 1, 1, tzinfo=timezone.utc)
        self.rows = [
            dict(time=(start + timedelta(days=i)).isoformat(), close={"units": str(i + 1)},
                 volume="20" if i == 199 else "10", isComplete=i < 200)
            for i in range(201)
        ]
        self.calls = []

        def post(method, body):
            self.calls.append(method)
            if method == "InstrumentsService/Shares":
                return {"instruments": [dict(ticker="TEST", classCode=c, uid=c) for c in ("OTHER", "TQBR")]}
            if method == "MarketDataService/GetCandles":
                self.assertEqual(body["instrumentId"], "TQBR")
                self.assertEqual(body["interval"], "CANDLE_INTERVAL_DAY")
                return {"candles": self.rows[::-1] + self.rows[:1]}
            self.assertEqual(body["instrumentId"], ["TQBR"])
            return {"lastPrices": [dict(instrumentUid="TQBR", time="2025-07-20T10:00:00Z",
                                        price=dict(units="200", nano=500000000))]}
        self.adapter._post = post

    def test_snapshot_and_cache(self):
        report = self.adapter.fetch("test")
        self.assertEqual(report.sessions, 200)
        s = report.snapshot
        self.assertEqual((s.price, s.sma50, s.sma200, s.rsi14, s.volume_ratio),
                         (200.5, 175.5, 100.5, 100, 2))
        self.assertIsNone(s.pe)
        self.assertIsNone(s.news_sentiment)
        self.assertEqual(report, self.adapter.fetch("TEST"))
        self.assertEqual(len(self.calls), 4)
        self.assertEqual(self.calls[-1], "MarketDataService/GetLastPrices")

    def test_short_history(self):
        self.rows.pop(0)
        with self.assertRaisesRegex(ValueError, "SMA200"):
            self.adapter.fetch("TEST")

    def test_unknown(self):
        with self.assertRaisesRegex(ValueError, "акций"):
            self.adapter.fetch("UNKNOWN")

    def test_rsi(self):
        self.assertEqual(rsi14([5] * 200), 50)
        self.assertEqual(rsi14(list(range(200, 0, -1))), 0)

class ContractTests(unittest.TestCase):
    def test_contract_id_and_time(self):
        from investment_analyst.data.tinvest import timestamp
        self.assertEqual(timestamp('2026-12-24T16:00:12.820084618Z').microsecond,820084)
        with TemporaryDirectory() as d, patch.dict(os.environ,T_INVEST_SANDBOX_TOKEN="test"):
            adapter=TInvestMarketDataAdapter(cache_dir=Path(d))
            rows=[dict(ticker="AMDperpA",classCode=c,uid=c) for c in ("SPBDMFUT","OTHER")]
            with patch.object(adapter,"_post",return_value=dict(instruments=rows)) as post:
                self.assertEqual(adapter.instrument("amdperpa")["uid"],"SPBDMFUT")
                with self.assertRaises(ValueError):
                    adapter.instrument("UNKNOWNperpA")
                self.assertEqual(post.call_count,1)

import unittest
from dataclasses import replace
from datetime import date, datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from investment_analyst.demo import demo_snapshot
from investment_analyst.analysis.ideas import classify
from investment_analyst.data.market import MarketReport
from investment_analyst.persistence.memory import ForecastMemory
from investment_analyst.domain.models import AgentOpinion, InvestmentConclusion, Signal
from investment_analyst.services.settlement import reconcile
from investment_analyst.data.tinvest import TInvestMarketDataAdapter


class IdeaTests(unittest.TestCase):
    def test_candidates(self):
        now = datetime.now(timezone.utc)
        snapshot = demo_snapshot()
        report = MarketReport(snapshot, now, now, 250)
        self.assertEqual(classify(report)["side"], "LONG")
        down = replace(snapshot, price=80, sma50=90, change_1m_pct=-4)
        self.assertEqual(classify(replace(report, snapshot=down))["side"], "SHORT")
        self.assertEqual(classify(replace(report, snapshot=replace(down, rsi14=25)))["side"], "WAIT")

    def test_first_complete_session(self):
        adapter = object.__new__(TInvestMarketDataAdapter)
        adapter.instrument = lambda symbol: {"uid": "test"}
        adapter._post = lambda *args: {"candles": [
            dict(time=f"2025-02-0{i}T00:00:00Z", volume=0 if i == 3 else 1,
                 isComplete=i!=2, close={"units": i}) for i in (5,4,3,2,1)]}
        self.assertEqual(adapter.closing_price("TEST", "2025-02-02"), ("2025-02-04",4))

    @patch("investment_analyst.persistence.memory.today")
    @patch("investment_analyst.services.settlement.TInvestMarketDataAdapter")
    def test_reconcile(self, provider, today):
        with TemporaryDirectory() as folder:
            path = Path(folder)/"journal.db"
            with patch("investment_analyst.services.settlement.ForecastMemory", lambda: ForecastMemory(path)):
                today.return_value = date(2025,1,1)
                with ForecastMemory(path) as db:
                    db.save(100, InvestmentConclusion("TEST",Signal.HOLD,0,0,"",(),(),(
                        AgentOpinion("technical",Signal.BUY,.8,"private"),
                        AgentOpinion("news",Signal.SELL,.8,"private"))))
                    reconcile()
                    provider.assert_not_called()
                    today.return_value = date(2025,2,15)
                    provider.return_value.closing_price.return_value = ("2025-02-03",90)
                    reconcile()
                    reconcile()
                    provider.return_value.closing_price.assert_called_once_with("TEST","2025-01-31")
                    self.assertEqual(db.summary()["forecasts"][0]["observed"], "2025-02-03")
                    self.assertEqual(db.track_record("OTHER"), {})
                    self.assertEqual(db.track_record("TEST"), {
                        "technical":{"BUY":{"total":1,"errors":1}},
                        "news":{"SELL":{"total":1,"errors":0}}})

    def test_risk_levels(self):
        from investment_analyst.analysis.ideas import evaluate
        from investment_analyst.data.market import Candle
        now = datetime.now(timezone.utc)
        candles = tuple(Candle(now,100+i%2,10,102,99) for i in range(100))
        report = MarketReport(demo_snapshot(), now, now, 250, candles)
        long = evaluate(report, 14)
        short = evaluate(replace(report, snapshot=replace(report.snapshot, price=80, sma50=90, change_1m_pct=-5)), 14)
        self.assertTrue(long["target"] > long["price"] > long["stop"])
        self.assertTrue(short["target"] < short["price"] < short["stop"])
        self.assertGreater(evaluate(report,90)["reward_pct"],evaluate(report,3)["reward_pct"])
        self.assertAlmostEqual(long["ratio"],long["reward_pct"]/long["risk_pct"],places=2)

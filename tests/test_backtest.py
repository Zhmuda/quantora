import unittest
from datetime import date, datetime, timedelta, timezone
from unittest.mock import patch

from investment_analyst.analysis.backtest import portfolio, signals, simulate, settle_bar
from investment_analyst.data.market import Candle


def bar(day, open=100, high=104, low=96, close=100):
    t = datetime(2025, 1, 1, tzinfo=timezone.utc) + timedelta(days=day)
    return Candle(t, close, 100, high, low, open)


def idea(symbol="SBER", side="LONG", score=1):
    stop, target = (95, 110) if side == "LONG" else (105, 90)
    return dict(symbol=symbol, score=score, side=side, horizon=3, stop=stop, target=target)


class BacktestTests(unittest.TestCase):
    def test_ambiguous_and_gaps(self):
        due = date(2025, 2, 1)
        both = bar(1, high=120, low=80)
        self.assertEqual(settle_bar(both, 1, 95, 110, due), (95, "stop"))
        self.assertEqual(settle_bar(both, -1, 105, 90, due), (105, "stop"))
        self.assertEqual(settle_bar(bar(1, 88, 92, 87, 91), 1, 95, 110, due), (88, "stop"))
        self.assertIsNone(simulate(idea(), [bar(0), bar(1, open=93)], 0, 0, 0, 0))

    def test_fees_entry_and_deadline(self):
        bars = [bar(0, close=102), bar(1), bar(4, close=103)]
        t = simulate(idea(), bars, 0, .05, .10, 0)
        self.assertAlmostEqual(t["entry"], 100.1)
        self.assertEqual(t["reason"], "time")
        self.assertEqual(t["closed"], "2025-01-05")
        self.assertAlmostEqual(t["net"], 100*((103*.999*.9995)/(100*1.001)-1.0005))

    def test_short_costs(self):
        bars = [bar(0), bar(1), bar(3, low=88)]
        t = simulate(idea(side="SHORT"), bars, 0, 0, 0, 36.5)
        self.assertAlmostEqual(t["net"], 9.8)
        self.assertEqual(t["reason"], "target")
        self.assertEqual(simulate(idea(), bars[:2], 0, 0, 0, 0)["reason"], "end")

    def test_top_only_and_no_overlap(self):
        bars = [bar(i) for i in range(7)]
        days = {(b.time.date(), 3): [(idea(), i), (idea("TEST","SHORT",2), i)] for i,b in enumerate(bars[:6])}
        result = portfolio(days,{"TEST":bars, "SBER":bars},3,"ALL",0,0,0)
        self.assertEqual([t["symbol"] for t in result["trades"]], ["TEST","TEST"])
        self.assertEqual(result["trades"][1]["opened"], "2025-01-05")

    def test_only_past_bars_visible(self):
        bars = [bar(i) for i in range(210)]
        day = bars[203].time.date()
        with patch("investment_analyst.analysis.backtest.evaluate", return_value={}) as evaluate:
            signals({"TEST":bars}, day, day+timedelta(days=1))
            self.assertEqual(evaluate.call_count, 5)
            for call in evaluate.call_args_list:
                self.assertEqual(call.args[0].candles, tuple(bars[:204]))

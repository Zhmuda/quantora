import unittest

from investment_analyst.domain.agents import FundamentalAnalyst, NewsAnalyst, TechnicalAnalyst
from investment_analyst.domain.coordinator import Coordinator
from investment_analyst.domain.models import MarketSnapshot, Signal


class CoordinatorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.coordinator = Coordinator((TechnicalAnalyst(), NewsAnalyst(), FundamentalAnalyst()))

    def test_conflicting_signals_become_hold_and_keep_explanations(self) -> None:
        snapshot = MarketSnapshot(
            "TEST", 118, 8, 110, 98, 61, 1.4, -0.72,
            ("negative regulatory news",), 34, 21, 9, 1.15,
        )
        result = self.coordinator.evaluate(snapshot)
        self.assertEqual(result.signal, Signal.HOLD)
        self.assertGreaterEqual(len(result.conflicts), 2)
        self.assertEqual({op.agent for op in result.opinions}, {"technical", "news", "fundamental"})

    def test_aligned_positive_signals_produce_buy(self) -> None:
        snapshot = MarketSnapshot(
            "TEST", 118, 8, 110, 98, 61, 1.4, 0.8,
            ("strong demand",), 18, 21, 24, 0.3,
        )
        result = self.coordinator.evaluate(snapshot)
        self.assertEqual(result.signal, Signal.BUY)
        self.assertEqual(result.conflicts, ())


if __name__ == "__main__":
    unittest.main()

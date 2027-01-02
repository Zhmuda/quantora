import unittest

from investment_analyst.services.auto_analysis import DEFAULT, next_run


class AutoAnalysisTests(unittest.TestCase):
    def test_rotates_symbols_and_short_horizons(self):
        state = DEFAULT.copy()
        actual = []
        for _ in range(6):
            symbol, horizon, state = next_run(state, ("SBER", "LKOH"))
            actual.append((symbol, horizon))
        self.assertEqual(actual, [
            ("SBER", 3), ("LKOH", 7), ("SBER", 14),
            ("LKOH", 3), ("SBER", 7), ("LKOH", 14),
        ])


if __name__ == "__main__":
    unittest.main()

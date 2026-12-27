import unittest
from datetime import date

from investment_analyst.analysis.dividends import estimate


class Dividends(unittest.TestCase):
    def test_eps_requires_recent_positive_ruble_earnings(self):
        today = date(2026, 12, 27)
        report = dict(ltm=dict(eps=11.11), ltm_date="28.10.2026", currency="RUB")
        for symbol in ("SBER", "ROSN"):
            card = dict(symbol=symbol)
            self.assertEqual(estimate(card, report, today)["amount"], 5.56)
            for invalid in (dict(currency="USD"), dict(ltm={}), dict(ltm=dict(eps=-1)),
                            dict(ltm_date=""), dict(ltm_date="29.12.2026"), dict(ltm_date="01.01.2026")):
                self.assertIsNone(estimate(card, report | invalid, today))

    def test_latest_revisions_and_zero_payouts(self):
        today = date(2026, 12, 27)
        rows = [dict(year=y, metrics=dict(currency="RUB", dividend=value))
                for y, value in [(2025,0), (2025,55), (2024,0), (2023,25)]]
        card = dict(symbol="GAZP", reports=rows)
        result = estimate(card, {}, today)
        self.assertEqual(result["amount"], 0)
        self.assertEqual(len(result["history"]), 3)
        self.assertIsNone(estimate(dict(card, symbol="SBERP"), {}, today))
        self.assertIsNone(estimate(card, {}, date(2027, 1, 1)))
        rows[0]["metrics"]["dividend"] = None
        self.assertIsNone(estimate(card, {}, today))

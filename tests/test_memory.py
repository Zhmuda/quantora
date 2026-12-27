import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from investment_analyst.persistence.memory import ForecastMemory
from investment_analyst.domain.models import InvestmentConclusion, Signal


class HistoryTests(unittest.TestCase):
    @patch("investment_analyst.persistence.memory.today")
    def test_evaluation(self, today):
        today.return_value = date(2026, 1, 1)
        with TemporaryDirectory() as directory:
            path = Path(directory) / "test.db"
            with ForecastMemory(path) as memory:
                ids = [memory.save(100, InvestmentConclusion("TEST", signal, .8, 0, "", (), (), ()))
                       for signal in (Signal.BUY, Signal.SELL, Signal.HOLD)]
                with self.assertRaises(ValueError):
                    memory.settle(ids[0], 120)
            today.return_value = date(2026, 1, 31)
            with ForecastMemory(path) as memory:
                for key in ids:
                    memory.settle(key, 110)
                with self.assertRaises(ValueError):
                    memory.settle(ids[0], 90)
                self.assertEqual(memory.summary()["evaluated"], 2)
                self.assertEqual(memory.summary()["direction_accuracy"], .5)

import unittest
from datetime import date, datetime, timedelta
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import patch
from investment_analyst.services import paper
from investment_analyst.data.market import Candle
from investment_analyst.analysis.walkforward import run_window


class PaperTests(unittest.TestCase):
    def setUp(self):
        d = TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.stamp = datetime(2026,12,24,14,tzinfo=paper.MSK)
        for mock in [patch.object(paper,"PATH",Path(d.name)/"db"), patch.object(paper,"now",return_value=self.stamp)]:
            mock.start()
            self.addCleanup(mock.stop)
        paper.configure(True)
        self.idea = dict(symbol="TEST",side="LONG",horizon=7,price=100,score=1,stop=95,target=110)

    def test_schedule(self):
        self.assertFalse(paper.reserve(self.stamp-timedelta(hours=2)))
        self.assertTrue(paper.reserve(self.stamp))
        self.assertFalse(paper.reserve(self.stamp))
        self.assertEqual(paper.six_months(date(2026,8,31)),date(2027,2,28))
        self.assertFalse(paper.reserve(self.stamp.replace(year=2027,month=6)))
        paper.configure(False)
        self.assertFalse(paper.reserve(self.stamp+timedelta(days=1)))
        paper.configure(True)
        self.assertTrue(paper.reserve(self.stamp+timedelta(days=1)))

    def test_no_lookahead(self):
        def bar(n,hi):
            return Candle(self.stamp+timedelta(days=n),101,20,hi,99,100)
        bars = [bar(0,112)]
        def outcome():
            return paper.outcome(self.idea,self.stamp.isoformat(),bars)
        self.assertIsNone(outcome())
        bars.append(bar(1,103))
        self.assertEqual(outcome()["state"],"open")
        bars.append(bar(2,111))
        self.assertEqual(outcome()["reason"],"target")
        self.assertEqual(outcome()["opened"],"2026-12-25")
        days={self.stamp.date():[("trend",1,True,True,self.idea,0)]}
        result=run_window(days,{"TEST":bars},self.stamp.date(),bars[-1].time.date(),("trend",False,False,1))
        self.assertLess(result["net"],1)

    def test_paired(self):
        for i,signal in enumerate(["BUY","SELL","HOLD"]):
            stamp=self.stamp+timedelta(days=i)
            self.assertTrue(paper.reserve(stamp))
            paper.update(stamp.date().isoformat(),"closed",candidate=paper.encode(self.idea),
                         report=paper.encode(dict(signal=signal)),outcome=paper.encode(dict(net=i+1)))
        self.assertTrue(paper.reserve(self.stamp+timedelta(days=4)))
        stats=paper.summary()
        self.assertEqual(stats["pairs"],3)
        self.assertEqual(stats["baseline"],2)
        self.assertAlmostEqual(stats["agents"],1/3)

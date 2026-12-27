import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch,Mock
from datetime import datetime,date
from dataclasses import replace

try:
    from investment_analyst.services import feed
    from investment_analyst.services import events
    from investment_analyst.services import portfolios
except ModuleNotFoundError as e:
    if e.name not in ("bs4","httpx"):
        raise
    raise unittest.SkipTest("web")
from investment_analyst.data.market import Candle
from investment_analyst.demo import demo_snapshot
from investment_analyst.ai.llm import LLMCoordinator
from investment_analyst.ai.openrouter import OpenRouterModels


class Integration(unittest.TestCase):
    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        for p in (patch.object(feed,"DB",Path(temp.name)/"events.db"),patch.dict(os.environ,NEWSAPI_KEY="")):
            p.start()
            self.addCleanup(p.stop)

    def test_proxy_routes(self):
        with patch.dict(os.environ, OPENROUTER_PROXY="localhost:8080",
                        CONTOUR_NEWS_PROXY="http://localhost:8081"), patch.object(feed.httpx,"Client") as client:
            feed.client()
            client.assert_called_once_with(proxy="http://localhost:8080",timeout=12,trust_env=False)
            feed.client(newsapi=True)
            self.assertEqual(client.call_args.kwargs["proxy"],"http://localhost:8081")
            del os.environ["OPENROUTER_PROXY"]
            with self.assertRaises(ValueError):
                feed.client()

    def test_archive(self):
        d=feed.now().isoformat()
        html=f'<div class="tgme_widget_message" data-post="channel/1"><time datetime="{d}"></time><div class="tgme_widget_message_text">Сбербанк дивиденды</div></div>'
        posts=feed.parse_channel(html,"channel")
        posts.extend([dict(posts[0],url="https://example.org",title="Сбербанк дивиденды!"),
                      dict(posts[0],url="https://example.org/2",title="Ключевая ставка ЦБ РФ")])
        rows,ids=feed.merge("SBER",[],[],posts)
        self.assertEqual(len(ids),2)
        self.assertEqual(rows[0]["category"],"Дивиденды")
        self.assertEqual(feed.recent("MACRO")[0]["source"],"@channel")
        self.assertFalse(feed.merge("SBER",[],[],posts)[1])
        self.assertFalse(feed.matches("IT","T"))
        self.assertTrue(feed.matches("$T","T"))

    def test_paused(self):
        with patch.object(events,"sync") as sync:
            events.tick(None)
            sync.assert_not_called()
        self.assertFalse(events.settings()["notify"])

    def test_books(self):
        idea=dict(symbol="SBER",price=100,target=110,stop=90,horizon=7,side="LONG",score=2)
        report=dict(signal="SELL",opinions=[dict(agent="news",signal="SELL")])
        provider=Mock()
        provider.history.return_value=[Candle(datetime(2026,1,2),110,100,112,99,100)]
        b=portfolios.replay([("2026-01-01T12:00:00+03:00",idea,report)],provider,date(2026,1,3))["books"]
        self.assertGreater(b[0]["balance"],100000)
        self.assertFalse(b[1]["trades"] or b[2]["trades"])
        self.assertLess(b[3]["balance"],100000)

    def test_macro_and_history(self):
        from test_web import answer
        client=Mock(models=OpenRouterModels())
        client.complete_json.side_effect=answer
        team=LLMCoordinator(client,history={"news":{"BUY":{"total":20,"errors":18}}})
        result=team.evaluate(replace(demo_snapshot(),market_context='{"macro_headlines":["ставка"]}'))
        self.assertIn("macro",[o.agent for o in result.opinions])
        self.assertAlmostEqual(team.weights["news"],.6)

class DashboardTests(unittest.TestCase):
    def test_chart_includes_session_volume(self):
        from datetime import datetime
        from investment_analyst.services import overview
        from investment_analyst.data.market import Candle
        bar = Candle(datetime(2026, 1, 12), 101, 12345, 105, 99, 100)
        with patch.object(overview, "TInvestMarketDataAdapter") as adapter:
            adapter.return_value.history.return_value = [bar]
            self.assertEqual(overview.chart("SBER")["bars"][0]["volume"], 12345)


    def test_real_model_and_direction_only(self):
        import json
        from investment_analyst.services import overview
        memory = Mock()
        report = dict(horizon=7, signal="HOLD", opinions=[dict(agent="technical", signal="BUY")],
                      execution=dict(events=[
                          dict(role="technical", state="retry", model="first"),
                          dict(role="technical", state="done", model="actual")]))
        memory.db.execute.return_value = [dict(report=json.dumps(report), price=100, final_price=price)
                                          for price in (100, 104)]
        self.assertEqual(overview.ranking(memory), [
            dict(role="technical", model="actual", horizon=7, total=2, correct=1)])

    def test_experiment_totals(self):
        from investment_analyst.services import overview
        from investment_analyst.services import manual
        from investment_analyst.services import paper
        with TemporaryDirectory() as tmp, patch.object(paper, "PATH", Path(tmp)/"test.db"):
            manual.setup()
            self.assertIsNone(overview.experiments()["net"])
            with paper.database() as db:
                db.execute("""INSERT INTO trials(day,state,outcome) VALUES('2026-02-02','closed','{"net":2}')""")
                db.execute("""INSERT INTO manual_items(state,outcome) VALUES('closed','{"net":-1}')""")
                db.execute("""INSERT INTO manual_items(state) VALUES('open')""")
            self.assertEqual(overview.experiments(),dict(profit=100, count=2, net=.5))

    def test_checks_without_credentials(self):
        from investment_analyst.services import overview
        with patch.dict(os.environ, {}, clear=True):
            self.assertFalse(any(overview.connections().values()))

class NeoNewsTests(unittest.TestCase):
    def test_explicit_selection(self):
        from investment_analyst.data import neo
        with patch.object(neo, "research", return_value={"news":[{"id":9}]}) as collect, patch.object(
            feed, "recent", return_value=[{"id":1},{"id":2}]
        ):
            self.assertEqual(neo.selected_news("AMDPERPA",[2]),[{"id":2}])
            self.assertEqual(neo.selected_news("AMDPERPA",[]),[])
            with self.assertRaises(neo.SelectionExpired):
                neo.selected_news("AMDPERPA",[3])
            collect.assert_not_called()
            self.assertEqual(neo.selected_news("AMDPERPA",None),[{"id":9}])

    def test_underlying_aliases(self):
        self.assertTrue(feed.matches("SanDisk results", "SNDKPERPA"))
        self.assertTrue(feed.matches("Advanced Micro Devices", "AMDPERPA"))
        self.assertFalse(feed.matches("AMD reports earnings", "SNDKPERPA"))

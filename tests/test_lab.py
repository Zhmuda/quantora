import json
import os
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

try:
    from fastapi.testclient import TestClient
except (ImportError, RuntimeError):
    raise unittest.SkipTest("Установите web и test")

from investment_analyst.analysis import anomalies
from investment_analyst.services import events
from investment_analyst.services import feed
from investment_analyst.analysis import laboratory
from investment_analyst.data import sources
from investment_analyst import web
from investment_analyst.demo import demo_snapshot
from investment_analyst.data.market import Candle
from investment_analyst.ai.llm import LLMCoordinator
from investment_analyst.ai.openrouter import OpenRouterClient
from test_web import answer


class LabTests(unittest.TestCase):
    def setUp(self):
        path = TemporaryDirectory()
        self.addCleanup(path.cleanup)
        for p in (
            patch.object(feed, "DB", Path(path.name) / "news.db"),
            patch.dict(os.environ, QUANTORA_ADMIN_PASSWORD="test"),
        ):
            p.start()
            self.addCleanup(p.stop)
        web.failures.clear()
        self.client = TestClient(web.app, base_url="http://localhost", headers={"x-trade-ui": "1"})
        self.addCleanup(self.client.close)

    def test_admin_page(self):
        with patch.object(web, "FileResponse", return_value=web.JSONResponse({"page": "app"})) as response:
            self.assertEqual(self.client.get("/admin").status_code, 200)
            response.assert_called_once_with(Path("frontend/dist/index.html"))
        self.assertEqual(self.client.post("/api/admin/collector").status_code, 401)

    def test_admin(self):
        path = "/api/admin/sources"
        self.assertEqual(self.client.post(path).status_code, 401)
        self.client.headers["x-admin-password"] = "test"
        cfg = dict(channels=["@Example", "https://t.me/example"], rss=[], crypto=["BTCUSDPERPA"])
        self.assertEqual(self.client.post(path, json=cfg).status_code, 200)
        self.assertEqual(feed.channels(), ["example"])
        for url in ("https://127.0.0.1/feed", "http://example.com", "https://user:pass@example.com"):
            self.assertEqual(self.client.post(path, json=dict(cfg, rss=[url])).status_code, 400)
        self.assertFalse(self.client.post("/api/admin/collector").json()["config"]["enabled"])
        with patch.object(events, "sync") as sync:
            events.research_tick(web)
            sync.assert_not_called()

    def test_rss(self):
        rss = b"<rss><channel><item><title>SBER</title><link>https://example.org/1</link><pubDate>Fri, 25 Dec 2026 09:00:00 GMT</pubDate></item></channel></rss>"
        atom = b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>SBER</title><link href="https://example.org/1"/><updated>2026-12-25T09:00:00Z</updated></entry></feed>'
        self.assertEqual(sources.parse(rss, "example.org"), sources.parse(atom, "example.org"))
        import httpx

        def respond(req):
            self.assertEqual(req.url.host, "93.184.216.34")
            self.assertEqual(req.headers["host"], "example.org")
            self.assertEqual(req.extensions["sni_hostname"], "example.org")
            return httpx.Response(200, stream=httpx.ByteStream(rss))

        client = httpx.Client(transport=httpx.MockTransport(respond))
        with (
            patch.object(sources, "endpoint", return_value=("example.org", "93.184.216.34")),
            patch.object(httpx, "Client", return_value=client),
        ):
            self.assertEqual(sources.read("https://example.org/rss")[0]["title"], "SBER")
        with self.assertRaises(ValueError):
            sources.parse(b"<!DOCTYPE rss>" + rss, "example.org")

    def test_batch(self):
        ids = feed.archive(
            "SBER", [dict(title="Сбер", url="https://example.org", date=feed.now().isoformat())]
        )
        with patch.object(feed, "gemini", return_value={str(ids[0]): 0.5}) as call:
            self.assertEqual(anomalies.score(["SBER"]), 1)
            self.assertEqual(anomalies.score(["SBER"]), 0)
            self.assertEqual(call.call_count, 1)

    def test_asof(self):
        now = datetime(2026, 12, 25, 23, 59, tzinfo=feed.MSK)
        with feed.database() as db:
            for i in range(21):
                stamp = (now - timedelta(days=i)).isoformat()
                for j in range(3):
                    k = i * 3 + j + 1
                    db.execute(
                        "INSERT INTO articles(id,symbol,published,seen) VALUES(?,?,?,?)",
                        (k, "SBER", stamp, stamp),
                    )
                    db.execute(
                        "INSERT INTO scores VALUES(?,?,?,?,?)",
                        (k, 1 if not i else i % 2, "model", "v1", stamp),
                    )
            row = anomalies.daily(db, "SBER", now.isoformat())
            self.assertEqual(row["z"], 1)
            self.assertEqual(row["days"], 20)
            tomorrow = (now + timedelta(minutes=1)).isoformat()
            self.assertEqual(anomalies.daily(db, "SBER", tomorrow)["n"], 0)
            db.execute("UPDATE scores SET assessed=? WHERE article=1", (tomorrow,))
            self.assertIsNone(anomalies.daily(db, "SBER", now.isoformat())["z"])
            db.execute("UPDATE articles SET seen=? WHERE id=2", (tomorrow,))
            self.assertEqual(anomalies.daily(db, "SBER", now.isoformat())["n"], 1)
        self.assertIsNone(anomalies.z(1, [0] * 20))

    def test_rank(self):
        rows = [dict(group="Акции", price=1, z=z, reason="") for z in [5, 4, 4, 3, 2, 1, 0, -1]]
        anomalies.rank(rows)
        self.assertEqual(
            [r.get("candidate") for r in rows], ["LONG", None, None, None, None, None, "SHORT", "SHORT"]
        )

    def test_scan(self):
        provider = Mock()
        provider.fetch.return_value = Mock()
        with (
            patch.object(anomalies, "index_closes", return_value={}),
            patch.object(
                anomalies, "features", return_value=dict(symbol="SBER", price=12, move=1, volume=1)
            ),
        ):
            snap = anomalies.scan(provider, ["SBER"], [])
        with patch.object(web.accounts, "current", return_value={"login":"reader", "plan":"free"}):
            self.assertEqual(self.client.get("/api/anomalies?key=1").json()["snapshot"], snap)

    def test_next_session(self):
        row = dict(symbol="SBER", group="Акции", price=100, z=2, side="LONG", volume=3, move=0, rsi=50)
        day = datetime(2025, 1, 10, tzinfo=feed.MSK)
        with feed.database() as db:
            data = json.dumps(dict(rows=[row], created=day.isoformat()))
            db.execute("INSERT INTO scans(created,payload) VALUES(?,?)", (day.isoformat(), data))
        provider = Mock()
        provider.history.return_value = [Candle(day + timedelta(days=3), 105, 100, 106, 99, 100)]
        rule = web.Rule(
            start=day.date(),
            side="LONG",
            horizon=7,
            news=True,
            z=1,
            volume=1,
            move=1,
            low=0,
            high=65,
            stop=2,
            target=5,
            fee=0.05,
            slippage=0.05,
            borrow=20,
        )
        with patch.object(laboratory, "index_closes", return_value={"a": 100, "b": 105}):
            report = laboratory.compare(provider, rule)
        self.assertAlmostEqual(report["index"], 5)
        self.assertEqual(report["results"][0]["drawdown"], 0)
        trade = report["trades"][0]
        self.assertEqual(trade["opened"], "2025-01-13")
        self.assertLess(trade["net"], 5)

    def test_pair(self):
        client = OpenRouterClient("test")
        with patch.object(client, "complete_json", side_effect=answer):
            snap = demo_snapshot()
            result = LLMCoordinator(client, rounds=1).evaluate(snap)
            pairs = laboratory.controls(
                client, snap, web.Run(rounds=1), result, dict(regime="Рост", side="LONG", z=2), {}, None
            )
            self.assertEqual(pairs["Дебаты и аномалии"], "BUY")

    def test_collector_limits(self):
        feed.put("collector", dict(enabled=True, interval=60, limit=0))
        with (
            patch.object(events, "sync", return_value={"warnings": []}) as sync,
            patch.object(anomalies, "score") as score,
            patch.object(anomalies, "scan") as scan,
        ):
            events.research_tick(Mock())
            events.research_tick(Mock())
            score.assert_not_called()
            scan.assert_called_once()
            sync.assert_called_once_with(unittest.mock.ANY, events.DEFAULT["symbols"], research_only=True)

    def test_signals_without_prices(self):
        with patch.object(anomalies, "index_closes", return_value={}):
            provider = Mock()
            provider.fetch.side_effect = ValueError()
            row = anomalies.scan(provider, ["SBER"], [])["rows"][0]
            self.assertNotIn("candidate", row)
            self.assertNotIn("price", row)

    def test_agents(self):
        client = OpenRouterClient("test")
        with patch.object(
            client,
            "complete_json",
            return_value=dict(side="SHORT", volume="2", z="off", move="1", reason="test"),
        ):
            rule = laboratory.suggest(client, [dict(group="Акции", symbol="SBER", price=10)])["rule"]
            self.assertFalse(rule["news"])
            self.assertEqual(rule["volume"], 2)
        with patch.object(client, "complete_json", return_value=dict(review="Разбор")):
            self.assertEqual(laboratory.review_errors(client, [dict(thesis="Факт")])["review"], "Разбор")

    def test_sector(self):
        day = datetime(2025, 1, 1, tzinfo=feed.MSK)
        bars = [Candle(day + timedelta(days=i), 100 + i % 7, 25) for i in range(61)]
        reports = [Mock(candles=bars), Mock(candles=bars)]
        rows = [dict(symbol="A"), dict(symbol="B")]
        anomalies.compare_sectors(reports, {"A": "test", "B": "test"}, rows)
        self.assertAlmostEqual(rows[0]["sector_corr"], 0)

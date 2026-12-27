import os
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

try:
    from fastapi.testclient import TestClient
except (ImportError, RuntimeError):
    raise unittest.SkipTest("Установите web и test")

from investment_analyst.analysis import anomalies
from investment_analyst.services import diagnostics
from investment_analyst.analysis import discovery
from investment_analyst.services import feed
from investment_analyst.analysis import intelligence
from investment_analyst.data import tape, research
from investment_analyst.services import events
from investment_analyst import web
from investment_analyst.data.market import Candle
from investment_analyst.data.tinvest import TInvestMarketDataAdapter


class DataDesk(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path=Path(folder.name)
        for mock in (patch.object(feed,"DB",self.path/"news.db"),patch.dict(os.environ,QUANTORA_ADMIN_PASSWORD="secret",TINVEST_TOKEN="test")):
            mock.start()
            self.addCleanup(mock.stop)
        self.api=TestClient(web.app,base_url="http://localhost",headers={"x-trade-ui":"1","x-admin-password":"secret"})
        self.addCleanup(self.api.close)
        web.failures.clear()

    @patch.object(research, "fetch")
    def test_annual_history_and_cache(self, fetch):
        page = """<title>Сбер (SBER)</title><table>
            <tr class="header_row"><td>2024</td><td>2025</td><td>LTM</td></tr>
            <tr field="currency"><td>RUB</td><td>RUB</td><td>RUB</td></tr>
            <tr field="net_operating_income"><td>100</td><td>110</td><td>113</td></tr>
            <tr field="net_income"><td>0</td><td>10</td><td>13</td></tr>
            <tr field="roe"><td>—</td><td>4,5%</td><td>5%</td></tr></table>"""
        fetch.return_value = research.BeautifulSoup(page, "html.parser")
        now = feed.now()
        with patch.object(feed, "now", return_value=now) as clock:
            first = research.report("SBER")
            self.assertEqual(first["report"]["ltm"]["roe"], 5)
            self.assertEqual(first["values"], {"operating_income_growth_pct": 10})
            self.assertEqual(first, research.report("SBER"))
            fetch.assert_called_once()
            for i, profit in enumerate([10, 11, 12, 13], 1):
                clock.return_value = now + timedelta(hours=6*i)
                fetch.return_value = research.BeautifulSoup(
                    page.replace(">10<", f">{profit}<"), "html.parser")
                research.report("SBER")
            self.assertEqual(fetch.call_count, 5)
            clock.return_value += timedelta(hours=7)
            fetch.side_effect = OSError()
            with patch.object(feed, "merge", return_value=([], [])):
                self.assertIsNone(research.collect("SBER")["report"])
        self.api.headers.pop("x-admin-password")
        self.assertEqual(self.api.get("/api/issuers/SBER").status_code, 401)
        self.assertEqual(self.api.post("/api/issuers/SBER").status_code, 401)
        self.assertEqual(self.api.get("/api/issuers").status_code, 401)
        with patch.object(web.accounts, "PATH", self.path / "accounts.db"):
            login = self.api.post("/api/auth/register", json={"login": "reader", "password": "fixture password"})
            self.assertEqual(login.status_code, 200)
            self.assertEqual(self.api.get("/api/issuers").json(), [{"symbol":"SBER", "name":"Сбер"}])
            self.assertEqual(self.api.post("/api/issuers/XPERPA").status_code, 400)
            self.assertEqual(self.api.post("/api/issuers/TEST").status_code, 503)
            self.assertTrue(self.api.post("/api/issuers/SBER").json()["stale"])
            fetch.side_effect = None
            card = self.api.post("/api/issuers/sber").json()
            self.assertTrue(card["bank"])
            self.assertNotIn("stale", card)
            response = self.api.get("/api/issuers/sber")
            self.assertEqual(self.api.get("/api/issuers/TEST").status_code, 404)
        self.assertEqual(response.status_code, 200)
        rows = response.json()["reports"]
        self.assertEqual([r["revision"] for r in rows], [4, 3, 2, 1])
        self.assertEqual([r["metrics"]["net_income"] for r in rows], [13, 12, 11, 0])
        self.assertNotIn("roe", rows[-1]["metrics"])
        self.assertEqual(rows[0]["metrics"]["roe"], 4.5)

    @patch.object(research, "report", side_effect=OSError())
    def test_background_reports(self, report):
        due = {}
        events.refresh_issuer(due)
        report.assert_not_called()
        feed.put("watch", dict(enabled=True, symbols=["XPERPA", "SBER", "GAZP"]))
        events.refresh_issuer(due)
        report.assert_called_once_with("SBER")
        events.refresh_issuer(due)
        events.refresh_issuer(due)
        self.assertEqual(report.call_count, 2)
        report.assert_called_with("GAZP")

    def test_disk_history_and_cache_cleanup(self):
        folder = self.path / "host"
        folder.mkdir()
        old = folder / "quantora-old.tmp"
        fresh = folder / "quantora-new.tmp"
        other = folder / "other.tmp"
        for path in (old, fresh, other):
            path.touch()
        for path in (old, other):
            os.utime(path, (1, 1))
        today = feed.now().date().toordinal()
        feed.put("disk_history", [[today-31, 900], [today-7, 800]])
        with patch.object(diagnostics, "Path", return_value=self.path), \
             patch.object(diagnostics, "disk_usage", return_value=Mock(total=1000, free=700)):
            diagnostics.maintain()
            diagnostics.maintain()
            self.assertEqual(feed.get("disk_history"), [[today-7, 800], [today, 700]])
        self.assertFalse(old.exists())
        self.assertTrue(fresh.exists() and other.exists())
        with patch.object(diagnostics, "disk_usage", return_value=Mock(total=1000, free=700)):
            self.assertEqual(diagnostics.resources()["days"], 49)
            for prior in ([today-6, 800], [today-7, 600], [today-7, 700]):
                feed.put("disk_history", [prior, [today, 700]])
                self.assertIsNone(diagnostics.resources()["days"])

    @patch.dict(os.environ, OPENROUTER_API_KEY="test")
    @patch.object(feed, "client")
    def test_quota_only_exposes_spending(self, client):
        response = client.return_value.__enter__.return_value.get.return_value
        response.raise_for_status.return_value.json.return_value = {
            "data": {"limit": 2, "limit_remaining": 2, "limit_reset": None,
                     "usage_daily": 0, "usage_weekly": 0.00001, "label": "private"}
        }
        result = diagnostics.quota()
        self.assertEqual(result["limit_remaining"], 2)
        self.assertEqual(result["usage_weekly"], 0.00001)
        self.assertIsNone(result["limit_reset"])
        self.assertNotIn("label", result)

    def test_duplicates_and_conflict(self):
        stamp=feed.now()
        with patch.object(feed,"now",return_value=stamp):
            for i,title in enumerate(["Сбер рекомендовал дивиденды","Сбер рекомендовал дивиденды","Сбер направит рекордную сумму на выплаты акционерам","Сбер отменил дивиденды"]):
                feed.archive("SBER",[dict(url=f"https://example.org/{i}",source=str(i),title=title,date=stamp.isoformat())])
            stories=web.stories("SBER")["groups"]
        self.assertEqual(len(stories),2)
        self.assertEqual(len(stories[-1]["links"]),3)
        self.assertEqual(stories[0]["conflict"],stories[-1]["id"])
        self.assertEqual(diagnostics.summary()["counts"]["duplicates"],1)
        with feed.database() as db:
            self.assertEqual(anomalies.daily(db,"SBER",stamp.isoformat())["total"],2)

    def test_reactions_skip_gaps(self):
        start=datetime(2026,1,15,10,30,tzinfo=timezone.utc)
        event=dict(first="a",links=[dict(source=s,seen=start.isoformat()) for s in "ab"])
        bars=[Candle(start.replace(minute=0)+timedelta(hours=i),100+i,10) for i in (0,1,26)]
        a,b=intelligence.ranking([event],bars)
        self.assertAlmostEqual(a["one"],1)
        self.assertIsNone(a["day"])
        self.assertEqual(b["first"],0)

    def test_estimate_once(self):
        body=dict(symbol="SBER",metric="Прибыль",period="2026",estimated=100,unit="млн",source="Тест")
        self.assertEqual(self.api.post("/api/admin/estimate",json=body).status_code,200)
        path="/api/admin/fact/1"
        self.assertEqual(self.api.post(path,json=dict(actual=110)).json()[0]["actual"],110)
        self.assertEqual(self.api.post(path,json=dict(actual=120)).status_code,409)
        self.assertEqual(self.api.post("/api/admin/probe",json=dict(name="http://localhost")).status_code,400)
        self.assertEqual(self.api.post("/api/admin/health",headers={"X-Admin-Password":"wrong"}).status_code,401)

    def test_source_diagnostics(self):
        with self.assertRaises(ValueError):
            feed.fetch_source("SMART-LAB",Mock(side_effect=ValueError("private")))
        item=diagnostics.summary()["sources"][0]
        self.assertEqual(item["error"],"ValueError")
        feed.fetch_source("SMART-LAB",lambda:[1,2])
        item=diagnostics.summary()["sources"][0]
        self.assertEqual(item["day"],2)
        self.assertEqual(item["ok"],1)

    def test_intraday_keeps_times(self):
        client=TInvestMarketDataAdapter(cache_dir=self.path)
        client.instrument=Mock(return_value={"uid":"test"})
        rows=[dict(time=f"2025-01-12T10:0{i}:00Z",isComplete=i<2,volume="5",volumeBuy="3",volumeSell="2",
                   **{k:{"units":"10"} for k in ("open","close","high","low")}) for i in range(3)]
        client._post=Mock(return_value=dict(candles=rows))
        bars=client.history("TEST",date(2025,1,12),date(2025,1,12),"1_MIN")
        self.assertEqual(len(bars),2)
        self.assertEqual(bars[0].volume_delta,1)
        self.assertEqual(client._post.call_args.args[1]["interval"],"CANDLE_INTERVAL_1_MIN")

    def test_flow(self):
        bars=[Candle(feed.now(),100,10,101,99,100,1)]*20+[Candle(feed.now(),100,30,101,99,100,5)]
        row=tape.metrics(dict(bids=[{"price":{"units":"10"},"quantity":3}],asks=[{"price":{"units":"11"},"quantity":1}]),[],bars)
        self.assertEqual(row["imbalance"],50)
        self.assertIn("поглощение",row["signals"][0]["signal"])
        self.assertEqual(row["signals"][0]["delta"],9)
        provider=Mock()
        provider._cached.side_effect=[[dict(expirationDate="2027-03-01",classCode="SPBFUT",basicAsset="TEST",ticker="AB")],
               dict(columns=["SECID","OPENPOSITION","SYSTIME"],data=[["AB",10,"now"]])]
        self.assertEqual(tape.futures_interest(provider,"TEST","2026-12-01"),("AB",10,"now"))

    def test_research_split(self):
        start=date(2025,1,1)
        rule=web.Rule(start=start,side="LONG",news=False,horizon=3,volume=1,z=1,move=10,
                      low=0,high=100,stop=2,target=5,fee=.05,slippage=.05,borrow=20)
        sample={start+timedelta(days=i):{} for i in range(120)}
        self.assertEqual(len(discovery.candidates(rule)),12)
        def compare(provider,rule,*,sample,until,cache):
            self.assertLessEqual(max(sample),until)
            return dict(trades=[dict(net=1)]*12)
        with patch.object(discovery.laboratory,"compare",side_effect=compare) as call:
            rows=discovery.evaluate(Mock(),discovery.candidates(rule),sample)
            self.assertEqual(call.call_count,48)
            self.assertEqual(rows[0]["status"],"Наблюдение")
        with patch.object(discovery,"run") as run:
            discovery.tick(web)
            run.assert_not_called()

    def test_stock_only(self):
        with patch.object(web,"TInvestMarketDataAdapter") as mock:
            mock.return_value.shares.return_value=[dict(ticker="SBER",classCode="TQBR")]
            mock.return_value.neo_contracts.return_value=[dict(ticker="SKIP",assetType="TYPE_INDEX"),
                                                        dict(ticker="AMDperpA",name="AMD",assetType="TYPE_SECURITY")]
            self.assertEqual([r["symbol"] for r in web.universe()["rows"]],["AMDPERPA","SBER"])

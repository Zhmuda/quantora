import os
import time
import unittest
from dataclasses import asdict, replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

try:
    from fastapi.testclient import TestClient
except (ImportError, RuntimeError):
    raise unittest.SkipTest("Установите web и test")

from investment_analyst import web
from investment_analyst.persistence.memory import ForecastMemory
from investment_analyst.demo import demo_snapshot


def answer(model, messages, *, schema):
    fields = schema["properties"]
    if "argument" in fields:
        return dict(argument="Довод", evidence=["Цена"], invalidation="Падение")
    if "checks" in fields:
        return dict(severity="low", data_quality="sufficient", checks=["Объём"], rationale="Данные есть")
    if "conflicts" in fields:
        return dict(conflicts=[])
    if "thesis" in fields:
        return dict(signal="BUY", confidence=.8, thesis="Рост", required_checks=["Цена"])
    return dict(signal="BUY", confidence=.8, rationale="Рост", evidence=["Цена"], risks=[], assumptions=[])


class WebTests(unittest.TestCase):
    def setUp(self):
        web.accounts.attempts.clear()
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "test.db"
        for mock in (patch.dict(os.environ, QUANTORA_ADMIN_PASSWORD="test", OPENROUTER_API_KEY="fake", T_INVEST_SANDBOX_TOKEN="fake", OPENROUTER_PROXY="localhost:80"),
                     patch.object(web, "ForecastMemory", lambda: ForecastMemory(self.path)),
                     patch.object(web.OpenRouterClient, "complete_json", side_effect=answer)):
            self.router = mock.start()
            self.addCleanup(mock.stop)
        self.client = TestClient(web.app, base_url="http://localhost", headers={"x-trade-ui": "1", "x-admin-password":"test"})
        self.addCleanup(self.client.close)
        db = patch.object(web.accounts, "PATH", self.path)
        db.start()
        self.addCleanup(db.stop)
        self.assertEqual(self.client.post("/api/admin/enter").status_code,200)

    def run_job(self, **params):
        if not any(k in params for k in ("snapshot","contract","candidates")):
            params["snapshot"] = dict(asdict(demo_snapshot()),symbol="TEST")
        started = self.client.post("/api/jobs", json=params)
        self.assertEqual(started.status_code, 202)
        for _ in range(100):
            job = self.client.get("/api/jobs/"+started.json()["id"]).json()
            if job["state"] != "running":
                return job
            time.sleep(.01)
        self.fail("Job timed out")

    def test_admin_session(self):
        self.client.cookies.clear()
        self.client.headers.pop("x-admin-password")
        with patch.object(web.accounts, "PATH", self.path):
            with patch.dict(os.environ, QUANTORA_ADMIN_PASSWORD="1234"):
                self.assertEqual(self.client.post("/api/admin/enter", headers={"x-admin-password":"1234"}).status_code,503)
            self.assertEqual(self.client.post("/api/admin/enter", headers={"x-admin-password":"test"}).status_code,200)
            self.assertEqual(self.client.get("/api/config").json()["user"]["plan"], "admin")
            self.client.post("/api/auth/logout")
            self.assertEqual(self.client.get("/api/history").status_code,401)

    def test_auto_analysis_can_be_enabled_and_paused(self):
        with patch.object(web.feed, "DB", self.path.parent / "auto-analysis.db"):
            self.assertFalse(self.client.get("/api/admin/auto-analysis").json()["enabled"])
            self.assertTrue(self.client.post("/api/admin/auto-analysis", json={"enabled":True}).json()["enabled"])
            self.assertTrue(self.client.get("/api/admin/auto-analysis").json()["enabled"])
            self.assertFalse(self.client.post("/api/admin/auto-analysis", json={"enabled":False}).json()["enabled"])

    def test_demo_only(self):
        self.client.cookies.clear()
        self.client.headers.pop("x-admin-password")
        config = self.client.get("/api/config")
        self.assertNotIn("set-cookie", config.headers)
        self.assertEqual(config.json()["user"], {"plan":"guest","login":None})
        self.assertEqual(self.client.post("/api/trial", json={"symbol":"SBER"}).status_code,404)
        self.assertEqual(self.client.post("/api/jobs", json={"snapshot":{"symbol":"SBER"}}).status_code,401)
        self.router.assert_not_called()

    def test_product_metrics(self):
        from datetime import date
        self.client.cookies.clear()
        self.client.headers.pop("x-admin-password")
        self.assertNotEqual(self.client.post("/api/admin/metrics").status_code, 200)
        with patch.object(web.accounts, "quota_day", return_value=date(2026, 1, 1)) as day:
            self.assertEqual(self.client.post("/api/visit?source=telegram").status_code, 200)
            login = "metrics_alice"
            self.assertEqual(self.client.post("/api/auth/register?source=telegram",
                json=dict(login=login, password="test password")).status_code, 200)
            web.metrics.record("start", login)
            web.metrics.record("done", login, usd=.2, elapsed=12)
            web.metrics.record("open", login)
            web.metrics.record("open", login)
            self.client.headers["x-admin-password"] = "test"
            data = self.client.post("/api/admin/metrics").json()
            self.assertEqual(data["channels"]["telegram"], dict(demo=1,register=1,start=1,done=1,open=1))
            self.assertNotIn(login, str(data))
            self.assertEqual(data["unit"], .2)
            web.metrics.record("error", login, missing=1)
            self.assertIsNone(web.metrics.summary()["unit"])
            day.return_value = date(2026, 1, 2)
            self.client.post("/api/visit")
            self.assertIsNone(web.metrics.summary()["cohorts"]["2026-01-01"]["d1"])
            day.return_value = date(2026, 1, 9)
            self.assertEqual(web.metrics.summary()["cohorts"]["2026-01-01"], dict(size=1,d1=1,d7=0,d30=None))

    def test_metrics_job_opened_once(self):
        self.client.cookies.clear()
        self.client.headers.pop("x-admin-password")
        self.client.post("/api/auth/register",json=dict(login="metrics_bob",password="test password"))
        job = self.run_job(snapshot={"symbol":"TEST","pe":12})
        self.assertEqual(job["state"], "done")
        key = next(k for k,j in web.jobs.items() if j["_owner"] == "metrics_bob")
        for _ in range(2):
            self.assertEqual(self.client.post(f"/api/jobs/{key}/opened").status_code, 200)
        for _ in range(100):
            data = web.metrics.summary()
            if data["counts"].get("done"):
                break
            time.sleep(.01)
        self.assertEqual(data["channels"]["direct"],dict(demo=0,register=1,start=1,done=1,open=1))
        self.assertEqual(data["counts"]["open"],1)
        for _ in range(2):
            self.assertEqual(self.client.post(f"/api/jobs/{key}/feedback?useful=true").status_code,200)
        self.assertEqual(web.metrics.summary()["counts"]["helpful"],1)

    def test_user_queue(self):
        from threading import Event
        from concurrent.futures import ThreadPoolExecutor
        release = Event()
        users = ["FIRST", "SECOND", "THIRD"]
        entered = {name: Event() for name in users}

        def run(job, *args):
            entered[job["symbol"]].set()
            release.wait(10)
            job.update(state="error", message="test")

        self.client.cookies.clear()
        self.client.headers.pop("x-admin-password")

        def signup(name):
            response = self.client.post("/api/auth/register", json=dict(login=name,password="test password"))
            self.assertEqual(response.status_code, 200)

        def start(index):
            return self.client.post("/api/jobs",json={"snapshot":{"symbol":users[index],"pe":9}})

        with ThreadPoolExecutor(max_workers=web.MAX_PARALLEL) as pool, patch.object(web, "analysis_pool", pool), patch.object(web, "execute", side_effect=run):
            try:
                signup(users[0])
                first = start(0).json()["id"]
                self.assertTrue(entered[users[0]].wait(2))
                second = start(1).json()["id"]
                self.assertTrue(entered[users[1]].wait(2))
                self.assertNotIn("ahead", self.client.get("/api/jobs/"+second).json())
                self.assertEqual(start(2).status_code,409)
                signup(users[2])
                self.assertEqual(self.client.get("/api/jobs/"+first).status_code,404)
                today = web.accounts.quota_day().isoformat()
                for _ in range(2):
                    web.accounts.consume("third", today)
                third = start(2).json()["id"]
                self.assertEqual(self.client.get("/api/config").json()["user"]["quota"]["remaining"],0)
                self.assertEqual(start(0).status_code,429)
                self.assertEqual(self.client.get("/api/jobs/"+third).json()["ahead"],2)
                self.assertFalse(entered[users[2]].is_set())
            finally:
                release.set()
                pool.shutdown(wait=True)
        self.assertTrue(entered[users[2]].is_set())
        web.accounts.consume("third", "2000-01-01")
        self.assertEqual(self.client.get("/api/config").json()["user"]["quota"]["remaining"],1)
        self.assertEqual(web.metrics.summary()["counts"]["wait"],3)

    def test_auto_sources_keep_manual_pe(self):
        data = dict(values={"pe": 9, "sector_pe": 12}, report_url="https://smart-lab.ru/",
                    report=None, news=[], macro=[])
        with patch.object(web, "collect", return_value=data) as source:
            job = self.run_job(snapshot=dict(symbol="TEST", price=100, pe=7), auto_collect=True)
        source.assert_called_once_with("TEST")
        self.assertEqual(job["state"], "done")
        self.assertEqual(job["report"]["execution"]["score_audit"]["coordinator_signal"], "BUY")
        self.assertIn({"pe":7, "sector_pe":12},[r["metrics"] for r in job["report"]["opinions"]])

    def test_daily_limit(self):
        from datetime import date
        self.client.cookies.clear()
        self.client.headers.pop("x-admin-password")
        alice = {"login":"quota_alice","password":"test password"}
        def remaining():
            return self.client.get("/api/config").json()["user"]["quota"]["remaining"]
        with patch.object(web.accounts,"quota_day",return_value=date(2026,12,31)) as day:
            response = self.client.post("/api/auth/register",json=alice)
            self.assertIn("Max-Age=7776000",response.headers["set-cookie"])
            self.run_job(snapshot={"symbol":"TEST"})
            self.assertEqual(remaining(),3)
            with patch.object(web.OpenRouterClient,"complete_json",side_effect=RuntimeError("OpenRouter HTTP 401")):
                self.assertEqual(self.run_job()["state"],"error")
            self.assertEqual(remaining(),3)
            for n in (2,1,0):
                self.assertEqual(self.run_job(snapshot={"symbol":"TEST","pe":12})["state"],"done")
                self.assertEqual(remaining(),n)
            self.client.post("/api/auth/logout")
            self.client.post("/api/auth/register",json=dict(alice,login="quota_bob"))
            self.assertEqual(remaining(),3)
            self.client.post("/api/auth/login",json=alice)
            self.assertEqual(remaining(),0)
            self.assertEqual(self.client.post("/api/jobs",json={"snapshot":{"symbol":"SBER"}}).status_code,429)
            day.return_value = date(2027,1,1)
            self.assertEqual(remaining(),3)
            self.assertEqual(self.run_job()["state"],"done")
            self.assertEqual(remaining(),2)

    def test_recovery(self):
        self.client.cookies.clear()
        user = dict(login="recover_me", password="not real password")
        post = self.client.post
        registered = post("/api/auth/register", json=user)
        code = registered.json()["recovery_code"]
        self.assertEqual(registered.headers["cache-control"], "no-store")
        with web.accounts.database() as db:
            digest = db.execute("SELECT digest FROM recovery_codes WHERE login=?", (user["login"],)).fetchone()[0]
            self.assertEqual(digest, web.accounts.token_hash(code))
        self.assertEqual(post("/api/auth/recovery-code",json=dict(user,password="another password")).status_code,401)
        active = post("/api/auth/recovery-code",json=user).json()["recovery_code"]
        body = dict(user, password="new test passphrase", code=code)
        self.assertEqual(post("/api/auth/recover",json=body).status_code,400)
        body["code"] = active
        reset = post("/api/auth/recover",json=body)
        self.assertNotEqual(reset.json()["recovery_code"],active)
        self.assertEqual(self.client.get("/api/config").json()["user"]["plan"],"guest")
        self.assertEqual(post("/api/auth/recover",json=body).status_code,400)
        self.assertEqual(post("/api/auth/login",json=user).status_code,401)
        self.assertEqual(post("/api/auth/login",json=dict(user,password=body["password"])).status_code,200)

    def test_support_is_private(self):
        self.client.cookies.clear()
        self.client.headers.pop("x-admin-password")
        self.assertEqual(self.client.get("/api/support").status_code,401)
        post = self.client.post
        user = dict(login="asker", password="not real password")
        post("/api/auth/register", json=user)
        message = dict(message="Need help")
        self.assertEqual(post("/api/support",json={"message":"   "}).status_code,422)
        self.assertEqual(post("/api/support",json=message).status_code,200)
        self.assertEqual(post("/api/support",json=message).status_code,409)
        self.assertNotEqual(post("/api/admin/support").status_code,200)
        post("/api/auth/register", json=dict(user,login="other_user"))
        self.assertEqual(self.client.get("/api/support").json(),{})
        self.client.headers["x-admin-password"]="test"
        ticket = post("/api/admin/support").json()[0]
        answer = dict(ticket=ticket["ticket"],message="Done")
        self.assertEqual(post("/api/admin/support",json=answer).json(),[])
        post("/api/auth/login",json=user)
        self.assertEqual(self.client.get("/api/support").json()["answer"],"Done")
        self.assertEqual(post("/api/support",json=message).status_code,200)
        self.assertEqual(post("/api/admin/support",json=answer).status_code,409)

    def test_accounts(self):
        self.client.cookies.clear()
        self.client.headers.pop("x-admin-password")
        with patch.object(web.accounts, "PATH", self.path), patch.dict(os.environ, QUANTORA_PRO_MODEL="vendor/premium"):
            self.assertEqual(self.client.get("/api/history").status_code, 401)
            self.assertEqual(self.client.post("/api/jobs", json={}).status_code, 401)
            alice = {"login":"alice", "password":"random test phrase"}
            response = self.client.post("/api/auth/register", json=alice)
            self.assertEqual(response.json()["plan"], "free")
            self.assertIn("HttpOnly", response.headers["set-cookie"])
            self.assertEqual(self.client.post("/api/auth/register", json=alice).status_code,409)
            self.assertEqual(self.client.post("/api/jobs", json={"rounds":3}).status_code,403)
            self.assertEqual(self.client.post("/api/events/settings", json={}).status_code,403)
            self.assertNotIn("vendor/premium", self.client.get("/api/config").json()["choices"])
            self.client.headers["x-admin-password"] = "test"
            self.assertNotIn("vendor/premium", self.client.get("/api/config").json()["choices"])
            self.client.headers.pop("x-admin-password")
            models = dict(web.defaults, technical="vendor/premium")
            self.assertEqual(self.client.post("/api/jobs", json={"models":models}).status_code,400)
            plan = {"login":"alice","plan":"pro"}
            self.assertEqual(self.client.post("/api/admin/subscription", json=plan).status_code,401)
            self.assertEqual(self.client.post("/api/admin/subscription", json=plan,
                             headers={"x-admin-password":"test"}).status_code,403)
            self.assertNotIn("vendor/premium", self.client.get("/api/config").json()["choices"])
            job = self.run_job(rounds=2)
            self.assertEqual(job["state"], "done")
            key = list(web.jobs)[-1]
            self.assertEqual(len(self.client.get("/api/history").json()["forecasts"]),1)
            old = self.client.cookies.get(web.accounts.cookie())
            self.client.post("/api/auth/logout")
            self.client.cookies.set(web.accounts.cookie(),old)
            self.assertEqual(self.client.get("/api/history").status_code,401)
            self.client.cookies.clear()
            self.client.post("/api/auth/register",json=dict(alice,login="bob"))
            self.assertEqual(self.client.get("/api/history").json()["forecasts"],[])
            self.assertEqual(self.client.get("/api/history/1").status_code,404)
            self.assertEqual(self.client.get("/api/jobs/"+key).status_code,404)
            self.assertEqual(self.client.post("/api/auth/login",json=alice).json()["plan"],"free")
            self.assertEqual(self.client.get("/api/history/1").status_code,200)

    def test_default_and_fallback(self):
        self.assertEqual(web.defaults["bear"], "particle-ai/particle-1:free")
        def retry(*args, **kwargs):
            if self.router.call_count in (2, 3):
                raise RuntimeError("OpenRouter HTTP 504")
            return answer(*args, **kwargs)
        self.router.side_effect = retry
        with patch("investment_analyst.ai.llm.time.sleep"):
            job = self.run_job(models=dict(web.defaults, technical="liquid/lfm-3-1.7b:free"))
        self.assertEqual(job["state"], "done")
        self.assertEqual(job["total"], 10)
        self.assertEqual(len(job["events"]), 12)
        self.assertEqual(job["events"][0]["model"], "liquid/lfm-3-1.7b:free")
        self.assertEqual(job["events"][2]["model"], job["events"][0]["model"])
        self.assertEqual(job["events"][3]["model"], "openrouter/free")
        self.assertTrue(self.path.exists())
        self.assertEqual(job["report"]["execution"]["snapshot"]["symbol"], "TEST")
        self.assertIn("model_cost_usd", job["report"]["execution"])

    def test_contract(self):
        from dataclasses import replace
        self.assertEqual(self.client.post("/api/jobs",json={}).status_code,400)
        self.assertEqual(self.client.post("/api/jobs",json={"contract":"AMD"}).status_code,400)
        sample = replace(demo_snapshot(),symbol="AMDPERPA", news_items=(), news_sentiment=None,
                         pe=None,sector_pe=None,revenue_growth_pct=None,debt_to_equity=None,
                         market_context='{"type":"SPBDMFUT","IMOEX_20_sessions":null}')
        with patch.object(web.neo,"prepare",return_value=sample) as prepare:
            job = self.run_job(contract="AMDperpA",rounds=2,news_ids=[])
        prepare.assert_called_once_with("AMDPERPA",news_ids=[])
        self.assertEqual(job["state"],"done")
        self.assertEqual(job["total"],9)
        self.assertEqual(len(job["report"]["debate"]),4)
        self.assertEqual(self.client.get("/api/history").json()["forecasts"][0]["symbol"],"AMDPERPA")
        for call in self.router.call_args_list:
            self.assertIn("SPBDMFUT",call.args[1][0]["content"])

    def test_unknown_ticker(self):
        with patch.object(web.TInvestMarketDataAdapter, "fetch", side_effect=web.UnknownTicker()):
            for ticker in ["UNKNOWN","UNKNOWNPERPA"]:
                r = self.client.get("/api/quotes/"+ticker)
                self.assertEqual(r.status_code,404)
                self.assertEqual(r.json()["detail"],"По данному тикеру ничего не нашлось.")

    def test_journal(self):
        snapshot = dict(asdict(demo_snapshot()), symbol="TEST")
        job = self.run_job(snapshot=snapshot, rounds=0)
        self.assertEqual(job["total"], 5)
        self.assertEqual(self.client.get("/api/history/1").json()["execution"]["events"], job["events"])
        self.assertEqual(self.client.post("/api/history/1", json={"price":123}).status_code, 400)
        summary = self.client.get("/api/history").json()
        self.assertEqual(summary["evaluated"], 0)
        self.assertEqual(summary["forecasts"][0]["confidence"], .8)
        self.assertIsNone(summary["forecasts"][0]["risk"])
        self.run_job(snapshot=snapshot, rounds=2)
        latest = self.client.get("/api/history").json()["forecasts"][0]
        self.assertEqual(latest["risk"], "low")
        self.assertEqual(latest["profile_signals"], dict(conservative="BUY", balanced="BUY", aggressive="BUY"))
        self.assertEqual(len(self.client.get("/api/history").json()["forecasts"]), 2)
        self.assertNotIn("report", latest)

    def test_rejected(self):
        for params in (dict(rounds=4), dict(models=dict(web.defaults, bull="paid")), dict(snapshot={})):
            self.assertGreaterEqual(self.client.post("/api/jobs", json=params).status_code, 400)
        self.router.assert_not_called()
        self.router.side_effect = RuntimeError("OpenRouter HTTP 401")
        self.assertEqual(self.run_job()["state"], "error")
        self.assertEqual(self.router.call_count, 1)

    def test_optional_snapshot(self):
        job = self.run_job(snapshot={"symbol": "TEST"})
        self.assertEqual(job["report"]["signal"], "HOLD")
        self.router.assert_not_called()
        job = self.run_job(snapshot={"symbol": "TEST", "revenue_growth_pct": 0}, rounds=0)
        self.assertEqual(job["state"], "done")
        self.assertNotIn("forecast_id", job["report"])
        self.assertEqual(job["report"]["opinions"][0]["metrics"], {"revenue_growth_pct": 0})
        for invalid in ({"price": 0}, {"rsi14": 101}):
            self.assertEqual(self.client.post("/api/jobs", json={"snapshot": {"symbol": "TEST", **invalid}}).status_code, 422)

    def test_adaptive_research(self):
        calls = []
        def delegate(model, messages, *, schema):
            result = answer(model, messages, schema=schema)
            if "requests" in schema["properties"]:
                result["requests"] = [{"agent": "fundamental", "question": "Какой P/E?"},
                                      {"agent": "news", "question": "Новости?"}]
            calls.append(messages[1]["content"])
            return result

        self.router.side_effect = delegate
        data = dict(values={"pe": 9, "sector_pe": 12}, report_url="https://smart-lab.ru/", report=None,
                    news=[dict(title="Прибыль", date="2026", url="https://smart-lab.ru/1")])
        with patch.object(web, "collect", return_value=data) as source:
            job = self.run_job(snapshot=dict(symbol="TEST", price=100, pe=7), adaptive=True, rounds=2)
        source.assert_called_once_with("TEST")
        self.assertEqual(job["state"], "done")
        report = job["report"]
        self.assertEqual(len(report["execution"]["research"]), 2)
        self.assertEqual(report["opinions"][1]["metrics"], {"pe": 7, "sector_pe": 12})
        self.assertIn("Какой P/E?", calls[-4])
        self.assertIn("Прибыль", calls[-4])
        self.assertEqual(report["execution"]["profile"], "balanced")
        self.assertEqual(self.client.post("/api/jobs", json={"profile":"unknown"}).status_code, 422)

    def test_economy_access_and_cache(self):
        from investment_analyst.services import feed
        from datetime import timedelta
        stamp = feed.now()
        with patch.object(feed, "DB", self.path.with_name("market.db")), \
             patch.object(feed, "now", return_value=stamp) as clock, \
             patch.object(web.economy, "download") as download:
            download.return_value = [{"date":"2025-12-19", "value":10.0}]
            url = "/api/economy/rate"
            first = self.client.get(url).json()
            self.assertFalse(first["stale"])
            self.assertEqual(self.client.get(url).json(), first)
            download.assert_called_once_with("rate")
            clock.return_value = stamp + timedelta(hours=1)
            download.side_effect = ValueError()
            stale = self.client.get(url).json()
            self.assertTrue(stale["stale"])
            self.assertEqual(stale["checked"], first["checked"])
            self.assertEqual(stale["rows"], first["rows"])
            self.assertEqual(self.client.get(url).json(), stale)
            self.assertEqual(download.call_count, 2)
            self.assertEqual(self.client.get("/api/economy/fx").json()["rows"], [])
            self.assertEqual(self.client.get("/api/economy/other").status_code, 404)
            self.client.cookies.clear()
            self.assertEqual(self.client.get(url).status_code, 401)

    def test_corporate_calendar(self):
        from investment_analyst.services import feed
        from datetime import datetime, timezone
        row = """<tr><td>12.01.2026</td><td></td><td>
          <a href="/forum/TEST">TEST: Совет директоров</a></td></tr>"""
        html = """<table class="trades-table events"><tr><th>Дата</th><th>Страна</th>
          <th>Описание</th></tr>""" + row * 2 + row.replace("12.", "11.") + row.replace("/forum/", "/blog/") + "</table>"
        events = web.economy.parse("events", html)
        self.assertEqual(len(events), 2)
        with patch.object(feed, "DB", self.path.with_name("calendar.db")), \
             patch.object(feed, "now", return_value=datetime(2026, 1, 12, tzinfo=timezone.utc)), \
             patch.object(web.economy, "download", return_value=events):
            self.assertEqual(self.client.get("/api/economy/events").json()["rows"],
                             [dict(symbol="TEST", date="2026-01-12", title="Совет директоров")])

    def test_economy_tables(self):
        parse = web.economy.parse
        def table(headers, cells, kind="data"):
            return (f'<table class="{kind}"><thead><tr>' + "".join(f"<th>{h}</th>" for h in headers)
                    + '</tr></thead><tbody><tr class="dividend_approved">'
                    + "".join(f"<td>{v}</td>" for v in cells) + "</tr></tbody></table>")
        rate = table(["Дата","Ставка"],["01.12.2025","13,50"])
        self.assertEqual(parse("rate", rate), [{"date":"2025-12-01","value":13.5}])
        with self.assertRaises(ValueError):
            parse("rate", rate.replace("Ставка","Цена"))
        inflation = table(["Дата","Ставка","Инфляция, % г/г"],["10.2025","15","7,1"])
        self.assertEqual(parse("inflation", inflation), [{"date":"2025-10","value":7.1}])
        fx = '<input data-default-value="01.12.2025">' + table(
            ["код","Букв. код","Единиц","Валюта","Курс"],["156","CNY","10","юань","121,5"])
        self.assertEqual(parse("fx", fx)[0]["value"], 12.15)
        curve = table(["Дата","Срок до погашения, лет","0,25","5"],["02.12.2025","0","11,10"])
        self.assertEqual([r["value"] for r in parse("curve", curve)], [0, 11.1])
        dividends = table(["","Тикер","","Дивиденд, руб","","","","Дата закрытия реестра",""],
                          ["","TEST","2025","0,0123","","","01.12.2025","02.12.2025",""],"trades-table")
        item = parse("dividends", dividends)[0]
        self.assertEqual((item["record"], item["amount"], item["recommended"]), ("2025-12-02",0.0123,True))
        self.assertFalse(parse("dividends", dividends.replace("0,0123","0,0123 (П)"))[0]["recommended"])

    def test_excerpts_in_analysis(self):
        from investment_analyst.services import feed
        note = dict(symbol="TEST", year=2024, source="https://example.org/annual", page=9,
                    body="Чистая прибыль выросла.")
        admin = "/api/admin/excerpts/TEST"
        url = "/api/issuers/TEST/evidence"
        with patch.object(feed, "DB", self.path.with_name("events.db")):
            for bad in [dict(page=0), dict(source="http://example.org"), dict(symbol="OTHER"),
                        dict(body=" "), dict(source="https://user:password@example.org")]:
                self.assertIn(self.client.post(admin, json={**note, **bad}).status_code, (400, 422))
            for _ in range(2):
                self.assertEqual(len(self.client.post(admin, json=note).json()), 1)
            self.assertEqual(self.client.get(url, params={"q":"прибыль 2024"}).json()[0]["page"], 9)
            self.assertFalse(self.client.get(url, params={"q":"2023"}).json())
            self.assertFalse(self.client.get("/api/issuers/OTHER/evidence").json())
            job = self.run_job(snapshot=dict(symbol="TEST", pe=7, price=100), rounds=0)
            self.assertEqual(job["state"], "done")
            self.assertEqual(job["report"]["execution"]["report_evidence"][0]["body"], note["body"])
            prompts = [c.args[1][1]["content"] for c in self.router.call_args_list]
            self.assertEqual(sum(note["body"] in prompt for prompt in prompts), 1)
            self.assertEqual(len(prompts), 4)
            self.assertEqual(self.client.post(admin, json=dict(note, remove=True)).json(), [])
            self.client.headers.pop("x-admin-password")
            self.assertEqual(self.client.post(admin, json=note).status_code, 401)
            self.client.cookies.clear()
            self.assertEqual(self.client.get(url).status_code, 401)

    def test_bank_without_sentiment(self):
        data = dict(asdict(demo_snapshot()), symbol="TEST", news_sentiment=None,
                    operating_income_growth_pct=7, revenue_growth_pct=None,
                    debt_to_equity=None, financial_context="МСФО 2025")
        result = self.run_job(snapshot=data)
        self.assertEqual(result["state"], "done")
        fund = self.router.call_args_list[2].args[1][1]["content"]
        self.assertIn("МСФО 2025", fund)
        self.assertNotIn("debt_to_equity", fund)

    def test_sources(self):
        from investment_analyst.data.research import financials, headlines, sector_pe, MSK
        from datetime import datetime
        from bs4 import BeautifulSoup
        news = BeautifulSoup('<ul class="temp_headers"><li>31/12 <a href="/blog/1.php">Тест</a></li>'
                             '<li>31/12 <a href="/blog/2.php">Тест</a></li>'
                             '<li>11/11 <a href="/blog/3.php">Архив</a></li></ul>', "html.parser")
        items = headlines(news, datetime(2026, 1, 1, tzinfo=MSK))
        self.assertEqual([i["date"] for i in items], ["2025-12-31"])
        rows = {"revenue": ["100","110","130"], "debt":["","","5"], "net_assets":["","","20"],
                "p_e":["","","4,5"],"currency":["RUB"]*3}
        page = '<title>Тест (TEST)</title><table><tr class="header_row"><td>2024</td><td>2025</td><td>LTM</td></tr>'
        for k, vals in rows.items():
            page += f'<tr field="{k}">'+''.join(f'<td>{v}</td>' for v in vals)+'</tr>'
        metrics, _ = financials(BeautifulSoup(page+'</table>', "html.parser"), "TEST")
        self.assertEqual(metrics, dict(pe=4.5,revenue_growth_pct=10,debt_to_equity=.25))
        table = '<table><tr><th>Тикер</th><th>P/E</th><th>отчет</th></tr>'
        for k,v in zip(["TEST","A","B","C","D"],[7,3,4,9,-10]):
            table += f'<tr><td>{k}</td><td>{v}</td><td>LTM-МСФО</td></tr>'
        self.assertEqual(sector_pe(BeautifulSoup(table+"</table>", "html.parser"), "TEST"), (4,3))

    def test_queue_and_horizons(self):
        from dataclasses import replace
        from datetime import date
        with patch.object(web, "prepare", side_effect=[
                ValueError("Сигнал изменился"),
                (replace(demo_snapshot(), symbol="TEST"), {"side": "LONG", "target": 130})]):
            job = self.run_job(candidates=[dict(symbol="OLD", side="SHORT"), dict(symbol="TEST", side="LONG")],
                               rounds=2, horizon=7)
        self.assertEqual([child["state"] for child in job["queue"]], ["error", "done"])
        self.assertEqual(len(job["queue"][1]["report"]["debate"]), 4)
        self.assertEqual(self.router.call_count, 10)
        for call in self.router.call_args_list:
            self.assertIn("днях — 7.", call.args[1][0]["content"])
        self.assertIn("scenario_to_challenge", self.router.call_args_list[-1].args[1][1]["content"])
        with ForecastMemory(self.path) as memory:
            item = memory.summary()["forecasts"][0]
            self.assertEqual((date.fromisoformat(item["due"])-date.fromisoformat(item["created"])).days, 7)
            self.assertEqual(memory.report(1)["horizon"], 7)
        self.assertEqual(self.client.post("/api/jobs", json={"horizon": 8}).status_code, 422)
        for h in [3,14,30,90]:
            self.assertEqual(self.run_job(horizon=h)["report"]["horizon"], h)

    def test_manual_experiments_keep_pause(self):
        from dataclasses import replace
        from datetime import timedelta
        from investment_analyst.services import manual
        from investment_analyst.services import paper
        from investment_analyst.data.market import Candle
        with patch.object(paper,"PATH",self.path.with_name("manual.db")):
            manual.setup()
            paper.configure(True)
            paper.configure(False)
            picks = [dict(symbol="SBER",side="LONG"),dict(symbol="GAZP",side="SHORT")]
            self.assertEqual(self.client.post("/api/experiments",json={"picks":picks*2}).status_code,400)
            def prepare(pick,horizon,manual_run):
                self.assertTrue(manual_run)
                if pick.symbol=="GAZP":
                    raise ValueError("Нет новостей или МСФО")
                return replace(demo_snapshot(),symbol=pick.symbol),dict(
                    price=118,symbol=pick.symbol,side=pick.side,score=1,horizon=horizon,target=125,stop=110)
            with patch.object(web,"prepare",side_effect=prepare):
                for _ in range(2):
                    response = self.client.post("/api/experiments",json=dict(name="TEST",picks=picks))
                    self.assertEqual(response.status_code,202)
                    for _ in range(200):
                        if not web.paper_running:
                            break
                        time.sleep(.01)
                    self.assertFalse(web.paper_running)
            data = self.client.get("/api/experiments").json()
            self.assertEqual(len(data),2)
            self.assertEqual([i["state"] for i in data[0]["items"]],["pending","error"])
            self.assertEqual(self.client.get("/api/experiments/items/1").json()["signal"],"BUY")
            self.assertFalse(paper.enabled())
            self.assertEqual(paper.summary()["items"],[])
            t = paper.now()+timedelta(days=1)
            with patch.object(manual,"TInvestMarketDataAdapter") as adapter:
                adapter.return_value.history.return_value = [Candle(t,124,100,126,117,118)]
                manual.reconcile(t+timedelta(days=1))
                self.assertEqual(manual.runs()[0]["items"][0]["outcome"]["reason"],"target")
            self.assertFalse(paper.enabled())

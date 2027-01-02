import os
import io
import json
import unittest
from dataclasses import replace
from unittest.mock import patch
from urllib.error import HTTPError

from investment_analyst.demo import demo_snapshot
from investment_analyst.ai.llm import LLMCoordinator
from investment_analyst.domain.models import Signal
from investment_analyst.ai.openrouter import OpenRouterClient, OpenRouterModels


OP = dict(signal="BUY", confidence=0.8, rationale="Рост", evidence=["Факт"],
          risks=[], assumptions=[])
FINAL = dict(signal="BUY", confidence=0.7, thesis="Рост", required_checks=["Цена"])
CONFLICT = dict(topic="Цена", agents=["technical", "news"], description="Расхождение",
                question="Проверить?", severity="high")


def response(data):
    content = data if isinstance(data, str) else json.dumps(data)
    return io.BytesIO(json.dumps({"choices": [{"finish_reason": "stop",
                                               "message": {"content": content}}]}).encode())


class LLMTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("OPENROUTER_PROXY", None)
        self.client = OpenRouterClient("test", OpenRouterModels.automatic())
        self.team = LLMCoordinator(self.client)
        mock = patch("investment_analyst.ai.openrouter.urlopen")
        self.http = mock.start()
        self.addCleanup(mock.stop)

    def run_team(self, review=None, final=FINAL):
        self.http.side_effect = [response(x) for x in
                                 (OP, OP, OP, review or {"conflicts": []}, final)]
        return self.team.evaluate(demo_snapshot())

    def test_five_requests(self):
        result = self.run_team()
        self.assertEqual(result.signal, Signal.BUY)
        self.assertAlmostEqual(result.score, 0.8)
        self.assertAlmostEqual(self.team.score_audit["weighted_score"], 0.8)
        self.assertEqual(self.team.score_audit["score_direction"], "BUY")
        self.assertEqual(self.team.score_audit["coordinator_signal"], "BUY")
        self.assertTrue(all(check["passed"] for check in self.team.score_audit["checks"] if check["required"]))
        bodies = [json.loads(call.args[0].data) for call in self.http.call_args_list]
        self.assertEqual(len(bodies), 5)
        for body in bodies:
            self.assertEqual(body["model"], "openrouter/free")
            self.assertTrue(body["response_format"]["json_schema"]["strict"])
            self.assertEqual(body["provider"]["max_price"]["completion"], 0)
        self.assertNotIn("news_items", bodies[0]["messages"][1]["content"])
        self.assertIn("news_items", bodies[1]["messages"][1]["content"])
        self.assertEqual(len(result.opinions), 3)

    def test_invalid_opinion(self):
        for bad in ("junk", [], dict(OP, extra=True), dict(OP, confidence=True),
                    dict(OP, confidence=1.1), dict(OP, signal="WAIT"), dict(OP, evidence=[])):
            self.http.side_effect = [response(bad)]
            result = self.team.evaluate(demo_snapshot())
            self.assertEqual((result.signal, result.confidence), (Signal.HOLD, 0))
            self.assertIn("technical", result.thesis)

    def test_conflict_guard(self):
        result = self.run_team({"conflicts": [CONFLICT]})
        self.assertEqual(result.signal, Signal.HOLD)
        self.assertEqual(result.conflicts[0].severity, "high")
        self.assertIn("coordinator", result.thesis)
        self.assertIn("противоречие высокого приоритета", result.thesis)
        self.assertEqual(self.team.score_audit["high_conflicts"], ["Цена"])
        self.assertFalse(self.team.score_audit["checks"][2]["passed"])

    def test_rejected_direction_explains_score_mismatch(self):
        result = self.run_team(final=dict(FINAL, signal="SELL"))
        self.assertTrue(self.team.failed)
        self.assertIn("score +0.800 не достигает порога 0.10 в пользу SELL", result.thesis)

    def test_moderate_directional_score_is_not_forced_to_hold(self):
        balanced = dict(OP, signal="HOLD", confidence=.6)
        self.http.side_effect = [response(x) for x in
                                 (OP, balanced, balanced, {"conflicts": []}, FINAL)]
        result = self.team.evaluate(demo_snapshot())
        self.assertEqual(result.signal, Signal.BUY)
        self.assertGreaterEqual(result.score, .10)
        coordinator_prompt = json.loads(self.http.call_args_list[-1].args[0].data)["messages"][0]["content"]
        self.assertIn("модуле score от 0.10", coordinator_prompt)

    def test_aggressive_uses_supported_direction_when_coordinator_abstains(self):
        neutral = dict(OP, signal="HOLD", confidence=.6)
        turn = dict(argument="Факт за рост", evidence=["Подтверждённый факт"], invalidation="Отмена факта")
        risk = dict(severity="high", data_quality="sufficient", rationale="Высокая волатильность", checks=["Проверить цену"])
        self.http.side_effect = [response(x) for x in
                                 (OP, neutral, neutral, {"conflicts": []}, turn, turn, risk,
                                  dict(FINAL, signal="HOLD", confidence=0))]
        team = LLMCoordinator(self.client, rounds=1, profile="aggressive")
        result = team.evaluate(demo_snapshot())
        self.assertEqual(result.signal, Signal.BUY)
        self.assertGreater(result.confidence, 0)
        self.assertIn("Координатор воздержался", result.thesis)
        self.assertEqual(team.profile_signals,
                         dict(conservative="HOLD", balanced="HOLD", aggressive="BUY"))

    def test_bad_critic(self):
        result = self.run_team({"conflicts": [dict(CONFLICT, agents=["unknown"])]})
        self.assertIn("critic", result.thesis)
        self.assertEqual(self.http.call_count, 4)

    def test_rate_limit(self):
        self.http.side_effect = HTTPError("url", 429, "secret", {}, None)
        result = self.team.evaluate(demo_snapshot())
        self.assertIn("429", result.thesis)
        self.assertNotIn("secret", result.thesis)
        self.assertEqual(result.signal, Signal.HOLD)

    def test_paid_model_blocked(self):
        with self.assertRaises(ValueError):
            self.client.complete("paid/model", [])
        self.http.assert_not_called()

    def test_missing_data(self):
        self.http.side_effect = [response(x) for x in (OP, OP, {"conflicts": []}, FINAL)]
        result = self.team.evaluate(replace(demo_snapshot(), news_items=(), news_sentiment=None))
        self.assertFalse(self.team.failed)
        self.assertEqual([o.agent for o in result.opinions], ["technical", "fundamental"])

    def test_profiles(self):
        turn = dict(argument="A", evidence=["B"], invalidation="C")
        for profile, severity, quality, expected in [
            ("conservative", "medium", None, Signal.HOLD),
            ("balanced", "medium", None, Signal.BUY),
            ("balanced", "high", None, Signal.HOLD),
            ("aggressive", "high", "sufficient", Signal.BUY),
            ("aggressive", "high", "critical", Signal.HOLD),
        ]:
            risk = dict(severity=severity, rationale="Риск", checks=["Цена"])
            risk["data_quality"] = quality or "sufficient"
            self.http.side_effect = [response(x) for x in
                                     (OP, OP, OP, {"conflicts": []}, turn, turn, risk, FINAL)]
            team = LLMCoordinator(self.client, rounds=1, profile=profile)
            result = team.evaluate(demo_snapshot())
            self.assertFalse(team.failed)
            self.assertEqual(result.signal, expected)
            self.assertEqual(bool(team.block), expected == Signal.HOLD)

    def test_research(self):
        turn = dict(argument="A", evidence=["B"], invalidation="C")
        risk = dict(severity="high", data_quality="sufficient", rationale="Риск", checks=["Проверка"])
        self.http.side_effect = [response(x) for x in
                                 (OP, OP, OP, {"conflicts": []}, turn, turn, turn, turn, risk, FINAL)]
        team = LLMCoordinator(self.client, rounds=2)
        result = team.evaluate(demo_snapshot())
        self.assertFalse(team.failed)
        self.assertEqual(result.signal, Signal.HOLD)
        self.assertEqual([t.side for t in result.debate], ["bull", "bear"] * 2)
        self.assertEqual(result.risk.severity, "high")
        self.assertEqual(self.http.call_count, 10)
        self.assertEqual(team.profile_signals, dict(conservative="HOLD", balanced="HOLD", aggressive="BUY"))
        def context(index):
            messages = json.loads(self.http.call_args_list[index].args[0].data)["messages"]
            return json.loads(messages[1]["content"])
        self.assertEqual(len(context(5)["debate"]), 1)
        self.assertEqual(len(context(8)["debate"]), 4)
        self.assertEqual(context(9)["risk"], risk)

    @patch("investment_analyst.ai.openrouter.HTTPSConnection")
    def test_proxy(self, connection):
        os.environ["OPENROUTER_PROXY"] = "user:pass@localhost:8123"
        client = OpenRouterClient("test")
        tunnel = connection.return_value
        reply = response(OP)
        reply.status = 200
        tunnel.getresponse.return_value = reply
        self.assertEqual(client.complete_json("openrouter/free", []), OP)
        self.assertEqual(tunnel.set_tunnel.call_args.args, ("openrouter.ai", 443))
        self.assertEqual(list(tunnel.set_tunnel.call_args.kwargs["headers"]), ["Proxy-Authorization"])
        self.assertNotIn("proxy-authorization", str(tunnel.request.call_args).lower())
        tunnel.request.side_effect = OSError("private")
        with self.assertRaisesRegex(RuntimeError, "прокси"):
            client.complete_json("openrouter/free", [])
        self.http.assert_not_called()

import os
import unittest

from investment_analyst.ai.openrouter import OpenRouterClient, OpenRouterModels


class OpenRouterTests(unittest.TestCase):
    def test_model_assignment(self) -> None:
        models = OpenRouterModels()
        self.assertIn(":free", models.technical)
        self.assertIn("glm-5.3", models.fundamental)
        self.assertIn("intellect-4", models.critic)

    def test_client_requires_environment_key(self) -> None:
        previous = os.environ.pop("OPENROUTER_API_KEY", None)
        try:
            with self.assertRaises(ValueError):
                OpenRouterClient()
        finally:
            if previous is not None:
                os.environ["OPENROUTER_API_KEY"] = previous

    def test_client_rejects_paid_models_even_when_configured(self) -> None:
        client = OpenRouterClient("test")
        with self.assertRaisesRegex(ValueError, "только бесплатные"):
            client.complete("vendor/paid-model", [])


if __name__ == "__main__":
    unittest.main()

import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from investment_analyst.env import load_openrouter_env


class EnvTests(unittest.TestCase):
    @patch.dict(os.environ, {"OPENROUTER_API_KEY": "original"}, clear=True)
    def test_local_settings(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / ".env"
            load_openrouter_env(path)
            path.write_text('OPENROUTER_API_KEY=second\nexport OPENROUTER_PROXY="u:p@localhost:8000"\nOTHER=ignored')
            load_openrouter_env(path)
            self.assertEqual(os.environ["OPENROUTER_API_KEY"], "original")
            self.assertEqual(os.environ["OPENROUTER_PROXY"], "u:p@localhost:8000")
            self.assertNotIn("OTHER", os.environ)

    @patch.dict(os.environ, {}, clear=True)
    def test_sandbox_isolation(self):
        from investment_analyst.env import load_sandbox_env
        from investment_analyst.data.tinvest import TInvestMarketDataAdapter
        with TemporaryDirectory() as folder:
            path = Path(folder) / ".env"
            path.write_text("T_INVEST_SANDBOX_TOKEN=sandbox\nTINVEST_TOKEN=ignored")
            load_sandbox_env(path)
            self.assertEqual(TInvestMarketDataAdapter().token, "sandbox")
            with self.assertRaises(ValueError):
                TInvestMarketDataAdapter(production=True)

    @patch.dict(os.environ, {}, clear=True)
    def test_production_token_is_loaded_separately(self):
        from investment_analyst.env import load_tinvest_env
        from investment_analyst.data.tinvest import TInvestMarketDataAdapter
        with TemporaryDirectory() as folder:
            path = Path(folder) / ".env"
            path.write_text("TINVEST_TOKEN=production\nT_INVEST_SANDBOX_TOKEN=sandbox")
            load_tinvest_env(path)
            self.assertEqual(TInvestMarketDataAdapter(production=True).token, "production")
            self.assertEqual(TInvestMarketDataAdapter().token, "production")

"""Load project settings without executing shell code."""
import os
from pathlib import Path


def load_openrouter_env(path=Path(".env")):
    _load(path, {"OPENROUTER_API_KEY", "OPENROUTER_PROXY"})


def load_sandbox_env(path=Path(".env")):
    _load(path, {"T_INVEST_SANDBOX_TOKEN"})


def load_tinvest_env(path=Path(".env")):
    _load(path, {"TINVEST_TOKEN"})


def _load(path, keys):
    try:
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except FileNotFoundError:
        return
    for line in lines:
        key, _, value = line.strip().removeprefix("export ").partition("=")
        key, value = key.strip(), value.strip()
        if key not in keys:
            continue
        if len(value) >= 2 and value[0] in ("'", '"') and value[-1] == value[0]:
            value = value[1:-1]
        if value:
            os.environ.setdefault(key, value)


def load_news_env():
    keys = {"NEWSAPI_KEY", "GEMINI_API_KEY", "GEMINI_MODEL", "NEWS_TELEGRAM_CHANNELS",
            }
    _load(Path(".env"), keys | {"CONTOUR_NEWS_PROXY", "CONTOUR_NEWS_BOT_ENV", "CONTOUR_NOTIFY_TOKEN",
                                "CONTOUR_NOTIFY_CHAT","OPENROUTER_PROXY"})
    source = os.getenv("CONTOUR_NEWS_BOT_ENV", "../tinkoff_news_bot/.env")
    if source != "off":
        try:
            _load(Path(source), keys)
        except (OSError, UnicodeError):
            pass

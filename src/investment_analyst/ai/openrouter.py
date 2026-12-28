"""Small OpenRouter adapter with no secret stored in the repository."""

from __future__ import annotations

import base64
import json
import os
from dataclasses import dataclass, fields
from urllib.error import HTTPError
from http.client import HTTPException, HTTPSConnection
from urllib.parse import unquote, urlsplit
from urllib.request import Request, urlopen


@dataclass(frozen=True)
class OpenRouterModels:
    technical: str = "nvidia/nemotron-3.5-super-vl:free"
    news: str = "nvidia/nemotron-3.5-super-vl:free"
    fundamental: str = "z-ai/glm-5.3:free"
    critic: str = "prime-intellect/intellect-4:free"
    coordinator: str = "nvidia/nemotron-3-ultra-550b-a55b:free"
    bull: str = "openrouter/free"
    bear: str = "openrouter/free"
    risk: str = "openrouter/free"
    macro: str = "nvidia/nemotron-3.5-super-vl:free"


    @classmethod
    def balanced(cls):
        particle = "particle-ai/particle-1:free"
        nvidia = cls().technical
        return cls(nvidia, nvidia, nvidia, particle, nvidia, nvidia, particle, particle)

    @classmethod
    def automatic(cls):
        return cls(**{field.name: "openrouter/free" for field in fields(cls)})


class OpenRouterClient:
    """OpenAI-compatible client using only the Python standard library."""

    endpoint = "https://openrouter.ai/api/v1/chat/completions"

    def __init__(self, api_key: str | None = None, models: OpenRouterModels | None = None, *, premium=None) -> None:
        self.cost_usd = 0.0
        self.unpriced = 0
        self.premium = premium
        self.api_key = api_key or os.environ.get("OPENROUTER_API_KEY")
        if not self.api_key:
            raise ValueError("Set OPENROUTER_API_KEY in the environment")
        self.models = models or OpenRouterModels()

        self.proxy = os.environ.get("OPENROUTER_PROXY")
        if self.proxy is not None:
            try:
                proxy = urlsplit(self.proxy if "://" in self.proxy else "http://" + self.proxy)
                if (proxy.scheme != "http" or not proxy.hostname or not proxy.port
                        or proxy.path not in ("", "/") or proxy.query or proxy.fragment
                        or (proxy.username is None) != (proxy.password is None)):
                    raise ValueError
            except ValueError:
                raise ValueError("Ожидается OPENROUTER_PROXY в формате http://user:password@host:port") from None
            self.proxy = proxy

    def _via_proxy(self, request):
        proxy = self.proxy
        headers = {}
        if proxy.username is not None:
            auth = f"{unquote(proxy.username)}:{unquote(proxy.password)}".encode()
            headers["Proxy-Authorization"] = "Basic " + base64.b64encode(auth).decode()
        connection = HTTPSConnection(proxy.hostname, proxy.port, timeout=120)
        try:
            connection.set_tunnel("openrouter.ai", 443, headers=headers)
            connection.request("POST", request.selector, request.data, dict(request.header_items()))
            with connection.getresponse() as response:
                if response.status != 200:
                    raise RuntimeError(f"OpenRouter HTTP {response.status}")
                return json.load(response)
        finally:
            connection.close()

    def complete(self, model: str, messages: list[dict[str, str]], *, temperature: float = 0.1, schema: dict | None = None) -> str:
        paid = bool(self.premium and model == self.premium and not model.endswith(":free") and model != "openrouter/free")
        if not paid and model != "openrouter/free" and not model.endswith(":free"):
            raise ValueError("Разрешены только бесплатные модели")
        params = {"model": model, "messages": messages, "temperature": temperature,
                  "provider": {"max_price": {"prompt": 0, "completion": 0, "request": 0}}}
        if paid:
            params["provider"] = {}
        if schema:
            params["provider"]["require_parameters"] = True
            params["response_format"] = {"type": "json_schema", "json_schema": {
                "name": "analysis", "strict": True, "schema": schema,
            }}
        body = json.dumps(params).encode()
        request = Request(
            self.endpoint,
            data=body,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
                "X-Title": "Multi-Agent Investment Analyst",
            },
            method="POST",
        )
        self.unpriced += 1
        ok=False
        try:
            if self.proxy is not None:
                payload = self._via_proxy(request)
            else:
                with urlopen(request, timeout=120) as response:
                    payload = json.load(response)
            usage = payload.get("usage")
            cost = usage.get("cost") if isinstance(usage, dict) else None
            if type(cost) in (int, float) and 0 <= cost < float("inf"):
                self.cost_usd += cost
                self.unpriced -= 1
            self.resolved_model = payload.get("model") or model
            choice = payload["choices"][0]
            if choice.get("finish_reason") != "stop" or not isinstance(choice["message"]["content"], str):
                raise RuntimeError("OpenRouter не завершил ответ")
            ok=True
            return choice["message"]["content"]
        except HTTPError as exc:
            raise RuntimeError(f"OpenRouter HTTP {exc.code}") from None
        except (OSError, HTTPException):
            route = " через прокси" if self.proxy is not None else ""
            raise RuntimeError("Ошибка соединения с OpenRouter" + route) from None
        except (KeyError, IndexError, TypeError, ValueError):
            raise RuntimeError("Некорректный ответ OpenRouter") from None

        finally:
            # The standalone CLI also works without the web dependencies.
            try:
                from investment_analyst.services import feed
            except ImportError:
                pass
            else:
                feed.log("model",self.resolved_model if ok else model,ok)

    def complete_json(self, model: str, messages: list[dict[str, str]], *, schema=None) -> dict:
        content = self.complete(model, messages, schema=schema)
        try:
            result = json.loads(content)
        except ValueError:
            raise RuntimeError("Модель вернула некорректный JSON") from None
        if not isinstance(result, dict):
            raise RuntimeError("Ожидался JSON-объект")
        return result

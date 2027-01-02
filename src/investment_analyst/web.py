"""Quantora API. Run with one Uvicorn worker."""
import json
from contextvars import copy_context
from fastapi import Depends, Response
from fastapi.exceptions import RequestValidationError
from investment_analyst.services import accounts, metrics
from investment_analyst.persistence.memory import owner
import secrets
import time
from urllib.parse import unquote
import os
import sys
import asyncio
from contextlib import asynccontextmanager, suppress
import re
from datetime import date, timedelta
from typing import Literal
from copy import deepcopy
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, replace
from pathlib import Path
from threading import Lock, Thread
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field, HttpUrl
from starlette.middleware.trustedhost import TrustedHostMiddleware

from investment_analyst.persistence import storage
from investment_analyst.data import neo
from investment_analyst.analysis import anomalies, dividends
from investment_analyst.analysis import laboratory
from investment_analyst.data import sources
from investment_analyst.services import diagnostics
from investment_analyst.analysis import intelligence
from investment_analyst.analysis import discovery
from investment_analyst.data import economy, tape
from investment_analyst.data.tinvest import neo as is_neo
from investment_analyst.env import load_openrouter_env, load_sandbox_env, load_tinvest_env, load_news_env, _load
from investment_analyst.ai.llm import LLMCoordinator
from investment_analyst.persistence.memory import ForecastMemory, today
from investment_analyst.domain.models import MarketSnapshot
from investment_analyst.ai.openrouter import OpenRouterClient, OpenRouterModels
from investment_analyst.data import research as smartlab
from investment_analyst.data.research import collect
from investment_analyst.persistence import issuers, evidence
from investment_analyst.analysis.backtest import backtest
from investment_analyst.analysis.ideas import evaluate, liquid
from investment_analyst.services import overview
from investment_analyst.services import paper
from investment_analyst.services import settlement
from investment_analyst.services import manual
from investment_analyst.services import feed
from investment_analyst.services import events
from investment_analyst.services import auto_analysis
from investment_analyst.services import portfolios
from investment_analyst.analysis import quant
from investment_analyst.data.tinvest import TInvestMarketDataAdapter, UnknownTicker

load_openrouter_env()
load_sandbox_env()
load_tinvest_env()
load_news_env()
_load(Path(".env"), {"QUANTORA_ADMIN_PASSWORD", "QUANTORA_DAILY_ALERT_USD"})


@asynccontextmanager
async def lifespan(app):
    storage.initialize()
    manual.setup()
    manual.interrupted()
    async with settlement.lifespan(app):
        task = asyncio.create_task(paper.monitor(sys.modules[__name__]))
        watcher = asyncio.create_task(events.monitor(sys.modules[__name__]))
        automatic = asyncio.create_task(auto_analysis.monitor(sys.modules[__name__]))
        try:
            yield
        finally:
            task.cancel()
            watcher.cancel()
            automatic.cancel()
            with suppress(asyncio.CancelledError):
                await watcher
            with suppress(asyncio.CancelledError):
                await automatic
            with suppress(asyncio.CancelledError):
                await task


paper_running = False
PUBLIC = {"/", "/admin", "/api/config", "/api/overview", "/api/deployment-status"}
SHARED_WRITES = {"/api/paper", "/api/events/settings", "/api/events/sync", "/api/experiments",
                 "/api/anomalies/scan", "/api/studies", "/api/events/gemini/{symbol}"}


async def access(request: Request):
    route = request.scope["route"].path
    if route.startswith("/api/admin/") or route == "/api/anomalies/score":
        authorize(request)
        return
    if route.startswith("/api/auth/"):
        return
    if route in PUBLIC - {"/api/config", "/api/overview"}:
        return
    user = await asyncio.to_thread(accounts.current, request)
    request.state.user = user
    owner.set("" if user["plan"] == "admin" else user["login"] or "")
    if route in PUBLIC or route == "/api/visit":
        return
    if user["plan"] == "guest":
        raise HTTPException(401, "Войдите в аккаунт")
    if route.startswith("/api/experiments") or (request.method == "POST" and route in SHARED_WRITES):
        if user["plan"] != "admin":
            raise HTTPException(403, "Только для администратора")


app = FastAPI(dependencies=[Depends(access)], lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.include_router(accounts.router)


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    return JSONResponse(status_code=422, content={"detail": [
        {"loc": list(error["loc"]), "msg": "Проверьте поле"} for error in exc.errors()]})


app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
defaults = asdict(OpenRouterModels.balanced())
choices = list(dict.fromkeys([*defaults.values(), "openrouter/free", "~recursive/flint-latest:free",
                              "liquid/lfm-3-1.7b:free", "particle-ai/particle-1:free",
                              "nvidia/nemotron-3-ultra-550b-a55b:free",
                              "google/gemma-4-26b-a4b-it:free", "google/gemma-4-31b-it:free"]))
lock = Lock()
jobs = {}
MAX_PARALLEL = 2
analysis_pool = ThreadPoolExecutor(max_workers=MAX_PARALLEL, thread_name_prefix="analysis")
MAX_PENDING = 6


@app.middleware("http")
async def local_only(request: Request, call_next):
    if request.method != "GET" and Path(".local/deploying").exists():
        return JSONResponse({"detail": "Обновление сервера"}, status_code=503)
    if request.method != "GET" and (request.headers.get("x-trade-ui") != "1" or request.headers.get("sec-fetch-site") == "cross-site"):
        return JSONResponse({"detail": "Запрос отклонён"}, status_code=403)
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Frame-Options"] = "DENY"
    return response


@app.get("/")
@app.get("/admin")
def index():
    return FileResponse(Path("frontend/dist/index.html"))


def model_choices(user):
    return choices


def configuration(user):
    return dict(user=user, defaults=defaults, choices=model_choices(user), tinvest=bool(os.getenv("T_INVEST_SANDBOX_TOKEN") or os.getenv("TINVEST_TOKEN")),
                production=bool(os.getenv("TINVEST_TOKEN")),
                ready=bool(os.getenv("OPENROUTER_API_KEY")))


@app.post("/api/visit")
def visit(request: Request, source: str = ""):
    user = request.state.user
    if user["plan"] == "guest":
        metrics.record("demo", channel=source)
    elif user["plan"] == "free":
        metrics.record("visit", user["login"])


@app.post("/api/jobs/{key}/opened")
def opened(key: str, request: Request):
    with lock:
        job = jobs.get(key)
        if not job or job["_owner"] != owner.get() or job["state"] != "done":
            raise HTTPException(404, "Отчёт не найден")
        if job.get("_opened") or not job.get("report", {}).get("opinions"):
            return
        job["_opened"] = True
    if request.state.user["plan"] == "free":
        metrics.record("open", owner.get())


@app.get("/api/config")
def config(request: Request):
    user = request.state.user
    if user["plan"] == "free":
        day = accounts.quota_day()
        with lock:
            quota = accounts.quota(user["login"], day)
            reserved = sum(j["_owner"] == user["login"] and j["state"] == "running"
                           and j["_quota_day"] == day.isoformat() for j in jobs.values())
            user["quota"] = dict(quota, remaining=max(0, quota["remaining"] - reserved))
    return configuration(user)


class Fields(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, str_strip_whitespace=True)


class Snapshot(Fields):
    symbol: str = Field(pattern=r"^[A-Z0-9_-]{1,20}$")
    price: float | None = Field(default=None, gt=0)
    change_1m_pct: float | None = None
    sma50: float | None = Field(default=None, gt=0)
    sma200: float | None = Field(default=None, gt=0)
    rsi14: float | None = Field(default=None, ge=0, le=100)
    volume_ratio: float | None = Field(default=None, ge=0)
    news_sentiment: float | None = Field(default=None, ge=-1, le=1)
    news_items: list[str] = Field(default_factory=list, max_length=50)
    pe: float | None = None
    sector_pe: float | None = None
    revenue_growth_pct: float | None = None
    debt_to_equity: float | None = None
    operating_income_growth_pct: float | None = None
    market_context: str = Field(default="",max_length=4000)
    financial_context: str = Field(default="", max_length=1500)


Horizon = Literal[3, 7, 14, 30, 90]


class Candidate(Fields):
    symbol: str = Field(pattern=r"^[A-Z0-9_-]{1,20}$")
    side: Literal["LONG", "SHORT"]


class Run(Fields):
    profile: Literal["conservative", "balanced", "aggressive"] = "balanced"
    adaptive: bool = False
    auto_collect: bool = False
    production: bool = False
    compare_scan: int | None = Field(default=None,gt=0)
    news_ids: list[int] | None = Field(default=None, max_length=12)
    contract: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]{1,20}$")
    horizon: Horizon = 30
    candidates: list[Candidate] = Field(default_factory=list, max_length=3)
    rounds: int = Field(default=2, ge=0, le=3, strict=True)
    models: dict[str, str] = Field(default_factory=lambda: defaults.copy())
    snapshot: Snapshot | None = None
    use_history: bool = True


class Watchlist(Fields):
    symbols: list[str] = Field(default_factory=list, max_length=15)
    horizon: Horizon = 30
    automatic: bool = False
    production: bool = False


class Backtest(Fields):
    start: date
    end: date
    symbols: list[str] = Field(min_length=1, max_length=20)
    fee: float = Field(default=.05, ge=0, le=5)
    slippage: float = Field(default=.05, ge=0, le=5)
    borrow: float = Field(default=0, ge=0, le=300)


@app.post("/api/backtest")
def run_backtest(body: Backtest):
    if not all(re.fullmatch(r"[A-Z0-9_-]{1,20}", s) and not is_neo(s) for s in body.symbols):
        raise HTTPException(400, "Проверьте тикеры")
    if not timedelta(days=1) <= body.end-body.start < timedelta(days=1095) or body.end >= today():
        raise HTTPException(400, "Укажите от 2 до 1095 дней, включая максимум вчерашнюю дату UTC")
    try:
        return backtest(TInvestMarketDataAdapter(), list(dict.fromkeys(body.symbols)),
                        body.start, body.end, body.fee, body.slippage, body.borrow)
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@app.post("/api/ideas")
def ideas(body: Watchlist):
    if not body.automatic and not body.symbols:
        raise HTTPException(400, "Введите тикеры")
    if not all(re.fullmatch(r"[A-Z0-9_-]{1,20}", s) for s in body.symbols):
        raise HTTPException(400, "Проверьте тикеры")
    try:
        provider = TInvestMarketDataAdapter(production=body.production)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    try:
        universe = liquid(provider) if body.automatic else {symbol: {} for symbol in body.symbols}
    except Exception:
        raise HTTPException(503, "Не получен оборот Мосбиржи. Попробуйте свой список.")

    def scan(symbol):
        try:
            report = provider.fetch(symbol)
            return dict(evaluate(report, body.horizon), votes=quant.diagnostics(report), **universe[symbol])
        except Exception:
            return dict(symbol=symbol, side="ERROR", **universe[symbol])

    with ThreadPoolExecutor(max_workers=3) as pool:
        rows = list(pool.map(scan, universe))
    return sorted(rows, key=lambda r: ("score" not in r, -r.get("score", 0)))


@app.get("/api/issuers/{symbol}/evidence")
def report_evidence(symbol: str, q: str = ""):
    if len(q) > 120 or not re.fullmatch(r"[A-Z0-9_-]{1,20}", symbol.upper()):
        raise HTTPException(400, "Проверьте тикер и запрос")
    return evidence.search(symbol.upper(), q)


class Excerpt(Fields):
    symbol: str = Field(pattern=r"^[A-Z0-9_-]{1,20}$")
    year: int = Field(ge=2000, le=2099)
    source: HttpUrl
    page: int = Field(ge=1, le=10000)
    body: str = Field(min_length=1, max_length=600)
    remove: bool = False


@app.post("/api/admin/excerpts/{symbol}")
def manage_excerpts(symbol: str, item: Excerpt | None = None):
    if not re.fullmatch(r"[A-Z0-9_-]{1,20}", symbol) or is_neo(symbol):
        raise HTTPException(400, "Проверьте тикер")
    if item:
        url = item.source
        if (item.symbol != symbol or item.year > today().year or url.scheme != "https"
                or url.username or url.password or len(str(url)) > 400):
            raise HTTPException(400, "Проверьте тикер, год и HTTPS-ссылку")
        evidence.edit(symbol, item.year, str(url), item.page, None if item.remove else item.body)
    return evidence.search(symbol, notes_only=True)


@app.get("/api/issuers")
def issuer_directory():
    return issuers.directory()


@app.post("/api/issuers/{symbol}")
def company_card(symbol: str):
    symbol = symbol.upper()
    if not re.fullmatch(r"[A-Z0-9_-]{1,20}", symbol) or is_neo(symbol):
        raise HTTPException(400, "Проверьте тикер")
    try:
        snapshot = smartlab.report(symbol)
    except smartlab.ERRORS:
        archive = issuers.history(symbol)
        if archive:
            return dict(archive, stale=True)
        raise HTTPException(503, "Не удалось загрузить отчётность. Проверьте тикер или повторите позже.")
    data = issuer_history(symbol)
    data["estimate"] = dividends.estimate(data, snapshot["report"], feed.now().date())
    return data


@app.get("/api/issuers/{symbol}")
def issuer_history(symbol: str):
    data = issuers.history(symbol.upper())
    if data is None:
        raise HTTPException(404, "Нет сохранённой отчётности")
    return data


@app.get("/api/research/{symbol}")
def research(symbol: str):
    try:
        return neo.research(symbol.upper()) if is_neo(symbol) else collect(symbol)
    except ValueError:
        raise HTTPException(400, "Проверьте тикер")


@app.get("/api/quotes/{symbol}")
def quotes(symbol: str, production: bool = False):
    try:
        report = TInvestMarketDataAdapter(production=production).fetch(symbol)
    except UnknownTicker:
        raise HTTPException(404,"По данному тикеру ничего не нашлось.")
    except Exception as exc:
        if is_neo(symbol):
            if str(exc).startswith("Для SMA200"):
                raise HTTPException(400,str(exc))
            raise HTTPException(400,"Нет котировки SPBDMFUT. Проверьте тикер и доступ T-Invest.")
        raise HTTPException(400, "Не удалось загрузить котировку. Попробуйте позже.")
    return dict(snapshot=report.snapshot, votes=quant.diagnostics(report), quote_time=report.quote_time, last_candle=report.last_candle)


def investigate(snapshot, agent, cache, production):
    """Only trusted adapters choose URLs. Keep manual inputs and fetch each channel once."""
    symbol = snapshot.symbol
    source = "T-Invest" if agent == "technical" else "SMART-LAB и ленты новостей"
    try:
        if agent == "technical":
            quote = TInvestMarketDataAdapter(production=production).fetch(symbol)
            source += " · " + quote.quote_time.isoformat()
            market = json.loads(snapshot.market_context or "{}")
            market["T-Invest"] = {"source": source, "price": quote.snapshot.price,
                                  "last_candle": quote.last_candle.isoformat()}
            additions = {k: getattr(quote.snapshot, k) for k in
                         ("price", "change_1m_pct", "sma50", "sma200", "rsi14", "volume_ratio")
                         if getattr(snapshot, k) is None}
            additions["market_context"] = json.dumps(market, ensure_ascii=False)
        else:
            if "data" not in cache:
                cache["data"] = None
                cache["data"] = collect(symbol)
            data = cache["data"]
            if not data:
                return snapshot, source + " · источник недоступен"
            additions = {}
            if agent == "fundamental":
                source = data["report_url"] + (" · " + str(data["fetched"]) if data.get("fetched") else "")
                additions = {k: v for k, v in data["values"].items()
                             if k in ("pe", "sector_pe", "operating_income_growth_pct", "revenue_growth_pct",
                                      "debt_to_equity") and getattr(snapshot, k) is None}
                if data["report"]:
                    facts = json.dumps(data["values"], ensure_ascii=False)
                    detail = source + " · " + facts
                    if not snapshot.financial_context:
                        detail += " · " + json.dumps(data["report"], ensure_ascii=False)[:1000]
                    if detail not in snapshot.financial_context:
                        combined = (snapshot.financial_context + "\n" + detail).strip()
                        if len(combined) <= 1500:
                            additions["financial_context"] = combined
            elif agent == "news":
                items = list(snapshot.news_items)
                for row in data["news"][:12]:
                    if any(row["title"] in item or row["url"] in item for item in items):
                        continue
                    line = f'{row["date"]} · {row["title"]} · {row["url"]}'
                    if len(items) < 50 and sum(map(len, items)) + len(line) <= 16000:
                        items.append(line)
                        additions["news_items"] = items
            elif agent == "macro":
                market = json.loads(snapshot.market_context or "{}")
                rows = [r["date"] + " " + r["title"] for r in data["macro"]]
                if rows and not market.get("macro_headlines"):
                    market["macro_headlines"] = rows
                    additions["market_context"] = json.dumps(market, ensure_ascii=False)
        if additions:
            updated = checked_snapshot(Snapshot(**{**asdict(snapshot), **additions}))
            return updated, source
        return snapshot, source + " · новых данных нет"
    except Exception:
        return snapshot, source + " · не удалось получить или проверить данные"


def execute(job, client, snapshot, run, scenario=None, notify=None):
    def progress(role, model, attempt, state, message):
        if notify:
            notify(role, attempt, state)
        with lock:
            if state == "running":
                if attempt == 1 and adaptive and role in ("technical", "news", "fundamental", "macro", "critic") and any(
                        e["role"] == "bear" for e in job["events"]):
                    job["total"] += 1
                job["events"].append(dict(role=role, attempt=attempt, requested=getattr(client.models, role)))
            job["events"][-1].update(model=model, state=state, message=message)

    try:
        history = {}
        cache = {}
        adaptive = run.adaptive and run.rounds >= 2 and run.snapshot is not None
        def lookup(current, agent):
            with lock:
                job["message"] = "Идёт дополнительная проверка источников…"
            updated, source = investigate(current, agent, cache, run.production)
            with lock:
                job["message"] = ""
            return updated, source

        initial = []
        needs_data = adaptive and not LLMCoordinator.active_roles(snapshot)
        if (run.auto_collect and run.snapshot) or needs_data:
            sources = ["fundamental", "news", "macro"]
            if snapshot.price is None:
                sources.insert(0, "technical")
            for agent in sources:
                snapshot, source = lookup(snapshot, agent)
                initial.append(dict(agent=agent, question="Поиск исходных данных", source=source, round=0))
        if snapshot.market_context:
            context=json.loads(snapshot.market_context)
            if "IMOEX_20_sessions" not in context and context.get("strategy_votes"):
                context["IMOEX_20_sessions"]=quant.index_context(today()-timedelta(days=1))
                snapshot=replace(snapshot,market_context=paper.encode(context))
        with lock:
            job["total"] = len(LLMCoordinator.active_roles(snapshot)) + (3 + 2*run.rounds if run.rounds else 2)
        if run.use_history and snapshot.symbol != "DEMO":
            with ForecastMemory() as memory:
                history = memory.track_record(snapshot.symbol, run.horizon)
        team = LLMCoordinator(client, rounds=run.rounds, retry=True, progress=progress,
                              history=history, horizon=run.horizon, scenario=scenario,
                              profile=run.profile, investigate=lookup if adaptive and not needs_data else None,
                              retrieve=evidence.retrieve)
        result = team.evaluate(snapshot)
        snapshot = team.snapshot
        if team.failed:
            with lock:
                if job["events"]:
                    job["events"][-1].update(state="error", message=result.thesis)
                job.update(state="error", message=result.thesis)
            return
        comparisons = {}
        if run.compare_scan:
            payload = laboratory.candidate(run.compare_scan, snapshot.symbol)
            with ForecastMemory() as memory:
                stats = memory.track_record(snapshot.symbol,run.horizon)
            def observe(role,model,attempt,state,message):
                progress(role,model,attempt,state,message)
                if state=="running":
                    with lock:
                        job["total"]=max(job["total"],len(job["events"])+1)
            comparisons = laboratory.controls(client,snapshot,run,result,payload,stats,observe)
            with lock:
                job["total"]=len(job["events"])
        execution = dict(profile=run.profile if run.rounds else None, proposed=team.proposed,
                         score_audit=team.score_audit,
                         auto_analysis=job.get("auto_analysis", False),
                         profile_signals=team.profile_signals, risk_block=team.block, research=initial + team.research_log, comparisons=comparisons, compare_scan=run.compare_scan, rounds=run.rounds, use_history=run.use_history, scenario=scenario, history=history, weights=team.weights,
                         snapshot=asdict(snapshot), models=asdict(client.models), events=job["events"],
                         model_cost_usd=client.cost_usd, unpriced_requests=client.unpriced,
                         financial_context=snapshot.financial_context, news=snapshot.news_items,
                         report_evidence=team.report_evidence,
                         checked_at=time.time(), has_price=snapshot.price is not None)
        report = dict(asdict(result), execution=execution, horizon=run.horizon)
        warning = ""
        if job.get("_quota_day") and result.opinions:
            with lock:
                accounts.consume(owner.get(), job["_quota_day"])
                job["_quota_day"] = None
        if snapshot.price is None:
            warning = "Без начальной цены отчёт не сохраняется в журнале прогнозов."
        elif snapshot.symbol != "DEMO":
            try:
                with ForecastMemory() as memory:
                    report["forecast_id"] = memory.save(snapshot.price, result, execution=execution, horizon=run.horizon)
            except Exception:
                warning = "Отчёт готов, но запись в журнал не удалась. Сохраните результаты до закрытия страницы."
        with lock:
            job.update(state="done", report=report, message=warning, total=sum(e["state"] == "done" for e in job["events"]))
    except Exception:
        with lock:
            job.update(state="error", message="Сбой обработки. Проверьте данные и соединение.")


def prepare(candidate, horizon, *, manual_run=False):
    if is_neo(candidate.symbol):
        if manual_run:
            raise ValueError("Для неоактивов используйте Новый анализ")
        snapshot = neo.prepare(candidate.symbol)
        return snapshot, None
    data = collect(candidate.symbol)
    if not data["news"] or not data["report"]:
        raise ValueError("Нет новостей или МСФО")
    report = TInvestMarketDataAdapter().fetch(candidate.symbol)
    side = candidate.side if manual_run and candidate.side != "AUTO" else None
    idea = evaluate(report, horizon, side=side)
    if not manual_run and idea["side"] != candidate.side:
        raise ValueError("Сигнал изменился")
    scenario = {k: v for k, v in idea.items() if k not in ("quote_time", "last_candle")}
    scenario["quote_time"] = report.quote_time.isoformat()
    fields = asdict(report.snapshot)
    fields.update(data["values"])
    fields["market_context"] = paper.encode({"strategy_votes":quant.diagnostics(report),
        "quote_time":report.quote_time, "IMOEX_20_sessions":quant.index_context(report.last_candle.date()),
        "macro_headlines":[r["date"]+" "+r["title"] for r in data.get("macro",[])]})
    fields["news_items"] = [f'{n["date"]} · {n.get("source","")} · {n["title"]} · {n["url"]}' for n in data["news"]]
    meta = data["report"]
    fields["financial_context"] = (
        f'МСФО {data["report_url"]}, получено {meta.get("checked", data["fetched"])}. Рост за {meta["year"]} год к предыдущему. '
        f'P/E LTM, сектор — медиана положительных P/E без эмитента. Дата LTM {meta["ltm_date"]}. '
        f'Прибыль LTM, млрд {meta["currency"]}: {meta["profit"]}.')
    return checked_snapshot(Snapshot(**fields)), scenario


def batch(job, client, run):
    for candidate in run.candidates:
        child = dict(symbol=candidate.symbol, state="running", events=[])
        with lock:
            job["queue"].append(child)
        try:
            snapshot, scenario = prepare(candidate, run.horizon)
            execute(child, client, snapshot, run, scenario)
        except Exception as exc:
            with lock:
                reason = "Сигнал изменился" if str(exc) == "Сигнал изменился" else "Недостаточно проверенных данных. Откройте ручной анализ."
                child.update(state="error", message=reason)
    with lock:
        job["state"] = "done"


def checked_snapshot(source):
    snapshot = MarketSnapshot(**source.model_dump())
    if snapshot.market_context:
        try:
            if not isinstance(json.loads(snapshot.market_context),dict):
                raise ValueError()
        except (ValueError, RecursionError):
            raise HTTPException(400,"Некорректные данные рынка")
    if not all(snapshot.news_items) or sum(map(len, snapshot.news_items)) > 16000:
        raise HTTPException(400, "Проверьте новости. Допустимо до 16 000 символов.")
    return snapshot


@app.get("/api/contracts")
def contracts():
    try:
        return sorted([dict(symbol=r["ticker"],name=r["name"]) for r in
                       TInvestMarketDataAdapter().neo_contracts()],key=lambda r:r["symbol"])
    except Exception:
        raise HTTPException(503,"Справочник неоактивов недоступен")


def run_contract(job,client,run):
    try:
        snapshot = neo.prepare(run.contract.upper(), news_ids=run.news_ids)
    except neo.SelectionExpired:
        with lock:
            job.update(state="error",message="Обновите новости и повторите выбор.")
        return
    except Exception:
        with lock:
            job.update(state="error",message="Не удалось загрузить контракт. Проверьте тикер и наличие 200 свечей.")
        return
    execute(job,client,snapshot,run)


def process_job(target, job, client, *args):
    with lock:
        waited = time.monotonic() - job.pop("_enqueued")
    try:
        if job["_quota_day"]:
            metrics.record("wait", job["_owner"], elapsed=waited)
            measured_run(target, job, client, *args)
        else:
            target(job, client, *args)
    except Exception:
        with lock:
            if job["state"] == "running":
                job.update(state="error", message="Ошибка обработки. Повторите анализ.")


def measured_run(target, job, client, *args):
    start = time.monotonic()
    login = job["_owner"]
    metrics.record("start", login)
    try:
        target(job, client, *args)
    finally:
        success = job["state"] == "done" and job.get("report", {}).get("opinions")
        metrics.record("done" if success else "error", login, elapsed=time.monotonic()-start,
                       usd=client.cost_usd, missing=client.unpriced)


@app.post("/api/jobs", status_code=202)
def start(run: Run, request: Request):
    user = request.state.user
    if user["plan"] == "free" and (run.rounds > 2 or run.compare_scan or run.candidates):
        raise HTTPException(403, "Этот режим недоступен для вашего аккаунта")
    if run.models.keys() != defaults.keys() or not set(run.models.values()) <= set(model_choices(user)):
        raise HTTPException(400, "Эта модель недоступна")
    if run.candidates and (run.snapshot or not run.rounds or
                           len({c.symbol for c in run.candidates}) != len(run.candidates)):
        raise HTTPException(400, "Для очереди нужны уникальные тикеры и минимум один раунд")
    if sum((bool(run.contract), bool(run.snapshot), bool(run.candidates))) != 1:
        raise HTTPException(400,"Выберите один источник данных для анализа")
    if run.news_ids is not None and not run.contract:
        raise HTTPException(400,"Выбранные новости требуют тикера контракта")
    if run.contract and not is_neo(run.contract):
        raise HTTPException(400,"Укажите тикер контракта SPBDMFUT")
    if run.snapshot and (run.snapshot.symbol == "DEMO" or is_neo(run.snapshot.symbol)):
        raise HTTPException(400,"Для неоактива выберите режим фьючерса")
    snapshot = checked_snapshot(run.snapshot) if run.snapshot else None
    if run.compare_scan and (not snapshot or snapshot.price is None or not run.rounds or not laboratory.candidate(run.compare_scan,snapshot.symbol)):
        raise HTTPException(400,"Для сравнения нужен снимок с ценой и Z по этой акции и хотя бы один раунд")
    try:
        client = OpenRouterClient(models=OpenRouterModels(**run.models))
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    with lock:
        pending = [j for j in jobs.values() if j["state"] == "running"]
        if paper_running:
            raise HTTPException(409, "Выполняется эксперимент. Повторите позже.")
        mine = [j for j in pending if j["_owner"] == owner.get()]
        if len(mine) >= MAX_PARALLEL:
            raise HTTPException(409, "Достигнут лимит одновременных анализов.")
        if len(pending) >= MAX_PENDING:
            raise HTTPException(429, "Очередь заполнена. Повторите позже.")
        # Pending jobs reserve quota for their submission date, including time in the queue.
        day = None
        if user["plan"] == "free":
            day = accounts.quota_day()
            remaining = accounts.quota(user["login"], day)["remaining"]
            if remaining and remaining <= sum(j["_quota_day"] == day.isoformat() for j in mine):
                raise HTTPException(429, "Оставшийся анализ уже запущен. Дождитесь результата.")
            if not remaining:
                raise HTTPException(429, "Дневной лимит исчерпан. Обновление в 00:00 МСК.")
        if len(jobs) >= 12:
            jobs.pop(next(k for k,j in jobs.items() if j["state"] != "running"))
        key = uuid4().hex
        job = jobs[key] = dict(state="running", symbol=snapshot.symbol if snapshot else (run.contract or "").upper(), events=[],
                               total=6 + 2*run.rounds if run.rounds else 5)
        if run.candidates:
            job.update(symbol="Очередь", queue=[], count=len(run.candidates))
            target, args = batch, (job, client, run)
        elif run.contract:
            target, args = run_contract, (job, client, run)
        else:
            target, args = execute, (job, client, snapshot, run)
        job["_owner"] = owner.get()
        job["_quota_day"] = day.isoformat() if day else None
        context = copy_context()
        job["_enqueued"] = time.monotonic()
        analysis_pool.submit(context.run, process_job, target, *args)
    return {"id": key}


@app.get("/api/jobs/{key}")
def status(key: str):
    with lock:
        if key not in jobs or jobs[key].get("_owner") != owner.get():
            raise HTTPException(404, "Запуск не найден. Проверьте журнал.")
        job = jobs[key]
        data = deepcopy({k:v for k,v in job.items() if not k.startswith("_")})
        if "_enqueued" in job:
            data["ahead"] = [k for k,j in jobs.items() if j["state"] == "running"].index(key)
        return data


@app.post("/api/jobs/{key}/feedback")
def feedback(key: str, useful: bool, request: Request):
    with lock:
        job = jobs.get(key)
        if not job or job["_owner"] != owner.get() or job["state"] != "done" or not job.get("report", {}).get("opinions"):
            raise HTTPException(404, "Отчёт не найден")
        if job.get("_rated"):
            return
        job["_rated"] = True
    if request.state.user["plan"] == "free":
        metrics.record("helpful" if useful else "unhelpful", owner.get())


@app.get("/api/history")
def history():
    with ForecastMemory() as memory:
        return dict(memory.summary(), today=today(), agents=memory.track_record())


@app.get("/api/history/{key}")
def report(key: int, request: Request):
    with ForecastMemory() as memory:
        result = memory.report(key)
        if not result:
            raise HTTPException(404, "Прогноз не найден")
    if request.state.user["plan"] == "free":
        metrics.record("open", owner.get())
        metrics.record("history", owner.get())
    return result


class Settlement(Fields):
    price: float = Field(gt=0)


@app.post("/api/history/{key}")
def settle(key: int, body: Settlement):
    try:
        with ForecastMemory() as memory:
            memory.settle(key, body.price)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    return history()


class PaperControl(Fields):
    enabled: bool = Field(strict=True)


@app.get("/api/paper")
def paper_status():
    return paper.summary()


@app.post("/api/paper")
def paper_control(body: PaperControl):
    if body.enabled:
        try:
            OpenRouterClient()
            TInvestMarketDataAdapter()
        except ValueError as exc:
            raise HTTPException(400, str(exc))
    paper.configure(body.enabled)
    return paper.summary()


@app.get("/api/paper/{day}")
def paper_detail(day: date):
    result = paper.detail(day.isoformat())
    if not result:
        raise HTTPException(404,"Нет записи за эту дату")
    return result


@app.get("/api/walkforward")
def walkforward():
    path = Path("reports/walkforward.json")
    if not path.is_file():
        raise HTTPException(404,"Сначала выполните python -m investment_analyst.analysis.walkforward")
    return FileResponse(path, media_type="application/json")


class ManualPick(Fields):
    symbol: str = Field(pattern=r"^[A-Z0-9_-]{1,20}$")
    side: Literal["AUTO","LONG","SHORT"] = "AUTO"


class ManualRun(Fields):
    name: str = Field(default="",max_length=80)
    horizon: Horizon = 7
    rounds: Literal[1,2,3] = 2
    picks: list[ManualPick] = Field(min_length=1,max_length=10)
    models: dict[str,str] = Field(default_factory=lambda: defaults.copy())
    use_history: bool = True


@app.get("/api/experiments")
def experiments():
    return manual.runs()


@app.get("/api/experiments/items/{key}")
def experiment_report(key: int):
    data = manual.report(key)
    if not data:
        raise HTTPException(404,"Отчёт ещё не готов")
    return data


@app.post("/api/experiments",status_code=202)
def launch_experiment(body: ManualRun):
    global paper_running
    if any(is_neo(p.symbol) for p in body.picks):
        raise HTTPException(400,"Для неоактивов доступен раздел «Новый анализ»")
    if len({p.symbol for p in body.picks}) != len(body.picks):
        raise HTTPException(400,"Уберите повторяющиеся тикеры")
    if body.models.keys()!=defaults.keys() or not set(body.models.values()) <= set(choices):
        raise HTTPException(400,"Проверьте выбранные модели")
    try:
        TInvestMarketDataAdapter()
        client = OpenRouterClient(models=OpenRouterModels(**body.models))
    except ValueError as exc:
        raise HTTPException(400,str(exc))
    run = Run(horizon=body.horizon,rounds=body.rounds,models=body.models,use_history=body.use_history)
    with lock:
        if paper_running or any(j["state"]=="running" for j in jobs.values()):
            raise HTTPException(409,"Уже идёт анализ. Дождитесь завершения и повторите запуск.")
        key, ids = manual.create(body)
        paper_running = True
        Thread(target=manual.worker,args=(sys.modules[__name__],ids,body.picks,run,client),daemon=True).start()
    return {"id":key}


@app.get("/api/experiments/symbols")
def experiment_symbols():
    try:
        shares = TInvestMarketDataAdapter().shares()
        return sorted([dict(symbol=s["ticker"],name=s.get("name","")) for s in shares
                       if s["classCode"]=="TQBR"],key=lambda s:s["symbol"])
    except Exception:
        raise HTTPException(503,"Справочник TQBR недоступен. Введите тикеры вручную.")


class Watch(Fields):
    symbols: list[str] = Field(min_length=1,max_length=32)
    enabled: bool = False
    debates: bool = False
    notify: bool = False
    interval: Literal[30,60,120,360] = 120


def valid_symbols(symbols):
    if not all(s!="MACRO" and re.fullmatch(r"[A-Z0-9_-]{1,20}",s) for s in symbols):
        raise HTTPException(400,"Некорректный тикер")
    return list(dict.fromkeys(symbols))


@app.get("/api/events")
def archive(symbol: str="SBER",days: Literal["3","14","90","365"]="14"):
    valid_symbols([symbol])
    return dict(articles=feed.recent(symbol,int(days)),macro=feed.recent("MACRO",int(days)),
                opinion=feed.opinion(symbol),settings=events.settings(),latest=feed.get("latest"),
                channels=feed.channels(),newsapi=bool(os.getenv("NEWSAPI_KEY")),
                gemini=bool(os.getenv("GEMINI_API_KEY")),
                notify=bool(os.getenv("CONTOUR_NOTIFY_TOKEN") and os.getenv("CONTOUR_NOTIFY_CHAT")))


@app.post("/api/events/settings")
def watch_settings(body: Watch):
    body.symbols=valid_symbols(body.symbols)
    if body.notify and not (os.getenv("CONTOUR_NOTIFY_TOKEN") and os.getenv("CONTOUR_NOTIFY_CHAT")):
        raise HTTPException(400,"Настройте Telegram-получателя")
    events_dict=body.model_dump()
    feed.put("watch",events_dict)
    return events_dict


@app.post("/api/events/sync")
def sync(body: Watch):
    try:
        return events.sync(sys.modules[__name__],valid_symbols(body.symbols))
    except ValueError as exc:
        raise HTTPException(409,str(exc))


@app.post("/api/events/gemini/{symbol}")
def assess(symbol:str):
    valid_symbols([symbol])
    try:
        return feed.assess(symbol)
    except Exception:
        raise HTTPException(503,"Gemini недоступен или нет публикаций за последние три дня.")


@app.get("/api/books")
def books():
    try:
        return portfolios.summary(include_manual=not owner.get())
    except ValueError:
        raise HTTPException(400,"Проверьте токен песочницы")


@app.post("/api/strategies")
def strategies(body: Watch):
    symbols=valid_symbols(body.symbols)
    try:
        provider=TInvestMarketDataAdapter()
    except ValueError:
        raise HTTPException(400,"Добавьте токен T-Invest")
    def fetch(s):
        try:
            return provider.fetch(s)
        except Exception:
            return None
    with ThreadPoolExecutor(max_workers=3) as pool:
        loaded=list(pool.map(fetch,symbols))
    reports=[r for r in loaded if r]
    regime=quant.index_context(today()-timedelta(days=1))
    rows=[]
    for r in reports:
        votes=quant.diagnostics(r)
        sym=r.snapshot.symbol
        sentiment=feed.opinion(sym)
        rows.append(dict(symbol=sym,date=r.last_candle,votes=votes,change=r.snapshot.change_1m_pct,
                         sentiment=sentiment["score"] if sentiment else None))
    rows.sort(key=lambda r:-r["change"])
    return dict(rows=rows,missing=[s for s,r in zip(symbols,loaded) if not r],index=regime,
                pairs=quant.compare(reports))


@app.get("/api/economy/{key}")
def economic_data(key: str):
    if key not in economy.SOURCES:
        raise HTTPException(404, "Нет такого источника")
    return economy.snapshot(key)


@app.get("/api/overview")
def dashboard(request: Request):
    if request.state.user["plan"] == "guest":
        return {"status": "ok"}
    with ForecastMemory() as memory:
        return dict(ranking=overview.ranking(memory), experiments=overview.experiments(include_manual=not owner.get()))


@app.get("/api/chart/{symbol}")
def chart(symbol: str, interval: Literal["1_MIN","5_MIN","15_MIN","HOUR","4_HOUR","DAY","WEEK"]="DAY"):
    valid_symbols([symbol])
    try:
        return overview.chart(symbol,interval,include_manual=not owner.get())
    except Exception:
        raise HTTPException(503, "Свечи T-Invest недоступны. Проверьте тикер и подключение.")


@app.post("/api/connections")
def connections():
    return overview.connections()


admin_lock = Lock()
failures = []


def authorize(request):
    password = os.getenv("QUANTORA_ADMIN_PASSWORD")
    if not password or password == "1234" or (os.getenv("QUANTORA_HTTPS") == "1" and len(password) < 16):
        raise HTTPException(503, "Установите новый QUANTORA_ADMIN_PASSWORD")
    with admin_lock:
        now = time.monotonic()
        failures[:] = [t for t in failures if now - t < 60]
        if len(failures) >= 5:
            raise HTTPException(429, "Повторите вход через минуту")
        if not secrets.compare_digest(
            unquote(request.headers.get("x-admin-password", "")).encode(), password.encode()
        ):
            failures.append(now)
            raise HTTPException(401, "Неверный пароль")
        failures.clear()


@app.post("/api/admin/enter")
def enter_admin(request: Request, response: Response):
    return accounts.operator(request, response)


@app.post("/api/admin/subscription")
def subscription(request: Request, body: accounts.Subscription):
    if body.plan == "pro":
        raise HTTPException(403, "Pro пока недоступен")
    return accounts.subscribe(body)


class Sources(Fields):
    channels: list[str] = Field(max_length=20)
    rss: list[str] = Field(max_length=10)
    crypto: list[str] = Field(default_factory=list, max_length=32)


class AutoAnalysisControl(Fields):
    enabled: bool = Field(strict=True)


@app.get("/api/admin/auto-analysis")
def auto_analysis_status():
    return auto_analysis.settings()


@app.post("/api/admin/auto-analysis")
def auto_analysis_control(body: AutoAnalysisControl):
    return auto_analysis.configure(body.enabled)


@app.post("/api/admin/sources")
def manage_sources(request: Request, body: Sources | None = None):
    if body is None:
        return feed.sources()
    channels = list(
        dict.fromkeys(
            s.strip().removeprefix("https://t.me/").removeprefix("@").lower() for s in body.channels
        )
    )
    if any(not re.fullmatch("[a-z0-9_]{5,32}", s) for s in channels):
        raise HTTPException(400, "Введите @канал или https://t.me/канал")
    if not all(is_neo(s) for s in body.crypto):
        raise HTTPException(400, "Укажите полные тикеры с окончанием PERPA")
    rss = list(dict.fromkeys(s.strip() for s in body.rss))
    for url in rss:
        try:
            if len(url) > 500:
                raise ValueError()
            sources.endpoint(url)
        except (ValueError, OSError):
            raise HTTPException(400, "Проверьте публичный адрес RSS: HTTPS, без параметров и порта")
    cfg = dict(channels=channels, rss=rss, crypto=valid_symbols(body.crypto))
    feed.put("sources", cfg)
    return cfg


@app.post("/api/anomalies/score")
def score_news(request: Request):
    try:
        return dict(added=anomalies.score(events.settings()["symbols"]))
    except Exception:
        raise HTTPException(503, "Оценка не выполнена. Проверьте Gemini, прокси и формат ответа.")


@app.get("/api/anomalies")
def snapshots(key: int | None = None):
    with feed.database() as db:
        scans = [dict(r) for r in db.execute("SELECT id,created FROM scans ORDER BY id DESC LIMIT 100")]
        row = db.execute(
            "SELECT payload FROM scans WHERE id=?", (key or (scans[0]["id"] if scans else 0),)
        ).fetchone()
        stamp = feed.now().isoformat()
        coverage = [anomalies.daily(db, s, stamp) for s in events.settings()["symbols"]]
    snapshot = json.loads(row[0]) if row else None
    return dict(
        scans=scans,
        snapshot=snapshot,
        coverage=coverage,
        hypotheses=laboratory.hypotheses(snapshot["rows"]) if snapshot else [],
    )


@app.post("/api/anomalies/scan")
def make_scan():
    try:
        provider = TInvestMarketDataAdapter()
    except ValueError:
        raise HTTPException(400, "Нужен токен T-Invest")
    return anomalies.scan(provider, events.settings()["symbols"], feed.sources().get("crypto", []))


class Rule(Fields):
    start: date
    side: Literal["LONG", "SHORT"]
    horizon: Horizon
    news: bool
    z: float = Field(ge=0, le=100)
    volume: float = Field(ge=0, le=100)
    move: float = Field(ge=0, le=100)
    low: float = Field(ge=0, le=100)
    high: float = Field(ge=0, le=100)
    stop: float = Field(gt=0, lt=100)
    target: float = Field(gt=0, lt=100)
    fee: float = Field(ge=0, le=5)
    slippage: float = Field(ge=0, le=5)
    borrow: float = Field(ge=0, le=200)


@app.post("/api/lab")
def lab(body: Rule):
    if body.low > body.high or body.start > feed.now().date():
        raise HTTPException(400, "Проверьте дату и диапазон RSI")
    try:
        return laboratory.compare(TInvestMarketDataAdapter(), body)
    except ValueError:
        raise HTTPException(400, "Проверьте токен и данные T-Invest")


@app.get("/api/lab/audit")
def audit():
    with ForecastMemory() as memory:
        return laboratory.audit(memory)


class Collector(Fields):
    enabled: bool = False
    interval: Literal[60, 120, 360, 720, 1440] = 360
    limit: int = Field(default=0, ge=0, le=24, strict=True)


@app.post("/api/admin/collector")
def collector(request: Request, body: Collector | None = None):
    if body is not None:
        feed.put("collector", body.model_dump())
    return dict(
        config=feed.get("collector", Collector().model_dump()),
        last=feed.get("research_last"),
        used=feed.get("research_calls_" + feed.now().date().isoformat(), 0),
    )


@app.post("/api/lab/audit/paths")
def price_paths():
    try:
        provider = TInvestMarketDataAdapter()
    except ValueError:
        raise HTTPException(400, "Нужен токен T-Invest")
    with ForecastMemory() as memory:
        return laboratory.audit(memory, provider)


@app.post("/api/lab/research/{key}")
def suggest_rule(key: int):
    with feed.database() as db:
        row = db.execute("SELECT payload FROM scans WHERE id=?", (key,)).fetchone()
    if row is None:
        raise HTTPException(404, "Нет снимка")
    try:
        return laboratory.suggest(OpenRouterClient(), json.loads(row[0])["rows"])
    except (ValueError, RuntimeError):
        raise HTTPException(503, "Проверьте данные акций и подключение OpenRouter")


@app.post("/api/lab/review")
def review_errors():
    errors = audit()["errors"]
    if not errors:
        raise HTTPException(400, "Нет ошибок для разбора")
    try:
        return laboratory.review_errors(OpenRouterClient(), errors)
    except (ValueError, RuntimeError):
        raise HTTPException(503, "Проверьте подключение OpenRouter")


class SupportMessage(Fields):
    message: str = Field(min_length=1, max_length=2000)


class SupportAnswer(SupportMessage):
    ticket: str = Field(pattern="^[0-9a-f]{32}$")


@app.get("/api/support")
def my_request(request: Request, response: Response):
    response.headers["Cache-Control"] = "no-store"
    with accounts.database() as db:
        row = db.execute("SELECT message,answer FROM support_requests WHERE login=?",
                         (request.state.user["login"],)).fetchone()
        return dict(row) if row else {}


@app.post("/api/support")
def contact(body: SupportMessage, request: Request):
    with accounts.database() as db:
        changed = db.execute("""INSERT INTO support_requests(login,ticket,created,message)
            VALUES(?,?,?,?) ON CONFLICT(login) DO UPDATE SET ticket=excluded.ticket,
            created=excluded.created,message=excluded.message,answer=NULL
            WHERE support_requests.answer IS NOT NULL""",
            (request.state.user["login"], uuid4().hex, int(time.time()), body.message))
        if not changed.rowcount:
            raise HTTPException(409, "Дождитесь ответа на предыдущее обращение")
    return {"message": body.message, "answer": None}


@app.post("/api/admin/support")
def support_inbox(response: Response, body: SupportAnswer | None = None):
    response.headers["Cache-Control"] = "no-store"
    with accounts.database() as db:
        if body and not db.execute("""UPDATE support_requests SET answer=?
                WHERE ticket=? AND answer IS NULL""", (body.message, body.ticket)).rowcount:
            raise HTTPException(409, "Обращение уже закрыто")
        return [dict(row) for row in db.execute("""SELECT ticket,created,message,login
                FROM support_requests WHERE answer IS NULL ORDER BY created LIMIT 50""")]


@app.post("/api/admin/metrics")
def product_metrics():
    return metrics.summary()


@app.post("/api/admin/health")
def health(request: Request):
    return dict(diagnostics.summary(), watch=events.settings(), autolab=feed.get("autolab", {}))


class Probe(Fields):
    name: str = Field(min_length=1, max_length=500)


@app.post("/api/admin/probe")
def probe(request: Request, body: Probe):
    if body.name not in diagnostics.providers():
        raise HTTPException(400, "Выберите сохранённый источник")
    try:
        return dict(count=diagnostics.probe(body.name))
    except Exception:
        raise HTTPException(503, "Источник недоступен. Подробности в журнале.")


@app.post("/api/admin/quota")
def quota(request: Request):
    try:
        return diagnostics.quota()
    except Exception:
        raise HTTPException(503, "OpenRouter не вернул данные по ключу")


@app.get("/api/universe")
def universe():
    try:
        provider = TInvestMarketDataAdapter()
        rows = [
            dict(symbol=r["ticker"], name=r.get("name"), sector=r.get("sector") or "Другое", group="Акции")
            for r in provider.shares()
            if r.get("classCode") == "TQBR"
        ]
    except Exception:
        raise HTTPException(503, "Справочник акций недоступен")
    warning = ""
    try:
        from investment_analyst.data.tinvest import quotation

        rows.extend(
            dict(
                symbol=r["ticker"].upper(),
                name=r["name"],
                sector=r.get("sector") or "Другое",
                group="Неоакции",
                step=quotation(r.get("minPriceIncrement") or {}),
                cost=quotation(r.get("minPriceIncrementAmount") or {}),
                currency=r.get("currency", ""),
            )
            for r in provider.neo_contracts()
            if r.get("assetType") == "TYPE_SECURITY"
        )
    except Exception:
        warning = "Справочник неоакций недоступен"
    return dict(rows=sorted(rows, key=lambda r: r["symbol"]), warning=warning)


@app.get("/api/stories/{symbol}")
def stories(symbol: str):
    valid_symbols([symbol])
    with feed.database() as db:
        stamp=feed.now()
        start=(stamp-timedelta(days=30)).isoformat()
        intelligence.index_missing(db,symbol,start,stamp.isoformat())
        groups=intelligence.groups(db,symbol,start)
        estimates = [
            dict(r)
            for r in db.execute("SELECT * FROM expectations WHERE symbol=? ORDER BY id DESC", (symbol,))
        ]
    return dict(groups=groups, estimates=estimates, ranking=intelligence.ranking(groups, []))


@app.post("/api/reaction/{symbol}")
def reaction(symbol: str):
    valid_symbols([symbol])
    if is_neo(symbol):
        raise HTTPException(400, "Для расчёта выберите акцию")
    end = today()
    try:
        bars = TInvestMarketDataAdapter().history(symbol, end - timedelta(days=31), end, "HOUR")
        if not bars:
            raise ValueError()
    except Exception:
        raise HTTPException(503, "Часовые свечи недоступны")
    return intelligence.ranking(stories(symbol)["groups"], bars)


class Estimate(Fields):
    symbol: str
    metric: Literal["Прибыль", "Выручка", "Дивиденды", "EPS"]
    period: str = Field(min_length=1, max_length=50)
    unit: str = Field(min_length=1, max_length=30)
    source: str = Field(min_length=1, max_length=200)
    estimated: float = Field(ge=-1e15, le=1e15)


@app.post("/api/admin/estimate")
def estimate(request: Request, body: Estimate):
    valid_symbols([body.symbol])
    with feed.database() as db:
        db.execute(
            """INSERT INTO expectations(symbol,metric,period,unit,source,estimated,created)
                    VALUES(:symbol,:metric,:period,:unit,:source,:estimated,:stamp)""",
            dict(body.model_dump(), stamp=feed.now().isoformat()),
        )
    return stories(body.symbol)["estimates"]


class Fact(Fields):
    actual: float = Field(ge=-1e15, le=1e15)


@app.post("/api/admin/fact/{key}")
def fact(request: Request, key: int, body: Fact):
    with feed.database() as db:
        row = db.execute(
            "UPDATE expectations SET actual=?,reported=? WHERE id=? AND actual IS NULL RETURNING symbol",
            (body.actual, feed.now().isoformat(), key),
        ).fetchone()
        if not row:
            raise HTTPException(409, "Запись отсутствует или факт уже сохранён")
    return stories(row["symbol"])["estimates"]


@app.post("/api/tape/{symbol}")
def flow(symbol: str):
    valid_symbols([symbol])
    try:
        return tape.snapshot(TInvestMarketDataAdapter(), symbol)
    except Exception:
        raise HTTPException(503, "Проверьте доступ к данным акции или неоакции")


@app.get("/api/studies")
def studies():
    return discovery.archive()


@app.post("/api/studies")
def study(body: Rule):
    if body.start > today() or body.low > body.high:
        raise HTTPException(400, "Проверьте правило")
    try:
        provider = TInvestMarketDataAdapter()
        discovery.forward(provider, Rule)
        discovery.run(provider, body)
        return studies()
    except ValueError as exc:
        raise HTTPException(400, str(exc))


class Schedule(Fields):
    enabled: bool
    rule: Rule


@app.post("/api/admin/autolab")
def autolab(request: Request, body: Schedule):
    if body.enabled and (body.rule.start > today() or body.rule.low > body.rule.high):
        raise HTTPException(400, "Проверьте параметры")
    cfg = body.model_dump(mode="json")
    feed.put("autolab", cfg)
    return cfg

@app.post("/api/tape/{symbol}/analyst")
def smart_analyst(symbol:str):
    from investment_analyst.ai.llm import TEXT,record
    valid_symbols([symbol])
    try:
        provider=TInvestMarketDataAdapter()
        result=tape.snapshot(provider,symbol)
        frames={}
        for interval,days in (("HOUR",7),("DAY",60)):
            bars=provider.history(symbol,today()-timedelta(days=days),today(),interval)
            if len(bars)>=20:
                frames[interval]=dict(last=bars[-1].time.isoformat(),change20=100*(bars[-1].close/bars[-20].close-1))
        if not result["depth"] and not result["trades"] and not result["signals"]:
            raise ValueError()
        data=dict(symbol=symbol,frames=frames,flow=json.loads(json.dumps(result,default=str)))
        result["analysis"]=LLMCoordinator(OpenRouterClient(),horizon=3)._ask("technical",
            "Ты аналитик Smart Money. Сопоставь 15-минутные сигналы, часовые и дневные изменения, "
            "стакан и обезличенные сделки. Отдели наблюдения от гипотез. Не приписывай сделки конкретным "
            "участникам. Укажи ограничения и условия опровержения. Не предлагай сделки.",
            data,record(facts=TEXT,hypothesis=TEXT,limits=TEXT))
        return result
    except Exception:
        raise HTTPException(503,"Проверьте доступ к T-Invest, данные и OpenRouter")


@app.post("/api/stories/{symbol}/review")
def story_review(symbol:str):
    from investment_analyst.ai.llm import TEXT,record
    data=stories(symbol)
    rows=[dict(id=r["id"],title=r["title"],time=r["release"],source=r["first"]) for r in data["groups"][:25]]
    if not rows:
        raise HTTPException(400,"Нет публикаций для анализа")
    try:
        return LLMCoordinator(OpenRouterClient(),horizon=7)._ask("news",
            "Сопоставь заголовки по смыслу. Если несколько заголовков описывают одно событие, "
            "сгруппируй номера и укажи самое раннее сообщение среди известных. Для новых событий дай "
            "значимость и горизонт. Отдельно перечисли возможные противоречия. "
            "Не додумывай факты и консенсусы, учитывай даты.",
            dict(symbol=symbol,headlines=rows,expectations=data["estimates"][:10]),
            record(groups=TEXT,novelty=TEXT,conflicts=TEXT))
    except (ValueError,RuntimeError):
        raise HTTPException(503,"Не удалось получить разбор от OpenRouter")


@app.get("/api/deployment-status")
def deployment_status():
    with lock:
        busy = paper_running or any(j["state"] == "running" for j in jobs.values())
    return dict(busy=busy)

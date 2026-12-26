"""Single-user local UI. Run with one Uvicorn worker."""
import json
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
from pydantic import BaseModel, ConfigDict, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import neo
from .tinvest import neo as is_neo
from .env import load_openrouter_env, load_sandbox_env, load_news_env
from .llm import LLMCoordinator
from .memory import ForecastMemory, today
from .models import MarketSnapshot
from .openrouter import OpenRouterClient, OpenRouterModels
from .research import collect
from .backtest import backtest
from .ideas import evaluate, liquid
from . import overview, paper, settlement, manual, feed, events, portfolios, quant
from .tinvest import TInvestMarketDataAdapter, UnknownTicker

load_openrouter_env()
load_sandbox_env()
load_news_env()


@asynccontextmanager
async def lifespan(app):
    manual.setup()
    manual.interrupted()
    async with settlement.lifespan(app):
        task = asyncio.create_task(paper.monitor(sys.modules[__name__]))
        watcher = asyncio.create_task(events.monitor(sys.modules[__name__]))
        try:
            yield
        finally:
            task.cancel()
            watcher.cancel()
            with suppress(asyncio.CancelledError):
                await watcher
            with suppress(asyncio.CancelledError):
                await task


paper_running = False
app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
defaults = asdict(OpenRouterModels.balanced())
choices = list(dict.fromkeys([*defaults.values(), "openrouter/free", "liquid/lfm-3-1.7b:free",
                              *asdict(OpenRouterModels()).values()]))
lock = Lock()
jobs = {}


@app.middleware("http")
async def local_only(request: Request, call_next):
    if request.method != "GET" and request.headers.get("x-trade-ui") != "1":
        return JSONResponse({"detail": "Запрос отклонён"}, status_code=403)
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Frame-Options"] = "DENY"
    return response


@app.get("/")
def index():
    return FileResponse(Path("frontend/dist/index.html"))


@app.get("/api/config")
def config():
    return dict(defaults=defaults, choices=choices, tinvest=bool(os.getenv("T_INVEST_SANDBOX_TOKEN") or os.getenv("TINVEST_TOKEN")),
                production=bool(os.getenv("TINVEST_TOKEN")),
                ready=bool(os.getenv("OPENROUTER_API_KEY")))


class Fields(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, str_strip_whitespace=True)


class Snapshot(Fields):
    symbol: str = Field(pattern=r"^[A-Z0-9_-]{1,20}$")
    price: float = Field(gt=0)
    change_1m_pct: float
    sma50: float = Field(gt=0)
    sma200: float = Field(gt=0)
    rsi14: float = Field(ge=0, le=100)
    volume_ratio: float = Field(ge=0)
    news_sentiment: float | None = Field(default=None, ge=-1, le=1)
    news_items: list[str] = Field(min_length=1, max_length=50)
    pe: float
    sector_pe: float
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


def execute(job, client, snapshot, run, scenario=None, notify=None):
    def progress(role, model, attempt, state, message):
        if notify:
            notify(role, attempt, state)
        with lock:
            if state == "running":
                job["events"].append(dict(role=role, attempt=attempt, requested=getattr(client.models, role)))
            job["events"][-1].update(model=model, state=state, message=message)

    try:
        history = {}
        if is_neo(snapshot.symbol) and not snapshot.news_items:
            with lock:
                job["total"] = (6+2*run.rounds if run.rounds else 5)-1
        if snapshot.market_context:
            context=json.loads(snapshot.market_context)
            if "IMOEX_20_sessions" not in context and context.get("strategy_votes"):
                context["IMOEX_20_sessions"]=quant.index_context(today()-timedelta(days=1))
                snapshot=replace(snapshot,market_context=paper.encode(context))
            if context.get("IMOEX_20_sessions") or context.get("macro_headlines"):
                with lock:
                    job["total"]=(6+2*run.rounds if run.rounds else 5)+1
        if run.use_history and snapshot.symbol != "DEMO":
            with ForecastMemory() as memory:
                history = memory.track_record(snapshot.symbol, run.horizon)
        team = LLMCoordinator(client, rounds=run.rounds, retry=True, progress=progress,
                              history=history, horizon=run.horizon, scenario=scenario)
        result = team.evaluate(snapshot)
        if team.failed:
            with lock:
                if job["events"]:
                    job["events"][-1].update(state="error", message=result.thesis)
                job.update(state="error", message=result.thesis)
            return
        execution = dict(scenario=scenario, history=history, weights=team.weights,
                         market_context=snapshot.market_context, models=asdict(client.models), events=job["events"],
                         financial_context=snapshot.financial_context, news=snapshot.news_items)
        report = dict(asdict(result), execution=execution, horizon=run.horizon)
        warning = ""
        if snapshot.symbol != "DEMO":
            try:
                with ForecastMemory() as memory:
                    report["forecast_id"] = memory.save(snapshot.price, result, execution=execution, horizon=run.horizon)
            except Exception:
                warning = "Отчёт готов, но запись в журнал не удалась. Сохраните результаты до закрытия страницы."
        with lock:
            job.update(state="done", report=report, message=warning)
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
        f'МСФО {data["report_url"]}, получено {data["fetched"]}. Рост за {meta["year"]} год к предыдущему. '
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
    if snapshot.operating_income_growth_pct is None and (
            snapshot.revenue_growth_pct is None or snapshot.debt_to_equity is None):
        raise HTTPException(400, "Укажите рост выручки и долг к капиталу или рост операционного дохода банка.")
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


@app.post("/api/jobs", status_code=202)
def start(run: Run):
    if run.models.keys() != defaults.keys() or not set(run.models.values()) <= set(choices):
        raise HTTPException(400, "Выберите бесплатную модель для каждой роли")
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
    try:
        client = OpenRouterClient(models=OpenRouterModels(**run.models))
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    with lock:
        if paper_running or any(j["state"] == "running" for j in jobs.values()):
            raise HTTPException(409, "Другой анализ ещё выполняется")
        if len(jobs) >= 12:
            jobs.pop(next(iter(jobs)))
        key = uuid4().hex
        job = jobs[key] = dict(state="running", symbol=snapshot.symbol if snapshot else (run.contract or "").upper(), events=[],
                               total=6 + 2*run.rounds if run.rounds else 5)
        if run.candidates:
            job.update(symbol="Очередь", queue=[], count=len(run.candidates))
            worker = Thread(target=batch, args=(job, client, run), daemon=True)
        elif run.contract:
            worker = Thread(target=run_contract, args=(job,client,run),daemon=True)
        else:
            worker = Thread(target=execute, args=(job, client, snapshot, run), daemon=True)
        worker.start()
    return {"id": key}


@app.get("/api/jobs/{key}")
def status(key: str):
    with lock:
        if key not in jobs:
            raise HTTPException(404, "Запуск не найден. Проверьте журнал.")
        job = jobs[key]
        return deepcopy(job)


@app.get("/api/history")
def history():
    with ForecastMemory() as memory:
        return dict(memory.summary(), today=today(), agents=memory.track_record())


@app.get("/api/history/{key}")
def report(key: int):
    with ForecastMemory() as memory:
        result = memory.report(key)
        if not result:
            raise HTTPException(404, "Прогноз не найден")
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
        raise HTTPException(404,"Сначала выполните python -m investment_analyst.walkforward")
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
    symbols: list[str] = Field(min_length=1,max_length=8)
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
        return portfolios.summary()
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


@app.get("/api/overview")
def dashboard():
    with ForecastMemory() as memory:
        return dict(ranking=overview.ranking(memory), experiments=overview.experiments())


@app.get("/api/chart/{symbol}")
def chart(symbol: str):
    valid_symbols([symbol])
    try:
        return overview.chart(symbol)
    except Exception:
        raise HTTPException(503, "Свечи T-Invest недоступны. Проверьте тикер и подключение.")


@app.post("/api/connections")
def connections():
    return overview.connections()

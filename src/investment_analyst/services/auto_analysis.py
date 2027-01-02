"""Continuous, single-job forecast collection for later calibration."""
import asyncio
import logging
from contextvars import copy_context
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from investment_analyst.persistence.memory import owner

log = logging.getLogger(__name__)
SYMBOLS = ("SBER", "LKOH", "GAZP", "ROSN", "NVTK", "TATN", "GMKN", "MOEX", "MTSS", "MGNT")
HORIZONS = (3, 7, 14)
DEFAULT = dict(enabled=False, symbol_index=0, horizon_index=0, last_state="idle", last_symbol=None,
               last_horizon=None, last_job=None, last_started=None, last_finished=None,
               completed=0, last_error=None)


def settings():
    from investment_analyst.services import feed

    return {**DEFAULT, **feed.get("auto_analysis", {})}


def configure(enabled):
    from investment_analyst.services import feed

    state = settings()
    state["enabled"] = enabled
    feed.put("auto_analysis", state)
    return state


def next_run(state, symbols=SYMBOLS):
    if not symbols:
        raise ValueError("Нет доступных акций для автоанализа")
    symbol = symbols[state["symbol_index"] % len(symbols)]
    horizon = HORIZONS[state["horizon_index"] % len(HORIZONS)]
    return symbol, horizon, {**state, "symbol_index": state["symbol_index"] + 1,
                             "horizon_index": state["horizon_index"] + 1}


def update(**changes):
    from investment_analyst.services import feed

    state = settings()
    state.update(changes)
    feed.put("auto_analysis", state)
    return state


def run_one(web):
    state = settings()
    if not state["enabled"]:
        return None
    with web.lock:
        if sum(item["state"] == "running" for item in web.jobs.values()) >= web.MAX_PARALLEL:
            return None
    provider = web.TInvestMarketDataAdapter()
    available = {row["ticker"] for row in provider.shares() if row.get("classCode") == "TQBR"}
    symbols = tuple(symbol for symbol in SYMBOLS if symbol in available)
    symbol, horizon, state = next_run(state, symbols)
    update(symbol_index=state["symbol_index"], horizon_index=state["horizon_index"],
           last_state="preparing", last_symbol=symbol, last_horizon=horizon,
           last_started=datetime.now(timezone.utc).isoformat(), last_error=None)
    quote = provider.fetch(symbol)
    run_snapshot = web.Snapshot(**web.asdict(quote.snapshot))
    snapshot = web.checked_snapshot(run_snapshot)
    run = web.Run(profile="aggressive", rounds=2, adaptive=True, auto_collect=True,
                  production=False, horizon=horizon, use_history=True, snapshot=run_snapshot,
                  models=web.defaults.copy())
    client = web.OpenRouterClient(models=web.OpenRouterModels(**run.models))
    key = uuid4().hex
    job = dict(state="running", symbol=symbol, events=[], auto_analysis=True, total=0,
               _owner="", _quota_day=None)
    with web.lock:
        running = sum(item["state"] == "running" for item in web.jobs.values())
        if running >= web.MAX_PARALLEL:
            update(last_state="waiting", last_error=None)
            return None
        if len(web.jobs) >= 12:
            old = next((item for item, value in web.jobs.items() if value["state"] != "running"), None)
            if old:
                web.jobs.pop(old)
        web.jobs[key] = job
    update(last_state="running", last_job=key)
    owner.set("")
    context = copy_context()
    future = web.analysis_pool.submit(context.run, web.execute, job, client, snapshot, run)
    future.result()
    done = job["state"] == "done"
    update(last_state="done" if done else "error", last_job=key,
           last_finished=datetime.now(timezone.utc).isoformat(),
           completed=settings()["completed"] + int(done),
           last_error=None if done else (job.get("message") or "Ошибка автоанализа")[:300])
    return done


async def monitor(web):
    while True:
        try:
            state = settings()
        except Exception:
            log.exception("Не удалось прочитать состояние автоанализа")
            await asyncio.sleep(300)
            continue
        if not state["enabled"] or Path(".local/deploying").exists():
            await asyncio.sleep(30)
            continue
        try:
            done = await asyncio.to_thread(run_one, web)
        except Exception as exc:
            log.exception("Автоанализ не запустился")
            try:
                update(last_state="error", last_finished=datetime.now(timezone.utc).isoformat(),
                       last_error=type(exc).__name__)
            except Exception:
                log.exception("Не удалось сохранить состояние ошибки автоанализа")
            done = False
        if done is None:
            await asyncio.sleep(30)
            continue
        await asyncio.sleep(60 if done else 3600)

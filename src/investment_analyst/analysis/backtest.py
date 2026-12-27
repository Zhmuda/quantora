"""Daily close signals. The next session's open is the earliest possible entry."""
from bisect import bisect_left
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from http.client import HTTPException

from investment_analyst.analysis.ideas import evaluate
from investment_analyst.data.market import build_report
from investment_analyst.persistence.memory import HORIZONS


def settle_bar(bar, direction, stop, target, due):
    # Opening gaps precede intraday touches. Unknown intraday ordering favours the stop.
    if direction*(bar.open-stop) <= 0:
        return bar.open, "stop"
    if direction*(bar.open-target) >= 0:
        return bar.open, "target"
    adverse, favourable = (bar.low, bar.high) if direction == 1 else (bar.high, bar.low)
    if direction*(adverse-stop) <= 0:
        return stop, "stop"
    if direction*(favourable-target) >= 0:
        return target, "target"
    if bar.time.date() >= due:
        return bar.close, "time"
    return None


def simulate(idea, bars, idx, fee, slippage, borrow, *, signal_day=None):
    if idx+1 >= len(bars):
        return None
    first = bars[idx+1]
    direction = 1 if idea["side"] == "LONG" else -1
    stop, target = idea["stop"], idea["target"]
    # An opening print outside the original bracket invalidates the order.
    if not min(stop,target) < first.open < max(stop,target):
        return None
    entry = first.open*(1+direction*slippage/100)
    if not min(stop,target) < entry < max(stop,target):
        return None
    signal = signal_day or bars[idx].time.date()
    due = signal + timedelta(days=idea["horizon"])
    for bar in bars[idx+1:]:
        result = settle_bar(bar, direction, stop, target, due)
        if result:
            raw, reason = result
            break
    else:
        raw, reason = bar.close, "end"
    exit_price = raw*(1-direction*slippage/100)
    days = (bar.time.date()-first.time.date()).days
    gross = direction*(exit_price/entry-1)
    costs = fee/100*(1+exit_price/entry)
    if direction < 0:
        costs += borrow/100*days/365
    return dict(symbol=idea["symbol"], side=idea["side"], signal=signal.isoformat(),
                opened=first.time.date().isoformat(), closed=bar.time.date().isoformat(),
                entry=entry, exit=exit_price, reason=reason, stop=stop, target=target,
                score=idea["score"], net=100*(gross-costs))


def signals(histories, start, end):
    days = defaultdict(list)
    for symbol, bars in histories.items():
        dates = [b.time.date() for b in bars]
        for i, day in enumerate(dates):
            if not start <= day < end:
                continue
            left = bisect_left(dates, day-timedelta(days=365))
            if i-left+1 < 200:
                continue
            bar = bars[i]
            report = build_report(symbol, bar.close, bar.time, bars[left:i+1])
            for horizon in HORIZONS:
                idea = evaluate(report, horizon)
                if "score" in idea:
                    days[day, horizon].append((idea,i))
    return days


def portfolio(days, histories, horizon, side, fee, slippage, borrow):
    trades = []
    equity = peak = 1.0
    drawdown = 0.0
    blocked = None
    skipped = 0
    calendar = sorted({b.time.date() for bars in histories.values() for b in bars})
    following = dict(zip(calendar, calendar[1:]))
    for day, h in sorted(days):
        if h != horizon or (blocked and day.isoformat() < blocked):
            continue
        picks = [(idea,i) for idea,i in days[day,h] if side == "ALL" or idea["side"] == side]
        if not picks:
            continue
        idea, i = min(picks, key=lambda pair: (-pair[0]["score"],pair[0]["symbol"]))
        bars = histories[idea["symbol"]]
        if i+1 >= len(bars) or bars[i+1].time.date() != following.get(day):
            skipped += 1
            continue
        trade = simulate(idea, bars, i, fee, slippage, borrow)
        if not trade:
            skipped += 1
            continue
        blocked = trade["closed"]
        equity = max(0, equity*(1+trade["net"]/100))
        peak = max(peak, equity)
        drawdown = max(drawdown,1-equity/peak)
        trades.append(dict(trade, equity=round(equity*100, 4)))
        if not equity or trade["reason"] == "end":
            break
    n = len(trades)
    return dict(horizon=horizon, side=side, trades=trades, count=n, skipped=skipped,
                win=100*sum(t["net"]>0 for t in trades)/n if n else None,
                net=(equity-1)*100 if n else None, drawdown=100*drawdown if n else None,
                **{key:sum(t["reason"]==key for t in trades) for key in ("target","stop","time","end")})


def backtest(provider, symbols, start, end, fee, slippage, borrow):
    def load(symbol):
        try:
            bars = provider.history(symbol, start-timedelta(days=365), end)
            if len(bars) >= 201 and bars[-1].time.date() >= start:
                return bars
        except (OSError, HTTPException, ValueError, KeyError, TypeError):
            pass
        return []

    with ThreadPoolExecutor(max_workers=3) as pool:
        loaded = dict(zip(symbols, pool.map(load, symbols)))
    histories = {s:bars for s,bars in loaded.items() if bars}
    if not histories:
        raise ValueError("Нет доступных свечей. Проверьте период, тикеры и токен песочницы.")
    days = signals(histories, start, end)
    results = [portfolio(days, histories, h, side, fee, slippage, borrow)
               for side in ("ALL","LONG","SHORT") for h in HORIZONS]
    return dict(start=start, end=end, fee=fee, slippage=slippage, borrow=borrow,
                stale=[s for s,b in histories.items() if b[-1].time.date() < end-timedelta(days=10)],
                symbols=list(histories), excluded=[s for s in loaded if not loaded[s]], results=results)

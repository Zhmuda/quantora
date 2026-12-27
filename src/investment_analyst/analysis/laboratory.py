"""Compare frozen signals on identical next-session execution assumptions."""

from collections import defaultdict
from datetime import date, timedelta
from statistics import fmean
from random import Random
import json

from investment_analyst.services import feed
from investment_analyst.analysis.backtest import simulate
from investment_analyst.persistence.memory import today
from investment_analyst.analysis.walkforward import index_closes
from investment_analyst.data.tinvest import neo


def matches(row, rule):
    direction = 1 if rule.side == "LONG" else -1
    return (
        row.get("price")
        and (not rule.news or row["z"] is not None and direction * row["z"] >= rule.z)
        and row["volume"] >= rule.volume
        and abs(row["move"]) <= rule.move
        and rule.low <= row["rsi"] <= rule.high
    )


def observations(start):
    with feed.database() as db:
        scans = [
            json.loads(r[0])
            for r in db.execute(
                "SELECT payload FROM scans WHERE created>=? ORDER BY id", (start.isoformat(),)
            )
        ]
    universe = defaultdict(dict)
    for scan in scans:
        day = date.fromisoformat(scan["created"][:10])
        for row in scan["rows"]:
            if row["group"] == "Акции" and row.get("price"):
                universe[day].setdefault(row["symbol"], row)
    return universe


def compare(provider, rule, *, sample=None, cache=None, until=None):
    universe=observations(rule.start) if sample is None else sample
    strategies = ["Правило", "Скринер", "Новости", "Совпадение", "Случайный", "Перемешивание", "Сдвиг"]
    if sample is not None:strategies=strategies[:1]
    trades = {name: [] for name in strategies}
    counts = dict.fromkeys(strategies, 0)
    histories = {} if cache is None else cache
    previous = {}
    end = until or today() - timedelta(days=1)
    benchmark = None
    if sample is None and universe and min(universe) < end:
        try:
            closes = index_closes(min(universe), end)
            benchmark = 100 * (closes[max(closes)] / closes[min(closes)] - 1)
        except Exception:
            pass
    for day, items in sorted(universe.items()):
        rng = Random(day.isoformat())
        labels = [r.get("candidate") for r in items.values()]
        rng.shuffle(labels)
        for (symbol, r), label in zip(sorted(items.items()), labels):
            news = r.get("candidate")
            trend = r["side"]
            signals = [
                rule.side if matches(r, rule) else None,
                trend,
                news,
                news if news == trend else None,
                rng.choice(["LONG", "SHORT"]) if news else None,
                label,
                previous.get(symbol),
            ]
            for name, side in zip(strategies, signals):
                if side not in ("LONG", "SHORT"):
                    continue
                counts[name] += 1
                if day >= end or (trades[name] and day.isoformat() < trades[name][-1]["closed"]):
                    continue
                if symbol not in histories:
                    try:
                        histories[symbol] = provider.history(symbol, min(universe), end)
                    except Exception:
                        histories[symbol] = []
                bars = histories[symbol]
                idx = next((i for i, b in enumerate(bars) if b.time.date() > day), None)
                if idx is None:
                    continue
                entry = bars[idx].open
                d = 1 if side == "LONG" else -1
                idea = dict(
                    symbol=symbol,
                    side=side,
                    horizon=rule.horizon,
                    score=0,
                    stop=entry * (1 - d * rule.stop / 100),
                    target=entry * (1 + d * rule.target / 100),
                )
                result = simulate(idea, bars, idx - 1, rule.fee, rule.slippage, rule.borrow, signal_day=day)
                if result:
                    # Reserve the capital even while the last trade is still open.
                    trades[name].append(result)
        previous = {s: r.get("candidate") for s, r in items.items()}
    results = []
    for name, rows in trades.items():
        if rows and rows[-1]["reason"] == "end":
            rows.pop()
        values = [r["net"] for r in rows]
        equity = peak = 1
        drawdown = turnover = 0
        recent = []
        cutoff = int(len(universe) * 0.7)
        for row in rows:
            turnover += equity * (1 + row["exit"] / row["entry"])
            equity = max(0, equity * (1 + row["net"] / 100))
            peak = max(peak, equity)
            drawdown = max(drawdown, 100 * (1 - equity / peak))
            if cutoff and row["signal"] >= sorted(universe)[cutoff].isoformat():
                recent.append(row["net"])
        results.append(
            dict(
                name=name,
                n=len(rows),
                skipped=counts[name] - len(rows),
                net=100 * (equity - 1) if rows else None,
                drawdown=drawdown if rows else None,
                turnover=turnover if rows else None,
                recent=fmean(recent) if recent else None,
                mean=fmean(values) if rows else None,
                win=100 * fmean(v > 0 for v in values) if rows else None,
            )
        )
    return dict(index=benchmark, days=len(universe), results=results, trades=trades["Правило"])


def audit(memory, provider=None):
    groups = defaultdict(list)
    errors = []
    paired = defaultdict(list)
    incomplete = 0
    for r in memory.db.execute(
        """SELECT * FROM forecasts WHERE owner=? AND symbol!='DEMO'
            AND final_price IS NOT NULL AND observed<=? ORDER BY observed DESC,id DESC""",
        (memory.owner, today().isoformat()),
    ):
        report = json.loads(r["report"])
        execution = report.get("execution", {})
        votes = {o["agent"]: o["signal"] for o in report.get("opinions", [])}
        votes["Координатор"] = r["signal"]
        move = 100 * (r["final_price"] / r["price"] - 1)
        variants = execution.get("comparisons")
        if variants and None in variants.values():
            incomplete += 1
        elif variants:
            for name, signal in variants.items():
                if name != "Режим":
                    paired[name].append(
                        move if signal in ("BUY", "LONG") else -move if signal in ("SELL", "SHORT") else 0
                    )
                    if name == "Дебаты":
                        paired["Дебаты · " + variants["Режим"]].append(paired[name][-1])
        signed = []
        for role, vote in votes.items():
            if vote not in ("BUY", "SELL"):
                continue
            change = move if vote == "BUY" else -move
            groups[role].append(change)
            if role != "Координатор":
                signed.append(1 if vote == "BUY" else -1)
            elif change <= 0 and len(errors) < 30:
                error = dict(
                    id=r["id"],
                    symbol=r["symbol"],
                    move=move,
                    vote=vote,
                    thesis=report.get("thesis", "")
                    + " · "
                    + " · ".join(
                        o["agent"] + ": " + o.get("rationale", "") for o in report.get("opinions", [])
                    ),
                    reason="Нет движения"
                    if not move
                    else "Разногласия"
                    if len(set(signed)) > 1
                    else "Ошибка направления",
                )
                if provider and not neo(r["symbol"]):
                    try:
                        bars = provider.history(
                            r["symbol"],
                            date.fromisoformat(r["created"]) + timedelta(days=1),
                            date.fromisoformat(r["observed"]),
                        )
                        changes = [
                            (price / r["price"] - 1) * (100 if vote == "BUY" else -100)
                            for bar in bars
                            for price in (bar.high, bar.low)
                        ]
                        if changes:
                            error.update(favorable=max(0, max(changes)), adverse=min(0, min(changes)))
                            if error["favorable"] > abs(change):
                                error["reason"] = "Разворот после движения в плюс"
                    except (OSError, ValueError, KeyError, TypeError):
                        pass
                errors.append(error)
        if sum(signed):
            groups["Большинство"].append(move if sum(signed) > 0 else -move)
        if "rounds" in execution and r["signal"] in ("BUY", "SELL"):
            key = ("Дебаты" if execution["rounds"] else "Без дебатов") + (
                " · с памятью" if execution["use_history"] else " · без памяти"
            )
            groups[key].append(move if r["signal"] == "BUY" else -move)
    summary = [
        dict(role=k, n=len(v), win=100 * fmean(x > 0 for x in v), mean=fmean(v)) for k, v in paired.items()
    ]
    return dict(
        errors=errors,
        paired=summary,
        incomplete=incomplete,
        roles=[
            dict(role=k, n=len(v), win=100 * fmean(x > 0 for x in v), mean=fmean(v))
            for k, v in groups.items()
        ],
    )


def hypotheses(rows):
    """Generate testable rules from current cross-sectional extremes, without future returns."""
    candidates = [r for r in rows if r.get("price") and r["group"] == "Акции"]
    rules = []
    for sign, side in [(1, "LONG"), (-1, "SHORT")]:
        scores = [r["z"] * sign for r in candidates if r["z"] is not None and r["z"] * sign > 0]
        if scores:
            rules.append(
                dict(
                    name="Тональность · " + side,
                    side=side,
                    z=round(fmean(scores), 2),
                    news=True,
                    volume=0,
                    move=100,
                    low=0,
                    high=100,
                )
            )
        volumes = [r["volume"] for r in candidates if r["move"] * sign > 0]
        if volumes:
            rules.append(
                dict(
                    name="Объём · " + side,
                    side=side,
                    volume=round(fmean(volumes), 2),
                    news=False,
                    move=100,
                    low=50 if sign > 0 else 0,
                    high=100 if sign > 0 else 50,
                )
            )
    return rules


def candidate(key, symbol):
    with feed.database() as db:
        row = db.execute("SELECT payload FROM scans WHERE id=?", (key,)).fetchone()
    if row:
        scan = json.loads(row[0])
        for r in scan["rows"]:
            if (
                r["symbol"] == symbol
                and r.get("price")
                and r.get("z") is not None
                and r["group"] == "Акции"
            ):
                return dict(created=scan["created"], regime=scan["regime"], **r)


def controls(client, snapshot, run, base, payload, history, progress):
    from investment_analyst.ai.llm import LLMCoordinator

    results = {
        "Режим": payload["regime"],
        "Скринер": payload["side"],
        "Рейтинг": payload.get("candidate", "WAIT"),
        "Один аналитик": next(o.signal.value for o in base.opinions if o.agent == "technical"),
    }
    for label, rounds, memory, extra in [
        ("Без дебатов", 0, False, None),
        ("Дебаты", run.rounds, False, None),
        ("Дебаты и память", run.rounds, True, None),
        ("Дебаты и аномалии", run.rounds, False, payload),
    ]:
        result = base
        if extra or (rounds, memory) != (run.rounds, run.use_history):
            team = LLMCoordinator(
                client,
                rounds=rounds,
                history=history if memory else {},
                profile=run.profile,
                horizon=run.horizon,
                progress=progress,
            )
            result = team.evaluate(snapshot, anomaly=extra)
            if team.failed:
                results[label] = None
                continue
        results[label] = result.signal.value
    return results


def suggest(client, rows):
    from investment_analyst.ai.llm import LLMCoordinator, TEXT, record

    metrics = [
        {k: r.get(k) for k in ("symbol", "z", "volume", "rsi", "move", "side")}
        for r in rows
        if r["group"] == "Акции" and r.get("price")
    ]
    if not metrics:
        raise ValueError()
    schema = record(
        side={"type": "string", "enum": ["LONG", "SHORT"]},
        volume={"type": "string", "enum": ["0", "1", "1.5", "2", "3"]},
        z={"type": "string", "enum": ["off", "1", "1.5", "2", "3"]},
        move={"type": "string", "enum": ["1", "2", "5", "100"]},
        reason=TEXT,
    )
    proposal = LLMCoordinator(client, horizon=7)._ask(
        "technical",
        "Ты исследователь. Предложи одну проверяемую гипотезу на следующие наблюдения. "
        "volume — нижняя граница относительного объёма, move — максимальное абсолютное "
        "движение в процентах, z — порог Z по направлению или off при нехватке данных. "
        "Объясни гипотезу и условие опровержения. Не утверждай, что она прибыльна.",
        metrics,
        schema,
    )
    return dict(
        reason=proposal["reason"],
        rule=dict(
            side=proposal["side"],
            volume=float(proposal["volume"]),
            news=proposal["z"] != "off",
            z=0 if proposal["z"] == "off" else float(proposal["z"]),
            move=float(proposal["move"]),
            low=0,
            high=100,
        ),
    )


def review_errors(client, errors):
    from investment_analyst.ai.llm import LLMCoordinator, TEXT, record

    data = [dict(e, thesis=e["thesis"][:800]) for e in errors[:5]]
    return LLMCoordinator(client)._ask(
        "critic",
        "Ты аудитор прогнозов. Разбери каждую ошибку по номеру. Отдели факт от возможных причин. "
        "Укажи, какие аргументы оказались слабыми и что проверять в будущем. Не придумывай данные.",
        data,
        record(review=TEXT),
    )

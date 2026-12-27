"""Rolling evaluation on a fixed universe. Does not change the live experiment."""
import json
import ssl
from bisect import bisect_left
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from itertools import product
from pathlib import Path
from statistics import fmean
from urllib.request import urlopen

from investment_analyst.analysis.backtest import portfolio
from investment_analyst.env import load_sandbox_env
from investment_analyst.analysis.ideas import classify, evaluate
from investment_analyst.data.market import build_report
from investment_analyst.persistence.memory import today
from investment_analyst.data.tinvest import TInvestMarketDataAdapter

SYMBOLS = "SBER GAZP LKOH YDEX NVTK ROSN T MTSS".split()
RULES = list(product(("trend", "reversion", "breakout"), (False, True), (False, True), (.8, 1., 1.25)))


def index_closes(start, end):
    ctx = ssl.create_default_context()
    ctx.load_verify_locations(cafile=str(Path(__file__).resolve().parents[1] / "tinvest-root.pem"))
    closes = {}
    left = start
    while left <= end:
        right = min(end, left + timedelta(days=299))
        url = ("https://iss.moex.com/iss/engines/stock/markets/index/securities/IMOEX/candles.json"
               f"?from={left}&till={right}&interval=24&iss.meta=off&candles.columns=begin,close")
        with urlopen(url, context=ctx, timeout=25) as r:
            block = json.load(r)["candles"]
        if block["columns"] != ["begin", "close"] or not block["data"]:
            raise ValueError("Нет данных IMOEX")
        for stamp, close in block["data"]:
            closes[stamp[:10]] = close
        left = right + timedelta(days=1)
    return closes


def index_trend(start, end):
    closes = index_closes(start - timedelta(days=70),end)
    dates = sorted(closes)
    return {d: "LONG" if closes[d] > closes[dates[i-20]] else "SHORT"
            for i,d in enumerate(dates) if i >= 20}


def features(histories, index, start):
    result = defaultdict(list)
    for symbol, bars in histories.items():
        dates = [c.time.date() for c in bars]
        for i, day in enumerate(dates):
            if day < start:
                continue
            left = bisect_left(dates, day-timedelta(days=365))
            if i-left < 199:
                continue
            c = bars[i]
            report = build_report(symbol,c.close,c.time,bars[left:i+1])
            prev = bars[i-20:i]
            avg = fmean(x.close for x in prev)
            rsi = report.snapshot.rsi14
            rules = dict(trend=classify(report)["side"],
                         reversion="LONG" if rsi < 35 and c.close < avg else
                         "SHORT" if rsi > 65 and c.close > avg else "WAIT",
                         breakout="LONG" if c.close > max(x.high for x in prev) else
                         "SHORT" if c.close < min(x.low for x in prev) else "WAIT")
            for name, side in rules.items():
                if side == "WAIT":
                    continue
                for width in (.8,1.,1.25):
                    idea = evaluate(report,7,side=side,width=width)
                    if "score" in idea:
                        result[day].append((name, width, side == index.get(day.isoformat()),
                                            report.snapshot.volume_ratio >= 1.5, idea, i))
    return result


def run_window(data, histories, start, until, rule):
    name, market, volume, width = rule
    signals = defaultdict(list)
    for day, entries in data.items():
        if not start <= day < until:
            continue
        for strategy, w, aligned, spike, idea, i in entries:
            if strategy == name and w == width and (not market or aligned) and (not volume or spike):
                signals[day,7].append((idea,i))
    # Truncate bars at the boundary. Positions cannot earn future returns in training.
    clipped = {s:[b for b in bars if b.time.date()<until] for s,bars in histories.items()}
    result = portfolio(signals, clipped, 7, "ALL", .05, .05, 20)
    return {k:result[k] for k in ("net","drawdown","count","win")}


def study(histories, index, start, until):
    data = features(histories,index,start)
    folds = []
    test = start + timedelta(days=365)
    equity = baseline = 1.
    while test < until:
        end = min(test + timedelta(days=91), until)
        training = [(rule, run_window(data,histories,test-timedelta(days=365),test,rule))
                    for rule in RULES]
        eligible = [(rule,m) for rule,m in training if m["count"]>=10]
        if not eligible:
            raise ValueError("Слишком мало сделок для выбора")
        rule, train = max(eligible,key=lambda pair:pair[1]["net"]-pair[1]["drawdown"])
        out = run_window(data,histories,test,end,rule)
        base = run_window(data,histories,test,end,("trend", False, False, 1.))
        equity *= 1+(out["net"] or 0)/100
        baseline *= 1+(base["net"] or 0)/100
        folds.append(dict(start=str(test),end=str(end-timedelta(days=1)),rule=rule,train=train,
                          test=out,base=base))
        test = end
    return dict(start=str(start),end=str(until-timedelta(days=1)),symbols=list(histories),
                variants=len(RULES),folds=folds,net=(equity-1)*100,baseline=(baseline-1)*100)


if __name__ == "__main__":
    load_sandbox_env()
    provider = TInvestMarketDataAdapter()
    until = today()
    start = until-timedelta(days=1825)
    with ThreadPoolExecutor(max_workers=3) as pool:
        bars = dict(zip(SYMBOLS,pool.map(lambda s: provider.history(s,start-timedelta(days=365),
                                                                  until-timedelta(days=1)),SYMBOLS)))
    print({s:len(c) for s,c in bars.items()},flush=True)
    data = study(bars,index_trend(start,until-timedelta(days=1)),start,until)
    Path("reports").mkdir(exist_ok=True)
    dest = Path("reports/walkforward.json")
    dest.with_suffix(".tmp").write_text(json.dumps(data,indent=2))
    dest.with_suffix(".tmp").replace(dest)
    print(len(data["folds"]),data["net"],data["baseline"])

"""Equal-notional virtual books replayed from timestamped experiments."""
import json
from datetime import date, timedelta

from investment_analyst.services import paper
from investment_analyst.data.tinvest import TInvestMarketDataAdapter
from investment_analyst.analysis.walkforward import index_closes

INITIAL=100000
SIZE=10000


def decisions(include_manual=True):
    with paper.database() as db:
        items=[]
        for table in (("trials","manual_items") if include_manual else ("trials",)):
            for row in db.execute(f"SELECT decided,candidate,report FROM {table} WHERE decided IS NOT NULL"):
                items.append((row["decided"],json.loads(row["candidate"]),json.loads(row["report"])))
        return sorted(items,key=lambda r:r[0])


def replay(items, provider, end):
    books={name:dict(name=name,balance=INITIAL,reserved=0,skipped=0,trades=[])
           for name in ("Скринер","Скринер + новости","Скринер + координатор","Только координатор")}
    unavailable=[]
    cache={}
    for stamp,idea,report in items:
        day=date.fromisoformat(stamp[:10])
        symbol=idea["symbol"]
        if day>=end:
            continue
        try:
            if symbol not in cache:
                cache[symbol]=provider.history(symbol,day+timedelta(days=1),end)
            bars=cache[symbol]
            base=paper.outcome(idea,stamp,bars)
        except Exception:
            unavailable.append(symbol)
            continue
        if not base:
            continue
        expected="BUY" if idea["side"]=="LONG" else "SELL"
        opposite="SELL" if expected=="BUY" else "BUY"
        news=next((o["signal"] for o in report["opinions"] if o["agent"]=="news"),None)
        for name,book in books.items():
            direction=idea["side"]
            trade=base
            if name=="Скринер + новости" and news==opposite:
                continue
            if name=="Скринер + координатор" and report["signal"]!=expected:
                continue
            if name=="Только координатор":
                if report["signal"]=="HOLD":
                    continue
                if report["signal"]!=expected:
                    direction="SHORT" if direction=="LONG" else "LONG"
                    mirror=dict(idea,side=direction,stop=2*idea["price"]-idea["stop"],
                                target=2*idea["price"]-idea["target"])
                    trade=paper.outcome(mirror,stamp,bars)
            if trade["state"]!="gap":
                book["trades"].append(dict(trade,symbol=symbol,side=direction))
    for book in books.values():
        funded=[]
        for trade in sorted(book["trades"],key=lambda x:x["opened"]):
            cash=INITIAL
            for old in funded:
                cash+=old["profit"] if old.get("closed","9999")<trade["opened"] else -SIZE
            if cash<SIZE:
                book["skipped"]+=1
                continue
            trade["profit"]=round(SIZE*trade["net"]/100,2) if "net" in trade else None
            funded.append(trade)
        book["trades"]=funded
        book["reserved"]=SIZE*sum(t["state"]=="open" for t in funded)
        book["balance"]+=round(sum(t["profit"] or 0 for t in funded),2)
    return dict(books=list(books.values()),missing=sorted(set(unavailable)),decisions=len(items),end=end)


def summary(include_manual=True):
    end=paper.now().date()-timedelta(days=1)
    items=decisions(include_manual)
    result=replay(items,TInvestMarketDataAdapter() if items and items[0][0][:10]<end.isoformat() else None,end)
    dates=[t["opened"] for b in result["books"] for t in b["trades"]]
    if dates:
        try:
            start=date.fromisoformat(min(dates))
            prices=index_closes(start,end)
            first,last=min(prices),max(prices)
            result["index"]=dict(start=first,end=last,net=100*(prices[last]/prices[first]-1))
        except Exception:
            result["index"]=None
    return result

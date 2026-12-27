"""Public issuer headlines and IFRS tables. No brokerage or model credentials."""
import math
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from statistics import median
from http.client import HTTPException
from urllib.request import urlopen

from bs4 import BeautifulSoup
from investment_analyst.services import feed
from investment_analyst.persistence import issuers

ROOT = "https://smart-lab.ru"
MSK = timezone(timedelta(hours=3))


def fetch(path):
    with urlopen(ROOT + path, timeout=12) as response:
        if response.url != ROOT + path:
            raise ValueError("Unexpected redirect")
        raw = response.read(2_000_001)
    if len(raw) > 2_000_000:
        raise ValueError("Large response")
    return BeautifulSoup(raw.decode("utf-8"), "html.parser")


def headlines(page, now):
    found = {}
    for link in page.select("ul.temp_headers li a[href]"):
        path = link["href"]
        title = " ".join((link.get("title") or link.get_text()).split())
        if not re.fullmatch(r"/blog/(?:news/)?\d+\.php", path) or not title:
            continue
        stamp = str(link.previous_sibling).strip()
        try:
            if re.fullmatch(r"\d{1,2}:\d\d", stamp):
                hour, minute = map(int, stamp.split(":"))
                date = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
                if date > now:
                    date -= timedelta(days=1)
                label = date.strftime("%Y-%m-%d %H:%M МСК")
            elif re.fullmatch(r"\d{1,2}/\d\d", stamp):
                day, month = map(int, stamp.split("/"))
                date = now.replace(month=month, day=day)
                if date > now:
                    date = date.replace(year=date.year-1)
                label = date.date().isoformat()
            else:
                continue
        except ValueError:
            continue
        if now - date <= timedelta(days=14):
            found.setdefault(title.casefold(), dict(title=title[:500], date=label, url=ROOT+path))
        if len(found) >= 8:
            break
    return list(found.values())


def number(text):
    try:
        value = float("".join(text.split()).replace(",", ".").replace("−", "-").rstrip("%"))
        return value if math.isfinite(value) else None
    except ValueError:
        return None


def sector_pe(page, symbol):
    rows = [[c.get_text(strip=True) for c in r.select("th,td")] for r in page.select("tr")]
    header = next(r for r in rows if "P/E" in r and "Тикер" in r)
    peers = {}
    for row in rows:
        if len(row) != len(header) or row[header.index("отчет")] != "LTM-МСФО":
            continue
        value = number(row[header.index("P/E")])
        if value and value > 0:
            peers[row[header.index("Тикер")]] = value
    peers.pop(symbol, None)
    if len(peers) < 3:
        raise ValueError("Too few peers")
    return round(median(peers.values()), 3), len(peers)


FIELDS = ("revenue", "net_operating_income", "net_income", "ebitda", "ocf", "fcf", "capex",
          "debt", "net_debt", "cash", "net_assets", "bank_assets", "capital", "roe", "roa",
          "p_e", "p_b", "p_bv", "ev_ebitda", "debt_ebitda", "net_margin", "ebitda_margin",
          "eps", "dividend", "div_yield")
ERRORS = (OSError, HTTPException, ValueError, AttributeError, IndexError, KeyError, StopIteration)


def financials(page, symbol, annual=None):
    if not page.title or f"({symbol})" not in page.title.get_text().upper():
        raise ValueError("Ticker mismatch")
    header = page.select_one("tr.header_row")
    columns = {c.get_text(strip=True).rstrip("?"): i for i,c in enumerate(header.select("td"))}
    years = sorted(int(k) for k in columns if re.fullmatch(r"20\d\d", k))
    year = years[-1]
    rows = {r["field"]: [c.get_text(strip=True) for c in r.select("td")]
            for r in page.select("tr[field]")}

    width = len(header.select("td"))

    def cell(field, period="LTM"):
        row = rows.get(field, [])
        idx = columns.get(str(period))
        return row[idx] if idx is not None and len(row) == width else ""

    def metric(field, period="LTM"):
        return number(cell(field, period))

    def metrics(period):
        return {key: value for key in FIELDS if (value := metric(key, period)) is not None}

    if annual is not None:
        for period in years:
            data = metrics(period)
            if data.keys() & {"net_income", "revenue", "net_operating_income"}:
                annual[period] = dict(data, currency=cell("currency", period), date=cell("date", period))
        if not annual:
            raise ValueError("Missing annual data")
    bank = "net_operating_income" in rows and "revenue" not in rows
    income = "net_operating_income" if bank else "revenue"
    prev, current = metric(income, year-1), metric(income, year)
    values = {"pe": metric("p_e")}
    if prev and prev > 0 and current is not None and cell("currency", year) == cell("currency", year-1):
        values["operating_income_growth_pct" if bank else "revenue_growth_pct"] = round((current/prev-1)*100, 2)
    debt, equity = metric("debt"), metric("net_assets")
    if not bank and debt is not None and equity and equity > 0:
        values["debt_to_equity"] = round(debt/equity, 4)
    sector = page.select_one('a[href^="/q/shares_fundamental2/?sector_id"]')
    path = sector["href"] if sector else ""
    if not re.fullmatch(r"/q/shares_fundamental2/\?sector_id%5B%5D=\d+", path):
        path = ""
    info = dict(year=year, bank=bank, annual_date=cell("date", year), ltm_date=cell("date"),
                profit=metric("net_income"), currency=cell("currency"), income=current,
                annual_currency=cell("currency", year), sector_path=path, ltm=metrics("LTM"))
    return {k:v for k,v in values.items() if v is not None}, info


def report(symbol):
    if not re.fullmatch(r"[A-Z0-9_-]{1,20}", symbol):
        raise ValueError("Invalid ticker")
    cached = issuers.cached(symbol)
    if cached:
        return cached
    path = f"/q/{symbol}/f/y/MSFO/"
    page = fetch(path)
    annual = {}
    values, info = financials(page, symbol, annual)
    info["checked"] = feed.now().isoformat()
    if info["sector_path"]:
        try:
            values["sector_pe"], info["peers"] = sector_pe(fetch(info["sector_path"]), symbol)
        except ERRORS:
            pass
    result = dict(values=values, report=info)
    name = page.title.get_text(strip=True).split("(")[0].strip()[:150] or symbol
    issuers.save(symbol, name, ROOT + path, result, annual)
    return result


def collect(symbol):
    if not re.fullmatch(r"[A-Z0-9_-]{1,20}", symbol):
        raise ValueError("Invalid ticker")
    now = datetime.now(MSK)
    news_path, report_path = f"/forum/news/{symbol}/", f"/q/{symbol}/f/y/MSFO/"
    warnings, news, values, info = [], [], {}, None
    with ThreadPoolExecutor(max_workers=2) as pool:
        news_future = pool.submit(fetch, news_path)
        table = pool.submit(report, symbol)
        try:
            news = headlines(news_future.result(), now)
        except ERRORS:
            pass
        if not news:
            warnings.append("Нет новых заголовков SMART-LAB.")
        try:
            result = table.result()
            values, info = result["values"], result["report"]
        except ERRORS:
            warnings.append("Не удалось прочитать МСФО. Можно продолжить без отчётности.")
    if info:
        if "sector_pe" not in values:
            warnings.append("Не получена медиана P/E сектора. Поле можно оставить пустым.")
        if info["bank"]:
            warnings.append("Банк. Для анализа используем рост чистого операционного дохода. Долг к капиталу не требуется.")
    news,_=feed.merge(symbol,news,warnings)
    assessment=feed.opinion(symbol)
    if assessment and assessment["ids"]==[r["id"] for r in feed.recent(symbol,3,12)]:
        values["news_sentiment"]=assessment["score"]
    return dict(symbol=symbol, macro=feed.recent("MACRO",3,3), fetched=now.isoformat(timespec="minutes"), news=news,
                news_url=ROOT+news_path, report_url=ROOT+report_path, values=values,
                report=info, warnings=warnings)

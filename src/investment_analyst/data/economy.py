"""Small shared snapshots, loaded only when the market page is opened."""
import re
from datetime import datetime, timedelta
from threading import Lock

import httpx
from bs4 import BeautifulSoup

from investment_analyst.data.research import number
from investment_analyst.services import feed

SOURCES = {
    "rate": "https://www.cbr.ru/hd_base/KeyRate/",
    "inflation": "https://www.cbr.ru/hd_base/infl/",
    "curve": "https://www.cbr.ru/hd_base/zcyc_params/",
    "fx": "https://www.cbr.ru/currency_base/daily/",
    "events": "https://smart-lab.ru/calendar/stocks/",
    "dividends": "https://smart-lab.ru/dividends/",
}
LOCKS = {key: Lock() for key in SOURCES}


def date_iso(text):
    return datetime.strptime(text, "%d.%m.%Y").date().isoformat()


def dividends(table):
    rows = []
    for tr in table.select("tbody tr"):
        cells = [" ".join(td.stripped_strings) for td in tr.select("td")]
        if len(cells) < 9 or not re.fullmatch(r"[A-Z0-9_-]{1,20}", cells[1]):
            continue
        forecast = "П" in cells[3] or "П" in cells[7]
        try:
            record = date_iso(cells[7].rstrip(" (П)"))
        except ValueError:
            continue
        amount = number(cells[3].rstrip(" (П)"))
        if amount is None or amount < 0:
            continue
        rows.append(dict(symbol=cells[1], period=cells[2][:32], amount=amount, record=record,
                         recommended=not forecast and "dividend_approved" in tr.get("class", [])))
    return sorted(rows, key=lambda r: (r["record"], r["symbol"]))[:300]


def corporate_events(table):
    events = {}
    for tr in table.select("tr"):
        cells = tr.find_all("td", recursive=False)
        if len(cells) < 3:
            continue
        link = cells[2].select_one('a[href^="/forum/"]')
        if not link or not re.fullmatch(r"/forum/[A-Z0-9_-]{1,20}/?", link["href"]):
            continue
        symbol = link["href"].split("/")[2]
        title = " ".join(link.stripped_strings).removeprefix(symbol + ":").strip()[:300]
        try:
            day = date_iso(cells[0].get_text(strip=True))
        except ValueError:
            continue
        if title:
            events[day, symbol, title] = dict(date=day, symbol=symbol, title=title)
    return [events[k] for k in sorted(events)[:300]]


def parse(key, html):
    page = BeautifulSoup(html, "html.parser")
    if key == "events":
        table = page.select_one("table.trades-table.events")
        if not table or [th.get_text(strip=True) for th in table.select("th")][:3] != ["Дата", "Страна", "Описание"]:
            raise ValueError("Unexpected calendar")
        return corporate_events(table)
    table = page.select_one("table.trades-table" if key == "dividends" else "table.data")
    if not table:
        raise ValueError("Missing table")
    header = [" ".join(c.stripped_strings) for c in table.select("th")]
    if key == "dividends":
        if len(header) < 8 or header[1] != "Тикер" or "руб" not in header[3] or "реестра" not in header[7]:
            raise ValueError("Unexpected dividend units")
        return dividends(table)
    rows = [[c.get_text(strip=True) for c in r.select("td")] for r in table.select("tr") if r.td]
    if key == "fx" and header[1:3] == ["Букв. код", "Единиц"] and header[4] == "Курс":
        day = date_iso(page.select_one("[data-default-value]")["data-default-value"])
        return [dict(date=day, code=r[1], value=round(number(r[4]) / int(r[2]), 6))
                for r in rows if len(r) == 5 and r[1] in ("USD", "EUR", "CNY")
                and number(r[4]) and r[2].isdigit() and int(r[2]) > 0]
    if key == "curve" and "Срок до погашения" in header[1]:
        day = date_iso(rows[0][0])
        terms = [number(h) for h in header[2:]]
        if len(terms) != len(rows[0])-1 or not all(terms):
            raise ValueError("Unexpected maturities")
        return [dict(date=day, years=t, value=number(v)) for t, v in zip(terms, rows[0][1:])
                if number(v) is not None]
    if key == "rate" and header == ["Дата", "Ставка"]:
        return [dict(date=date_iso(rows[0][0]), value=number(rows[0][1]))]
    if key == "inflation" and header[2] == "Инфляция, % г/г":
        return [dict(date=datetime.strptime(r[0], "%m.%Y").strftime("%Y-%m"), value=number(r[2]))
                for r in rows[:2]]
    raise ValueError("Unexpected columns")


def download(key):
    body = bytearray()
    with httpx.stream("GET", SOURCES[key], timeout=10, trust_env=False) as response:
        response.raise_for_status()
        for chunk in response.iter_bytes():
            body.extend(chunk)
            if len(body) > 1_000_000:
                raise ValueError("Large response")
    rows = parse(key, body.decode("utf-8"))
    if (not rows and key not in ("events", "dividends")) or any(row.get("value", 0) is None for row in rows):
        raise ValueError("No published values")
    return rows


def snapshot(key):
    name = "economy_" + key
    with LOCKS[key]:
        now = feed.now()
        data = feed.get(name, {})
        if not data or now >= datetime.fromisoformat(data["retry"]):
            try:
                rows = feed.fetch_source(SOURCES[key], lambda: download(key))
                data = dict(rows=rows, checked=now.isoformat(), stale=False)
            except (httpx.HTTPError, ValueError, IndexError, TypeError, KeyError):
                data["stale"] = True
            data["retry"] = (now + timedelta(minutes=10 if data["stale"] else 60)).isoformat()
            feed.put(name, data)
        rows = data.get("rows", [])
        if key in ("dividends", "events"):
            field = "record" if key == "dividends" else "date"
            rows = [r for r in rows if r[field] >= now.date().isoformat()]
        return dict(source=SOURCES[key], checked=data.get("checked"), stale=data["stale"], rows=rows)

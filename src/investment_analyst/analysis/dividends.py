"""Annual scenarios in RUB per ordinary share. Never add interim dividends."""
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from statistics import median


def estimate(data, report, today):
    symbol = data["symbol"]
    year = today.year
    if symbol in ("SBER", "ROSN"):
        eps = report.get("ltm", {}).get("eps")
        try:
            stamp = datetime.strptime(report.get("ltm_date", ""), "%d.%m.%Y").date()
        except ValueError:
            return None
        if (eps is None or eps <= 0 or report.get("currency") != "RUB"
                or not 0 <= (today - stamp).days <= 180):
            return None
        amount = (Decimal(str(eps)) / 2).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        return dict(method="eps", eps=eps, date=stamp.isoformat(), amount=float(amount))
    # The source has a separate row for preferred shares. Never use ordinary payouts for them.
    if symbol not in ("GAZP", "MOEX", "LKOH"):
        return None
    annual = {}
    for row in data["reports"]:
        annual.setdefault(row["year"], row["metrics"])
    history = []
    for period in range(year - 3, year):
        metrics = annual.get(period, {})
        amount = metrics.get("dividend")
        if amount is None or amount < 0 or metrics.get("currency") != "RUB":
            return None
        history.append(dict(year=period, amount=amount))
    return dict(method="median", history=history, year=year, amount=median(r["amount"] for r in history))

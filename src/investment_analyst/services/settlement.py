import asyncio
import logging
from contextlib import asynccontextmanager, suppress

from investment_analyst.services import diagnostics
from investment_analyst.persistence.memory import ForecastMemory
from investment_analyst.data.tinvest import TInvestMarketDataAdapter

logger = logging.getLogger(__name__)


def reconcile():
    with ForecastMemory() as journal:
        pending = journal.pending()
        if not pending:
            return
        try:
            provider = TInvestMarketDataAdapter()
        except ValueError:
            return
        prices = {}
        for row in pending:
            key = row["symbol"], row["due"]
            try:
                if key not in prices:
                    prices[key] = provider.closing_price(*key)
                if prices[key]:
                    day, price = prices[key]
                    journal.settle(row["id"], price, observed=day, account=row["owner"])
            except Exception:
                logger.warning("Не удалось проверить прогноз %s", row["id"])


async def monitor():
    while True:
        try:
            await asyncio.to_thread(reconcile)
        except Exception:
            logger.warning("Журнал недоступен, проверка повторится через час")
        try:
            await asyncio.to_thread(diagnostics.maintain)
        except Exception:
            logger.exception("Не удалось выполнить обслуживание хранилища")
        await asyncio.sleep(3600)


@asynccontextmanager
async def lifespan(app):
    task = asyncio.create_task(monitor())
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task

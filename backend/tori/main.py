import asyncio
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI

from tori.admin import router as admin_router
from tori.aftercare import router as aftercare_router
from tori.auth import router as auth_router
from tori.booking_api import router as booking_router
from tori.catalogue import router as catalogue_router
from tori.checkout import router as checkout_router
from tori.db import database_engine
from tori.exchange import ExchangeRateApi
from tori.fit import router as fit_router
from tori.fit_withdrawal import router as fit_withdrawal_router
from tori.fulfilment import router as fulfilment_router
from tori.hardware_fit import router as hardware_fit_router
from tori.orders import router as orders_router
from tori.payments import router as payments_router
from tori.pricing_api import router as pricing_router
from tori.rates import refresh_daily
from tori.staff_desk import router as staff_desk_router
from tori.staff_operations import router as staff_operations_router


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    if os.environ.get("TORI_REFRESH_RATES") != "1":
        yield
        return
    task = asyncio.create_task(refresh_daily(database_engine(), ExchangeRateApi()))
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


app = FastAPI(title="Tori", lifespan=lifespan)
app.include_router(auth_router, prefix="/api")
app.include_router(admin_router, prefix="/api")
app.include_router(catalogue_router, prefix="/api")
app.include_router(fit_router, prefix="/api")
app.include_router(hardware_fit_router, prefix="/api")
app.include_router(fit_withdrawal_router, prefix="/api")
app.include_router(checkout_router, prefix="/api")
app.include_router(orders_router, prefix="/api")
app.include_router(fulfilment_router, prefix="/api")
app.include_router(pricing_router, prefix="/api")
app.include_router(payments_router, prefix="/api")
app.include_router(aftercare_router, prefix="/api")
app.include_router(booking_router, prefix="/api")
app.include_router(staff_desk_router, prefix="/api")
app.include_router(staff_operations_router, prefix="/api")


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}

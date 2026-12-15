from fastapi import FastAPI

from tori.aftercare import router as aftercare_router
from tori.auth import router as auth_router
from tori.catalogue import router as catalogue_router
from tori.checkout import router as checkout_router
from tori.fulfilment import router as fulfilment_router
from tori.orders import router as orders_router
from tori.payments import router as payments_router
from tori.pricing_api import router as pricing_router

app = FastAPI(title="Tori")
app.include_router(auth_router, prefix="/api")
app.include_router(catalogue_router, prefix="/api")
app.include_router(checkout_router, prefix="/api")
app.include_router(orders_router, prefix="/api")
app.include_router(fulfilment_router, prefix="/api")
app.include_router(pricing_router, prefix="/api")
app.include_router(payments_router, prefix="/api")
app.include_router(aftercare_router, prefix="/api")


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}

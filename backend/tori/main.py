from fastapi import FastAPI

from tori.admin import router as admin_router
from tori.auth import router as auth_router
from tori.catalogue import router as catalogue_router
from tori.fit import router as fit_router

app = FastAPI(title="Tori")
app.include_router(auth_router, prefix="/api")
app.include_router(admin_router, prefix="/api")
app.include_router(catalogue_router, prefix="/api")
app.include_router(fit_router, prefix="/api")


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}

from fastapi import FastAPI

from tori.auth import router as auth_router

app = FastAPI(title="Tori")
app.include_router(auth_router, prefix="/api")


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}

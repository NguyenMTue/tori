from fastapi import FastAPI

app = FastAPI(title="Tori")


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}

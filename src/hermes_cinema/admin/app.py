"""Admin web UI entry point."""

from fastapi import FastAPI

app = FastAPI(title="Hermes Cinema admin")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}

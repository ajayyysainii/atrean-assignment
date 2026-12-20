"""HTTP API. /ask is added in phase 5."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import config

app = FastAPI(title="Kestrel - Ask My Portfolio")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "model": config.MODEL, "prompt_version": config.PROMPT_VERSION}

"""HTTP API for the web app.

POST /ask       {"question": "..."} -> AgentResult (answer, explanation, SQL, rows, cost)
GET  /examples  every eval question (id, question, category, required), for the UI's example lists
GET  /health
"""

from contextlib import asynccontextmanager

import yaml
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from app import config
from app.agent.loop import AgentResult, ask
from app.db.loader import readonly_connection

QUESTIONS_FILE = config.BACKEND / "evals" / "questions.yaml"


@asynccontextmanager
async def lifespan(_: FastAPI):
    readonly_connection()  # build the database once at startup, not on the first question
    yield


app = FastAPI(title="Kestrel - Ask My Portfolio", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=500)


@app.post("/ask")
def ask_question(req: AskRequest) -> AgentResult:
    # Sync endpoint: FastAPI runs it in a worker thread, so one slow question doesn't block others.
    return ask(req.question.strip())


class Example(BaseModel):
    id: str
    question: str
    category: str
    required: bool = False


@app.get("/examples")
def examples() -> list[Example]:
    return [Example(**{k: q[k] for k in Example.model_fields if k in q})
            for q in yaml.safe_load(QUESTIONS_FILE.read_text())]


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "model": config.MODEL, "prompt_version": config.PROMPT_VERSION}

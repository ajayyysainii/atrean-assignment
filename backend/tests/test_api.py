"""API wiring, with the agent stubbed (no model calls)."""

import pytest
from fastapi.testclient import TestClient

from app import api
from app.agent.loop import AgentResult, Query


@pytest.fixture
def client(monkeypatch):
    def fake_ask(question):
        return AgentResult(
            question=question, status="answered", value=1011411.53, unit="USD",
            explanation="Total incl. cash.", model="fake", prompt_version="v2",
            queries=[Query(id=1, sql="SELECT 1", columns=["x"], rows=[[1]])],
        )

    monkeypatch.setattr(api, "ask", fake_ask)
    with TestClient(api.app) as c:
        yield c


def test_ask_returns_answer_sql_and_rows(client):
    r = client.post("/ask", json={"question": "  Total value on 2026-09-30?  "})
    assert r.status_code == 200
    body = r.json()
    assert body["question"] == "Total value on 2026-09-30?"
    assert body["value"] == 1011411.53 and body["queries"][0]["rows"] == [[1]]


@pytest.mark.parametrize("payload", [{}, {"question": ""}, {"question": "x" * 501}])
def test_ask_validates_input(client, payload):
    assert client.post("/ask", json=payload).status_code == 422


def test_examples_list_every_eval_question(client):
    ex = client.get("/examples").json()
    assert len(ex) == 28 and sum(q["required"] for q in ex) == 6
    assert {"id", "question", "category", "required"} <= ex[0].keys()


def test_health(client):
    assert client.get("/health").json()["status"] == "ok"

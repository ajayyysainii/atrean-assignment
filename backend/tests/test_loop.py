"""Agent loop with a scripted fake model (no API calls): checks the control flow and guards."""

import json
from types import SimpleNamespace

import pytest

from app.agent import loop


class FakeMessage:
    def __init__(self, name: str, args: dict, call_id: str):
        self.tool_calls = [SimpleNamespace(id=call_id, function=SimpleNamespace(name=name, arguments=json.dumps(args)))]

    def model_dump(self, **_):
        return {"role": "assistant", "tool_calls": [
            {"id": c.id, "type": "function", "function": {"name": c.function.name, "arguments": c.function.arguments}}
            for c in self.tool_calls]}


@pytest.fixture
def script(monkeypatch):
    """Replace litellm.completion with a list of (tool, args) the 'model' will call in order."""
    seen: list[list[dict]] = []

    def install(*steps):
        it = iter(steps)

        def fake_completion(messages, **_):
            seen.append(list(messages))
            name, args = next(it)
            msg = FakeMessage(name, args, f"call_{len(seen)}")
            return SimpleNamespace(choices=[SimpleNamespace(message=msg)],
                                   usage=SimpleNamespace(prompt_tokens=100, completion_tokens=10))

        monkeypatch.setattr(loop.litellm, "completion", fake_completion)
        return seen

    return install


TOTAL_SQL = "SELECT * FROM portfolio_value('2026-09-30')"


def test_answer_from_query(script):
    script(("run_sql", {"query": TOTAL_SQL}),
           ("final_answer", {"value": 1011411.53, "unit": "USD", "explanation": "Total incl. cash.", "query_ids": [1]}))
    r = loop.ask("Total value on 2026-09-30?", model="fake")
    assert r.status == "answered" and r.value == 1011411.53
    assert len(r.queries) == 1 and r.queries[0].rows[-1][0] == "TOTAL"
    assert (r.steps, r.input_tokens, r.output_tokens) == (2, 200, 20)


def test_invented_number_is_rejected_then_fixed(script):
    seen = script(
        ("run_sql", {"query": TOTAL_SQL}),
        ("final_answer", {"value": 1_000_000, "unit": "USD", "explanation": "x", "query_ids": [1]}),
        ("final_answer", {"value": 1011411.53, "unit": "USD", "explanation": "x", "query_ids": [1]}),
    )
    r = loop.ask("Total?", model="fake")
    assert r.status == "answered" and r.steps == 3
    assert "not in the cited query results" in seen[-1][-1]["content"]


def test_table_answer(script):
    sql = "SELECT account_id, sum(amount_usd) FROM income WHERE type = 'FEE' GROUP BY 1 ORDER BY 1"
    script(("run_sql", {"query": sql}),
           ("final_answer", {"values": [{"label": "ACC-1", "value": 363.23}, {"label": "ACC-4", "value": 317.54}],
                             "unit": "USD", "explanation": "Fees by account.", "query_ids": [1]}))
    r = loop.ask("Fees by account?", model="fake")
    assert r.status == "answered" and [v.label for v in r.values] == ["ACC-1", "ACC-4"]


def test_refusal(script):
    script(("cannot_answer", {"reason": "No 2025 data."}))
    r = loop.ask("Bond fund yield in 2025?", model="fake")
    assert r.status == "cannot_answer" and "2025" in r.explanation


def test_blocked_sql_is_reported_to_the_model(script):
    seen = script(("run_sql", {"query": "DROP TABLE accounts"}), ("cannot_answer", {"reason": "x"}))
    r = loop.ask("Drop it", model="fake")
    assert r.queries[0].error and "read-only" in r.queries[0].error
    assert "error" in json.loads(seen[-1][-1]["content"])


def test_gives_up_after_repeated_bad_answers(script):
    bad = ("final_answer", {"value": 42.0, "unit": "USD", "explanation": "x", "query_ids": [1]})
    script(("run_sql", {"query": TOTAL_SQL}), bad, bad, bad)
    r = loop.ask("Total?", model="fake")
    assert r.status == "error" and "number guard" in r.explanation

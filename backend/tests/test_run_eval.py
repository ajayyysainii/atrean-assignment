"""run_config: saves after each question, stops on a used-up daily quota, resumes."""

import json

from app.agent import loop
from evals import run_eval

QUESTIONS = [{"id": f"q{i}", "category": "c", "question": f"question {i}"} for i in (1, 2, 3)]
EXPECTED = {q["id"]: {"kind": "refuse"} for q in QUESTIONS}


def fake_ask(quota_after: int | None):
    asked = []

    def ask(question, model, prompt_version):
        asked.append(question)
        if quota_after is not None and len(asked) > quota_after:
            return loop.AgentResult(question=question, status="error", model=model, prompt_version=prompt_version,
                                    explanation="Model call failed: RateLimitError: requests per day")
        return loop.AgentResult(question=question, status="cannot_answer", explanation="no",
                                model=model, prompt_version=prompt_version)
    return ask, asked


def test_quota_stop_then_resume(tmp_path, monkeypatch):
    monkeypatch.setattr(run_eval, "RESULTS", tmp_path)
    monkeypatch.setattr(run_eval, "git_commit", lambda: "test")

    ask, asked = fake_ask(quota_after=1)
    monkeypatch.setattr(loop, "ask", ask)
    run_eval.run_config("B", QUESTIONS, EXPECTED)
    saved = json.loads((tmp_path / "B.json").read_text())
    assert [r["id"] for r in saved["rows"]] == ["q1"]          # the quota error is not saved as a failure
    assert len(asked) == 2                                      # and the run stopped there

    ask, asked = fake_ask(quota_after=None)
    monkeypatch.setattr(loop, "ask", ask)
    run_eval.run_config("B", QUESTIONS, EXPECTED, resume=True)
    saved = json.loads((tmp_path / "B.json").read_text())
    assert [r["id"] for r in saved["rows"]] == ["q1", "q2", "q3"]
    assert asked == ["question 2", "question 3"]                # q1 was not asked again
    assert all(r["correct"] for r in saved["rows"])


def test_without_resume_starts_over(tmp_path, monkeypatch):
    monkeypatch.setattr(run_eval, "RESULTS", tmp_path)
    monkeypatch.setattr(run_eval, "git_commit", lambda: "test")
    for _ in range(2):
        ask, asked = fake_ask(quota_after=None)
        monkeypatch.setattr(loop, "ask", ask)
        run_eval.run_config("B", QUESTIONS, EXPECTED)
    assert len(asked) == 3 and len(json.loads((tmp_path / "B.json").read_text())["rows"]) == 3

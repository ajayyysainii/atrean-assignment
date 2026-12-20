"""The agent: a small tool-calling loop. The model writes SQL; DuckDB does the arithmetic.

    ask(question) -> AgentResult

Each turn the model must call one of: run_sql, final_answer, cannot_answer.
final_answer is accepted only if every number in it appears in a cited query result.
"""

import json
import time
from typing import Literal

import litellm
from pydantic import BaseModel

from app import config
from app.agent.guards import check_numbers
from app.agent.prompts import system_prompt
from app.agent.tools import TOOLS, run_sql
from app.db.loader import readonly_connection

MAX_STEPS = 8          # model calls per question
MAX_SQL_ERRORS = 3     # failed queries before giving up
MAX_REJECTIONS = 2     # final answers rejected by the number guard before giving up

litellm.suppress_debug_info = True


class Query(BaseModel):
    id: int
    sql: str
    columns: list[str] = []
    rows: list[list] = []
    truncated: bool = False
    error: str | None = None


class LabeledValue(BaseModel):
    label: str
    value: float


class AgentResult(BaseModel):
    question: str
    status: Literal["answered", "cannot_answer", "error"]
    value: float | None = None
    values: list[LabeledValue] | None = None
    label: str | None = None
    unit: str | None = None
    explanation: str
    queries: list[Query] = []
    model: str
    prompt_version: str
    steps: int = 0
    latency_ms: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0


class _Run:
    """Mutable state for one question; keeps ask() readable."""

    def __init__(self, question: str, model: str, prompt_version: str):
        self.question, self.model, self.prompt_version = question, model, prompt_version
        self.queries: list[Query] = []
        self.input_tokens = self.output_tokens = 0
        self.cost = 0.0
        self.steps = 0
        self.start = time.perf_counter()

    def track(self, response) -> None:
        usage = getattr(response, "usage", None)
        if usage:
            self.input_tokens += usage.prompt_tokens or 0
            self.output_tokens += usage.completion_tokens or 0
        try:
            self.cost += litellm.completion_cost(completion_response=response) or 0.0
        except Exception:  # unknown model price (e.g. local Ollama): report 0
            pass

    def result(self, status, explanation, **answer) -> AgentResult:
        return AgentResult(
            question=self.question, status=status, explanation=explanation, queries=self.queries,
            model=self.model, prompt_version=self.prompt_version, steps=self.steps,
            latency_ms=int((time.perf_counter() - self.start) * 1000),
            input_tokens=self.input_tokens, output_tokens=self.output_tokens,
            cost_usd=round(self.cost, 6), **answer,
        )


def _check_final(args: dict, queries: list[Query]) -> str | None:
    """Validate a final_answer. Returns an error to send back to the model, or None."""
    numbers = ([args["value"]] if args.get("value") is not None else []) + \
              [v["value"] for v in args.get("values") or []]
    if not numbers:
        return "final_answer needs `value` or `values`. If the data can't answer, call cannot_answer."
    ok = {q.id: q for q in queries if q.error is None}
    cited = [ok[i] for i in args.get("query_ids") or [] if i in ok] or list(ok.values())
    if not cited:
        return "Run a query first; every number must come from a run_sql result."
    missing = check_numbers(numbers, [r for q in cited for r in q.rows])
    if missing:
        return (f"These numbers are not in the cited query results: {missing}. Do not compute numbers "
                "yourself: run a SQL query that returns the exact figure, then cite it.")
    return None


def ask(question: str, model: str | None = None, prompt_version: str | None = None) -> AgentResult:
    model = model or config.MODEL
    prompt_version = prompt_version or config.PROMPT_VERSION
    con = readonly_connection()
    run = _Run(question, model, prompt_version)
    messages: list[dict] = [
        {"role": "system", "content": system_prompt(con, prompt_version)},
        {"role": "user", "content": question},
    ]
    sql_errors = rejections = 0

    while run.steps < MAX_STEPS:
        run.steps += 1
        try:
            response = litellm.completion(
                model=model, messages=messages, tools=TOOLS, tool_choice="required",
                temperature=0, num_retries=2, timeout=60,
            )
        except Exception as e:
            return run.result("error", f"Model call failed: {type(e).__name__}: {str(e)[:200]}")
        run.track(response)
        msg = response.choices[0].message
        calls = msg.tool_calls or []
        messages.append(msg.model_dump(exclude_none=True))
        if not calls:
            messages.append({"role": "user", "content": "Respond by calling one of the tools."})
            continue

        for call in calls:
            name = call.function.name
            try:
                args = json.loads(call.function.arguments or "{}")
            except json.JSONDecodeError:
                args, name = {}, f"invalid:{name}"

            if name == "run_sql":
                q = Query(id=len(run.queries) + 1, sql=args.get("query", ""))
                out = run_sql(con, q.sql)
                if "error" in out:
                    q.error = out["error"]
                    sql_errors += 1
                else:
                    q.columns, q.rows, q.truncated = out["columns"], out["rows"], out["truncated"]
                run.queries.append(q)
                reply = {"query_id": q.id, **out}

            elif name == "cannot_answer":
                return run.result("cannot_answer", args.get("reason") or "The data cannot answer this.")

            elif name == "final_answer":
                error = _check_final(args, run.queries)
                if error is None:
                    return run.result(
                        "answered", args.get("explanation", ""),
                        value=args.get("value"), values=args.get("values"),
                        label=args.get("label"), unit=args.get("unit"),
                    )
                rejections += 1
                if rejections > MAX_REJECTIONS:
                    return run.result("error", f"Answer rejected by the number guard: {error}")
                reply = {"error": error}

            else:
                reply = {"error": f"Unknown tool or bad arguments: {call.function.name}"}

            messages.append({"role": "tool", "tool_call_id": call.id, "content": json.dumps(reply)})

        if sql_errors >= MAX_SQL_ERRORS:
            return run.result("error", f"Gave up after {sql_errors} failed queries.")

    return run.result("error", f"No answer after {MAX_STEPS} steps.")

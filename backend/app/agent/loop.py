"""The agent: a small tool-calling loop. The model writes SQL; DuckDB does the arithmetic.

    ask(question) -> AgentResult

Each turn the model must call one of: run_sql, final_answer, cannot_answer.
final_answer is accepted only if every number in it appears in a cited query result.
"""

import json
import re
import time
from typing import Literal

import litellm
from pydantic import BaseModel

from app import config
from app.agent.exclusions import exclusion_note
from app.agent.guards import check_numbers
from app.agent.prompts import system_prompt
from app.agent.tools import TOOLS, run_sql
from app.db.loader import readonly_connection

MAX_STEPS = 8          # model calls per question
MAX_SQL_ERRORS = 3     # failed queries before giving up
MAX_REJECTIONS = 2     # final answers rejected by the number guard before giving up
MAX_RATE_LIMIT_WAITS = 6  # e.g. Groq free tier: 8k tokens/minute
MAX_BAD_TOOL_CALLS = 3    # replies the provider rejects (e.g. a tool name that does not exist)
# gpt-oss on Groq often answers in text when a tool call is forced, and Groq then rejects the
# whole reply (400 "model did not call a tool"). With "auto" the reply comes back and the loop
# below asks again for a tool call. Measured on q01: "required" failed 5 calls in a row, "auto" answered in 3.
AUTO_TOOL_CHOICE_MODELS = ("gpt-oss",)
MAX_RATE_LIMIT_PAUSE = 120  # seconds; a longer "try again in" means a daily quota, so give up
TOOL_NAMES = ", ".join(t["function"]["name"] for t in TOOLS)


def retry_after_seconds(message: str) -> float | None:
    """Seconds in a provider's "try again in 1h2m3.5s" / "in 2.5s" / "in 450ms", or None."""
    m = re.search(r"try again in ((?:[\d.]+(?:ms|h|m|s))+)", message)
    if not m:
        return None
    scale = {"ms": 0.001, "h": 3600, "m": 60, "s": 1}
    return sum(float(n) * scale[u] for n, u in re.findall(r"([\d.]+)(ms|h|m|s)", m.group(1)))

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
    rate_limit_wait_ms: int = 0  # time spent waiting on provider rate limits (not in latency_ms)


class _Run:
    """Mutable state for one question; keeps ask() readable."""

    def __init__(self, question: str, model: str, prompt_version: str):
        self.question, self.model, self.prompt_version = question, model, prompt_version
        self.queries: list[Query] = []
        self.input_tokens = self.output_tokens = 0
        self.cost = 0.0
        self.steps = 0
        self.waited = 0.0
        self.start = time.perf_counter()

    def track(self, response) -> None:
        usage = getattr(response, "usage", None)
        if not usage:
            return
        tokens_in, tokens_out = usage.prompt_tokens or 0, usage.completion_tokens or 0
        self.input_tokens += tokens_in
        self.output_tokens += tokens_out
        try:  # price by our model name: providers may echo it without the "groq/" prefix
            cost_in, cost_out = litellm.cost_per_token(
                model=self.model, prompt_tokens=tokens_in, completion_tokens=tokens_out)
            self.cost += cost_in + cost_out
        except Exception:  # unknown model price (e.g. local Ollama): report 0
            pass

    def complete(self, **kwargs):
        """One model call. On a short rate limit (per minute), wait as long as the provider asks,
        then retry. A long one (a daily quota) is raised at once: waiting would not help."""
        for _ in range(MAX_RATE_LIMIT_WAITS):
            try:
                return litellm.completion(model=self.model, **kwargs)
            except litellm.RateLimitError as e:
                hint = retry_after_seconds(str(e))
                if hint is not None and hint > MAX_RATE_LIMIT_PAUSE:
                    raise
                pause = min(hint + 1 if hint is not None else 20.0, 65.0)
                time.sleep(pause)
                self.waited += pause
        return litellm.completion(model=self.model, **kwargs)

    def result(self, status, explanation, **answer) -> AgentResult:
        return AgentResult(
            question=self.question, status=status, explanation=explanation, queries=self.queries,
            model=self.model, prompt_version=self.prompt_version, steps=self.steps,
            latency_ms=int((time.perf_counter() - self.start - self.waited) * 1000),
            rate_limit_wait_ms=int(self.waited * 1000),
            input_tokens=self.input_tokens, output_tokens=self.output_tokens,
            cost_usd=round(self.cost, 6), **answer,
        )


def _cited(args: dict, queries: list[Query]) -> list[Query]:
    """The successful queries an answer cites; all successful ones if it cites none of them."""
    ok = {q.id: q for q in queries if q.error is None}
    return [ok[i] for i in args.get("query_ids") or [] if i in ok] or list(ok.values())


def _check_final(args: dict, queries: list[Query]) -> str | None:
    """Validate a final_answer. Returns an error to send back to the model, or None."""
    numbers = ([args["value"]] if args.get("value") is not None else []) + \
              [v["value"] for v in args.get("values") or []]
    if not numbers:
        return "final_answer needs `value` or `values`. If the data can't answer, call cannot_answer."
    cited = _cited(args, queries)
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
    sql_errors = rejections = bad_tool_calls = 0
    tool_choice = "auto" if any(m in model for m in AUTO_TOOL_CHOICE_MODELS) else "required"

    while run.steps < MAX_STEPS:
        run.steps += 1
        try:
            response = run.complete(
                messages=messages, tools=TOOLS, tool_choice=tool_choice, temperature=0, timeout=60,
            )
        except litellm.BadRequestError as e:
            # Some open models call a tool that doesn't exist or none at all; the provider rejects
            # the reply. Tell the model and let it try again.
            text = str(e).lower()
            if bad_tool_calls < MAX_BAD_TOOL_CALLS and ("tool call validation" in text or "did not call a tool" in text):
                bad_tool_calls += 1
                messages.append({"role": "user", "content":
                                 f"Your last reply was rejected: {str(e)[-160:]}. Reply only by calling one of "
                                 f"these tools: {TOOL_NAMES}."})
                continue
            return run.result("error", f"Model call failed: BadRequestError: {str(e)[:200]}")
        except Exception as e:
            return run.result("error", f"Model call failed: {type(e).__name__}: {str(e)[:200]}")
        run.track(response)
        msg = response.choices[0].message
        calls = msg.tool_calls or []
        messages.append(msg.model_dump(exclude_none=True))
        if not calls:
            messages.append({"role": "user", "content": f"Respond by calling one of these tools: {TOOL_NAMES}."})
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
                    note = exclusion_note([q.sql for q in _cited(args, run.queries)])
                    return run.result(
                        "answered", " ".join(filter(None, [args.get("explanation", ""), note])),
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

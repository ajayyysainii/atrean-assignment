# AI Prompt Log — Kestrel ("Ask My Portfolio")

## Prompt 1: understand the data before designing anything

```
Read the brief (Take-home A PDF) and profile the CSVs in takehome-A-data/.
Don't write any app code yet. I want:
1. Row counts, date ranges, and which accounts and securities trade in which currencies.
2. Anything suspicious: prices that look off by a scale factor, currencies with no FX
   rate, gaps on weekends and holidays, negative positions, missing years.
3. For each issue: the evidence (exact rows), the possible readings, and which you'd assume.
4. Every term in the brief that has more than one possible meaning ("last quarter",
   "return", "allocation") and the convention you'd use.
```

*Why:* most of the score depends on the data quirks (GB1 priced in pence, the CHF fee). Getting the AI to find them with evidence comes before any design.

## Prompt 2: architecture as something I can review

```
Write architecture.md:
- a table mapping every requirement in the brief to the component that meets it;
- the data issues and your assumption for each;
- the finance conventions written precisely (Modified Dietz day counting,
  start and end values, FX on the flow date, average cost);
- a constraint: the LLM never does arithmetic. It writes SQL against prepared views,
  and every number in an answer must appear in a query result.
Flag anything you're unsure of as an open question; don't guess.
```

I review this and answer the open questions myself before going on.

## Prompt 3: a phased plan, each phase with a test for "done"

```
Turn architecture.md into IMPLEMENTATION_PLAN.md: the tech stack (one line on why
for each), then phases sized for about 5 hours in total. Each phase needs:
the files it touches, a concrete "done when" test, and a time budget.
Order the phases so that correctness is proven before the LLM is involved:
data layer → independent ground truth → agent → evals → UI → README.
```

## Prompt 4: the data layer, which carries most of the risk

```
Phase 1. Build the DuckDB layer: load the CSVs with explicit types, a clean.sql that
fixes the data issues (each with a comment), then semantic views and macros for
holdings, value on a date, Modified Dietz, realized and unrealized gains, fees,
income and allocation.
Shares must come back already in percent. Dates outside the data must return
nothing, not zero. Done when a scratch script answers the 6 required questions
from the views alone. Show me those 6 numbers. Don't commit.
```

## Prompt 5: independent proof that the numbers are right

```
Phase 2. Write evals/ground_truth.py in pandas only, with no imports from the SQL
layer, so a bug can't hide in shared code. Fix the data issues with its own code.
Then write tests:
- invariants (positions never negative, cash reconciles);
- the $50k deposit example for Modified Dietz;
- a cross-check that SQL and pandas agree to the cent on every question.
After that, deliberately break the GB1 fix and the Dietz weights and confirm the
tests fail. Report how many fail. Then put the code back.
```

The deliberate-breakage check is the step people skip. It shows the tests can actually catch mistakes.

## Prompt 6: the agent, made hard to fool

```
Phase 3. Build a tool-calling loop with LiteLLM. The tools are run_sql,
final_answer and cannot_answer.
Guards:
- sqlglot allows exactly one SELECT, blocks file-reading functions, and runs on a
  read-only connection;
- every number in final_answer must appear in a cited query result, otherwise
  send it back to the model.
Write two prompt versions: v1 minimal; v2 with the conventions, the data issues
and examples. Track latency, tokens and cost for every question.
Test the loop with a fake model, so the tests need no API keys.
```

## Prompt 7: evals I can't game

```
Phase 4. Write 25 or more questions in YAML: the 6 required ones, plus edge cases
(a weekend date, a date after the data ends, ambiguous wording) and questions it
should refuse. Expected answers come only from ground_truth.py.
The runner scores with stated tolerances, saves after every question, can resume
after a rate limit, and writes a report: accuracy by category, p50/p95 latency and
cost for each configuration.
Configurations: a closed model vs an open-weight one, and prompt v1 vs v2.
When a question fails, show me the SQL. Don't tune the prompts to the eval questions.
```

## Prompt 8: a UI that shows the evidence

```
Phase 5. FastAPI with POST /ask. A React page: question box, the 6 required
questions as example buttons, an answer card (value, unit, one-line explanation,
refusal state), and the SQL plus result rows for each query.
Check it in the browser with a value question, a table answer, a refusal and a
weekend date.
```

## Prompt 9: the README in my words

```
Phase 6. Draft the README: setup in 5 commands or fewer, how it works, and the
eval table. For the analysis: show the hand-check working, the $50k example
(naive vs Modified Dietz), the most common failure type from the real eval
results, and the data issues with my assumptions.
Keep the analysis to one page. I'll rewrite the analysis in my own voice.
```

## Prompts I'd use throughout

- **Review checkpoint:** "What's working, what's broken, what's left? List anything you assumed without checking."
- **Stop and question:** "Before you fix this, explain the root cause and the evidence for it."
- **Control:** "Don't commit. Show me the diff summary and suggest a commit message."
- **When it fails:** "Don't retry blindly. Measure how often it happens and why, then propose one fix."

## How each prompt maps to what was built

| Prompt | Deliverable in this repo | Evidence it worked |
|---|---|---|
| Pre-work + 1 | Data profile and D1–D5 assumptions in [architecture.md](../architecture.md) | `GB1` priced in pence and the `T0127` CHF fee caught with row-level evidence before any design |
| 2 | [architecture.md](../architecture.md): requirement→component table, conventions, zero-LLM-arithmetic constraint | Open data assumptions surfaced for my review before coding |
| 3 | [IMPLEMENTATION_PLAN.md](../IMPLEMENTATION_PLAN.md): stack, phases, “done when” tests | Correctness proven before the LLM: data → ground truth → agent → evals → UI → README |
| 4 | `clean.sql`, `loader.py`, `semantic.sql` | 6 required answers from the views alone; out-of-range dates return no rows (`e5d8c3c`) |
| 5 | pandas-only `ground_truth.py`, `test_semantic.py`, `test_dietz.py`, `test_crosscheck.py` | 49 tests; removing the GB1 fix fails 10, reversing the Dietz weights fails 4 (`f021be3`) |
| 6 | `loop.py`, `guards.py`, `tools.py`, prompts v1/v2 | Fake-model tests need no API keys; 81 tests (`6a08ce3`) |
| 7 | 28-question `questions.yaml`, `run_eval.py`, `results/report.md` | A 27/28, B 25/28, C 27/28 (all 6/6 required); failures shown with SQL; save-per-question and `--resume` |
| 8 | `api.py` (`POST /ask`), React `App` / `AnswerCard` / `SqlPanel` / `RowsTable` | Browser checks: value, per-account table, refusal, Saturday date |
| 9 | Root [README.md](../README.md) | Hand-check $1,011,411.53, $50k naive-vs-Dietz example, failure analysis, data assumptions |
| Throughout | Review / root-cause / no-commit / measure-before-retry | Every commit reviewed by me; Config B tool-call failures measured before one targeted fix |

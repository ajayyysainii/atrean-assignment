# Implementation plan — "Ask My Portfolio" agent

This is the build plan for [architecture.md](architecture.md), which it follows. Budget: **about 5 hours** in 6 phases. Each phase ends with a git commit and something that runs.

## 1. Tech stack

### 1.1 Local toolchain (already installed on this machine)

| Tool | Version | Used for |
|---|---|---|
| Python | 3.13 (project pins `>=3.11`) | backend, agent, evals |
| uv | 0.12 | Python env + lockfile (`uv sync`, `uv run`) |
| Node / npm | 22 / 10 | frontend |
| GNU Make | 3.81 | the one-command entry points |
| git | 2.50 | version control (repo not initialised yet) |
| Ollama | installed, not running | optional local fallback for the open-source model |

### 1.2 Backend (`backend/pyproject.toml`)

| Package | Role | Why this one |
|---|---|---|
| `duckdb` | Query engine over the CSVs | Recommended by the brief. In-process, `read_csv_auto`, window functions, `ASOF JOIN`, table macros |
| `litellm` | One LLM client for every provider | Same code for OpenAI and Groq/Ollama. Returns token usage, and `completion_cost()` gives cost per call |
| `fastapi` + `uvicorn` | HTTP API | Small, typed, auto docs at `/docs` |
| `pydantic` | `AgentResult` and request models | Shared by the API and evals |
| `sqlglot` | SQL guard | Parses the SQL to check for one statement, SELECT/WITH only, and no DDL/DML/ATTACH/COPY |
| `python-dotenv` | Loads `backend/.env` | Keys stay out of git |
| `pandas` | **Ground truth only** | Independent of the DuckDB semantic layer |
| `pyyaml` | `questions.yaml` | Readable eval set |
| `pytest` | Tests | Semantic layer, guards, cross-checks |

Not used on purpose: LangChain/LlamaIndex (a hand-rolled loop is smaller and can be changed live without AI), an ORM, or a database server.

### 1.3 LLM configurations

| Config | Model | Provider | Prompt | Role |
|---|---|---|---|---|
| **A** | `gpt-4.1-mini` | OpenAI | v2 | Closed model, baseline |
| **B** | `groq/openai/gpt-oss-120b` | Groq (OpenAI-compatible) | v2 | Open-weight model (required). Replaces Llama 3.3 70B, which LiteLLM no longer lists for Groq |
| C (optional) | `gpt-4.1-mini` | OpenAI | v1 | Prompt ablation, v1 vs v2 |
| Fallback for B | `qwen2.5-coder:32b` | local Ollama | v2 | Only if Groq isn't available. Cost is $0 |

Each config is one `MODEL` + `PROMPT_VERSION` pair, set in `backend/.env` or on the `run_eval.py` command line.

### 1.4 Frontend (`frontend/`, already scaffolded)

React 19 + Vite + TypeScript and plain CSS. No UI library, state library or router. The only change to the scaffold is adding a `/api → http://localhost:8000` proxy in `vite.config.ts`.

## 2. Phases

### Phase 0 — Repo skeleton (15 min)

- `git init`, then add `.gitignore` (`.env`, `.venv`, `node_modules`, `__pycache__`, `frontend/dist`).
- `backend/.env.example` with `OPENAI_API_KEY=`, `GROQ_API_KEY=`, `MODEL=gpt-4.1-mini`, `PROMPT_VERSION=v2`.
- `backend/pyproject.toml` with the deps above, then `uv sync`.
- `Makefile` targets: `setup`, `dev`, `api`, `web`, `test`, `eval`, `ground-truth`.
- `ai-logs/` folder; export this chat there at the end.

**Done when:** `make setup` succeeds from a clean clone. Commit: "skeleton".

### Phase 1 — Data layer (75 min, the most important phase)

Files: `backend/app/db/loader.py`, `clean.sql`, `semantic.sql`.

1. `loader.py`: `get_conn()` creates an in-memory DuckDB, loads the 5 CSVs with explicit types (`DATE`, `DECIMAL`), runs `clean.sql` then `semantic.sql`, and returns the connection. A second function gives a read-only cursor for the agent.
2. `clean.sql`:
   - `prices_clean`: GB1 `close / 100` (D1).
   - `transactions_clean`: recorded currency kept; a `note` flags any currency with no FX rate, such as T0127 (D2).
3. `semantic.sql`, built bottom-up and checked one view at a time:
   - `calendar`, which is the distinct dates in `prices`.
   - `signed_txns`: cash delta (+DEPOSIT/SELL/DIVIDEND/INTEREST, −WITHDRAWAL/BUY/FEE), unit delta (+BUY, −SELL), and the USD amount at that day's FX.
   - `daily_positions` and `daily_cash`: running sums over `calendar × account (× security)`.
   - `daily_values`: one row per date, account and holding (or cash), with `asset_class` and USD value, via an `ASOF JOIN` to prices/FX.
   - Macros:
     - `portfolio_value(d)`
     - `modified_dietz(start, end)`, which returns per account plus a TOTAL row and shows V_start, V_end, F, ΣwF and R
     - `realized_gains` (running average cost per account/security, done with a window or a recursive CTE)
     - `unrealized_gains(d)`
     - `income`
     - `coverage`
4. Average cost: compute the running cost basis with a window over BUY/SELL in date order. If the SQL gets complicated, do it in a small Python function that registers its result as a DuckDB table. This still counts as "arithmetic in code".

**Done when:** a scratch script prints sensible answers for the 6 required questions using the views only. Commit: "data layer".

### Phase 2 — Independent ground truth + tests (45 min)

Files: `backend/evals/ground_truth.py`, `backend/tests/`.

1. `ground_truth.py` uses **pandas only**. It reads the CSVs directly and applies D1/D2 with its own code. It recomputes positions, cash, values, Modified Dietz, average-cost realized gains, fees and allocation. Run it with `python -m evals.ground_truth`, and it writes `evals/expected.json` keyed by question id.
2. Tests:
   - `test_semantic.py`:
     - positions never go negative;
     - cash reconciles;
     - value on the first deposit day equals the deposits;
     - GB1 T0046 values at its trade amount;
     - T0127 is flagged and left out of ACC-3's cash and USD fees.
   - `test_dietz.py`: the README's $50k example (V_start 100,000, deposit 50,000 on day 91 of 92, V_end 152,000) gives about 1.99%, against a naive 52%.
   - `test_crosscheck.py`: the SQL answers for the 6 required questions match `expected.json` to within 0.01. **This is the main proof that the numbers are right.**

If the cross-check fails, work out which side is wrong by hand (one holding at a time) and write the finding down for the README.

**Done when:** `make test` passes. Commit: "ground truth + tests".

### Phase 3 — Agent (60 min)

Files: `backend/app/agent/{loop.py, tools.py, guards.py, prompts/v1.md, prompts/v2.md}`, `backend/app/config.py`.

1. `tools.py`: JSON schemas for `run_sql`, `final_answer` and `cannot_answer`, plus the `run_sql` implementation (guard → execute → cap at 200 rows → `{query_id, columns, rows}` or `{error}`).
2. `guards.py`:
   - `check_sql(sql)` uses sqlglot and allows exactly one statement, whose root is Select/With/Union. It also blocks unsafe functions (`read_csv`, `read_parquet`, file access).
   - `check_numbers(value, cited_queries)` requires every numeric value to appear in a cited result row, within a tolerance of 0.5% or 0.01. It also accepts ×100 and ÷100 for percentages.
3. `loop.py`: `ask(question, model, prompt_version) -> AgentResult`.
   - Build the system prompt: the template plus schema and view descriptions taken from `information_schema` at startup.
   - Loop for at most 8 turns:
     - call `litellm.completion(tools=...)`;
     - run tool calls;
     - stop on `final_answer` (after the number guard passes) or `cannot_answer`.
   - Add up tokens and cost (`litellm.completion_cost`) and time the run.
   - On a guard failure, send the reason back to the model once, then mark the result `error`.
4. Prompts:
   - **v1**: schema + the 3 rules (only use tool numbers, refuse when out of coverage, cite queries).
   - **v2**: v1 + conventions (§5.1 of the architecture) + data issues D1–D5 + "prefer the semantic macros" + 4 short worked examples (valuation, Dietz, fees by account, refusal).
5. A CLI for manual checks: `uv run python -m app.agent "question"` prints the result as JSON.

**Done when:** all 6 required questions give correct answers (or the correct refusal) from the CLI with config A. Commit: "agent".

### Phase 4 — Eval harness (50 min)

Files: `backend/evals/{questions.yaml, run_eval.py}`, `results/`.

1. `questions.yaml` has about 26 questions:

   | Category | # | Examples |
   |---|---|---|
   | Valuation | 4 | the 6 required questions + ACC-3 on a weekend date + per-currency value |
   | Return | 4 | highest Q3 return, total Q2 return, ACC-4 YTD |
   | Fees | 3 | 2026 by account, total in USD, by month |
   | Realized / unrealized | 4 | realized 2026, realized ACC-1, unrealized on 2026-11-30, the largest losing sale |
   | Allocation | 3 | equity share on 06-30, top 3 holdings, bond share |
   | Income | 3 | dividends 2026, USBF dividend yield 2026 (ambiguous wording) |
   | Unanswerable | 4 | bond fund yield 2025, 2025 performance, crypto holdings, next-year forecast, a date after 2026-11-30 |
   | Ambiguous | 1 | "the bond fund's dividends" |

2. `run_eval.py --configs A,B` works as follows:
   - For each config and each question it calls `ask()` directly (no HTTP) and scores the result against `expected.json`. Scoring uses a numeric tolerance, per-label checks for tables, and treats refusing correctly as a pass.
   - It saves `results/<config>.json`.
   - It renders `results/report.md`, which has:
     - a summary comparison table (accuracy overall and by category, p50/p95 latency, total cost);
     - a per-question table (question, expected, got A/B, ✓/✗, latency, tokens, cost).
   - It runs questions in sequence (simple, and stays under rate limits) and retries once on a provider error.
3. `make eval` = `ground-truth` → `run_eval --configs A,B`.

**Done when:** `make eval` writes `report.md` with both configs. Commit: "evals" (with the results committed).

### Phase 5 — API + UI (45 min)

1. `backend/app/api.py`:
   - `POST /ask` → `AgentResult`;
   - `GET /health`;
   - `GET /examples`, which returns the 6 required questions;
   - CORS for `localhost:5173`.
   - The DuckDB connection is built once at startup.
2. Frontend:
   - `src/api.ts`: a typed `ask()` call.
   - `App.tsx`: the input, example chips and a loading state.
   - `components/AnswerCard.tsx`: the value or table, the unit, the explanation, and a "Can't answer: …" variant.
   - `components/SqlPanel.tsx`: a `<details>` element per query, showing the SQL in a `<pre>`.
   - `components/RowsTable.tsx`: the columns and rows of each query.
   - Footer: model, latency, tokens and cost.
3. `make dev` runs `uvicorn` and `vite` together (`make -j2 api web`).

**Done when:** you can ask all 6 questions in the browser and see the answer, the SQL and the rows. Commit: "api + ui".

### Phase 6 — README + analysis (40 min)

`README.md`:

- 4-command setup;
- how to run it, the tests and the evals;
- the eval comparison table (copied from `report.md`);
- the **1-page analysis**:
  1. a hand-check of the total value on 2026-09-30 (a holdings × price × FX table plus cash, summed);
  2. the $50k example: naive 52% vs Modified Dietz ≈ 1.99%;
  3. the most common failure category from the eval, why it fails, and the fix;
  4. D1–D5 and the conventions;
- "with another week";
- the AI-use disclosure that points to `/ai-logs`.

Export the AI logs into `ai-logs/`. Final commit, then zip the repo with `.git` or push it to a private repo.

## 3. Time budget

| Phase | Time | Running total |
|---|---|---|
| 0 Skeleton | 0:15 | 0:15 |
| 1 Data layer | 1:15 | 1:30 |
| 2 Ground truth + tests | 0:45 | 2:15 |
| 3 Agent | 1:00 | 3:15 |
| 4 Evals | 0:50 | 4:05 |
| 5 API + UI | 0:45 | 4:50 |
| 6 README | 0:40 | 5:30 |

If time runs short, cut in this order: optional config C, `/schema`, the unrealized-gain questions, UI polish. Never cut: correct numbers, the cross-check tests, the two-config eval, or the README analysis.

## 4. Risks and mitigations

| Risk | Mitigation |
|---|---|
| Average cost in pure SQL gets messy | Compute it in Python and register it as a DuckDB table (still code, not LLM) |
| The open-source model calls tools badly | gpt-oss-120b on Groq supports tool calling. Keep tool schemas small. The fallback is Qwen-Coder through Ollama |
| The LLM ignores the macros and writes raw SQL | Prompt v2 examples. The number guard catches invented numbers. The eval category accuracy shows where |
| Ground truth and SQL agree but are both wrong | Hand-check one answer for the README. Unit-test Dietz against a hand-worked example |
| API costs | gpt-4.1-mini and Groq are cheap or free. A full eval of 2 configs × 26 questions should cost under $1 |
| A live-session change | Keep the logic in named SQL views and short Python functions. A change such as "add a new metric" is one macro plus one prompt line |

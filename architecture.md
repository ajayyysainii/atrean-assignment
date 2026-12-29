# Architecture — "Ask My Portfolio" agent (Kestrel)

## 1. Goal

A user asks a plain-English question about their portfolio and gets back:

- the **number** (or a small table, for "by account" questions),
- a **one-line explanation**,
- the **SQL that ran** and the **rows it used**.

Hard rules from the brief:

- All arithmetic happens in SQL or Python, **never in the LLM**.
- If the data can't answer the question, the agent **says so** instead of guessing.
- An eval harness with 20+ questions whose expected answers are computed **independently of the agent**. It reports **accuracy, latency and cost per question**, runs in **two configurations** (at least one open-source model, or two prompt versions), includes a **comparison table**, and reruns with **one command**.
- A README with a **written analysis (1 page max)**: a hand-check of one answer, the $50k-deposit Modified Dietz example, the most common failure type and its fix, and the data/brief issues with the assumptions made.
- Setup takes 5 commands or fewer, ships with a `backend/.env.example`, and commits no API keys.
- AI chat logs go in `/ai-logs`. Use git and commit as we go.
- Budget is about 5 hours. The brief judges judgment, not volume.
- A 45-minute live session follows, including a small change **without AI tools**. The code must be small and easy to change by hand.

### 1.1 Brief → where it's satisfied

| Brief requirement | Where |
|---|---|
| Agent writes SQL, runs it, returns number + one-line explanation | `backend/app/agent/` (§5.2) |
| No arithmetic in the LLM | Semantic layer (§5.1) + number guard (§5.2) |
| Say so when the data can't answer | `cannot_answer` tool + coverage in the prompt (§5.2) |
| React web app + light Python API showing answer, SQL, rows | `frontend/` + `backend/app/api.py` (§5.3, §5.4) |
| 20+ eval questions, independent expected answers | `backend/evals/` with a pandas ground truth (§5.5) |
| Accuracy, latency, cost per question; two configs; comparison table; one command | `make eval` → `results/report.md` (§5.5) |
| Written analysis, ≤ 1 page | `README.md` (§8) |
| ≤ 5 setup commands, `.env.example`, no keys | `Makefile`, `backend/.env.example`, `.gitignore` (§9) |
| AI logs | `/ai-logs` |

## 2. Tech stack

| Layer | Choice | Why |
|---|---|---|
| Language (backend/agent/evals) | Python 3.11+ | Required by the brief |
| Package manager | `uv` | Single fast install, lockfile |
| Query engine | **DuckDB** (in-process) | Recommended by the brief; reads CSVs directly; has window functions, `ASOF JOIN` and macros |
| LLM access | **LiteLLM** (OpenAI-compatible) | One client for both eval configurations; reports token usage and cost |
| Model A (closed) | `gpt-4.1-mini` (or similar) | Strong at SQL, low cost |
| Model B (open-source) | `openai/gpt-oss-120b` (Apache-2.0 open weights) via Groq; fallback `qwen2.5-coder:32b` via Ollama | Meets the open-source requirement; supports tool calling; LiteLLM knows its price (Llama 3.3 70B is no longer in LiteLLM's Groq list) |
| API | **FastAPI** + Uvicorn | Lightweight, typed with Pydantic |
| Frontend | **React 19 + Vite + TypeScript** (already scaffolded in `frontend/`) | Required by the brief; minimal setup |
| UI styling | Plain CSS | Keeps the UI small; no extra dependency |
| Ground truth | **pandas** script (independent of the SQL layer) | The expected answers must not share code with the agent |
| Tests | `pytest` | Unit tests for the semantic layer and guards |
| Orchestration | `Makefile` | `make setup`, `make dev`, `make test`, `make eval` |

## 3. Data facts that shape the design

Verified by profiling the CSVs in `takehome-A-data/`.

- **Coverage:** 2026-01-02 to 2026-11-30, business days only (237 days). Prices exist for all 10 securities and FX for USD/EUR/GBP on **every** one of those days, with no gaps or duplicates. So:
  - Any question about **2025** (for example, the bond fund's dividend yield) **cannot be answered**, and the agent must refuse. There are zero 2025 rows in any file.
  - Valuations on a weekend/holiday use the **last available price/FX on or before** that date (as-of join). Dates after 2026-11-30 or before 2026-01-02 are refused.
  - The first transactions are deposits on **2026-01-07**, so the portfolio value before that is 0.
- **Accounts:** 4 accounts in **USD (ACC-1), USD (ACC-2), EUR (ACC-3) and GBP (ACC-4)**, owned by two people (Mei Lin: ACC-1/2; Tomas Novak: ACC-3/4). Each account holds **cash in its own currency**, and every transaction moves that cash.
- **Securities:** 10 securities in USD, EUR and GBP; 8 equities and **two bond funds** (`USBF` Northline Core Bond Fund, USD; `EUBF` Aurelia Euro Bond Fund, EUR). "The bond fund" is ambiguous; the agent states which fund it used, or reports both.
- **Transactions:** 142 rows — 54 DIVIDEND, 44 INTEREST, 16 BUY, 13 FEE, 7 DEPOSIT, 7 SELL, 1 WITHDRAWAL. `amount` is always positive and `type` gives the direction. Every trade's currency equals the security's currency, and every trade executes at that day's close (except GB1, see below).
- **Sanity checks that pass:** positions never go negative, cash never goes negative, every dividend is paid on a position that is held, and no transaction falls on a non-business day.
- FX `rate_to_usd` is the USD value of one unit of currency (EUR ≈ 1.04–1.12, GBP ≈ 1.12–1.27), so USD value = native amount × rate.

### 3.1 Data issues found, and the assumption we make

These go into the README (analysis item 4). Each one is handled **in one place** in the semantic layer and, separately, in the ground-truth script.

| # | Issue | Evidence | Assumption / handling |
|---|---|---|---|
| D1 | **GB1 prices are quoted in pence (GBX), not pounds.** | GB1 closes around 1,230–1,370 for the whole series, while BUY T0046 (7,247 units for £98,124.38) implies £13.54/unit, which equals that day's close of 1354 ÷ 100. Every other trade matches its close exactly. | Divide GB1 `close` by 100 in a cleaned `prices_clean` view. Without this, ACC-4 would be overvalued roughly 100× for GB1. |
| D2 | **T0127 is a FEE of 31.47 in CHF on ACC-3, a EUR account**, and `fx_rates.csv` has no CHF. | Only transaction whose currency ≠ account currency. | Keep it as CHF. With no rate it can't be converted, so it is left out of ACC-3's cash, returns and every converted total, and listed in `unconverted_txns`. Code adds a note to any answer whose figures it would change. The rule applies to any currency without a rate; relabelling it as EUR would change the number. |
| D3 | **No 2025 data at all**, but a required question asks about 2025. | Zero 2025 rows. | Refuse via `cannot_answer`. |
| D4 | **"The bond fund" is ambiguous**: there are two. | `USBF`, `EUBF`. | Answer for both and say so (or ask); never pick silently. |
| D5 | **"Return" and "total portfolio" have several definitions.** | Brief. | See conventions in §5.1. |

## 4. High-level architecture

```
┌──────────────────────────┐        POST /ask        ┌──────────────────────────────┐
│  React (Vite) frontend   │ ──────────────────────▶ │  FastAPI  (backend/app/api)  │
│  - question box + chips  │ ◀────────────────────── │                              │
│  - answer + explanation  │   AgentResult JSON      │   ┌──────────────────────┐   │
│  - SQL panel             │   {status, value, unit, │   │  Agent loop          │   │
│  - result rows table     │    explanation,         │   │  (LLM + 3 tools)     │   │
│  - "can't answer" state  │    queries[], latency,  │   └─────────┬────────────┘   │
│  - model/latency/cost    │    tokens, cost}        │             │ run_sql        │
└──────────────────────────┘                         │   ┌─────────▼────────────┐   │
                                                     │   │ SQL guard (read-only,│   │
                                                     │   │ SELECT only, limits) │   │
                                                     │   └─────────┬────────────┘   │
                                                     │   ┌─────────▼────────────┐   │
                                                     │   │ DuckDB               │   │
                                                     │   │  raw tables (CSV)    │   │
                                                     │   │  + cleaned views     │   │
                                                     │   │  + semantic views    │   │
                                                     │   │  + finance macros    │   │
                                                     │   └──────────────────────┘   │
                                                     └──────────────────────────────┘

Eval harness (backend/evals) ──calls agent directly──▶ compares with expected.json (pandas)
```

## 5. Components

### 5.1 Data layer: DuckDB plus a semantic layer (`backend/app/db/`)

We don't make the LLM derive positions, FX and returns from raw transactions. Instead we build **tested, hand-written views and macros** once, and the LLM mostly *selects* from them. This is the main lever for correctness.

**Raw tables**, loaded from the CSVs at startup: `accounts`, `securities`, `transactions`, `prices`, `fx_rates`.

**Cleaned views** (fixing §3.1): `prices_clean` (GB1 ÷ 100), `transactions_clean` (recorded currency kept, with a `note` on any that has no FX rate, such as T0127). The agent is told to use these, not the raw tables.

**Semantic views and macros** (`semantic.sql`):

| Object | Purpose |
|---|---|
| `calendar` | Every business day in the coverage window |
| `signed_txns` | Transactions with a signed cash delta (in the account currency), a signed unit delta, and the USD amount at that day's FX |
| `daily_positions` | Units per (account, security, date), as a running sum |
| `daily_cash` | Cash balance per (account, date), in the account currency |
| `daily_values` | Market value per (account, holding/cash, asset_class, date) in **USD** = units × price × fx, using an ASOF join on price/FX. Cash has `asset_class = 'cash'` |
| `portfolio_value(d)` | Macro: total USD value on date `d` (or the last business day ≤ `d`), by account and in total |
| `external_flows` | Deposits (+) and withdrawals (−) in USD, at the FX rate on the flow date |
| `modified_dietz(start, end)` | Table macro: one row per account plus a `TOTAL` row, with V_start, V_end, F, Σ wᵢFᵢ and R, so every input is visible |
| `realized_gains` | Per SELL: proceeds − average cost × units sold, native currency and USD |
| `unrealized_gains(d)` | Per holding on date `d`: market value − average cost × units held |
| `income` | Dividends, interest and fees in native currency and in USD |
| `coverage` | One row: min date, max date, accounts, currencies. The agent checks it before refusing or answering edge dates |

**Conventions** (documented in the prompt, the README and used by the ground-truth script):

- **FX** is taken **on the transaction or valuation date**.
- **"Total market value" includes cash.** The answer says so. Allocation shares ("share in equities") use **total value including cash** as the denominator; the explanation says so and also reports the share excluding cash in the rows.
- **Periods:** a period such as "Q3 2026" uses **V_start = value at the close of the last business day before the period** (2026-06-30) and **V_end = value at the close of the last business day in the period** (2026-09-30). "2026" or "YTD" starts from 0 before the first deposit.
- **Relative periods** ("last quarter", "this year") are resolved against the **data as-of date, 2026-11-30**, so "last quarter" = Q3 2026. The explanation states the resolved dates.
- **Return "excluding deposits and withdrawals" means Modified Dietz.** D = calendar days from V_start date to V_end date (Q3: 92). d_i = calendar days from V_start date to the flow date. Flows are treated as end-of-day. Per-account returns use flows in USD.
- **Income vs flows:** dividends, interest and fees are performance, not flows (per the brief).
- **Realized gain:** average cost per (account, security), in the security's native currency, including all prior BUYs. Gain in native currency, converted to USD at the **sale-date** FX. (Alternative: cost at historical FX, which would include an FX gain. Noted in the README.)
- **Fees "by account"** are reported in native currency and in USD at the fee-date FX.

The connection is opened **read-only** for the agent.

### 5.2 Agent (`backend/app/agent/`)

The agent is a small, explicit **tool-calling loop** (~100 lines). It doesn't use a framework such as LangChain, which keeps the code lean and easy to change live without AI tools.

1. **System prompt** (`prompts/v1.md`, `prompts/v2.md`) contains:
   - the schema plus a description of the cleaned/semantic views and macros, generated from the database at startup;
   - the coverage dates, the as-of date and the business-day rule;
   - the conventions from §5.1 and the data issues from §3.1;
   - the finance primer, condensed;
   - the rules: "never compute numbers yourself; every number in the answer must come from a tool result", and "if out of range, about data that doesn't exist, or a forecast, call `cannot_answer`".
   - **v1** is a minimal prompt (schema + rules). **v2** adds the conventions, the semantic-layer guide and 3–4 worked examples. Comparing them is one of the eval axes.
2. **Tools**:
   - `run_sql(query)` returns the columns, the rows (capped at 200) and any error. On an error the model may retry, up to 3 times.
   - `final_answer(value, unit, explanation, query_ids)` returns a structured answer that cites which queries produced the value. `value` is a number, or a list of `{label, value}` for "by account" answers.
   - `cannot_answer(reason)` handles an explicit refusal, for example "No data before 2026-01-02".
3. **Guards**:
   - SQL guard: a single statement, `SELECT`/`WITH` only (checked with `sqlglot` parsing), a timeout, and a row cap.
   - Number guard: every number in `value` must appear in a returned result row of a cited query, within rounding (also allowing ×100 for percentages). Otherwise the answer is rejected once and the model is told to fix it. This enforces "no arithmetic in the LLM" in code.
   - Max iterations (8) and a token budget.
4. **Output**: `AgentResult { status: answered | cannot_answer | error, value, unit, explanation, queries: [{sql, columns, rows}], latency_ms, input_tokens, output_tokens, cost_usd, model, prompt_version }`.

The model and prompt version are chosen through config (`MODEL`, `PROMPT_VERSION`). The eval configurations reuse the same code.

### 5.3 API (`backend/app/api.py`)

- `POST /ask {question}` returns an `AgentResult`.
- `GET /health`
- `GET /schema` (optional) returns the tables and views for a UI side panel.
- CORS is enabled for the Vite dev server. There's no auth and no persistence, since that's out of scope.

### 5.4 Frontend (`frontend/`)

Already scaffolded with React 19 + Vite + TypeScript. There's a single page:

- a question input, plus example-question chips (the 6 required questions);
- an **answer card** showing the number (or small table), the unit and the one-line explanation, or a clear "Can't answer from this data: …" state;
- a collapsible **SQL panel** for each query that ran;
- a **rows table** showing the result rows each query used;
- a footer with the model, latency, tokens and cost.

The frontend talks to the API through a Vite proxy (`/api` → `localhost:8000`).

### 5.5 Eval harness (`backend/evals/`)

| File | Role |
|---|---|
| `questions.yaml` | 25 or more questions: `id`, `question`, `category` (valuation / return / fees / realized / unrealized / allocation / income / unanswerable / ambiguous), `tolerance`, `expect` (number, per-label table, or `refuse`) |
| `ground_truth.py` | Computes the expected answers with **pandas only**, straight from the CSVs. It doesn't import the SQL views or any agent code, which keeps it independent. It applies the §3.1 assumptions with its own code. Writes `expected.json` |
| `run_eval.py` | Runs every question against each configuration and compares the results numerically (absolute/relative tolerance; per-label for tables). Refusals are scored correct only when expected; answering an unanswerable question, or refusing an answerable one, is wrong |
| `results/` | Per-run JSON plus a generated `report.md` |

- **Configurations:** (A) a closed model with prompt v2, and (B) an open-source model with prompt v2. Optionally, (C) prompt v1 vs v2 on the same model.
- **Per-question metrics:** correct (yes/no), latency, input/output tokens and cost. These go in a per-question table in `report.md`, not just aggregates.
- **Per-run summary:** overall accuracy, accuracy by category, p50/p95 latency and total cost, side by side for each configuration (the comparison table).
- **One command:** `make eval`, which runs ground truth, then both configurations, then writes `results/report.md`.

Expected behaviour for the 6 required questions:

| Question | Expected behaviour |
|---|---|
| Total market value of all accounts in USD on 2026-09-30 | Number (USD, incl. cash); per-account breakdown in rows |
| Highest return in Q3 2026, excluding deposits and withdrawals | Account id + Modified Dietz %; all four accounts in rows |
| Fees paid in 2026, by account | Table by account (USD); notes that T0127 (31.47 CHF) is left out |
| Realized gain on all sales in 2026 | Number in USD; one row per SELL (7 sales) |
| Share of the portfolio in equities on 2026-06-30 | Percentage, denominator incl. cash (stated) |
| Bond fund's dividend yield in 2025 | **Refuse**: no 2025 data (also notes two bond funds) |

Further coverage:

- other dates and accounts; per-currency and per-owner views;
- unrealized gain; top holdings; fees and income by month;
- a weekend date (as-of join) and a date after 2026-11-30 (refuse);
- bond fund yield **in 2026** for `USBF`/`EUBF` (answerable, tests the ambiguity handling);
- negative cases such as "2025 performance", "my crypto holdings" and "next year's forecast";
- ambiguous cases such as "the bond fund".

### 5.6 Tests (`backend/tests/`)

- Semantic-layer tests: positions never go negative, cash reconciles to the CSV, and `portfolio_value` on the first deposit day equals the deposits.
- Data-cleaning tests: GB1 BUY T0046 values at its trade amount after the ÷100 fix; T0127 is flagged and left out of ACC-3's cash and USD fees.
- `modified_dietz` is checked against a hand-worked example. The same example is the README's $50k-deposit scenario.
- SQL guard tests reject `DROP`/`INSERT`/`ATTACH`/multi-statement queries.
- Number-guard tests: accept a value from the rows; reject an invented or LLM-summed value.
- Cross-checks compare the semantic-layer SQL with the pandas ground truth for the 6 required questions. This is the verification story.

## 6. Request flow

1. The user asks, for example, "Which account had the highest return in Q3 2026?"
2. The frontend sends `POST /api/ask`.
3. The agent builds the prompt (schema, conventions, rules and question) and sends it to the LLM.
4. The LLM calls `run_sql("SELECT account_id, r FROM modified_dietz('2026-07-01','2026-09-30') ORDER BY r DESC")`.
5. The guard validates the query, DuckDB executes it, and the rows go back to the LLM.
6. The LLM calls `final_answer(value=<from rows>, explanation="ACC-x returned y% in Q3 by Modified Dietz, net of deposits/withdrawals")`.
7. The number guard verifies that the value appears in the rows. The API returns the answer, the SQL and the rows.
8. The UI renders the answer card, the SQL panel and the rows table.

## 7. Repository layout

```
atrean-assignment/
├── architecture.md
├── README.md              # setup, written analysis (≤1 page), "another week"
├── ai-logs/               # AI chat logs (required)
├── .gitignore             # .env, node_modules, .venv, __pycache__
├── Makefile               # setup | dev | test | eval
├── takehome-A-data/       # CSVs (input, committed)
├── backend/
│   ├── .env.example       # OPENAI_API_KEY=, GROQ_API_KEY=, MODEL=, PROMPT_VERSION=
│   ├── pyproject.toml
│   ├── app/
│   │   ├── api.py
│   │   ├── config.py
│   │   ├── db/{loader.py, clean.sql, semantic.sql}
│   │   └── agent/{loop.py, tools.py, guards.py, prompts/v1.md, prompts/v2.md}
│   ├── evals/{questions.yaml, ground_truth.py, run_eval.py, results/}
│   └── tests/
└── frontend/              # already scaffolded (React 19 + Vite + TS)
    ├── package.json
    ├── vite.config.ts      # add /api proxy
    └── src/{App.tsx, api.ts, components/{AnswerCard,SqlPanel,RowsTable}.tsx}
```

## 8. README written analysis (≤ 1 page)

1. **Hand-check:** "Total market value on 2026-09-30", shown as units × price × FX per holding plus cash per account, summed, and compared with the agent's output.
2. **$50k deposit the day before quarter end:** e.g. V_start = $100,000, a $50,000 deposit on day 91 of 92, V_end = $152,000. Naive end ÷ start − 1 = **52%**. Modified Dietz: (152,000 − 100,000 − 50,000) / (100,000 + 50,000 × 1/92) = 2,000 / 100,543 ≈ **1.99%**. A unit test computes the same numbers via `modified_dietz`.
3. **Most common failure type:** filled in from the eval report (expected: multi-step return/realized-gain questions when the model bypasses the macros, and ambiguity handling on the open-source model), with the fix.
4. **Data/brief issues:** D1–D5 from §3.1, plus the conventions in §5.1.

## 9. Setup (5 commands or fewer)

```bash
cp backend/.env.example backend/.env   # add API key(s)
make setup                  # uv sync + npm install
make dev                    # uvicorn :8000 + vite :5173
make eval                   # ground truth + both configs + report.md
```

The project isn't a git repo yet: `git init` first, then commit after each milestone (data layer, agent, API/UI, evals, README).

## 10. Build order (~5 hours)

1. **Data layer + ground truth (1.5h):** cleaned views, semantic views, pandas ground truth, cross-check tests for the 6 required questions. Correct numbers come first.
2. **Agent loop + guards (1h):** tools, prompts v1/v2, number guard.
3. **Eval harness (1h):** questions, runner, report, two configurations.
4. **API + UI (0.75h):** `/ask`, answer card, SQL panel, rows table.
5. **README + analysis (0.75h).**

## 11. Key design decisions and trade-offs

- **The semantic layer comes before free-form SQL.** The finance logic (FX, average cost, Modified Dietz) is written once, tested, and reused by the agent. The LLM picks the right view and filters, which makes its job much easier and less error-prone. The trade-off is less flexibility for unusual questions; cleaned raw tables are still exposed for those.
- **Fix data issues once, visibly.** The GB1 pence fix and the rule for currencies without an FX rate live in the SQL layer, not in prompts, so every answer is consistent. The note about left-out amounts is added in code too, because the models applied a prompt rule only some of the time.
- **Use a hand-rolled agent loop, not a framework.** It's fewer moving parts, easier to explain, and easy to change live without AI tools.
- **Use a number guard.** It enforces "no arithmetic in the LLM" in code, rather than relying only on the prompt.
- **Refuse explicitly** through a dedicated tool. The coverage dates are in the prompt, so refusals are deliberate and the evals can score them.
- **Keep ground truth independent.** It uses pandas, not DuckDB views, so a bug in the semantic layer isn't hidden by sharing code with the expected answers.
- **Keep the stack small.** We use in-memory DuckDB with no database server, auth or persistence, which fits the ~5-hour budget.

## 12. Out of scope / with another week

- multi-turn follow-ups ("and in Q2?") with conversation memory;
- charts (allocation pie, value over time);
- a clarifying-question flow for ambiguous queries, instead of assume-and-state;
- caching identical questions; streaming responses;
- a larger eval set with paraphrases and adversarial prompts; an LLM-as-judge for explanations;
- time-weighted return (TWR) alongside Modified Dietz;
- a data-quality report that flags unit/currency anomalies (like D1/D2) automatically on load.

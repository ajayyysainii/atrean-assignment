# Kestrel · Ask My Portfolio

An agent that answers plain-English questions about an investment portfolio and shows its working: the **number**, a **one-line explanation**, the **SQL that ran** and the **rows it used**. The model only writes SQL. DuckDB does every calculation, and a guard in code rejects any answer whose reported values (`value` / `values`) don't appear in a query result. The free-text explanation is not checked by the guard; the prompt tells the model not to put new numbers there. Questions the data can't answer get an explicit refusal.

![stack](https://img.shields.io/badge/Python-3.11+-blue) ![stack](https://img.shields.io/badge/DuckDB-SQL-yellow) ![stack](https://img.shields.io/badge/React-Vite-61dafb)

## Setup (5 commands)

Needs Python 3.11+, [uv](https://docs.astral.sh/uv/), Node 20+ and make.

```bash
cp backend/.env.example backend/.env   # then add OPENAI_API_KEY and GROQ_API_KEY
make setup                             # uv sync + npm install
make dev                               # API on :8000, web app on http://localhost:5173
make test                              # 124 tests, no API calls
make eval                              # ground truth -> configs A and B -> backend/evals/results/report.md
```

`make eval` reruns everything with one command. Config C (the prompt comparison) runs with `cd backend && uv run python -m evals.run_eval --configs C`. Results are saved after every question. If a Groq free-tier limit stops B partway, the run stops without scoring the rest, and `--configs B --resume` finishes it later. Ask a single question from the terminal with `cd backend && uv run python -m app.agent "your question"`.

## How it works

```
question ─▶ agent loop (LiteLLM, tool calls) ─▶ run_sql ─▶ SQL guard ─▶ DuckDB (read-only)
                    │                                                   raw CSVs → cleaned views → semantic views + macros
                    └─▶ final_answer ─▶ number guard (value(s) must be in a cited result) ─▶ API ─▶ React UI
                    └─▶ cannot_answer (outside the dates, missing data, forecasts)
```

- **Semantic layer** ([clean.sql](backend/app/db/clean.sql), [semantic.sql](backend/app/db/semantic.sql), [loader.py](backend/app/db/loader.py)). The finance logic is written once and tested, so the model mostly picks a view:
  - **Positions, cash and values:** daily positions, cash and USD values, using an as-of join for weekends.
  - **Macros you call with a date:** `portfolio_value(d)`, `allocation(d)`, `unrealized_gains(d)` and `modified_dietz(start, end)`.
  - **Gains:** `realized_gains`, using average cost.
- **Agent** ([loop.py](backend/app/agent/loop.py)). A hand-rolled loop of about 200 lines with three tools: `run_sql`, `final_answer` and `cannot_answer`.
  - [guards.py](backend/app/agent/guards.py) holds the SQL guard (sqlglot) and the number guard.
  - [exclusions.py](backend/app/agent/exclusions.py) flags amounts left out because their currency has no FX rate. It reruns the cited SQL with a placeholder rate and adds a note if any figure changes.
  - Prompts are [v1](backend/app/agent/prompts/v1.md) (rules + schema) and [v2](backend/app/agent/prompts/v2.md) (+ conventions, data issues, examples). The schema text is generated from the database.
- **Evals** ([backend/evals](backend/evals)):
  - 28 questions, including the 6 from the brief.
  - Expected answers come from [ground_truth.py](backend/evals/ground_truth.py), which uses **pandas only** and shares no code with the SQL layer.
  - [run_eval.py](backend/evals/run_eval.py) scores every answer and writes [report.md](backend/evals/results/report.md), with accuracy, latency and cost for each question.
- **Tests** ([backend/tests](backend/tests)):
  - [test_crosscheck.py](backend/tests/test_crosscheck.py) checks the SQL against the pandas answers for all 28 questions. I broke the SQL on purpose to confirm these tests catch it: removing the GB1 fix fails 12 tests, reversing the Dietz weights fails 4, and counting the CHF fee as EUR fails 13.
  - The rest cover the semantic invariants, a hand-worked Modified Dietz example, both guards, the agent loop (with a fake model) and the API.

## Eval results

28 questions, one run per config. The full tables, including every question and every failure with its SQL, are in [backend/evals/results/report.md](backend/evals/results/report.md).

| | **A** `gpt-4.1-mini`, prompt v2 | **B** `gpt-oss-120b` (open-weight, Groq), v2 | **C** `gpt-4.1-mini`, prompt v1 |
|---|---|---|---|
| Accuracy | **28/28 (100%)** | **22/28 (79%)** | **27/28 (96%)** |
| Required 6 | 6/6 | 6/6 | 6/6 |
| Refusals (5 unanswerable) | 5/5 | 5/5 | 5/5 |
| No answer (errors) | 0 | 4 | 0 |
| Latency p50 / p95 | 4.6s / 5.9s | 2.5s / 5.9s | 4.7s / 11.2s |
| Cost per question | $0.0025 | $0.0041 | $0.0017 |
| Tokens (all 28) | 163k | 333k | 106k |

- **A vs B (two models, one open-weight):** B is typically faster but costs about 65% more per question. Even its correct answers use more input tokens (9.2k vs 5.7k), because it often replies in text first and needs a reminder to call a tool.
- **A vs C (two prompt versions):** one question apart (q28). The v2 prompt uses about 50% more tokens. Most of the correctness comes from the semantic layer, not the prompt.
- **Scores move between runs.** B got 25, 25 and 22 on three full runs, failing on different questions each time; A got 27, 27 and 28. The code changed slightly between those runs, but not in ways that explain B's failures. Read a gap of one or two questions as noise.

## Written analysis

**1. Hand-check: total market value on 2026-09-30.** Value = units × close × FX on 2026-09-30, plus each account's cash × FX. The FX rates that day are EUR 1.0935 and GBP 1.1522.

| Account | Securities (USD) | Cash (USD) | Total |
|---|---|---|---|
| ACC-1 | US1 22,317.22 + US2 14,428.05 + US3 104,140.72 + USBF 32,223.66 | 138,751.01 | 311,860.66 |
| ACC-2 | US3 66,472.80 + US4 46,322.00 + USBF 37,681.14 | 76,686.98 | 227,162.92 |
| ACC-3 | EU1 97,651.67 + EU2 44,368.50 + EUBF 28,189.99 (all × 1.0935) | 68,965.13 EUR → 75,413.37 | 245,623.53 |
| ACC-4 | GB1 7,247 × £12.79 × 1.1522 = 106,796.42 + GB2 31,226.48 | 77,019.20 GBP → 88,741.52 | 226,764.41 |
| **Total** | | | **$1,011,411.53** |

The agent's answer, the pandas script and this plain-Python check all agree to the cent.

**2. A $50,000 deposit the day before the quarter ends.** Say V_start = $100,000. The user deposits $50,000 on day 91 of 92, and the portfolio earns $2,000, so V_end = $152,000.
- The naive return is 152,000 ÷ 100,000 − 1 = **52%**. It counts the deposit as performance.
- Modified Dietz gives the deposit a weight of (92 − 91)/92 = 0.0109. So R = (152,000 − 100,000 − 50,000) ÷ (100,000 + 50,000 × 0.0109) = 2,000 ÷ 100,543 = **1.99%**, the real result.

[test_dietz.py](backend/tests/test_dietz.py) runs this exact case through the SQL macro and through the pandas code.

**3. What it gets wrong most often, and the fix.** The failures are in finishing the task and in reading the question.
- **B often never finishes (q09, q11, q12, q20 in this run).** gpt-oss ran the right query, then replied in plain text instead of calling `final_answer` until the 8-step limit. Forcing a tool call made this worse: Groq rejected the text replies outright, so I let gpt-oss choose and remind it in the loop. Fix: after a successful query, force `final_answer` by name.
- **Ambiguous wording gets the wrong shape of answer (q28, B and C).** Both added the two bond funds together instead of reporting each. Fix: put the expected shape (a total, per account or per fund) in `final_answer` and check it in code.
- **Dates just after the data ends are fragile.** A sometimes answers for 2026-11-30 instead of refusing. A prompt rule fixed q27 (10 of 10 tries), but 2026-12-01 still slipped through in 2 of 5. Fix: check the requested date in code.

**4. Problems in the data or the brief, and what I assumed.**
- **GB1 prices are in pence.** They run 1,230–1,370, while buy T0046 (7,247 units for £98,124.38) implies £13.54, which is exactly that day's close ÷ 100. I divide by 100. Without this, ACC-4 is overvalued by about $10.6M.
- **Fee T0127 is in CHF on a EUR account**, and there's no CHF exchange rate. I don't relabel or convert it: it's left out of ACC-3's cash, returns and every converted total, and code adds a note to any answer that changes ([exclusions.py](backend/app/agent/exclusions.py)). So 2026 fees are $1,386.74 **plus 31.47 CHF**. The same rule covers any currency without a rate.
- **There's no 2025 data.** The required question about the bond fund's yield in 2025 is refused.
- **There are two bond funds** (USBF and EUBF), so "the bond fund" is ambiguous. The agent reports both.
- **Choices I made where the brief allows more than one reading:**
  - Market value includes cash, and so does the total used for allocation shares.
  - Amounts are converted at the FX rate on the transaction or valuation date.
  - Returns are in USD, so EUR and GBP accounts include currency moves.
  - For Modified Dietz, V_start is the close of the last business day before the period, and D counts calendar days (92 for Q3). A flow counts as arriving at the end of its day.
  - Realized gain uses average cost in the security's currency, converted at the sale-date rate.
  - "Last quarter" is measured from the last data date, 2026-11-30, so it means Q3.
- **I reworded one eval question.** q19 "largest single holding" could mean one position (GB1 in ACC-4) or a security added up across accounts (US3). After the first run I reworded the question to the second meaning and kept the expected answer unchanged.

## With another week

- Ask a clarifying question when a question is ambiguous, instead of choosing a reading and saying so. Support follow-ups ("and in Q2?").
- A larger eval set with paraphrases and adversarial questions. Several runs per config to measure how much results vary between runs.
- A check on the shape of an answer (one total vs a breakdown). An LLM judge for the explanations.
- Extend the number guard to numbers in the explanation text, and stop it accepting a value that is a result ×100 or ÷100 (it does today, so a fraction can pass as a percent).
- Time-weighted return alongside Modified Dietz. Charts of value over time and allocation.
- Flag unit anomalies like GB1's pence automatically when the data loads.

## AI use

Built with AI assistance (Claude Code, Claude Opus 5.5). The prompts I used, the bugs caught and how correctness was verified are in [ai-logs/](ai-logs/); the full session transcript is available on request.

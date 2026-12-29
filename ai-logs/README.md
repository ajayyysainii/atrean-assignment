# AI Usage & Engineering Log

This folder contains the AI prompt log for **Kestrel · Ask My Portfolio** — the prompts I used to go from profiling the dataset and designing the architecture through the semantic SQL layer, independent pandas ground truth, agent loop, eval harness, web app, and README — plus the bugs caught and how correctness was verified.

## Overview

| Field | Value |
|---|---|
| Implementation tool | Claude Code (`claude-opus-5-5`); full session transcript available on request |
| Date | 2026-12-20 |
| Prompts | Pre-work + 9 phase prompts + 4 recurring control prompts |
| Git commits | `3600473` → `25106c0` |
| Automated tests | **124 passing** (`make test`, zero API calls) |
| Eval results | Config A (`gpt-4.1-mini`, v2): **27/28 (6/6 required)** · Config B (`gpt-oss-120b`, open-weight, on Groq): **25/28 (6/6 required)** · Config C (`gpt-4.1-mini`, v1): **27/28 (6/6 required)** |
| Latest eval (2026-12-22, after the CHF correction) | A **28/28** · B **22/28** · C **27/28** (6/6 required for all three) |

The full text of every prompt, and what each one produced, is in [conversation.md](conversation.md).

## Workflow & human ownership

I used AI as a spec-driven pair programmer rather than an autonomous code generator:

- **Specification before code (Prompts 1–3):** the brief and data were turned into two reviewable contracts — [architecture.md](../architecture.md) (requirements checklist, verified dataset profile, data-anomaly assumptions, financial conventions) and [IMPLEMENTATION_PLAN.md](../IMPLEMENTATION_PLAN.md) (stack rationale, phases, “done when” tests, time budget). I answered the open questions myself before any code.
- **Phase-gated execution (Prompts 4–9):** each phase carried its own “done when” test, and the next phase only started after I had checked the numbers, tests or browser behaviour.
- **Independent verification:** expected answers come from a pandas implementation that shares no code with the SQL layer, and I had the tests deliberately broken to prove they catch real bugs.
- **Git ownership:** “Don't commit. Show me the diff summary and suggest a commit message.” Every commit was reviewed and made by me.
- **Secrets kept out of prompts and logs:** API keys went directly into gitignored `backend/.env`; no secret appears in git history or these logs.
- **Measure before retrying:** when the open-weight Config B model hit Groq's daily quota and tool-calling failures, the runner was made resumable and the failure was measured before one targeted fix, instead of dropping the open model.

## Bugs & edge cases caught during the session

All issues below surfaced during development, live runs, or testing:

| Issue surfaced | Root cause | Resolution | Verification |
|---|---|---|---|
| `GB1` prices ~100× too high; fee `T0127` in `CHF` on EUR account `ACC-3` | `GB1` quoted in pence instead of GBP; no CHF FX rate in `fx_rates.csv` | Normalized `GB1` (`close / 100`) and mapped `T0127` to EUR with disclosure in `clean.sql` | `test_semantic.py` + mutation test (removing GB1 fix breaks 10 tests) |
| Smoke test failure on DuckDB 2.0 | `duckdb.sql(...).fetchone()` API change | Switched to explicit connection cursors (`con.execute(...)`) | 5 smoke tests passing (`3600473`) |
| Need independent proof SQL finance logic is right | Shared code between agent and evals hides bugs | Built standalone pandas ground truth (`ground_truth.py`) + cross-check tests + deliberate mutation tests | 49 tests passing; reversing Dietz weights breaks 4 tests (`f021be3`) |
| Llama 3.3 70B missing from LiteLLM Groq cost table | Updated LiteLLM pricing metadata | Switched Config B to Apache-2.0 `groq/openai/gpt-oss-120b` (tool calling + known pricing) | 81 offline tests passing (`6a08ce3`) |
| `q17` returned `0.755891` labelled `%` and multiplied ×100 in prose | `allocation()` returned fractions; number guard allowed fraction-for-percent | Changed `allocation()` in `semantic.sql` to return `pct_incl_cash` / `pct_excl_cash` directly in percent; tightened `prompts/v2.md` | Reran `q17` live (`75.5891 %`), 81 tests passing |
| Groq rate-limit waits inflated latency; Groq cost reported `$0`; malformed tool calls | 8k TPM free tier; LiteLLM pricing lookup mismatch; `gpt-oss-120b` emitting invalid tool names | Tracked `rate_limit_wait_ms` separately from `latency_ms`; priced Groq via token counts; added bounded retries for invalid tool calls | 2 new loop tests (83 passing) |
| Eval question `q19` ("largest single holding") had two valid readings | Per-position (`GB1` in `ACC-4`) vs. per-security across accounts (`US3`) | Clarified prompt wording to "across all accounts" without changing expected answer; documented in `questions.yaml` & `README.md` | 100 tests passing |
| ~20s startup lag on first request; UI badge showed `"1 rows"` | LiteLLM fetching remote cost map from GitHub on import; pluralization oversight | Pinned bundled cost map in `backend/app/__init__.py`; fixed `SqlPanel.tsx` pluralization | 106 tests + browser E2E checks across value, table, refusal, and Saturday dates |
| Partial Config B run lost when Groq hit 100 req/day quota | Runner only saved at end of run and retried multi-hour daily waits | Saved results after each question; detected multi-hour quota waits (`20h9m36s`) and stopped cleanly; added `--resume` | 8 new `test_run_eval.py` tests (**114 passing**) |
| gpt-oss failed q01–q03 with "model did not call a tool", using 5 calls each | Forcing a tool call (`tool_choice="required"`) made Groq reject gpt-oss's plain-text replies outright | Stopped the run to save quota; measured on q01 that `"auto"` answers in 3 calls; switched only gpt-oss models to `"auto"`, so the loop's own reminder handles text replies; reran B from scratch | 1 new loop test (**115 passing**); B 25/28, resumed once after a Groq limit |
| Fee `T0127` (CHF) had been counted as EUR (my correction, 2026-12-22) | The first fix relabelled a currency that has no FX rate, which changes the number | Kept as CHF, left out of converted totals and flagged by code (`exclusions.py`); a prompt rule alone was followed in only 1 of 8 answers | SQL and pandas agree on all 28 questions; **124 passing** |

## Verification guardrails (not trusting the model's math)

Correctness is enforced in code, not just prompt wording:

1. **Zero LLM arithmetic:** DuckDB semantic views/macros compute valuations, FX, average cost, and Modified Dietz returns. The number guard (`backend/app/agent/guards.py`) rejects any `final_answer` whose `value` / `values` do not appear in a cited query result (numbers in the explanation text are not checked; see the root README, "With another week").
2. **Read-only SQL sandbox:** `sqlglot` allows only a single `SELECT`/`WITH` statement, blocks DDL/DML and file-reading functions, and executes against a read-only DuckDB connection.
3. **Independent ground truth:** `backend/evals/ground_truth.py` computes all 28 expected answers in pure pandas with zero imports from `app/`, cross-checked to the cent in `test_crosscheck.py`.
4. **Plain-Python hand-check:** The `2026-09-30` total market value (**$1,011,411.53**) was recomputed from the raw CSVs and documented row-by-row in the root [README.md](../README.md).

## Honest failures preserved on purpose

Real agent and model weaknesses observed during evaluation were deliberately **not** tuned away or edited out of the logs:

- **Config A (`q12`):** returned a per-account breakdown when asked for a single October total.
- **Config C (`q28`):** summed both bond funds (`USBF` + `EUBF`) instead of reporting both separately.
- **Config B (`gpt-oss-120b`, 3 failures: `q04`, `q07`, `q08`):** ran the correct SQL and got the right row, then kept replying in plain text instead of calling `final_answer` until the 8-step limit. The proposed fix is in the root README, analysis point 3.
- **Weekend explanation phrasing:** on Saturday `2026-10-03`, the valuation correctly rolled back to Friday `2026-10-02`, though the one-line explanation did not mention the rollback.

---

*The implementation was carried out with Claude Code (`claude-opus-5-5`); the full session transcript is available on request.*

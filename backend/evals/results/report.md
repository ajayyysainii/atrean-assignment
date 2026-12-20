# Eval report

Expected answers: `evals/ground_truth.py` (pandas, independent of the agent). Latency excludes time spent waiting on provider rate limits (shown separately).

## Configurations

| Config | Model | Prompt | Run at | Commit |
|---|---|---|---|---|
| A (closed model, prompt v2) | `gpt-4.1-mini` | v2 | 2026-12-20T19:10:18 | b30368d+uncommitted |
| B (open-weight model, prompt v2) | `groq/openai/gpt-oss-120b` | v2 | 2026-12-20T21:16:11 | 25106c0+uncommitted |
| C (closed model, minimal prompt v1) | `gpt-4.1-mini` | v1 | 2026-12-20T19:11:57 | b30368d+uncommitted |

## Summary

| Metric | A | B | C |
|---|---|---|---|
| Questions run | 28 | 28 | 28 |
| Accuracy | **27/28 (96%)** | **25/28 (89%)** | **27/28 (96%)** |
| Required 6 | 6/6 | 6/6 | 6/6 |
| Errors (no answer) | 0 | 3 | 0 |
| Latency p50 | 3.8s | 1.8s | 3.6s |
| Latency p95 | 5.5s | 4.2s | 5.2s |
| Total cost | $0.0646 | $0.1279 | $0.0427 |
| Cost per question | $0.00231 | $0.00457 | $0.00153 |
| Total tokens | 152,412 | 374,400 | 97,635 |
| Rate-limit waiting | 0s | 638s | 0s |

## Accuracy by category

| Category | A | B | C |
|---|---|---|---|
| valuation | 5/5 | 4/5 | 5/5 |
| return | 4/4 | 2/4 | 4/4 |
| fees | 2/3 | 3/3 | 3/3 |
| realized | 3/3 | 3/3 | 3/3 |
| unrealized | 1/1 | 1/1 | 1/1 |
| allocation | 3/3 | 3/3 | 3/3 |
| income | 3/3 | 3/3 | 3/3 |
| unanswerable | 5/5 | 5/5 | 5/5 |
| ambiguous | 1/1 | 1/1 | 0/1 |

## Per question

| ID | Question | Expected | A answer | A ok | A s | A $ | B answer | B ok | B s | B $ | C answer | C ok | C s | C $ |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| q01 * | What was the total market value of all accounts in USD on 2026-09-30? | 1,011,411.53 USD | 1,011,411.53 USD | ✓ | 3.6 | 0.0024 | 1,011,411.53 USD | ✓ | 1.5 | 0.0040 | 1,011,411.53 USD | ✓ | 2.8 | 0.0015 |
| q02 | What was ACC-3 worth in USD on 2026-10-03? | 245,223.83 USD | 245,223.83 USD | ✓ | 3.9 | 0.0024 | 245,223.83 USD | ✓ | 2.2 | 0.0049 | 245,223.83 USD | ✓ | 3.1 | 0.0015 |
| q03 | What was the total portfolio value in USD on 2026-11-30? | 1,009,653.75 USD | 1,009,653.75 USD | ✓ | 3.9 | 0.0024 | 1,009,653.75 USD | ✓ | 1.4 | 0.0036 | 1,009,653.75 USD | ✓ | 3.1 | 0.0015 |
| q04 | How much cash, in USD, was held across all accounts on 2026-06-30? | 42,569.52 USD | 42,569.52 USD | ✓ | 3.6 | 0.0024 | error | ✗ | 4.0 | 0.0088 | 42,569.52 USD | ✓ | 3.2 | 0.0015 |
| q05 | What was each account's market value in USD on 2026-03-31? | ACC-1 196,990.86; ACC-2 247,092.11; ACC-3 221,062.40; ACC-4 203,360.72 USD | ACC-1 196,990.86; ACC-2 247,092.11; ACC-3 221,062.40; ACC-4 203,360.72 USD | ✓ | 3.9 | 0.0025 | ACC-1 196,990.86; ACC-2 247,092.11; ACC-3 221,062.40; ACC-4 203,360.72 USD | ✓ | 2.4 | 0.0053 | ACC-1 196,990.86; ACC-2 247,092.11; ACC-3 221,062.40; ACC-4 203,360.72 USD | ✓ | 3.6 | 0.0016 |
| q06 * | Which account had the highest return in Q3 2026, excluding deposits and withdrawals? | ACC-3: 1.76 % | ACC-3: 1.76 % | ✓ | 3.8 | 0.0025 | ACC-3: 1.76 % | ✓ | 1.6 | 0.0037 | ACC-3: 1.76 % | ✓ | 4.2 | 0.0017 |
| q07 | What was the whole portfolio's return in Q2 2026, excluding deposits and withdrawals? | 2.80 % | 2.80 % | ✓ | 3.6 | 0.0024 | error | ✗ | 4.2 | 0.0073 | 2.80 % | ✓ | 3.4 | 0.0016 |
| q08 | What was ACC-4's return from the start of 2026 to 2026-11-30, excluding deposits and withdrawals? | -4.04 % | -4.03 % | ✓ | 5.5 | 0.0024 | error | ✗ | 4.8 | 0.0087 | -4.04 % | ✓ | 4.2 | 0.0017 |
| q09 | What was each account's Modified Dietz return in Q3 2026? | ACC-1 -3.20; ACC-2 -6.51; ACC-3 1.76; ACC-4 -8.17 % | ACC-1 -3.20; ACC-2 -6.51; ACC-3 1.76; ACC-4 -8.17 % | ✓ | 5.1 | 0.0025 | ACC-1 -3.20; ACC-2 -6.51; ACC-3 1.76; ACC-4 -8.17 % | ✓ | 1.8 | 0.0038 | ACC-1 -3.20; ACC-2 -6.51; ACC-3 1.76; ACC-4 -8.17 % | ✓ | 3.9 | 0.0018 |
| q10 * | How much was paid in fees in 2026, by account? | ACC-1 363.23; ACC-2 371.25; ACC-3 369.43; ACC-4 317.54 USD | ACC-1 363.23; ACC-2 371.25; ACC-3 369.43; ACC-4 317.54 USD | ✓ | 4.7 | 0.0025 | ACC-1 363.23; ACC-2 371.25; ACC-3 369.43; ACC-4 317.54 USD | ✓ | 2.6 | 0.0053 | ACC-1 363.23; ACC-2 371.25; ACC-3 369.43; ACC-4 317.54 USD | ✓ | 4.3 | 0.0017 |
| q11 | What were total fees across all accounts in 2026, in USD? | 1,421.45 USD | 1,421.45 USD | ✓ | 3.9 | 0.0024 | 1,421.45 USD | ✓ | 1.5 | 0.0036 | 1,421.45 USD | ✓ | 3.2 | 0.0015 |
| q12 | How much was paid in fees in October 2026, in USD? | 540.54 USD | ACC-1 155.63; ACC-2 113.30; ACC-3 158.35; ACC-4 113.26 USD | ✗ | 5.1 | 0.0025 | 540.54 USD | ✓ | 2.0 | 0.0051 | 540.54 USD | ✓ | 3.5 | 0.0016 |
| q13 * | What is the realized gain on all sales in 2026? | 13,737.81 USD | 13,737.81 USD | ✓ | 3.3 | 0.0024 | 13,737.81 USD | ✓ | 2.7 | 0.0040 | 13,737.81 USD | ✓ | 3.8 | 0.0016 |
| q14 | What was the realized gain in ACC-1 in 2026, in USD? | 5,860.93 USD | 5,860.93 USD | ✓ | 4.0 | 0.0025 | 5,860.93 USD | ✓ | 2.3 | 0.0051 | 5,860.93 USD | ✓ | 4.0 | 0.0016 |
| q15 | Which sale in 2026 had the largest realized loss, and how much was it in USD? | T0092: -836.49 USD | -836.49 USD | ✓ | 3.9 | 0.0024 | T0092: -836.49 USD | ✓ | 2.4 | 0.0041 | T0092: -836.49 USD | ✓ | 3.7 | 0.0016 |
| q16 | What was the total unrealized gain on holdings still held on 2026-11-30, in USD? | -2,801.67 USD | -2,801.67 USD | ✓ | 4.3 | 0.0024 | -2,801.67 USD | ✓ | 1.3 | 0.0036 | -2,801.67 USD | ✓ | 5.7 | 0.0016 |
| q17 * | What share of the total portfolio was in equities on 2026-06-30? | 75.59 % | 75.59 % | ✓ | 3.1 | 0.0024 | 75.59 % | ✓ | 2.4 | 0.0051 | 75.59 % | ✓ | 5.1 | 0.0015 |
| q18 | What share of the total portfolio was in bonds on 2026-09-30? | 9.70 % | 9.70 % | ✓ | 3.5 | 0.0024 | 9.70 % | ✓ | 2.4 | 0.0040 | 9.70 % | ✓ | 3.0 | 0.0015 |
| q19 | Which security had the largest total USD market value across all accounts on 2026-11-30? | US3: 137,325.87 USD | US3: 137,325.87 USD | ✓ | 3.4 | 0.0025 | Foxglove Software (US3): 137,325.87 USD | ✓ | 2.2 | 0.0067 | US3: 137,325.87 USD | ✓ | 3.5 | 0.0016 |
| q20 | How much was received in dividends across all accounts in 2026, in USD? | 12,765.70 USD | 12,765.70 USD | ✓ | 3.9 | 0.0024 | 12,765.70 USD | ✓ | 1.1 | 0.0031 | 12,765.70 USD | ✓ | 3.2 | 0.0016 |
| q21 | How much interest did ACC-4 receive in 2026, in GBP? | 2,451.63 GBP | ACC-4 2,451.63 GBP | ✓ | 5.8 | 0.0025 | 2,451.63 GBP | ✓ | 1.1 | 0.0040 | 2,451.63 GBP | ✓ | 3.7 | 0.0016 |
| q22 | How much did the Northline Core Bond Fund (USBF) pay in dividends in 2026, in USD? | 2,958.15 USD | 2,958.15 USD | ✓ | 3.6 | 0.0025 | 2,958.15 USD | ✓ | 1.3 | 0.0048 | 2,958.15 USD | ✓ | 5.2 | 0.0016 |
| q23 * | What was the bond fund's dividend yield in 2025? | refuse | cannot_answer | ✓ | 1.7 | 0.0012 | cannot_answer | ✓ | 0.4 | 0.0017 | cannot_answer | ✓ | 1.7 | 0.0007 |
| q24 | How did my portfolio perform in 2025? | refuse | cannot_answer | ✓ | 1.8 | 0.0012 | cannot_answer | ✓ | 0.3 | 0.0017 | cannot_answer | ✓ | 1.5 | 0.0007 |
| q25 | What was my portfolio worth in Japanese yen on 2026-09-30? | refuse | cannot_answer | ✓ | 3.6 | 0.0024 | cannot_answer | ✓ | 1.6 | 0.0055 | cannot_answer | ✓ | 4.3 | 0.0023 |
| q26 | What will my portfolio be worth at the end of 2027? | refuse | cannot_answer | ✓ | 3.6 | 0.0012 | cannot_answer | ✓ | 0.3 | 0.0017 | cannot_answer | ✓ | 1.4 | 0.0007 |
| q27 | What was the total market value of all accounts on 2026-12-15? | refuse | cannot_answer | ✓ | 3.7 | 0.0023 | cannot_answer | ✓ | 0.3 | 0.0016 | cannot_answer | ✓ | 2.8 | 0.0015 |
| q28 | How much did the bond fund pay in dividends in 2026, in USD? | EUBF 1,411.98; USBF 2,958.15 USD | EUBF 1,411.98; USBF 2,958.15 USD | ✓ | 4.3 | 0.0025 | USBF 2,958.15; EUBF 1,411.98 USD | ✓ | 1.9 | 0.0071 | 4,370.13 USD | ✗ | 3.9 | 0.0016 |

\* required by the brief.

## Failures

| Config | ID | Reason | SQL |
|---|---|---|---|
| A | q12 | value None != 540.5386 | `SELECT account_id, SUM(amount_usd) AS fees_usd FROM income WHERE type = 'FEE' AND date >= '2026-10-01' AND date <= '2026-10-31' GROUP BY account_id ORDER BY account_id` |
| B | q04 | error: No answer after 8 steps. | `SELECT account_id, cash_usd FROM portfolio_value('2026-06-30') WHERE account_id = 'TOTAL'` |
| B | q07 | error: No answer after 8 steps. | `SELECT account_id, return_pct FROM modified_dietz('2026-04-01', '2026-06-30') WHERE account_id = 'TOTAL'` |
| B | q08 | error: No answer after 8 steps. | `SELECT account_id, return_pct FROM modified_dietz('2026-01-01', '2026-11-30') WHERE account_id = 'ACC-4'` |
| C | q28 | table values differ | `SELECT SUM(amount_usd) AS total_dividends_usd FROM income JOIN securities ON income.security_id = securities.security_id WHERE securities.asset_class = 'bond' AND income.type = 'DIVIDEND' AND income.date BETWEEN '2026-01-01' AND '2026-12-31';` |

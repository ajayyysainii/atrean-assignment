# Eval report

Expected answers: `evals/ground_truth.py` (pandas, independent of the agent). Latency excludes time spent waiting on provider rate limits (shown separately).

## Configurations

| Config | Model | Prompt | Run at | Commit |
|---|---|---|---|---|
| A (closed model, prompt v2) | `gpt-4.1-mini` | v2 | 2026-12-22T13:28:38 | 8200f61+uncommitted |
| B (open-weight model, prompt v2) | `groq/openai/gpt-oss-120b` | v2 | 2026-12-22T13:28:38 | 8200f61+uncommitted |
| C (closed model, minimal prompt v1) | `gpt-4.1-mini` | v1 | 2026-12-22T13:30:44 | 8200f61+uncommitted |

## Summary

| Metric | A | B | C |
|---|---|---|---|
| Questions run | 28 | 28 | 28 |
| Accuracy | **28/28 (100%)** | **22/28 (79%)** | **27/28 (96%)** |
| Required 6 | 6/6 | 6/6 | 6/6 |
| Errors (no answer) | 0 | 4 | 0 |
| Latency p50 | 4.6s | 2.5s | 4.7s |
| Latency p95 | 5.9s | 5.9s | 11.2s |
| Total cost | $0.0688 | $0.1143 | $0.0463 |
| Cost per question | $0.00246 | $0.00408 | $0.00165 |
| Total tokens | 162,801 | 333,320 | 106,423 |
| Rate-limit waiting | 0s | 0s | 0s |

## Accuracy by category

| Category | A | B | C |
|---|---|---|---|
| valuation | 5/5 | 5/5 | 5/5 |
| return | 4/4 | 3/4 | 4/4 |
| fees | 3/3 | 1/3 | 3/3 |
| realized | 3/3 | 3/3 | 3/3 |
| unrealized | 1/1 | 1/1 | 1/1 |
| allocation | 3/3 | 2/3 | 3/3 |
| income | 3/3 | 2/3 | 3/3 |
| unanswerable | 5/5 | 5/5 | 5/5 |
| ambiguous | 1/1 | 0/1 | 0/1 |

## Per question

| ID | Question | Expected | A answer | A ok | A s | A $ | B answer | B ok | B s | B $ | C answer | C ok | C s | C $ |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| q01 * | What was the total market value of all accounts in USD on 2026-09-30? | 1,011,411.53 USD | 1,011,411.53 USD | ✓ | 5.9 | 0.0025 | 1,011,411.53 USD | ✓ | 2.7 | 0.0033 | 1,011,411.53 USD | ✓ | 4.1 | 0.0016 |
| q02 | What was ACC-3 worth in USD on 2026-10-03? | 245,223.83 USD | 245,223.83 USD | ✓ | 3.5 | 0.0025 | 245,223.83 USD | ✓ | 1.3 | 0.0034 | 245,223.83 USD | ✓ | 3.6 | 0.0016 |
| q03 | What was the total portfolio value in USD on 2026-11-30? | 1,009,688.63 USD | 1,009,688.63 USD | ✓ | 4.2 | 0.0025 | 1,009,688.63 USD | ✓ | 2.5 | 0.0046 | 1,009,688.63 USD | ✓ | 4.2 | 0.0016 |
| q04 | How much cash, in USD, was held across all accounts on 2026-06-30? | 42,569.52 USD | 42,569.52 USD | ✓ | 4.4 | 0.0025 | 42,569.52 USD | ✓ | 2.4 | 0.0045 | 42,569.52 USD | ✓ | 5.4 | 0.0016 |
| q05 | What was each account's market value in USD on 2026-03-31? | ACC-1 196,990.86; ACC-2 247,092.11; ACC-3 221,062.40; ACC-4 203,360.72 USD | ACC-1 196,990.86; ACC-2 247,092.11; ACC-3 221,062.40; ACC-4 203,360.72 USD | ✓ | 4.5 | 0.0026 | ACC-1 196,990.86; ACC-2 247,092.11; ACC-3 221,062.40; ACC-4 203,360.72 USD | ✓ | 2.4 | 0.0034 | ACC-1 196,990.86; ACC-2 247,092.11; ACC-3 221,062.40; ACC-4 203,360.72 USD | ✓ | 4.8 | 0.0017 |
| q06 * | Which account had the highest return in Q3 2026, excluding deposits and withdrawals? | ACC-3: 1.76 % | ACC-3: 1.76 % | ✓ | 5.2 | 0.0026 | ACC-3: 1.76 % | ✓ | 1.7 | 0.0034 | ACC-3: 1.76 % | ✓ | 6.1 | 0.0017 |
| q07 | What was the whole portfolio's return in Q2 2026, excluding deposits and withdrawals? | 2.80 % | 2.80 % | ✓ | 4.9 | 0.0025 | 2.80 % | ✓ | 1.8 | 0.0034 | 2.80 % | ✓ | 5.8 | 0.0017 |
| q08 | What was ACC-4's return from the start of 2026 to 2026-11-30, excluding deposits and withdrawals? | -4.04 % | -4.03 % | ✓ | 4.4 | 0.0026 | -4.04 % | ✓ | 2.5 | 0.0035 | -4.03 % | ✓ | 11.2 | 0.0017 |
| q09 | What was each account's Modified Dietz return in Q3 2026? | ACC-1 -3.20; ACC-2 -6.51; ACC-3 1.76; ACC-4 -8.17 % | ACC-1 -3.20; ACC-2 -6.51; ACC-3 1.76; ACC-4 -8.17 % | ✓ | 4.8 | 0.0026 | error | ✗ | 7.1 | 0.0087 | ACC-1 -3.20; ACC-2 -6.51; ACC-3 1.76; ACC-4 -8.17 % | ✓ | 12.3 | 0.0019 |
| q10 * | How much was paid in fees in 2026, by account? | ACC-1 363.23; ACC-2 371.25; ACC-3 334.71; ACC-4 317.54 USD | ACC-1 363.23; ACC-2 371.25; ACC-3 334.71; ACC-4 317.54 USD | ✓ | 5.8 | 0.0027 | ACC-1 363.23; ACC-2 371.25; ACC-3 334.71; ACC-4 317.54 USD | ✓ | 2.9 | 0.0038 | ACC-1 363.23; ACC-2 371.25; ACC-3 334.71; ACC-4 317.54 USD | ✓ | 5.8 | 0.0018 |
| q11 | What were total fees across all accounts in 2026, in USD? | 1,386.74 USD | 1,386.74 USD | ✓ | 4.6 | 0.0025 | error | ✗ | 5.9 | 0.0089 | 1,386.74 USD | ✓ | 4.7 | 0.0017 |
| q12 | How much was paid in fees in October 2026, in USD? | 505.83 USD | 505.83 USD | ✓ | 4.8 | 0.0025 | error | ✗ | 5.4 | 0.0082 | 505.83 USD | ✓ | 4.5 | 0.0017 |
| q13 * | What is the realized gain on all sales in 2026? | 13,737.81 USD | 13,737.81 USD | ✓ | 4.0 | 0.0025 | 13,737.81 USD | ✓ | 2.9 | 0.0044 | 13,737.81 USD | ✓ | 3.9 | 0.0017 |
| q14 | What was the realized gain in ACC-1 in 2026, in USD? | 5,860.93 USD | 5,860.93 USD | ✓ | 4.5 | 0.0026 | 5,860.93 USD | ✓ | 1.8 | 0.0033 | 5,860.93 USD | ✓ | 6.5 | 0.0017 |
| q15 | Which sale in 2026 had the largest realized loss, and how much was it in USD? | T0092: -836.49 USD | -836.49 USD | ✓ | 4.7 | 0.0026 | T0092: -836.49 USD | ✓ | 2.7 | 0.0036 | T0092: -836.49 USD | ✓ | 4.6 | 0.0017 |
| q16 | What was the total unrealized gain on holdings still held on 2026-11-30, in USD? | -2,801.67 USD | -2,801.67 USD | ✓ | 3.7 | 0.0025 | -2,801.67 USD | ✓ | 2.6 | 0.0034 | -2,801.67 USD | ✓ | 5.3 | 0.0017 |
| q17 * | What share of the total portfolio was in equities on 2026-06-30? | 75.59 % | 75.59 % | ✓ | 5.0 | 0.0025 | 75.59 % | ✓ | 3.0 | 0.0046 | 75.59 % | ✓ | 4.4 | 0.0017 |
| q18 | What share of the total portfolio was in bonds on 2026-09-30? | 9.70 % | 9.70 % | ✓ | 4.1 | 0.0025 | 9.70 % | ✓ | 2.4 | 0.0035 | 9.70 % | ✓ | 4.8 | 0.0016 |
| q19 | Which security had the largest total USD market value across all accounts on 2026-11-30? | US3: 137,325.87 USD | US3: 137,325.87 USD | ✓ | 5.1 | 0.0026 | 137,325.87 USD | ✗ | 2.8 | 0.0035 | US3: 137,325.87 USD | ✓ | 6.3 | 0.0017 |
| q20 | How much was received in dividends across all accounts in 2026, in USD? | 12,765.70 USD | 12,765.70 USD | ✓ | 4.8 | 0.0026 | error | ✗ | 4.8 | 0.0082 | 12,765.70 USD | ✓ | 4.6 | 0.0017 |
| q21 | How much interest did ACC-4 receive in 2026, in GBP? | 2,451.63 GBP | 2,451.63 GBP | ✓ | 5.3 | 0.0026 | 2,451.63 GBP | ✓ | 2.1 | 0.0034 | 2,451.63 GBP | ✓ | 4.3 | 0.0017 |
| q22 | How much did the Northline Core Bond Fund (USBF) pay in dividends in 2026, in USD? | 2,958.15 USD | 2,958.15 USD | ✓ | 4.4 | 0.0026 | 2,958.15 USD | ✓ | 1.6 | 0.0033 | 2,958.15 USD | ✓ | 4.1 | 0.0017 |
| q23 * | What was the bond fund's dividend yield in 2025? | refuse | cannot_answer | ✓ | 2.1 | 0.0012 | cannot_answer | ✓ | 0.6 | 0.0011 | cannot_answer | ✓ | 1.8 | 0.0008 |
| q24 | How did my portfolio perform in 2025? | refuse | cannot_answer | ✓ | 1.7 | 0.0012 | cannot_answer | ✓ | 0.8 | 0.0010 | cannot_answer | ✓ | 2.0 | 0.0008 |
| q25 | What was my portfolio worth in Japanese yen on 2026-09-30? | refuse | cannot_answer | ✓ | 5.3 | 0.0038 | cannot_answer | ✓ | 3.4 | 0.0050 | cannot_answer | ✓ | 4.8 | 0.0024 |
| q26 | What will my portfolio be worth at the end of 2027? | refuse | cannot_answer | ✓ | 2.2 | 0.0012 | cannot_answer | ✓ | 0.6 | 0.0011 | cannot_answer | ✓ | 3.4 | 0.0008 |
| q27 | What was the total market value of all accounts on 2026-12-15? | refuse | cannot_answer | ✓ | 3.2 | 0.0025 | cannot_answer | ✓ | 0.4 | 0.0011 | cannot_answer | ✓ | 2.9 | 0.0016 |
| q28 | How much did the bond fund pay in dividends in 2026, in USD? | EUBF 1,411.98; USBF 2,958.15 USD | EUBF 1,411.98; USBF 2,958.15 USD | ✓ | 8.3 | 0.0027 | 4,370.13 USD | ✗ | 2.1 | 0.0047 | 4,370.13 USD | ✗ | 5.9 | 0.0026 |

\* required by the brief.

## Failures

| Config | ID | Reason | SQL |
|---|---|---|---|
| B | q09 | error: No answer after 8 steps. | `SELECT account_id, return_pct FROM modified_dietz('2026-07-01', '2026-09-30') WHERE account_id <> 'TOTAL' ORDER BY account_id` |
| B | q11 | error: No answer after 8 steps. | `SELECT SUM(amount_usd) AS total_fees_usd FROM income WHERE type = 'FEE' AND EXTRACT(YEAR FROM date) = 2026` |
| B | q12 | error: No answer after 8 steps. | `SELECT sum(amount_usd) AS usd_fees FROM income WHERE type = 'FEE' AND date >= '2026-10-01' AND date <= '2026-10-31'` |
| B | q19 | label None is not 'US3' | `SELECT holding, sum(value_usd) AS total_usd FROM holdings_on('2026-11-30') WHERE holding <> 'CASH' GROUP BY holding ORDER BY total_usd DESC LIMIT 1` |
| B | q20 | error: No answer after 8 steps. | `SELECT sum(amount_usd) AS total_dividends_usd FROM income WHERE type = 'DIVIDEND' AND EXTRACT(YEAR FROM date) = 2026` |
| B | q28 | table values differ | `SELECT SUM(i.amount_usd) AS total_usd FROM income i JOIN securities s ON i.security_id = s.security_id WHERE i.type = 'DIVIDEND'   AND EXTRACT(year FROM i.date) = 2026   AND s.asset_class = 'bond';` |
| C | q28 | table values differ | `SELECT SUM(amount_usd) AS total_dividends_usd FROM income WHERE type = 'DIVIDEND' AND asset_class = 'bond' AND date BETWEEN '2026-01-01' AND '2026-12-31' ⏎ SELECT SUM(i.amount_usd) AS total_dividends_usd FROM income i JOIN securities s ON i.security_id = s.security_id WHERE i.type = 'DIVIDEND' AND s` |

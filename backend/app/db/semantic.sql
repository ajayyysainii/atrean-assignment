-- Semantic layer: the finance logic, written once and tested.
-- The agent mostly SELECTs from these. All values in USD use the FX rate on that date.
-- Depends on: raw tables, clean.sql views, trade_ledger (built in loader.py).

------------------------------------------------------------------------------
-- Calendar and coverage
------------------------------------------------------------------------------
CREATE OR REPLACE VIEW calendar AS
SELECT DISTINCT date FROM prices_clean ORDER BY date;

COMMENT ON VIEW calendar IS 'Every business day with prices and FX (2026-01-02 .. 2026-11-30).';

CREATE OR REPLACE VIEW coverage AS
SELECT
    (SELECT min(date) FROM calendar) AS first_date,
    (SELECT max(date) FROM calendar) AS last_date,
    (SELECT count(*) FROM calendar) AS business_days,
    (SELECT min(date) FROM transactions_clean) AS first_transaction,
    (SELECT string_agg(DISTINCT currency, ', ' ORDER BY currency) FROM fx_rates) AS fx_currencies;

COMMENT ON VIEW coverage IS 'Date range the data covers. Questions outside it cannot be answered.';

-- Last business day on or before d; NULL if d is outside the coverage window.
CREATE OR REPLACE MACRO valuation_date(d) AS (
    SELECT max(date) FROM calendar
    WHERE date <= CAST(d AS DATE)
      AND CAST(d AS DATE) <= (SELECT max(date) FROM calendar)
);

------------------------------------------------------------------------------
-- Transactions with direction applied
------------------------------------------------------------------------------
CREATE OR REPLACE VIEW signed_txns AS
SELECT
    t.*,
    CASE WHEN t.type IN ('DEPOSIT', 'SELL', 'DIVIDEND', 'INTEREST') THEN 1 ELSE -1 END
        * CASE WHEN fx.rate_to_usd IS NULL THEN NULL             -- no rate: cannot be converted
               WHEN t.currency = a.currency THEN t.amount
               ELSE t.amount * fx.rate_to_usd / afx.rate_to_usd END
        AS cash_delta,
    CASE t.type WHEN 'BUY' THEN t.units WHEN 'SELL' THEN -t.units ELSE 0 END AS unit_delta,
    fx.rate_to_usd AS fx_rate,
    t.amount * fx.rate_to_usd AS amount_usd
FROM transactions_clean t
ASOF LEFT JOIN fx_rates fx
    ON fx.currency = t.currency AND fx.date <= t.date
JOIN accounts a ON a.account_id = t.account_id
ASOF LEFT JOIN fx_rates afx
    ON afx.currency = a.currency AND afx.date <= t.date;

COMMENT ON VIEW signed_txns IS
    'transactions_clean + cash_delta (signed, account currency), unit_delta (signed), fx_rate and amount_usd (positive) on the transaction date. cash_delta, fx_rate and amount_usd are NULL when the currency has no FX rate.';

CREATE OR REPLACE VIEW unconverted_txns AS
SELECT txn_id, date, account_id, type, amount, currency, note
FROM signed_txns WHERE fx_rate IS NULL;

COMMENT ON VIEW unconverted_txns IS
    'Transactions whose currency has no FX rate. They are left out of cash, values, returns and every USD total.';

------------------------------------------------------------------------------
-- Positions, cash and values per business day
------------------------------------------------------------------------------
CREATE OR REPLACE VIEW daily_positions AS
WITH keys AS (
    SELECT DISTINCT account_id, security_id FROM signed_txns WHERE type IN ('BUY', 'SELL')
), moves AS (
    SELECT account_id, security_id, date, sum(unit_delta) AS du
    FROM signed_txns WHERE type IN ('BUY', 'SELL')
    GROUP BY ALL
)
SELECT
    c.date, k.account_id, k.security_id,
    sum(coalesce(m.du, 0)) OVER (PARTITION BY k.account_id, k.security_id ORDER BY c.date) AS units
FROM keys k
CROSS JOIN calendar c
LEFT JOIN moves m
    ON m.account_id = k.account_id AND m.security_id = k.security_id AND m.date = c.date;

COMMENT ON VIEW daily_positions IS 'Units held per (date, account, security), end of day.';

CREATE OR REPLACE VIEW daily_cash AS
WITH moves AS (
    SELECT account_id, date, sum(cash_delta) AS dc FROM signed_txns GROUP BY ALL
)
SELECT
    c.date, a.account_id, a.currency,
    sum(coalesce(m.dc, 0)) OVER (PARTITION BY a.account_id ORDER BY c.date) AS cash
FROM accounts a
CROSS JOIN calendar c
LEFT JOIN moves m ON m.account_id = a.account_id AND m.date = c.date;

COMMENT ON VIEW daily_cash IS 'Cash balance per (date, account), end of day, in the account currency. Leaves out unconverted_txns.';

CREATE OR REPLACE VIEW daily_values AS
SELECT
    p.date, p.account_id, p.security_id AS holding, s.name, s.asset_class, s.currency,
    p.units, pr.close AS price, fx.rate_to_usd AS fx_rate,
    p.units * pr.close AS value_local,
    p.units * pr.close * fx.rate_to_usd AS value_usd
FROM daily_positions p
JOIN securities s USING (security_id)
JOIN prices_clean pr ON pr.security_id = p.security_id AND pr.date = p.date
JOIN fx_rates fx ON fx.currency = s.currency AND fx.date = p.date
WHERE p.units <> 0
UNION ALL
SELECT
    c.date, c.account_id, 'CASH' AS holding, 'Cash (' || c.currency || ')' AS name, 'cash' AS asset_class,
    c.currency, NULL AS units, NULL AS price, fx.rate_to_usd AS fx_rate,
    c.cash AS value_local,
    c.cash * fx.rate_to_usd AS value_usd
FROM daily_cash c
JOIN fx_rates fx ON fx.currency = c.currency AND fx.date = c.date;

COMMENT ON VIEW daily_values IS
    'Market value per (date, account, holding) incl. one CASH row per account. value_usd = units x price x fx (cash: balance x fx). asset_class in (equity, bond, cash).';

------------------------------------------------------------------------------
-- Point-in-time macros. d may be any date; weekends use the prior business day.
------------------------------------------------------------------------------
CREATE OR REPLACE MACRO holdings_on(d) AS TABLE
SELECT * FROM daily_values
WHERE date = valuation_date(d);

CREATE OR REPLACE MACRO portfolio_value(d) AS TABLE
SELECT
    coalesce(account_id, 'TOTAL') AS account_id,
    any_value(date) AS valuation_date,
    round(sum(value_usd), 2) AS value_usd,
    round(coalesce(sum(value_usd) FILTER (WHERE asset_class = 'cash'), 0), 2) AS cash_usd,
    round(coalesce(sum(value_usd) FILTER (WHERE asset_class <> 'cash'), 0), 2) AS securities_usd
FROM holdings_on(d)
GROUP BY GROUPING SETS ((account_id), ())
HAVING count(*) > 0  -- no rows at all when d is outside the data
ORDER BY grouping(account_id), account_id;

CREATE OR REPLACE MACRO allocation(d) AS TABLE
SELECT
    asset_class,
    any_value(date) AS valuation_date,
    round(sum(value_usd), 2) AS value_usd,
    -- Shares in percent (75.5891 means 75.5891%), so the model never converts units itself.
    round(100 * sum(value_usd) / sum(sum(value_usd)) OVER (), 4) AS pct_incl_cash,
    CASE WHEN asset_class <> 'cash' THEN round(
        100 * sum(value_usd) / sum(CASE WHEN asset_class <> 'cash' THEN sum(value_usd) END) OVER (), 4)
    END AS pct_excl_cash
FROM holdings_on(d)
GROUP BY asset_class
ORDER BY value_usd DESC;

------------------------------------------------------------------------------
-- Flows, income and gains
------------------------------------------------------------------------------
CREATE OR REPLACE VIEW external_flows AS
SELECT
    txn_id, date, account_id, type, currency, amount, fx_rate,
    CASE WHEN type = 'DEPOSIT' THEN amount_usd ELSE -amount_usd END AS flow_usd
FROM signed_txns
WHERE type IN ('DEPOSIT', 'WITHDRAWAL');

COMMENT ON VIEW external_flows IS 'Deposits (+) and withdrawals (-) in USD at the flow-date FX. Not gains or losses.';

CREATE OR REPLACE VIEW income AS
SELECT txn_id, date, account_id, type, security_id, currency, amount, fx_rate, amount_usd, note
FROM signed_txns
WHERE type IN ('DIVIDEND', 'INTEREST', 'FEE');

COMMENT ON VIEW income IS
    'DIVIDEND, INTEREST (cash received) and FEE (cash charged). amount and amount_usd are positive; type gives direction. amount is in the row''s own currency, so group by currency when summing it. amount_usd is NULL (left out of sums) when the currency has no FX rate; note says so.';

CREATE OR REPLACE VIEW realized_gains AS
SELECT
    l.txn_id, l.date, l.account_id, l.security_id, l.currency,
    l.units AS units_sold,
    l.amount AS proceeds_local,
    l.avg_cost_before AS avg_cost_local,
    l.cost_of_units_sold AS cost_local,
    l.realized_gain_local,
    fx.rate_to_usd AS fx_rate,
    l.amount * fx.rate_to_usd AS proceeds_usd,
    l.cost_of_units_sold * fx.rate_to_usd AS cost_usd,
    l.realized_gain_local * fx.rate_to_usd AS realized_gain_usd
FROM trade_ledger l
JOIN fx_rates fx ON fx.currency = l.currency AND fx.date = l.date
WHERE l.type = 'SELL';

COMMENT ON VIEW realized_gains IS
    'One row per SELL. Gain = proceeds - average cost x units sold, in the security currency, converted to USD at the sale-date FX.';

-- Cost basis at end of each trading day per (account, security).
CREATE OR REPLACE VIEW cost_basis_eod AS
SELECT date, account_id, security_id, units_after, cost_basis_after
FROM trade_ledger
QUALIFY row_number() OVER (PARTITION BY account_id, security_id, date ORDER BY txn_id DESC) = 1;

CREATE OR REPLACE MACRO unrealized_gains(d) AS TABLE
SELECT
    h.date AS valuation_date, h.account_id, h.holding AS security_id, h.name, h.asset_class, h.currency,
    h.units, h.price, h.value_local,
    cb.cost_basis_after AS cost_basis_local,
    h.value_local - cb.cost_basis_after AS unrealized_gain_local,
    h.fx_rate,
    h.value_usd,
    (h.value_local - cb.cost_basis_after) * h.fx_rate AS unrealized_gain_usd
FROM holdings_on(d) h
ASOF JOIN cost_basis_eod cb
    ON cb.account_id = h.account_id AND cb.security_id = h.holding AND cb.date <= h.date
WHERE h.asset_class <> 'cash';

------------------------------------------------------------------------------
-- Modified Dietz return for a period, per account and in total.
--   V_start = value at close of the last business day BEFORE start_date (0 if none)
--   V_end   = value at close of the last business day ON/BEFORE end_date
--   D = calendar days V_start date -> V_end date; d_i = days V_start date -> flow date
--   R = (V_end - V_start - F) / (V_start + sum(w_i F_i)),  w_i = (D - d_i) / D
-- Returns no rows if end_date is outside the data.
------------------------------------------------------------------------------
CREATE OR REPLACE MACRO modified_dietz(start_date, end_date) AS TABLE
WITH b AS (
    SELECT
        coalesce(
            (SELECT max(date) FROM calendar WHERE date < CAST(start_date AS DATE)),
            CAST(start_date AS DATE) - 1
        ) AS v_start_date,
        valuation_date(end_date) AS v_end_date
), bd AS (
    SELECT *, date_diff('day', v_start_date, v_end_date) AS days
    FROM b
    WHERE v_end_date IS NOT NULL AND v_end_date > v_start_date
), per_account AS (
    SELECT
        a.account_id,
        coalesce((SELECT sum(value_usd) FROM daily_values v
                  WHERE v.account_id = a.account_id AND v.date = bd.v_start_date), 0) AS v_start,
        coalesce((SELECT sum(value_usd) FROM daily_values v
                  WHERE v.account_id = a.account_id AND v.date = bd.v_end_date), 0) AS v_end,
        coalesce((SELECT sum(f.flow_usd) FROM external_flows f
                  WHERE f.account_id = a.account_id
                    AND f.date > bd.v_start_date AND f.date <= bd.v_end_date), 0) AS net_flows,
        coalesce((SELECT sum(f.flow_usd * (bd.days - date_diff('day', bd.v_start_date, f.date)) / bd.days)
                  FROM external_flows f
                  WHERE f.account_id = a.account_id
                    AND f.date > bd.v_start_date AND f.date <= bd.v_end_date), 0) AS weighted_flows
    FROM accounts a CROSS JOIN bd
), totals AS (
    SELECT
        coalesce(account_id, 'TOTAL') AS account_id,
        sum(v_start) AS v_start, sum(v_end) AS v_end,
        sum(net_flows) AS net_flows, sum(weighted_flows) AS weighted_flows,
        grouping(account_id) AS is_total
    FROM per_account
    GROUP BY GROUPING SETS ((account_id), ())
)
SELECT
    t.account_id,
    bd.v_start_date, bd.v_end_date, bd.days,
    round(t.v_start, 2) AS v_start_usd,
    round(t.v_end, 2) AS v_end_usd,
    round(t.net_flows, 2) AS net_flows_usd,
    round(t.weighted_flows, 2) AS weighted_flows_usd,
    round(t.v_end - t.v_start - t.net_flows, 2) AS gain_usd,
    round((t.v_end - t.v_start - t.net_flows) / nullif(t.v_start + t.weighted_flows, 0), 6) AS return_rate,
    round(100 * (t.v_end - t.v_start - t.net_flows) / nullif(t.v_start + t.weighted_flows, 0), 4) AS return_pct
FROM totals t CROSS JOIN bd
ORDER BY t.is_total, t.account_id;

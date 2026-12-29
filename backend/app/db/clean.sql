-- Data fixes. Each issue from architecture.md §3.1 is handled once, here.
-- Everything downstream reads the *_clean views, never the raw tables.

-- D1: GB1 is quoted in pence (GBX). BUY T0046 (7,247 units for £98,124.38 = £13.54)
-- matches that day's close of 1354 only after dividing by 100.
CREATE OR REPLACE VIEW prices_clean AS
SELECT
    security_id,
    date,
    CASE WHEN security_id = 'GB1' THEN close / 100 ELSE close END AS close
FROM prices;

COMMENT ON VIEW prices_clean IS
    'Daily closes in the security''s currency. GB1 converted from pence to pounds (÷100).';

-- D2: a transaction can be in a currency with no FX rate (T0127, a FEE of 31.47 CHF on ACC-3).
-- Keep the recorded currency and flag it. With no rate it has no USD or account-currency value,
-- so signed_txns gives it NULL amounts and every converted total leaves it out.
CREATE OR REPLACE VIEW transactions_clean AS
SELECT
    t.*,
    CASE
        WHEN t.currency NOT IN (SELECT currency FROM fx_rates)
        THEN t.txn_id || ' (' || t.date || ', ' || t.account_id || ' ' || t.type || ' '
             || printf('%.2f', t.amount) || ' ' || t.currency || '): no FX rate, left out of converted totals'
    END AS note
FROM transactions t;

COMMENT ON VIEW transactions_clean IS
    'Transactions in their recorded currency; amount always positive, type gives direction. note is set when the currency has no FX rate.';

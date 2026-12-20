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

-- D2: T0127 is a FEE in CHF on ACC-3 (a EUR account) and there is no CHF FX rate.
-- Assumption: the currency label is wrong and the amount is in the account currency.
CREATE OR REPLACE VIEW transactions_clean AS
SELECT
    t.txn_id,
    t.date,
    t.account_id,
    t.type,
    t.security_id,
    t.units,
    t.amount,
    a.currency AS currency,
    CASE
        WHEN t.currency <> a.currency
        THEN 'Recorded in ' || t.currency || ' (no FX rate); treated as ' || a.currency
    END AS note
FROM transactions t
JOIN accounts a USING (account_id);

COMMENT ON VIEW transactions_clean IS
    'Transactions; amount always positive, type gives direction. Currency is always the account currency (see note).';

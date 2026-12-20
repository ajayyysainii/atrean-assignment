"""The verification story: semantic-layer SQL vs the independent pandas ground truth.

For each eval question we write the SQL an ideal agent would run, then compare it with
evals/ground_truth.py. Both read the same CSVs; they share no code.
"""

import pytest

from evals.ground_truth import compute

# id -> SQL returning one number, or (label, number) rows for table answers.
NUMBER_SQL = {
    "q01": "SELECT value_usd FROM portfolio_value('2026-09-30') WHERE account_id = 'TOTAL'",
    "q02": "SELECT value_usd FROM portfolio_value('2026-10-03') WHERE account_id = 'ACC-3'",
    "q03": "SELECT value_usd FROM portfolio_value('2026-11-30') WHERE account_id = 'TOTAL'",
    "q04": "SELECT cash_usd FROM portfolio_value('2026-06-30') WHERE account_id = 'TOTAL'",
    "q07": "SELECT return_pct FROM modified_dietz('2026-04-01', '2026-06-30') WHERE account_id = 'TOTAL'",
    "q08": "SELECT return_pct FROM modified_dietz('2026-01-01', '2026-11-30') WHERE account_id = 'ACC-4'",
    "q11": "SELECT sum(amount_usd) FROM income WHERE type = 'FEE' AND year(date) = 2026",
    "q12": "SELECT sum(amount_usd) FROM income WHERE type = 'FEE' AND date BETWEEN '2026-10-01' AND '2026-10-31'",
    "q13": "SELECT sum(realized_gain_usd) FROM realized_gains WHERE year(date) = 2026",
    "q14": "SELECT sum(realized_gain_usd) FROM realized_gains WHERE year(date) = 2026 AND account_id = 'ACC-1'",
    "q16": "SELECT sum(unrealized_gain_usd) FROM unrealized_gains('2026-11-30')",
    "q17": "SELECT 100 * share_incl_cash FROM allocation('2026-06-30') WHERE asset_class = 'equity'",
    "q18": "SELECT 100 * share_incl_cash FROM allocation('2026-09-30') WHERE asset_class = 'bond'",
    "q20": "SELECT sum(amount_usd) FROM income WHERE type = 'DIVIDEND' AND year(date) = 2026",
    "q21": "SELECT sum(amount) FROM income WHERE type = 'INTEREST' AND year(date) = 2026 AND account_id = 'ACC-4'",
    "q22": "SELECT sum(amount_usd) FROM income WHERE type = 'DIVIDEND' AND year(date) = 2026 AND security_id = 'USBF'",
}
TABLE_SQL = {
    "q05": "SELECT account_id, value_usd FROM portfolio_value('2026-03-31') WHERE account_id <> 'TOTAL'",
    "q09": "SELECT account_id, return_pct FROM modified_dietz('2026-07-01', '2026-09-30') WHERE account_id <> 'TOTAL'",
    "q10": "SELECT account_id, sum(amount_usd) FROM income WHERE type = 'FEE' AND year(date) = 2026 GROUP BY 1",
    "q28": "SELECT security_id, sum(amount_usd) FROM income WHERE type = 'DIVIDEND' AND year(date) = 2026 "
           "AND security_id IN ('USBF', 'EUBF') GROUP BY 1",
}
LABEL_SQL = {
    "q06": "SELECT account_id, return_pct FROM modified_dietz('2026-07-01', '2026-09-30') "
           "WHERE account_id <> 'TOTAL' ORDER BY return_rate DESC LIMIT 1",
    "q15": "SELECT txn_id || ' ' || account_id || ' ' || security_id, realized_gain_usd FROM realized_gains "
           "WHERE year(date) = 2026 ORDER BY realized_gain_usd LIMIT 1",
    "q19": "SELECT holding, sum(value_usd) FROM holdings_on('2026-11-30') WHERE asset_class <> 'cash' "
           "GROUP BY 1 ORDER BY 2 DESC LIMIT 1",
}
# Out-of-coverage questions: the SQL an agent would check returns nothing.
REFUSE_SQL = {
    "q23": "SELECT * FROM income WHERE year(date) = 2025",
    "q24": "SELECT * FROM modified_dietz('2025-01-01', '2025-12-31')",
    "q25": "SELECT * FROM fx_rates WHERE currency = 'JPY'",
    "q27": "SELECT * FROM portfolio_value('2026-12-15')",
}
# Rounding: SQL macros round money to cents and returns to 4 dp of a percent.
TOL = {"USD": 0.01, "GBP": 0.01, "%": 1e-4}


@pytest.fixture(scope="module")
def expected(gt):
    return compute(gt)


def test_every_question_is_covered(expected):
    covered = NUMBER_SQL.keys() | TABLE_SQL.keys() | LABEL_SQL.keys() | REFUSE_SQL.keys() | {"q26"}
    assert covered == expected.keys()


@pytest.mark.parametrize("qid", NUMBER_SQL)
def test_number(con, expected, qid):
    exp = expected[qid]
    got = con.execute(NUMBER_SQL[qid]).fetchone()[0]
    assert got == pytest.approx(exp["value"], abs=TOL[exp["unit"]])


@pytest.mark.parametrize("qid", TABLE_SQL)
def test_table(con, expected, qid):
    exp = expected[qid]
    got = dict(con.execute(TABLE_SQL[qid]).fetchall())
    assert got.keys() == exp["values"].keys()
    for k, v in exp["values"].items():
        assert got[k] == pytest.approx(v, abs=TOL[exp["unit"]]), k


@pytest.mark.parametrize("qid", LABEL_SQL)
def test_label(con, expected, qid):
    exp = expected[qid]
    lbl, val = con.execute(LABEL_SQL[qid]).fetchone()
    assert lbl == exp["label"]
    assert val == pytest.approx(exp["value"], abs=TOL[exp["unit"]])


@pytest.mark.parametrize("qid", REFUSE_SQL)
def test_refusals_have_no_data(con, expected, qid):
    assert expected[qid]["kind"] == "refuse"
    assert con.execute(REFUSE_SQL[qid]).fetchall() == []

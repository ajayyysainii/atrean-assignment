"""Invariants of the semantic layer on the real data."""

import shutil

import duckdb
import pytest

from app.config import DATA_DIR
from app.db.loader import build
from evals.ground_truth import Portfolio
from tests.conftest import scalar


def test_positions_and_cash_never_negative(con):
    assert scalar(con, "SELECT min(units) FROM daily_positions") >= 0
    assert scalar(con, "SELECT min(cash) FROM daily_cash") >= -1e-6


def test_cash_reconciles_with_raw_transactions(con):
    # Final cash = sum of signed amounts straight from the raw table, except those with no FX rate.
    rows = con.execute("""
        SELECT c.account_id, c.cash,
               (SELECT sum(CASE WHEN type IN ('DEPOSIT','SELL','DIVIDEND','INTEREST') THEN amount ELSE -amount END)
                FROM transactions t WHERE t.account_id = c.account_id
                  AND t.currency IN (SELECT currency FROM fx_rates)) AS raw
        FROM daily_cash c WHERE date = (SELECT max(date) FROM calendar)
    """).fetchall()
    for acc, cash, raw in rows:
        assert cash == pytest.approx(raw, abs=0.005), acc


def test_value_on_first_deposit_day_equals_deposits(con):
    assert scalar(con, "SELECT value_usd FROM portfolio_value('2026-01-07') WHERE account_id = 'TOTAL'") == 426_600


def test_gb1_priced_in_pounds(con):
    # BUY T0046: 7,247 GB1 for GBP 98,124.38 on 2026-04-16, at that day's close.
    v = scalar(con, "SELECT value_local FROM daily_values WHERE holding = 'GB1' AND date = '2026-04-16'")
    assert v == pytest.approx(98_124.38, abs=0.01)


def test_fee_without_fx_rate_is_flagged_not_converted(con):
    row = con.execute("SELECT currency, amount, amount_usd, note FROM income WHERE txn_id = 'T0127'").fetchone()
    assert row[:3] == ("CHF", 31.47, None) and "31.47 CHF" in row[3] and "no FX rate" in row[3]
    assert con.execute("SELECT txn_id FROM unconverted_txns").fetchall() == [("T0127",)]


def test_fee_without_fx_rate_leaves_cash_unchanged(con):
    before, after = [scalar(con, f"SELECT cash FROM daily_cash WHERE account_id = 'ACC-3' AND date = '{d}'")
                     for d in ("2026-10-16", "2026-10-19")]
    others = scalar(con, "SELECT coalesce(sum(cash_delta), 0) FROM signed_txns "
                         "WHERE account_id = 'ACC-3' AND date = '2026-10-19' AND txn_id <> 'T0127'")
    assert after == pytest.approx(before + others)


def test_foreign_currency_with_a_rate_is_converted(tmp_path):
    # Not in the real data: a USD fee on the EUR account must reduce cash by its EUR value.
    shutil.copytree(DATA_DIR, tmp_path / "d")
    f = tmp_path / "d" / "transactions.csv"
    f.write_text(f.read_text().replace("31.47,CHF", "31.47,USD"))
    con = build(data_dir=tmp_path / "d")
    delta, rate = con.execute("""SELECT cash_delta, (SELECT rate_to_usd FROM fx_rates
        WHERE currency = 'EUR' AND date = '2026-10-19') FROM signed_txns WHERE txn_id = 'T0127'""").fetchone()
    assert delta == pytest.approx(-31.47 / rate)
    p = Portfolio(tmp_path / "d")
    assert p.tx.set_index("txn_id").signed_cash["T0127"] == pytest.approx(delta)
    assert con.execute("SELECT * FROM unconverted_txns").fetchall() == [] and p.unconverted.empty


def test_weekend_uses_previous_business_day(con):
    assert str(scalar(con, "SELECT valuation_date FROM portfolio_value('2026-10-03') LIMIT 1")) == "2026-10-02"


@pytest.mark.parametrize("d", ["2025-12-31", "2026-12-15"])
def test_dates_outside_data_return_nothing(con, d):
    assert con.execute(f"SELECT * FROM portfolio_value('{d}')").fetchall() == []


def test_period_past_data_returns_nothing(con):
    assert con.execute("SELECT * FROM modified_dietz('2026-10-01', '2026-12-31')").fetchall() == []


def test_average_cost_of_a_sale(con):
    # ACC-1 bought US1 twice before selling 153: (17,211.74 + 36,682.35) / (91 + 211).
    avg = scalar(con, "SELECT avg_cost_local FROM realized_gains WHERE txn_id = 'T0092'")
    assert avg == pytest.approx(53_894.09 / 302)


@pytest.mark.parametrize("sql", [
    "CREATE TABLE x AS SELECT 1",
    "DELETE FROM accounts",
    "SELECT * FROM read_csv('/etc/hosts')",
])
def test_agent_connection_is_read_only(ro_con, sql):
    with pytest.raises(duckdb.Error):
        ro_con.execute(sql)

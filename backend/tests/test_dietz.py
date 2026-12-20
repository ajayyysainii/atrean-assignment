"""Modified Dietz on a hand-worked example: the README's $50k deposit the day before quarter end.

One USD account, cash only. V_start = 100,000 at the close of 2026-06-30.
A 50,000 deposit on 2026-09-29 (day 91 of 92) and 2,000 of interest on 2026-09-30,
so V_end = 152,000 and the real gain is 2,000.

    naive          = 152,000 / 100,000 - 1                  = 52%
    Modified Dietz = 2,000 / (100,000 + 50,000 x (92-91)/92) = 1.9892%
"""

import datetime as dt

import pytest

from app.db.loader import build
from evals.ground_truth import Portfolio

EXPECTED = 2_000 / (100_000 + 50_000 * 1 / 92)


@pytest.fixture(scope="module")
def data_dir(tmp_path_factory):
    d = tmp_path_factory.mktemp("dietz")
    days = [dt.date(2026, 6, 30) + dt.timedelta(days=i) for i in range(93)]  # 06-30 .. 09-30
    (d / "accounts.csv").write_text("account_id,owner,account_type,currency\nA,Test,brokerage,USD\n")
    (d / "securities.csv").write_text("security_id,name,asset_class,currency\nX,Unused,equity,USD\n")
    (d / "prices.csv").write_text("security_id,date,close\n" + "".join(f"X,{x},1.0\n" for x in days))
    (d / "fx_rates.csv").write_text("currency,date,rate_to_usd\n" + "".join(f"USD,{x},1.0\n" for x in days))
    (d / "transactions.csv").write_text(
        "txn_id,date,account_id,type,security_id,units,amount,currency\n"
        "T1,2026-06-30,A,DEPOSIT,,,100000,USD\n"
        "T2,2026-09-29,A,DEPOSIT,,,50000,USD\n"
        "T3,2026-09-30,A,INTEREST,,,2000,USD\n"
    )
    return d


def test_expected_value_is_what_the_readme_says():
    assert EXPECTED == pytest.approx(0.019892, abs=1e-6)
    assert 152_000 / 100_000 - 1 == pytest.approx(0.52)


def test_sql_macro(data_dir):
    con = build(data_dir=data_dir)
    row = con.execute(
        "SELECT days, v_start_usd, v_end_usd, net_flows_usd, weighted_flows_usd, return_rate "
        "FROM modified_dietz('2026-07-01', '2026-09-30') WHERE account_id = 'TOTAL'"
    ).fetchone()
    days, v0, v1, f, wf, r = row
    assert (days, v0, v1, f) == (92, 100_000, 152_000, 50_000)
    assert wf == pytest.approx(50_000 / 92, abs=0.01)
    assert r == pytest.approx(EXPECTED, abs=1e-6)


def test_ground_truth(data_dir):
    md = Portfolio(data_dir).modified_dietz("2026-07-01", "2026-09-30")
    assert md.at["TOTAL", "return_pct"] / 100 == pytest.approx(EXPECTED, abs=1e-9)

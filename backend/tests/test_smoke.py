"""Smoke test: the CSVs exist and DuckDB can read every one of them."""

import duckdb
import pytest

from app.config import DATA_DIR

EXPECTED_ROWS = {
    "accounts": 4,
    "securities": 10,
    "transactions": 142,
    "prices": 2370,
    "fx_rates": 711,
}


@pytest.mark.parametrize("name,rows", EXPECTED_ROWS.items())
def test_csv_loads(name, rows):
    path = DATA_DIR / f"{name}.csv"
    con = duckdb.connect()
    n = con.execute(f"SELECT count(*) FROM read_csv_auto('{path}')").fetchone()[0]
    assert n == rows

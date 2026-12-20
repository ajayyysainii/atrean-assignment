import pytest

from app.agent.guards import check_numbers, check_sql


@pytest.mark.parametrize("sql", [
    "SELECT * FROM portfolio_value('2026-09-30')",
    "WITH x AS (SELECT 1 AS a) SELECT a FROM x",
    "SELECT account_id, sum(amount_usd) FROM income WHERE type = 'FEE' GROUP BY 1",
    "SELECT 1 UNION ALL SELECT 2",
    "SELECT * FROM modified_dietz('2026-07-01', '2026-09-30') ORDER BY return_rate DESC",
])
def test_allows_read_only_queries(sql):
    assert check_sql(sql) is None


@pytest.mark.parametrize("sql", [
    "DROP TABLE accounts",
    "INSERT INTO accounts VALUES ('x', 'y', 'z', 'USD')",
    "UPDATE prices SET close = 0",
    "DELETE FROM transactions",
    "SELECT 1; DROP TABLE accounts",
    "CREATE TABLE t AS SELECT 1",
    "ATTACH 'other.db'",
    "COPY accounts TO 'out.csv'",
    "SET enable_external_access = true",
    "PRAGMA version",
    "SELECT * FROM read_csv('/etc/passwd')",
    "SELECT * FROM read_parquet('s3://bucket/x.parquet')",
    "not sql at all ((",
])
def test_rejects_everything_else(sql):
    assert check_sql(sql) is not None


ROWS = [["ACC-1", 311860.66, 0.017629, 1.7629], ["TOTAL", 1011411.53, None, "2026-09-30"]]


@pytest.mark.parametrize("value", [
    1011411.53,   # exact
    1011411.5,    # rounded
    1.76,         # percent rounded from 1.7629
    1.7629,
    0.0176,       # fraction from the percent column
])
def test_accepts_numbers_from_results(value):
    assert check_numbers([value], ROWS) == []


@pytest.mark.parametrize("value", [
    1323272.19,   # 311860.66 + 1011411.53: summed by the model
    2.5,          # invented
    2026,         # strings like dates don't count as numbers
])
def test_rejects_numbers_not_in_results(value):
    assert check_numbers([value], ROWS) == [value]

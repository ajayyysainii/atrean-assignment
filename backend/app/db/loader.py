"""Build the DuckDB database: raw CSVs -> cleaned views -> trade ledger -> semantic layer.

`build()` returns a writable connection (used by tests and scripts).
`readonly_connection()` builds once into a temp file and reopens it read-only with
external access disabled; this is the only connection the agent gets.
"""

import atexit
import shutil
import tempfile
from functools import lru_cache
from pathlib import Path

import duckdb

from app.config import DATA_DIR

SQL_DIR = Path(__file__).parent

# Explicit column types, so nothing depends on CSV type sniffing.
TABLES: dict[str, dict[str, str]] = {
    "accounts": {
        "account_id": "VARCHAR", "owner": "VARCHAR", "account_type": "VARCHAR", "currency": "VARCHAR",
    },
    "securities": {
        "security_id": "VARCHAR", "name": "VARCHAR", "asset_class": "VARCHAR", "currency": "VARCHAR",
    },
    "transactions": {
        "txn_id": "VARCHAR", "date": "DATE", "account_id": "VARCHAR", "type": "VARCHAR",
        "security_id": "VARCHAR", "units": "DOUBLE", "amount": "DOUBLE", "currency": "VARCHAR",
    },
    "prices": {"security_id": "VARCHAR", "date": "DATE", "close": "DOUBLE"},
    "fx_rates": {"currency": "VARCHAR", "date": "DATE", "rate_to_usd": "DOUBLE"},
}


def _load_csvs(con: duckdb.DuckDBPyConnection, data_dir: Path) -> None:
    for name, cols in TABLES.items():
        columns = "{" + ", ".join(f"'{c}': '{t}'" for c, t in cols.items()) + "}"
        path = (data_dir / f"{name}.csv").as_posix()
        con.execute(
            f"CREATE OR REPLACE TABLE {name} AS "
            f"SELECT * FROM read_csv('{path}', header = true, columns = {columns})"
        )


def _build_trade_ledger(con: duckdb.DuckDBPyConnection) -> None:
    """Average-cost bookkeeping per (account, security), in the security's currency.

    BUY: units and cost basis both increase. SELL: cost of units sold = average cost x units;
    realized gain = proceeds - that cost; the average cost itself is unchanged by a sale.
    Done in Python because a running average with resets is clearer here than in SQL.
    """
    trades = con.execute(
        """
        SELECT txn_id, date, account_id, security_id, type, units, amount, currency
        FROM transactions_clean
        WHERE type IN ('BUY', 'SELL')
        ORDER BY date, txn_id
        """
    ).fetchall()

    state: dict[tuple[str, str], tuple[float, float]] = {}  # (units, cost basis)
    rows = []
    for txn_id, date, acc, sec, typ, units, amount, ccy in trades:
        held, cost = state.get((acc, sec), (0.0, 0.0))
        avg_cost = cost / held if held else 0.0
        if typ == "BUY":
            cost_sold = gain = None
            held, cost = held + units, cost + amount
        else:
            if units > held + 1e-9:
                raise ValueError(f"{txn_id}: sells {units} {sec} but only {held} held")
            cost_sold = avg_cost * units
            gain = amount - cost_sold
            held, cost = held - units, cost - cost_sold
        state[(acc, sec)] = (held, cost)
        rows.append((txn_id, date, acc, sec, typ, units, amount, ccy, avg_cost, cost_sold, gain, held, cost))

    con.execute(
        """
        CREATE OR REPLACE TABLE trade_ledger (
            txn_id VARCHAR, date DATE, account_id VARCHAR, security_id VARCHAR, type VARCHAR,
            units DOUBLE, amount DOUBLE, currency VARCHAR,
            avg_cost_before DOUBLE, cost_of_units_sold DOUBLE, realized_gain_local DOUBLE,
            units_after DOUBLE, cost_basis_after DOUBLE
        )
        """
    )
    if rows:
        con.executemany("INSERT INTO trade_ledger VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", rows)
    con.execute(
        "COMMENT ON TABLE trade_ledger IS 'Every BUY/SELL in date order with running average cost "
        "(security currency). For SELLs: cost_of_units_sold and realized_gain_local.'"
    )


def build(path: str = ":memory:", data_dir: Path = DATA_DIR, placeholder_fx: bool = False) -> duckdb.DuckDBPyConnection:
    """placeholder_fx gives currencies that have no FX rate a rate of 1. Its figures are wrong on
    purpose: it only shows which queries depend on those currencies (see app/agent/exclusions.py)."""
    con = duckdb.connect(path)
    _load_csvs(con, data_dir)
    if placeholder_fx:
        con.execute("""
            INSERT INTO fx_rates
            SELECT c.currency, d.date, 1.0
            FROM (SELECT DISTINCT currency FROM transactions WHERE currency NOT IN (SELECT currency FROM fx_rates)) c
            CROSS JOIN (SELECT DISTINCT date FROM fx_rates) d
        """)
    con.execute((SQL_DIR / "clean.sql").read_text())
    _build_trade_ledger(con)
    con.execute((SQL_DIR / "semantic.sql").read_text())
    return con


@lru_cache(maxsize=2)
def readonly_connection(placeholder_fx: bool = False) -> duckdb.DuckDBPyConnection:
    """The agent's connection: read-only file, no file/network access from SQL."""
    tmp = tempfile.mkdtemp(prefix="kestrel-")
    atexit.register(shutil.rmtree, tmp, ignore_errors=True)
    path = str(Path(tmp) / "portfolio.duckdb")
    build(path, placeholder_fx=placeholder_fx).close()
    return duckdb.connect(path, read_only=True, config={"enable_external_access": False})


def required_answers(con: duckdb.DuckDBPyConnection) -> None:
    """Print the brief's 6 required questions answered from the semantic layer (manual check)."""
    checks = {
        "Total market value (USD) on 2026-09-30":
            "SELECT * FROM portfolio_value('2026-09-30')",
        "Return in Q3 2026 excl. flows (Modified Dietz)":
            "SELECT * FROM modified_dietz('2026-07-01', '2026-09-30') ORDER BY return_rate DESC",
        "Fees in 2026 by account":
            """SELECT account_id, currency, round(sum(amount), 2) AS fees_local,
                      round(sum(amount_usd), 2) AS fees_usd, count(*) AS n
               FROM income WHERE type = 'FEE' AND year(date) = 2026 GROUP BY ALL ORDER BY 1""",
        "Realized gain on all sales in 2026":
            """SELECT round(sum(realized_gain_usd), 2) AS realized_gain_usd, count(*) AS sales
               FROM realized_gains WHERE year(date) = 2026""",
        "Equity share on 2026-06-30":
            "SELECT * FROM allocation('2026-06-30')",
        "Bond fund dividend yield in 2025 (expect no data)":
            "SELECT * FROM coverage",
    }
    for title, sql in checks.items():
        print(f"\n== {title}\n{sql.strip()}")
        print(con.sql(sql))


if __name__ == "__main__":
    required_answers(readonly_connection())

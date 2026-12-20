"""System prompts. v1.md / v2.md are templates; the schema is generated from the live database."""

from functools import cache
from pathlib import Path

import duckdb

PROMPT_DIR = Path(__file__).parent

# Table macros: (call used to read their columns, what they are for).
MACROS = {
    "holdings_on(d)": ("holdings_on('2026-06-30')",
                       "Every holding + one CASH row per account on date d (rows of daily_values)."),
    "portfolio_value(d)": ("portfolio_value('2026-06-30')",
                           "USD value per account plus a TOTAL row on date d. Includes cash."),
    "allocation(d)": ("allocation('2026-06-30')",
                      "USD value and percent share per asset_class (equity, bond, cash) on date d; pct_* are already in percent."),
    "unrealized_gains(d)": ("unrealized_gains('2026-06-30')",
                            "Per holding on date d: market value - average cost basis, local and USD."),
    "modified_dietz(start_date, end_date)": (
        "modified_dietz('2026-07-01', '2026-09-30')",
        "Return excluding deposits/withdrawals, per account plus TOTAL. Q3 2026 = ('2026-07-01', '2026-09-30'). "
        "No rows if end_date is after the data.",
    ),
}
# Raw tables the agent should not use directly (cleaned views exist).
PREFER_CLEAN = {"prices": "prices_clean", "transactions": "transactions_clean"}


def _columns(con, relation_sql: str) -> str:
    cols = con.execute(f"DESCRIBE SELECT * FROM {relation_sql}").fetchall()
    return ", ".join(f"{c[0]} {c[1]}" for c in cols)


@cache
def describe_schema(con: duckdb.DuckDBPyConnection) -> str:
    rel = con.execute(
        """
        SELECT table_name AS name, 'table' AS kind, comment FROM duckdb_tables()
        UNION ALL
        SELECT view_name, 'view', comment FROM duckdb_views() WHERE NOT internal
        ORDER BY kind, name
        """
    ).fetchall()
    lines = ["Tables and views (name: columns -- description):"]
    for name, kind, comment in rel:
        note = comment or ""
        if name in PREFER_CLEAN:
            note = f"RAW, do not use: query {PREFER_CLEAN[name]} instead."
        lines.append(f"- {kind} {name}: {_columns(con, name)}" + (f" -- {note}" if note else ""))
    lines.append("\nTable macros (use in FROM, e.g. SELECT * FROM portfolio_value('2026-09-30')):")
    for sig, (call, desc) in MACROS.items():
        lines.append(f"- {sig}: {_columns(con, call)} -- {desc}")
    lines.append("- valuation_date(d) [scalar]: last business day <= d, NULL if d is outside the data.")
    return "\n".join(lines)


def system_prompt(con: duckdb.DuckDBPyConnection, version: str) -> str:
    template = (PROMPT_DIR / f"{version}.md").read_text()
    first, last = con.execute("SELECT first_date, last_date FROM coverage").fetchone()
    return (template
            .replace("{schema}", describe_schema(con))
            .replace("{first_date}", str(first))
            .replace("{last_date}", str(last)))

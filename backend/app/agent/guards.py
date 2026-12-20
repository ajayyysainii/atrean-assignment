"""Guards that enforce the brief's rules in code, not just in the prompt.

check_sql:     one read-only SELECT/WITH statement, no file or extension access.
check_numbers: every number in a final answer must appear in a cited query result
               ("all arithmetic happens in SQL, never in the LLM").
"""

import math
from collections.abc import Iterable

import sqlglot
from sqlglot import exp

# Table functions that read files or the network. The connection also disables external access;
# this is the first line of defence and gives the model a clear error.
BLOCKED_FUNCTIONS = {
    "read_csv", "read_csv_auto", "read_parquet", "read_json", "read_json_auto", "read_text",
    "read_blob", "glob", "parquet_scan", "csv_scan", "sniff_csv", "query_table", "query",
}


def check_sql(sql: str) -> str | None:
    """Return an error message if the SQL is not allowed, else None."""
    try:
        statements = [s for s in sqlglot.parse(sql, read="duckdb") if s is not None]
    except sqlglot.errors.ParseError as e:
        return f"SQL could not be parsed: {str(e).splitlines()[0]}"
    if len(statements) != 1:
        return "Exactly one SQL statement is allowed."
    stmt = statements[0]
    if not isinstance(stmt, exp.Query):
        return "Only read-only SELECT (or WITH ... SELECT) queries are allowed."
    for node in stmt.walk():
        if isinstance(node, (exp.Insert, exp.Update, exp.Delete, exp.Create, exp.Drop, exp.Command)):
            return "Only read-only SELECT queries are allowed."
        if isinstance(node, (exp.Anonymous, exp.Func)):
            name = (node.name if isinstance(node, exp.Anonymous) else node.sql_name()).lower()
            if name in BLOCKED_FUNCTIONS:
                return f"Function {name}() is not allowed; query the tables and views instead."
    return None


def numbers_in(rows: Iterable[Iterable]) -> list[float]:
    out = []
    for row in rows:
        for cell in row:
            if isinstance(cell, bool):
                continue
            if isinstance(cell, (int, float)) and math.isfinite(cell):
                out.append(float(cell))
    return out


def _close(a: float, b: float, rel: float, abs_: float) -> bool:
    return abs(a - b) <= max(abs_, rel * abs(b))


def matches_result(value: float, candidates: list[float], rel: float = 0.005, abs_: float = 0.01) -> bool:
    """True if value equals some result cell, allowing rounding and fraction <-> percent (x100)."""
    for c in candidates:
        for scaled in (c, c * 100, c / 100):
            if _close(value, scaled, rel, abs_):
                return True
    return False


def check_numbers(values: list[float], result_rows: list[list]) -> list[float]:
    """Return the values that do NOT appear in any cited result (empty list = OK)."""
    candidates = numbers_in(result_rows)
    return [v for v in values if not matches_result(v, candidates)]

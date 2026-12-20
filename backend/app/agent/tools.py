"""Tool schemas the model sees, and the run_sql implementation."""

import datetime as dt
import decimal
import threading

import duckdb

from app.agent.guards import check_sql

MAX_ROWS = 200
SQL_TIMEOUT_S = 10

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "run_sql",
            "description": "Run one read-only DuckDB SELECT query. Returns query_id, columns and rows "
                           f"(at most {MAX_ROWS}). Do all arithmetic (sums, ratios, differences) here.",
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string", "description": "A single SELECT statement."}},
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "final_answer",
            "description": "Give the answer. Every number must be copied from a run_sql result. "
                           "Use `value` for one number, `values` for one number per account/security, "
                           "and `label` for 'which X' questions (with `value` as its figure).",
            "parameters": {
                "type": "object",
                "properties": {
                    "value": {"type": "number", "description": "The headline number, copied from a result row."},
                    "values": {
                        "type": "array",
                        "description": "One number per label, e.g. fees by account.",
                        "items": {
                            "type": "object",
                            "properties": {"label": {"type": "string"}, "value": {"type": "number"}},
                            "required": ["label", "value"],
                        },
                    },
                    "label": {"type": "string", "description": "The answer to a 'which' question, e.g. ACC-3."},
                    "unit": {"type": "string", "description": "USD, EUR, GBP or %."},
                    "explanation": {
                        "type": "string",
                        "description": "One sentence: what the number is, the dates used and any assumption.",
                    },
                    "query_ids": {
                        "type": "array", "items": {"type": "integer"},
                        "description": "The query_id(s) whose rows contain the number(s).",
                    },
                },
                "required": ["unit", "explanation", "query_ids"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "cannot_answer",
            "description": "Say the data cannot answer the question (outside the date range, data that "
                           "doesn't exist, a forecast). Never guess instead.",
            "parameters": {
                "type": "object",
                "properties": {"reason": {"type": "string", "description": "One sentence: why not."}},
                "required": ["reason"],
            },
        },
    },
]


def _jsonable(v):
    if isinstance(v, float):
        return round(v, 6)
    if isinstance(v, decimal.Decimal):
        return float(v)
    if isinstance(v, (dt.date, dt.datetime)):
        return v.isoformat()
    return v


def run_sql(con: duckdb.DuckDBPyConnection, sql: str) -> dict:
    """Guard, execute with a timeout, cap rows. Returns columns/rows or an error."""
    error = check_sql(sql)
    if error:
        return {"error": error}
    cur = con.cursor()  # own cursor: safe across threads, can be interrupted alone
    timer = threading.Timer(SQL_TIMEOUT_S, cur.interrupt)
    timer.start()
    try:
        res = cur.execute(sql)
        columns = [d[0] for d in res.description]
        rows = res.fetchmany(MAX_ROWS + 1)
    except duckdb.InterruptException:
        return {"error": f"Query took longer than {SQL_TIMEOUT_S}s."}
    except duckdb.Error as e:
        return {"error": str(e).splitlines()[0]}
    finally:
        timer.cancel()
        cur.close()
    return {
        "columns": columns,
        "rows": [[_jsonable(v) for v in r] for r in rows[:MAX_ROWS]],
        "truncated": len(rows) > MAX_ROWS,
    }

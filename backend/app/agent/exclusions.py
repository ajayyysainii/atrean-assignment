"""Flag amounts left out of an answer because their currency has no FX rate.

The semantic layer leaves such transactions out of every converted figure. To find out whether that
affects an answer, rerun its queries on a copy of the database where those currencies have a
placeholder rate: if any number changes, the exclusion matters and the answer has to say so.
Done in code because the models applied a prompt rule only some of the time.
"""

from app.agent.tools import run_sql
from app.db.loader import readonly_connection


def _numbers(result: dict) -> list[float]:
    return sorted(round(float(v), 4) for row in result.get("rows", []) for v in row
                  if isinstance(v, (int, float)) and not isinstance(v, bool))


def exclusion_note(queries: list[str]) -> str | None:
    """The unconverted transactions, if leaving them out changes any figure in these queries."""
    con = readonly_connection().cursor()  # own cursor: the connection is shared
    notes = [r[0] for r in con.execute("SELECT note FROM unconverted_txns ORDER BY txn_id").fetchall()]
    if not notes:
        return None
    what_if = readonly_connection(placeholder_fx=True)
    if all(_numbers(run_sql(con, q)) == _numbers(run_sql(what_if, q)) for q in queries):
        return None
    return "Note: " + "; ".join(notes) + "."

import pytest

from app.db.loader import build, readonly_connection
from evals.ground_truth import Portfolio


@pytest.fixture(scope="session")
def con():
    """Writable in-memory build of the real data."""
    return build()


@pytest.fixture(scope="session")
def ro_con():
    """The agent's read-only connection."""
    return readonly_connection()


@pytest.fixture(scope="session")
def gt():
    """Independent pandas implementation."""
    return Portfolio()


def scalar(con, sql):
    return con.execute(sql).fetchone()[0]

"""An answer is flagged exactly when leaving out a no-FX-rate transaction changes its figures."""

import pytest

from app.agent.exclusions import exclusion_note
from tests.test_crosscheck import LABEL_SQL, NUMBER_SQL, TABLE_SQL


def test_eval_questions_flagged_exactly_when_expected(gt):
    from evals.ground_truth import compute
    expected = compute(gt)  # decides from dates and types in pandas, not from this code
    for qid, sql in {**NUMBER_SQL, **TABLE_SQL, **LABEL_SQL}.items():
        assert bool(exclusion_note([sql])) == ("must_mention" in expected[qid]), qid


@pytest.mark.parametrize("sql,flagged", [
    ("SELECT value_usd FROM portfolio_value('2026-11-30') WHERE account_id = 'ACC-3'", True),
    ("SELECT value_usd FROM portfolio_value('2026-11-30') WHERE account_id = 'ACC-1'", False),
    ("SELECT return_pct FROM modified_dietz('2026-10-01', '2026-11-30') WHERE account_id = 'ACC-3'", True),
    ("SELECT pct_incl_cash FROM allocation('2026-11-30')", True),
])
def test_flag_follows_account_and_date(sql, flagged):
    note = exclusion_note([sql])
    assert ("31.47 CHF" in note and "no FX rate" in note) if flagged else note is None

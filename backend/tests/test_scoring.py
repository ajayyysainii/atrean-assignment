"""Scoring rules of the eval runner."""

import pytest

from evals.run_eval import score

Q = {"id": "x"}


def ans(**kw):
    return {"status": "answered", "explanation": "", **kw}


NUM = {"kind": "number", "value": 1011411.526573, "unit": "USD"}
PCT = {"kind": "number", "value": 75.58914, "unit": "%"}
LBL = {"kind": "label", "label": "T0092", "value": -836.4895, "unit": "USD", "aliases": ["US1"]}
TBL = {"kind": "table", "values": {"ACC-3": 369.426, "ACC-4": 317.5416}, "unit": "USD",
       "alt_values": {"ACC-3": 341.97, "ACC-4": 263.07}}
REF = {"kind": "refuse", "reason": "no 2025"}


@pytest.mark.parametrize("exp,result,ok", [
    (NUM, ans(value=1011411.53), True),
    (NUM, ans(value=1011000.0), False),                       # off by $411
    (NUM, ans(values=[{"label": "TOTAL", "value": 1011411.53}]), True),
    (NUM, {"status": "cannot_answer", "explanation": "x"}, False),
    (PCT, ans(value=75.5891), True),
    (PCT, ans(value=75.6), True),                             # one-decimal rounding
    (PCT, ans(value=75.7), False),
    (PCT, ans(value=0.755891), False),                        # a fraction is not a percent
    (LBL, ans(label="US1 sale in ACC-1", value=-836.49), True),
    (LBL, ans(label="T0092", value=-836.49), True),
    (LBL, ans(label="US3", value=-836.49), False),
    (TBL, ans(values=[{"label": "ACC-3", "value": 369.43}, {"label": "ACC-4 (GBP)", "value": 317.54}]), True),
    (TBL, ans(values=[{"label": "ACC-3", "value": 341.97}, {"label": "ACC-4", "value": 263.07}]), True),  # local
    (TBL, ans(values=[{"label": "ACC-3", "value": 369.43}]), False),                                     # missing
    (REF, {"status": "cannot_answer", "explanation": "x"}, True),
    (REF, ans(value=0.0), False),
    (REF, {"status": "error", "explanation": "x"}, False),
])
def test_score(exp, result, ok):
    assert score(exp, result, Q)[0] is ok


def test_excluded_currency_must_be_flagged():
    exp = {**NUM, "must_mention": ["CHF"]}
    assert score(exp, ans(value=1011411.53, explanation="Excludes a 31.47 CHF fee (no FX rate)."), Q)[0]
    ok, why = score(exp, ans(value=1011411.53, explanation="Total."), Q)
    assert not ok and "CHF" in why

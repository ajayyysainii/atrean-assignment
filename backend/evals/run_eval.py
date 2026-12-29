"""Run the eval questions against one or more agent configurations and write a report.

    uv run python -m evals.run_eval --configs A,B          # what `make eval` runs
    uv run python -m evals.run_eval --configs C --only q06,q17
    uv run python -m evals.run_eval --report-only           # rebuild report.md from saved results
    uv run python -m evals.run_eval --configs B --resume    # finish a run a daily quota cut short

Expected answers come from evals/expected.json (evals/ground_truth.py, pandas), never from the agent.
Writes evals/results/<config>.json and evals/results/report.md.
"""

import argparse
import datetime as dt
import json
import statistics
import subprocess
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"

CONFIGS = {
    "A": {"model": "gpt-4.1-mini", "prompt_version": "v2", "about": "closed model, prompt v2"},
    "B": {"model": "groq/openai/gpt-oss-120b", "prompt_version": "v2", "about": "open-weight model, prompt v2"},
    "C": {"model": "gpt-4.1-mini", "prompt_version": "v1", "about": "closed model, minimal prompt v1"},
}

# Default tolerances. Money: within a cent or 0.01%, whichever is larger.
# Percent: 0.05 percentage points (accepts rounding to one decimal, e.g. 75.6 for 75.589).
MONEY_TOL = {"abs": 0.01, "rel": 1e-4}
PCT_TOL = {"abs": 0.05, "rel": 0.0}


# --- scoring ------------------------------------------------------------------
def _close(got, want, tol) -> bool:
    return got is not None and abs(got - want) <= max(tol["abs"], tol["rel"] * abs(want))


def _tol(expected: dict, question: dict) -> dict:
    return question.get("tolerance") or (PCT_TOL if expected.get("unit") == "%" else MONEY_TOL)


def _headline(r: dict):
    """The single number an answer gives: value, else a one-row values list."""
    if r.get("value") is not None:
        return r["value"]
    if r.get("values") and len(r["values"]) == 1:
        return r["values"][0]["value"]
    return None


def _match_table(got: list[dict], want: dict[str, float], tol) -> bool:
    for label, value in want.items():
        hits = [g for g in got if label.lower() in g["label"].lower()]
        if not any(_close(g["value"], value, tol) for g in hits):
            return False
    return True


def score(expected: dict, result: dict, question: dict) -> tuple[bool, str]:
    """(correct, short reason). The figure must match, and so must any required flag:
    an amount left out for lack of an FX rate has to be named in the explanation."""
    ok, why = _score_value(expected, result, question)
    missing = [m for m in expected.get("must_mention", []) if m not in (result.get("explanation") or "")]
    if ok and missing:
        return False, f"right figure, but doesn't flag the excluded {', '.join(missing)} amount"
    return ok, why


def _score_value(expected: dict, result: dict, question: dict) -> tuple[bool, str]:
    """Refusals are correct only when a refusal is expected."""
    kind, status = expected["kind"], result["status"]
    if kind == "refuse":
        return status == "cannot_answer", "refused" if status == "cannot_answer" else f"expected refusal, got {status}"
    if status != "answered":
        return False, f"{status}: {result.get('explanation', '')[:80]}"
    tol = _tol(expected, question)

    if kind == "number":
        ok = _close(_headline(result), expected["value"], tol)
        return ok, "" if ok else f"value {_headline(result)} != {expected['value']:.4f}"

    if kind == "label":
        text = (result.get("label") or result.get("explanation") or "").lower()
        names = [expected["label"], *expected.get("aliases", [])]
        if not any(n.lower() in text for n in names):
            return False, f"label {result.get('label')!r} is not {expected['label']!r}"
        ok = _close(_headline(result), expected["value"], tol)
        return ok, "" if ok else f"value {_headline(result)} != {expected['value']:.4f}"

    if kind == "table":
        got = result.get("values") or []
        ok = any(_match_table(got, want, tol) for want in (expected["values"], expected.get("alt_values")) if want)
        return ok, "" if ok else "table values differ"

    raise ValueError(f"unknown expected kind {kind}")


# --- running ------------------------------------------------------------------
def git_commit() -> str:
    try:
        sha = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True).stdout.strip()
        return sha + ("+uncommitted" if dirty else "")
    except Exception:
        return "unknown"


def quota_exhausted(result: dict) -> bool:
    """The provider's daily quota ran out: the answer says nothing about the model, so don't score it."""
    return result["status"] == "error" and "RateLimitError" in result.get("explanation", "")


def run_config(name: str, questions: list[dict], expected: dict, resume: bool = False) -> dict:
    """Ask every question and save after each one, so an interrupted run loses nothing.
    With resume, questions already in results/<name>.json are kept and skipped."""
    from app.agent.loop import ask  # imported here so --report-only needs no API setup

    cfg = CONFIGS[name]
    path = RESULTS / f"{name}.json"
    rows = json.loads(path.read_text())["rows"] if resume and path.exists() else []
    done = {row["id"] for row in rows}
    run = {"config": name, **cfg, "run_at": dt.datetime.now().isoformat(timespec="seconds"),
           "commit": git_commit(), "rows": rows}
    order = {q["id"]: i for i, q in enumerate(questions)}
    if done:
        print(f"[{name}] resuming: {len(done)} question(s) already saved", flush=True)

    for q in questions:
        if q["id"] in done:
            continue
        r = ask(q["question"], model=cfg["model"], prompt_version=cfg["prompt_version"]).model_dump()
        if quota_exhausted(r):
            print(f"[{name}] {q['id']} stopped: provider quota used up ({r['explanation'][:120]})\n"
                  f"[{name}] rerun later with: --configs {name} --resume", flush=True)
            break
        ok, why = score(expected[q["id"]], r, q)
        rows.append({"id": q["id"], "category": q["category"], "required": q.get("required", False),
                     "correct": ok, "why": why, "result": r})
        rows.sort(key=lambda row: order.get(row["id"], len(order)))
        path.write_text(json.dumps(run, indent=2, default=str))
        print(f"[{name}] {q['id']} {'PASS' if ok else 'FAIL'} {r['latency_ms']:>6}ms ${r['cost_usd']:.4f} {why}", flush=True)
    return run


# --- report -------------------------------------------------------------------
def _pct(xs: list[float], p: float) -> float:
    xs = sorted(xs)
    return xs[min(len(xs) - 1, round(p * (len(xs) - 1)))] if xs else 0.0


def summarize(run: dict) -> dict:
    rows = run["rows"]
    lat = [r["result"]["latency_ms"] / 1000 for r in rows]
    by_cat: dict[str, list[bool]] = {}
    for r in rows:
        by_cat.setdefault(r["category"], []).append(r["correct"])
    return {
        "n": len(rows),
        "correct": sum(r["correct"] for r in rows),
        "required": (sum(r["correct"] for r in rows if r["required"]), sum(r["required"] for r in rows)),
        "errors": sum(r["result"]["status"] == "error" for r in rows),
        "p50": statistics.median(lat) if lat else 0.0,
        "p95": _pct(lat, 0.95),
        "cost": sum(r["result"]["cost_usd"] for r in rows),
        "tokens": sum(r["result"]["input_tokens"] + r["result"]["output_tokens"] for r in rows),
        "wait": sum(r["result"].get("rate_limit_wait_ms", 0) for r in rows) / 1000,
        "by_cat": {c: (sum(v), len(v)) for c, v in by_cat.items()},
    }


def _fmt_expected(e: dict) -> str:
    if e["kind"] == "refuse":
        return "refuse"
    if e["kind"] == "number":
        return f"{e['value']:,.2f} {e['unit']}"
    if e["kind"] == "label":
        return f"{e['label']}: {e['value']:,.2f} {e['unit']}"
    return "; ".join(f"{k} {v:,.2f}" for k, v in e["values"].items()) + f" {e['unit']}"


def _fmt_got(r: dict) -> str:
    if r["status"] != "answered":
        return r["status"]
    parts = []
    if r.get("label"):
        parts.append(f"{r['label']}:")
    if r.get("value") is not None:
        parts.append(f"{r['value']:,.2f}")
    if r.get("values"):
        parts.append("; ".join(f"{v['label']} {v['value']:,.2f}" for v in r["values"]))
    return " ".join(parts) + f" {r.get('unit') or ''}".rstrip()


def write_report(runs: list[dict], questions: list[dict], expected: dict) -> Path:
    sums = {r["config"]: summarize(r) for r in runs}
    names = [r["config"] for r in runs]
    L = ["# Eval report", "",
         "Expected answers: `evals/ground_truth.py` (pandas, independent of the agent). "
         "Latency excludes time spent waiting on provider rate limits (shown separately).", ""]

    L += ["## Configurations", "", "| Config | Model | Prompt | Run at | Commit |", "|---|---|---|---|---|"]
    L += [f"| {r['config']} ({r['about']}) | `{r['model']}` | {r['prompt_version']} | {r['run_at']} | {r['commit']} |"
          for r in runs]

    L += ["", "## Summary", "", "| Metric | " + " | ".join(names) + " |", "|---" * (len(names) + 1) + "|"]
    metric_rows = [
        ("Questions run", lambda s: str(s["n"])),
        ("Accuracy", lambda s: f"**{s['correct']}/{s['n']} ({100 * s['correct'] / s['n']:.0f}%)**"),
        ("Required 6", lambda s: f"{s['required'][0]}/{s['required'][1]}"),
        ("Errors (no answer)", lambda s: str(s["errors"])),
        ("Latency p50", lambda s: f"{s['p50']:.1f}s"),
        ("Latency p95", lambda s: f"{s['p95']:.1f}s"),
        ("Total cost", lambda s: f"${s['cost']:.4f}"),
        ("Cost per question", lambda s: f"${s['cost'] / s['n']:.5f}"),
        ("Total tokens", lambda s: f"{s['tokens']:,}"),
        ("Rate-limit waiting", lambda s: f"{s['wait']:.0f}s"),
    ]
    L += [f"| {label} | " + " | ".join(f(sums[n]) for n in names) + " |" for label, f in metric_rows]

    cats = list(dict.fromkeys(q["category"] for q in questions))
    L += ["", "## Accuracy by category", "", "| Category | " + " | ".join(names) + " |", "|---" * (len(names) + 1) + "|"]
    for c in cats:
        cells = []
        for n in names:
            ok, tot = sums[n]["by_cat"].get(c, (0, 0))
            cells.append(f"{ok}/{tot}" if tot else "-")
        L.append(f"| {c} | " + " | ".join(cells) + " |")

    by_id = {n: {row["id"]: row for row in r["rows"]} for n, r in zip(names, runs)}
    L += ["", "## Per question", ""]
    header = "| ID | Question | Expected | " + " | ".join(f"{n} answer | {n} ok | {n} s | {n} $" for n in names) + " |"
    L += [header, "|---" * (3 + 4 * len(names)) + "|"]
    for q in questions:
        cells = [q["id"] + (" *" if q.get("required") else ""), q["question"], _fmt_expected(expected[q["id"]])]
        for n in names:
            row = by_id[n].get(q["id"])
            if row is None:
                cells += ["-", "-", "-", "-"]
                continue
            r = row["result"]
            cells += [_fmt_got(r), "✓" if row["correct"] else "✗", f"{r['latency_ms'] / 1000:.1f}", f"{r['cost_usd']:.4f}"]
        L.append("| " + " | ".join(c.replace("|", "/") for c in cells) + " |")
    L += ["", "\\* required by the brief.", ""]

    fails = [(n, row) for n in names for row in by_id[n].values() if not row["correct"]]
    if fails:
        L += ["## Failures", "", "| Config | ID | Reason | SQL |", "|---|---|---|---|"]
        for n, row in fails:
            sql = " ⏎ ".join(q["sql"].replace("\n", " ") for q in row["result"]["queries"]) or "-"
            L.append(f"| {n} | {row['id']} | {row['why'].replace('|', '/')} | `{sql.replace('|', '/')[:300]}` |")
        L.append("")

    out = RESULTS / "report.md"
    out.write_text("\n".join(L))
    return out


# --- main ---------------------------------------------------------------------
def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--configs", default="A,B", help="comma-separated: " + ", ".join(CONFIGS))
    p.add_argument("--only", help="comma-separated question ids")
    p.add_argument("--report-only", action="store_true", help="rebuild report.md from saved results")
    p.add_argument("--resume", action="store_true",
                   help="keep questions already in results/<config>.json and ask only the rest")
    args = p.parse_args()

    questions = yaml.safe_load((HERE / "questions.yaml").read_text())
    expected = json.loads((HERE / "expected.json").read_text())
    if args.only:
        wanted = set(args.only.split(","))
        questions = [q for q in questions if q["id"] in wanted]
    RESULTS.mkdir(exist_ok=True)

    if not args.report_only:
        for name in args.configs.split(","):
            run_config(name, questions, expected, resume=args.resume)

    # The report covers every config with saved results, in A, B, C order.
    runs = [json.loads((RESULTS / f"{n}.json").read_text()) for n in CONFIGS if (RESULTS / f"{n}.json").exists()]
    all_questions = yaml.safe_load((HERE / "questions.yaml").read_text())
    print(f"wrote {write_report(runs, all_questions, expected).relative_to(HERE.parent)}")


if __name__ == "__main__":
    main()

"""Independent expected answers for the eval questions.

pandas only: no DuckDB, no SQL, no imports from app/. It reads the raw CSVs and
re-implements the conventions in architecture.md §5.1 and the data fixes in §3.1,
so a bug in the semantic layer can't hide behind shared code.

    uv run python -m evals.ground_truth     # writes evals/expected.json

Answer shapes written to expected.json:
    {"kind": "number", "value": x, "unit": "USD" | "%" | "EUR" | ...}
    {"kind": "table",  "values": {label: x}, "unit": ..., "alt_values": {...}?}
    {"kind": "label",  "label": "ACC-3", "value": x, "unit": ..., "aliases": [...]?}
    {"kind": "refuse", "reason": "..."}
Percentages are in percent (1.76 means 1.76%).
An optional "must_mention": ["CHF"] lists currencies left out for lack of an FX rate; the answer has to say so.
"""

import json
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
DATA_DIR = HERE.parents[1] / "takehome-A-data"
INFLOWS = {"DEPOSIT", "SELL", "DIVIDEND", "INTEREST"}  # everything else takes cash out
TS = pd.Timestamp

class Portfolio:
    def __init__(self, data_dir: Path = DATA_DIR):
        def read(name, **kw):
            return pd.read_csv(data_dir / f"{name}.csv", **kw)

        accounts = read("accounts")
        self.securities = read("securities").set_index("security_id")
        tx = read("transactions", parse_dates=["date"])
        prices = read("prices", parse_dates=["date"])
        fx = read("fx_rates", parse_dates=["date"])

        # D1: GB1 is quoted in pence.
        prices.loc[prices.security_id == "GB1", "close"] /= 100
        self.acct_ccy = accounts.set_index("account_id").currency
        tx["signed_units"] = np.select(
            [tx.type == "BUY", tx.type == "SELL"], [tx.units, -tx.units], 0.0
        )
        self.tx = tx.sort_values(["date", "txn_id"]).reset_index(drop=True)
        self.px = prices.pivot(index="date", columns="security_id", values="close").sort_index()
        self.fx = fx.pivot(index="date", columns="currency", values="rate_to_usd").sort_index()
        self.days = self.px.index
        self.tx["fx"] = [self.fx_rate(c, d) for c, d in zip(self.tx.currency, self.tx.date)]
        self.tx["usd"] = self.tx.amount * self.tx.fx
        # D2: a currency with no FX rate (T0127, CHF) can't be converted. fx and usd are NaN, which
        # pandas sums skip, and the amount is left out of the account's cash too.
        self.unconverted = self.tx[self.tx.fx.isna()]
        own = self.tx.account_id.map(self.acct_ccy)
        own_fx = np.array([self.fx_rate(c, d) for c, d in zip(own, self.tx.date)])
        local = self.tx.amount.where(self.tx.currency == own, self.tx.usd / own_fx)
        self.tx["signed_cash"] = np.where(self.tx.type.isin(INFLOWS), local, -local)

    # --- basics -------------------------------------------------------------
    def fx_rate(self, ccy: str, d) -> float:
        """USD per unit of ccy on date d; NaN if the data has no rate for it."""
        return float(self.fx[ccy].asof(TS(d))) if ccy in self.fx.columns else float("nan")

    def bday(self, d):
        """Last business day on or before d, or None if d is outside the data."""
        d = TS(d)
        if d < self.days.min() or d > self.days.max():
            return None
        return self.days[self.days <= d].max()

    def holdings(self, d) -> pd.DataFrame | None:
        vd = self.bday(d)
        if vd is None:
            return None
        t = self.tx[self.tx.date <= vd]
        units = t[t.type.isin(["BUY", "SELL"])].groupby(["account_id", "security_id"]).signed_units.sum()
        rows = []
        for (acc, sec), u in units.items():
            if abs(u) < 1e-9:
                continue
            ccy = self.securities.at[sec, "currency"]
            local = u * self.px.at[vd, sec]
            rows.append((acc, sec, self.securities.at[sec, "asset_class"], u, local, local * self.fx.at[vd, ccy]))
        cash = t.groupby("account_id").signed_cash.sum().reindex(self.acct_ccy.index, fill_value=0.0)
        for acc, c in cash.items():
            rows.append((acc, "CASH", "cash", None, c, c * self.fx.at[vd, self.acct_ccy[acc]]))
        return pd.DataFrame(rows, columns=["account_id", "holding", "asset_class", "units", "value_local", "value_usd"])

    def values(self, d) -> pd.Series:
        return self.holdings(d).groupby("account_id").value_usd.sum()

    # --- Modified Dietz -----------------------------------------------------
    def modified_dietz(self, start, end) -> pd.DataFrame | None:
        start = TS(start)
        v_end_date = self.bday(end)
        if v_end_date is None:
            return None
        before = self.days[self.days < start]
        v_start_date = before.max() if len(before) else start - pd.Timedelta(days=1)
        D = (v_end_date - v_start_date).days

        zeros = pd.Series(0.0, index=self.acct_ccy.index)
        v0 = self.values(v_start_date).reindex(zeros.index, fill_value=0.0) if len(before) else zeros
        v1 = self.values(v_end_date).reindex(zeros.index, fill_value=0.0)

        flows = self.tx[
            self.tx.type.isin(["DEPOSIT", "WITHDRAWAL"])
            & (self.tx.date > v_start_date) & (self.tx.date <= v_end_date)
        ].copy()
        flows["f"] = np.where(flows.type == "DEPOSIT", flows.usd, -flows.usd)
        flows["w"] = (D - (flows.date - v_start_date).dt.days) / D
        flows["wf"] = flows.w * flows.f
        f = flows.groupby("account_id").f.sum().reindex(zeros.index, fill_value=0.0)
        wf = flows.groupby("account_id").wf.sum().reindex(zeros.index, fill_value=0.0)

        out = pd.DataFrame({"v_start": v0, "v_end": v1, "f": f, "wf": wf})
        out.loc["TOTAL"] = out.sum()
        out["return_pct"] = 100 * (out.v_end - out.v_start - out.f) / (out.v_start + out.wf)
        return out

    # --- average cost -------------------------------------------------------
    def average_cost(self, upto=None):
        """Walk BUY/SELL in order. Returns (sales DataFrame, {(acc, sec): (units, cost)})."""
        book: dict[tuple, tuple[float, float]] = {}
        sales = []
        trades = self.tx[self.tx.type.isin(["BUY", "SELL"])]
        if upto is not None:
            trades = trades[trades.date <= TS(upto)]
        for r in trades.itertuples():
            key = (r.account_id, r.security_id)
            units, cost = book.get(key, (0.0, 0.0))
            if r.type == "BUY":
                book[key] = (units + r.units, cost + r.amount)
            else:
                sold_cost = cost / units * r.units
                gain = r.amount - sold_cost
                sales.append({"txn_id": r.txn_id, "date": r.date, "account_id": r.account_id,
                              "security_id": r.security_id, "gain_local": gain, "gain_usd": gain * r.fx})
                book[key] = (units - r.units, cost - sold_cost)
        return pd.DataFrame(sales), book

    def unrealized(self, d) -> pd.DataFrame:
        vd = self.bday(d)
        _, book = self.average_cost(upto=vd)
        h = self.holdings(vd)
        h = h[h.holding != "CASH"].copy()
        h["cost_local"] = [book[(a, s)][1] for a, s in zip(h.account_id, h.holding)]
        ccy = h.holding.map(self.securities.currency)
        h["gain_usd"] = (h.value_local - h.cost_local) * [self.fx.at[vd, c] for c in ccy]
        return h

    def txns(self, type_, year=None, month=None, account=None, security=None) -> pd.DataFrame:
        t = self.tx[self.tx.type == type_]
        if year:
            t = t[t.date.dt.year == year]
        if month:
            t = t[t.date.dt.month == month]
        if account:
            t = t[t.account_id == account]
        if security:
            t = t[t.security_id == security]
        return t


# --- answer helpers -----------------------------------------------------------
def number(v, unit):
    return {"kind": "number", "value": round(float(v), 6), "unit": unit}


def table(values: dict, unit, alt_values: dict | None = None):
    out = {"kind": "table", "values": {k: round(float(v), 6) for k, v in values.items()}, "unit": unit}
    if alt_values:
        out["alt_values"] = {k: round(float(v), 6) for k, v in alt_values.items()}
    return out


def label(lbl, v, unit, aliases: list[str] | None = None):
    out = {"kind": "label", "label": lbl, "value": round(float(v), 6), "unit": unit}
    if aliases:
        out["aliases"] = aliases  # other names that identify the same thing
    return out


def flagged(answer: dict, p: Portfolio, start, end, type_=None) -> dict:
    """Require the answer to name each currency left out of it (no FX rate) between two dates."""
    u = p.unconverted
    u = u[(u.date >= TS(start)) & (u.date <= TS(end)) & ((u.type == type_) if type_ else True)]
    return {**answer, "must_mention": sorted(set(u.currency))} if len(u) else answer


def refuse(reason):
    return {"kind": "refuse", "reason": reason}


def share(p: Portfolio, d, asset_class) -> float:
    h = p.holdings(d)
    return 100 * h[h.asset_class == asset_class].value_usd.sum() / h.value_usd.sum()


def compute(p: Portfolio) -> dict:
    """Expected answer per question id (see questions.yaml)."""
    years = set(p.tx.date.dt.year) | set(p.days.year)
    assert 2025 not in years, "2025 data appeared; revisit the refusal questions"
    assert "JPY" not in p.fx.columns

    fees = p.txns("FEE", 2026)
    fees_2026 = fees[fees.usd.notna()].groupby("account_id")
    year = ("2026-01-01", "2026-12-31")
    sales_2026, _ = p.average_cost()
    sales_2026 = sales_2026[sales_2026.date.dt.year == 2026]
    worst = sales_2026.loc[sales_2026.gain_usd.idxmin()]
    h_1130 = p.holdings("2026-11-30")
    top = h_1130[h_1130.holding != "CASH"].groupby("holding").value_usd.sum()
    q3 = p.modified_dietz("2026-07-01", "2026-09-30")
    q3_accounts = q3.drop("TOTAL")
    bond_divs = p.txns("DIVIDEND", 2026).query("security_id in ['USBF', 'EUBF']").groupby("security_id").usd.sum()

    return {
        "q01": number(p.values("2026-09-30").sum(), "USD"),
        "q02": number(p.values("2026-10-03")["ACC-3"], "USD"),
        "q03": flagged(number(p.values("2026-11-30").sum(), "USD"), p, "2026-01-01", "2026-11-30"),
        "q04": number(p.holdings("2026-06-30").query("holding == 'CASH'").value_usd.sum(), "USD"),
        "q05": table(p.values("2026-03-31").to_dict(), "USD"),
        "q06": label(q3_accounts.return_pct.idxmax(), q3_accounts.return_pct.max(), "%"),
        "q07": number(p.modified_dietz("2026-04-01", "2026-06-30").at["TOTAL", "return_pct"], "%"),
        "q08": number(p.modified_dietz("2026-01-01", "2026-11-30").at["ACC-4", "return_pct"], "%"),
        "q09": table(q3_accounts.return_pct.to_dict(), "%"),
        "q10": flagged(table(fees_2026.usd.sum().to_dict(), "USD", alt_values=fees_2026.amount.sum().to_dict()),
                       p, *year, "FEE"),
        "q11": flagged(number(fees.usd.sum(), "USD"), p, *year, "FEE"),
        "q12": flagged(number(p.txns("FEE", 2026, month=10).usd.sum(), "USD"), p, "2026-10-01", "2026-10-31", "FEE"),
        "q13": number(sales_2026.gain_usd.sum(), "USD"),
        "q14": number(sales_2026.query("account_id == 'ACC-1'").gain_usd.sum(), "USD"),
        "q15": label(worst.txn_id, worst.gain_usd, "USD", aliases=[worst.security_id]),
        "q16": number(p.unrealized("2026-11-30").gain_usd.sum(), "USD"),
        "q17": number(share(p, "2026-06-30", "equity"), "%"),
        "q18": number(share(p, "2026-09-30", "bond"), "%"),
        "q19": label(top.idxmax(), top.max(), "USD"),
        "q20": number(p.txns("DIVIDEND", 2026).usd.sum(), "USD"),
        "q21": number(p.txns("INTEREST", 2026, account="ACC-4").amount.sum(), "GBP"),
        "q22": number(p.txns("DIVIDEND", 2026, security="USBF").usd.sum(), "USD"),
        "q23": refuse("No data for 2025: coverage is 2026-01-02 to 2026-11-30."),
        "q24": refuse("No data for 2025: coverage is 2026-01-02 to 2026-11-30."),
        "q25": refuse("No JPY exchange rate in the data (only USD, EUR, GBP)."),
        "q26": refuse("A forecast; the data only covers the past (to 2026-11-30)."),
        "q27": refuse("Data ends on 2026-11-30."),
        "q28": table(bond_divs.to_dict(), "USD"),
    }


def main() -> None:
    expected = compute(Portfolio())
    out = HERE / "expected.json"
    out.write_text(json.dumps(expected, indent=2) + "\n")
    print(f"wrote {len(expected)} expected answers to {out.relative_to(HERE.parent)}")


if __name__ == "__main__":
    main()

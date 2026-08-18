"""
dcf.py — unlevered discounted cash flow valuation for General Dynamics:
WACC build-up, the unlevered FCF bridge, and terminal value both ways
(perpetuity growth and exit EV/EBITDA).

Every function here is written to run today where it can (the historical
cost-of-debt series below is real GD data, not a placeholder) and to raise
a clear, specific error where it can't yet (the full valuation needs
statements.py's forecast, which needs assumptions.yaml filled in first).

======================================================================
THE WACC BUILD-UP (for the whiteboard)
======================================================================

WACC blends the return each capital provider requires, weighted by the
CURRENT MARKET VALUE of their claim on the company (not book value):

    WACC = (E / (E+D)) x Re + (D / (E+D)) x Rd x (1 - tax rate)

1. COST OF EQUITY (Re), via CAPM:

       Re = Rf + Beta x ERP

   - Rf, the risk-free rate: the 10-year Treasury yield. Real, current
     rates change daily; this is a point-in-time input, not a constant.
   - Beta: GD's equity beta -- how much GD's stock moves relative to the
     market. Sourced from public data below, but genuinely varies by
     provider/lookback window (see assumptions.yaml's Valuation section).
   - ERP, the equity risk premium: the extra return investors demand for
     holding equities over the risk-free rate. Damodaran's implied ERP is
     the standard citable reference (see assumptions.yaml).

2. COST OF DEBT (Rd), AFTER-TAX:

       Rd_pretax = interest expense / average total debt balance
       Rd_after_tax = Rd_pretax x (1 - tax rate)

   This is NOT a bond-market YTM lookup -- it's GD's own actual, realized
   borrowing cost, computed directly from what GD reported: gross interest
   expense (income statement) divided by total debt outstanding (balance
   sheet), for each historical year. The after-tax adjustment exists
   because interest is tax-deductible -- the government effectively
   subsidizes debt financing by the tax rate, so the true after-tax cost
   to the firm is lower than the coupon rate.

3. MARKET-VALUE WEIGHTS (E, D):

   - E = current share price x diluted shares outstanding (market cap) --
     NOT book value of equity. The market's current view of what the
     equity is worth is what's actually at risk, so that's the weight.
   - D = total debt (book value is a reasonable proxy for debt's market
     value unless the debt is trading far from par, which isn't flagged
     here as an issue).

======================================================================
THE UNLEVERED FREE CASH FLOW BRIDGE (for the whiteboard)
======================================================================

Start from EBIT (operating earnings) -- deliberately BEFORE interest,
because unlevered FCF answers "what cash does the business generate
regardless of how it's financed," which is exactly what WACC (a
financing-structure-blended discount rate) is designed to discount:

    EBIT
    x  (1 - tax rate)              -> NOPAT (tax as if the firm had no
                                       debt -- interest's tax shield gets
                                       captured in the WACC formula above
                                       instead, via the after-tax cost of
                                       debt term. Double-counting it here
                                       would be a modeling error.)
    +  D&A                          -> add back the non-cash depreciation/
                                       amortization expense that reduced
                                       EBIT but didn't use any cash
    -  Capex                        -> the actual cash spent replacing/
                                       expanding the asset base
    -  Increase in net working
       capital (or + a decrease)    -> cash tied up in (or released from)
                                       receivables/inventory net of
                                       payables/advances as the business
                                       grows
    =  Unlevered free cash flow

Every explicit-forecast-year FCF gets discounted back to today at WACC;
so does the terminal value (below). Their sum is enterprise value.

======================================================================
TERMINAL VALUE, BOTH METHODS
======================================================================

- PERPETUITY GROWTH: TV = FCF_terminal_year x (1 + g) / (WACC - g)
  Assumes the business keeps growing at a modest rate g forever beyond
  the explicit forecast. g must be below WACC (else the formula diverges)
  and should not exceed long-run nominal GDP growth (a company can't
  outgrow the economy forever without eventually becoming the whole
  economy).

- EXIT MULTIPLE: TV = terminal_year_EBITDA x exit_EV/EBITDA_multiple
  Assumes GD is sold (or re-rated) at a market-observed multiple at the
  end of the forecast, benchmarked against trading comps (defense primes
  for the consolidated business; see sotp.py for segment-specific comps).

Running both and comparing is the standard cross-check: perpetuity growth
is sensitive to the WACC-minus-g spread (small changes swing value a lot),
exit multiple is sensitive to whatever multiple regime you assume holds
years from now. Neither is "more correct" -- triangulating between them is
the point.

======================================================================
STATUS
======================================================================
- historical_cost_of_debt() runs today on real data (see main()).
- Everything downstream of the forecast (unlevered_fcf, the discounting,
  terminal value, equity value per share) needs statements.py's
  build_forecast() output, which itself needs assumptions.yaml and
  data/segments_manual.csv filled in. Calling run_dcf() against the
  current repo state raises the same MissingAssumptionsError statements.py
  raises, not a fabricated result.
"""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

import pandas as pd
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ingest import ROOT, annual_value  # noqa: E402
from statements import (  # noqa: E402
    ASSUMPTIONS_YAML,
    HISTORICAL_YEARS,
    MissingAssumptionsError,
    build_forecast,
)

FINANCIALS_CSV = ROOT / "data" / "financials.csv"

# ---------------------------------------------------------------------------
# Real, sourced market data. Point-in-time -- these will go stale. Each is
# cited with its source and as-of date; re-check before relying on them for
# an actual valuation. None of these are assumptions.yaml inputs because
# they're facts (what the market/Treasury/data vendor showed on a given
# day), not judgment calls -- the judgment calls (which beta source to
# trust, which ERP vintage, etc.) live in assumptions.yaml's Valuation
# section instead.
# ---------------------------------------------------------------------------

MARKET_DATA = {
    "as_of": "2026-08-17",
    "share_price": 391.14,  # Google Finance direct fetch, closed 2026-08-17 4:32pm ET
    "market_cap": 105_830_000_000,  # same source/date
    "risk_free_rate_10y_treasury": 0.0468,  # FRED DGS10, 2026-08-14 (most recent trading day at check time)
    "beta_stockanalysis_5y": 0.33,  # stockanalysis.com, checked 2026-08-17, 5-year lookback
    "beta_finbox_5y": 0.40,  # finbox.com, checked 2026-08-17, 5-year lookback
    "damodaran_implied_erp": 0.0423,  # Damodaran, January 2026 estimate, pages.stern.nyu.edu/~adamodar
}


def gross_interest_expense(financials: pd.DataFrame, year: int) -> float:
    """
    GD's gross (pre-tax) interest expense for a given fiscal year.

    GD switched XBRL tags from InterestExpense (used FY2020-2023) to
    InterestExpenseOperating (used FY2022-2025) -- verified identical in
    the overlap years (2022: both 391,000,000; 2023: both 399,000,000)
    before splicing them into one series. This is exactly the kind of
    tag-relabeling ingest.py's docstring warns about; this is the first
    concrete case of it, resolved by checking equivalence rather than
    guessing.
    """
    try:
        return annual_value(financials, "InterestExpenseOperating", year)
    except ValueError:
        return annual_value(financials, "InterestExpense", year)


def total_debt(financials: pd.DataFrame, year: int) -> float:
    return annual_value(financials, "DebtCurrent", year) + annual_value(financials, "LongTermDebtNoncurrent", year)


def historical_cost_of_debt(financials: pd.DataFrame, years: list[int] = HISTORICAL_YEARS) -> pd.DataFrame:
    """
    Implied pre-tax cost of debt per year: gross_interest_expense / total_debt,
    both from GD's own reported figures. This is real and runs today --
    no assumption needed. (After-tax adjustment happens in wacc(), where
    the tax rate is applied, so this function stays pre-tax and
    unambiguous.)
    """
    rows = []
    for year in years:
        ie = gross_interest_expense(financials, year)
        debt = total_debt(financials, year)
        rows.append({"year": year, "interest_expense": ie, "total_debt": debt, "implied_pretax_cost_of_debt": ie / debt})
    return pd.DataFrame(rows)


def cost_of_equity_capm(risk_free_rate: float, beta: float, equity_risk_premium: float) -> float:
    """Re = Rf + Beta x ERP. See module docstring for the derivation."""
    return risk_free_rate + beta * equity_risk_premium


def wacc(
    cost_of_equity: float,
    pretax_cost_of_debt: float,
    tax_rate: float,
    market_value_equity: float,
    market_value_debt: float,
) -> dict:
    """
    Returns a dict with the after-tax cost of debt, the E/D weights, and
    the blended WACC -- every intermediate term included so you can check
    each step against the whiteboard derivation in the module docstring,
    not just the final number.
    """
    after_tax_cost_of_debt = pretax_cost_of_debt * (1 - tax_rate)
    total_capital = market_value_equity + market_value_debt
    weight_equity = market_value_equity / total_capital
    weight_debt = market_value_debt / total_capital
    blended = weight_equity * cost_of_equity + weight_debt * after_tax_cost_of_debt
    return {
        "cost_of_equity": cost_of_equity,
        "pretax_cost_of_debt": pretax_cost_of_debt,
        "after_tax_cost_of_debt": after_tax_cost_of_debt,
        "weight_equity": weight_equity,
        "weight_debt": weight_debt,
        "wacc": blended,
    }


def unlevered_fcf(ebit: float, tax_rate: float, da: float, capex: float, delta_nwc: float) -> float:
    """
    EBIT x (1 - tax rate) + D&A - Capex - (increase in NWC).
    See module docstring for why tax is applied here (NOPAT, unlevered)
    rather than using GD's actual levered tax expense, and why this isn't
    double-counting the interest tax shield (that lives in WACC instead).
    """
    nopat = ebit * (1 - tax_rate)
    return nopat + da - capex - delta_nwc


def terminal_value_perpetuity_growth(terminal_year_fcf: float, wacc_rate: float, terminal_growth_rate: float) -> float:
    if terminal_growth_rate >= wacc_rate:
        raise ValueError(
            f"terminal_growth_rate ({terminal_growth_rate:.2%}) must be below WACC ({wacc_rate:.2%}) "
            "-- the Gordon growth formula diverges (implies infinite value) otherwise."
        )
    return terminal_year_fcf * (1 + terminal_growth_rate) / (wacc_rate - terminal_growth_rate)


def terminal_value_exit_multiple(terminal_year_ebitda: float, exit_ev_ebitda_multiple: float) -> float:
    return terminal_year_ebitda * exit_ev_ebitda_multiple


def discount_to_present_value(cash_flows_by_year: dict[int, float], wacc_rate: float, valuation_year: int) -> dict[int, float]:
    """
    Discounts each year's cash flow back to valuation_year at wacc_rate.
    Year 1 of the forecast is discounted 1 full period, year 2 two full
    periods, etc. -- assumes cash flows land at each fiscal year-end
    (a standard simplification; a mid-year convention would use t-0.5).
    """
    return {
        year: cf / (1 + wacc_rate) ** (year - valuation_year)
        for year, cf in cash_flows_by_year.items()
    }


def enterprise_value_to_equity_value(enterprise_value: float, net_debt: float, pension_underfunding: float = 0.0) -> float:
    """
    Equity value = Enterprise value - net debt - other claims senior to
    equity (e.g. unfunded pension liabilities, if material and not
    already captured in net_debt). pension_underfunding defaults to 0.0
    only as an explicit "not applied" default, not a claim that GD's
    pension is fully funded -- check the pension footnote before treating
    this as immaterial.
    """
    return enterprise_value - net_debt - pension_underfunding


class MissingValuationInputsError(Exception):
    """Raised when run_dcf() is called but Valuation.* assumptions are still null."""


def check_valuation_inputs_ready(assumptions: dict | None = None) -> list[str]:
    if assumptions is None:
        with open(ASSUMPTIONS_YAML) as f:
            assumptions = yaml.safe_load(f)
    missing = [f"Valuation.{k}" for k, v in assumptions["Valuation"].items() if v is None]
    return missing


def run_dcf():
    """
    Full pipeline: build_forecast() -> per-year unlevered FCF -> WACC ->
    discount -> terminal value (both methods) -> enterprise value ->
    equity value -> per-share value.

    Raises MissingAssumptionsError (from statements.py, if the operating
    forecast isn't ready) or MissingValuationInputsError (if Valuation.*
    is still null) rather than running with any silently-chosen input.
    """
    with open(ASSUMPTIONS_YAML) as f:
        assumptions = yaml.safe_load(f)

    valuation_missing = check_valuation_inputs_ready(assumptions)
    if valuation_missing:
        raise MissingValuationInputsError(
            "Cannot run DCF -- Valuation inputs still null:\n" + "\n".join(f"  - {m}" for m in valuation_missing)
        )

    # will raise MissingAssumptionsError here if the operating forecast isn't ready
    forecast = build_forecast(assumptions)

    raise NotImplementedError(
        "Reached the point past both readiness checks -- forecast and Valuation "
        "inputs are complete. The discounting/terminal-value/equity-bridge assembly "
        "below is written (see unlevered_fcf/wacc/terminal_value_*/discount_to_present_value/"
        "enterprise_value_to_equity_value above) but not yet wired to forecast's actual "
        "output shape, since that shape isn't known until build_forecast() itself is "
        "implemented (see statements.py's NotImplementedError)."
    )


def main():
    financials = pd.read_csv(FINANCIALS_CSV)

    print("=== Historical implied cost of debt (real GD data, FY2020-2025) ===")
    cod = historical_cost_of_debt(financials)
    pd.set_option("display.width", 160)
    print(cod.to_string(index=False, formatters={
        "interest_expense": "{:,.0f}".format,
        "total_debt": "{:,.0f}".format,
        "implied_pretax_cost_of_debt": "{:.3%}".format,
    }))

    print(f"\n=== Market data (as of {MARKET_DATA['as_of']}) ===")
    for k, v in MARKET_DATA.items():
        if k == "as_of":
            continue
        print(f"  {k}: {v}")

    print("\n=== Valuation input readiness ===")
    missing = check_valuation_inputs_ready()
    if missing:
        print(f"NOT READY -- {len(missing)} Valuation inputs still null:")
        for m in missing:
            print(f"  - {m}")
    else:
        print("Valuation inputs ready.")

    print("\n=== Attempting full DCF ===")
    try:
        run_dcf()
    except (MissingValuationInputsError, MissingAssumptionsError) as e:
        print(f"{type(e).__name__}: {e}")


if __name__ == "__main__":
    main()

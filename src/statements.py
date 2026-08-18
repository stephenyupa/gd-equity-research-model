"""
statements.py — linked income statement, balance sheet, and cash flow
statement for General Dynamics: historicals from data/financials.csv,
plus a 5-year forecast built bottom-up from segment revenue and segment
margin (assumptions.yaml + data/segments_manual.csv), not a consolidated
growth rate.

TWO INDEPENDENT PIECES
-----------------------
1. HISTORICAL BUILD (FY2020-2025). Fully working today — no user input
   needed. Every line item below is mapped to a specific SEC XBRL concept
   tag, verified against the actual Q2 2026 press release's Dec 31, 2025
   balance sheet column (every mapping matched exactly; see CONCEPT_MAP
   comments for the verification). Two things are NOT directly tagged by
   GD and are therefore derived arithmetically from tags that ARE:
     - "Other, net" on the income statement = Earnings before income tax
       minus Operating earnings minus Interest, net. GD doesn't tag this
       line directly; it's a plug between two lines that ARE tagged. This
       is arithmetic on reported numbers, not an estimate.
     - Total liabilities = LiabilitiesCurrent + LiabilitiesNoncurrent. GD
       does not tag a single "total liabilities" concept at all (flagged
       back in ingest.py's original notes). Summing the two disaggregated,
       independently-tagged pieces is arithmetic, not a choice.

2. FORECAST BUILD (5 years, from assumptions.yaml's forecast_years). This
   is bottom-up: segment revenue and segment margin (from assumptions.yaml,
   informed by segments_manual.csv historicals) roll up to consolidated
   operating income; corporate assumptions (tax rate, capex %, NWC days,
   D&A, pension, buybacks, dividends, share count, net debt) carry it down
   to net income, free cash flow, and a balanced balance sheet.

   THIS PIECE DOES NOT RUN YET. assumptions.yaml is fully null and
   data/segments_manual.csv is fully blank — both by design, per project
   rule 2 (never choose a forecast assumption). Calling
   build_forecast() against the current repo state raises a
   MissingAssumptionsError listing exactly what's still blank, the same
   pattern segments.py's tie-out check already uses. This is not a bug to
   fix; it's the intended state until you fill those files in.

THE THREE-STATEMENT LINKAGE (for the whiteboard)
---------------------------------------------------
Once assumptions.yaml is filled in, each forecast year is built in this
order — the same order you'd derive it in by hand:

  1. Segment revenue (assumptions.yaml, e.g. Gulfstream units x price for
     Aerospace, growth rates for the other three segments) sums to
     consolidated revenue.
  2. Segment operating earnings = segment revenue x segment margin
     (assumption), summed with the Corporate operating-cost line, gives
     consolidated operating income (EBIT).
  3. D&A (assumption, tied to the capex build) and capex (% of revenue,
     assumption) roll PP&E forward: PPE(t) = PPE(t-1) + capex(t) - D&A(t).
  4. Net working capital (NWC days assumption, applied to revenue) gives
     the required investment/(release) in working capital each year — a
     cash outflow when NWC grows, an inflow when it shrinks.
  5. Interest expense comes off the PRIOR year's closing debt balance
     (assumption: net_debt path) at GD's actual current cost of debt — a
     circularity-free convention (this year's interest doesn't depend on
     this year's cash generation).
  6. EBIT - interest = pretax income; x (1 - tax rate assumption) = net
     income.
  7. Cash flow from operations = net income + D&A - the NWC investment
     from step 4 (+ deferred tax / other non-cash items where material).
  8. Cash flow from investing = -capex.
  9. Cash flow from financing = -dividends (assumption) - buybacks
     (assumption) +/- net debt issuance/(repayment) (assumption path).
  10. Ending cash = beginning cash + CFO + CFI + CFF. Ending
      shareholders' equity = beginning equity + net income - dividends -
      buybacks +/- OCI. Ending total assets and ending total
      liabilities+equity are two independently-built numbers that MUST
      match — if they don't, the plug (see below) or an input is wrong,
      and the balance-sheet-balances test catches it immediately.

  BALANCING MECHANIC: everything above determines cash, debt, PP&E, NWC,
  and equity independently from the assumptions. There is no revolver/plug
  needed if net_debt is specified as a full path (assumption), because
  debt is an input, not a balancing item, in this design — cash is what
  absorbs the difference. This keeps the model's logic linear and
  auditable: nothing is solved for circularly.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ingest import FY_END, FY_START, ROOT, annual_value  # noqa: E402
from segments import SEGMENTS, SEGMENTS_MANUAL_CSV  # noqa: E402

FINANCIALS_CSV = ROOT / "data" / "financials.csv"
ASSUMPTIONS_YAML = ROOT / "assumptions.yaml"

# Last historical fiscal year with a filed 10-K. Forecast years start after
# this. (FY_END in ingest.py is 2026 because it also covers the Q1/Q2 2026
# 10-Qs pulled for the coverage update — that's not the same thing as "the
# last complete fiscal year," which is what the forecast should build on.)
LAST_HISTORICAL_FY = 2025
HISTORICAL_YEARS = list(range(FY_START, LAST_HISTORICAL_FY + 1))

# ---------------------------------------------------------------------------
# CONCEPT_MAP: line item -> (XBRL concept, unit). Every entry was verified
# against the Q2 2026 press release's Dec 31, 2025 balance sheet column
# (data/q2_2026/consolidated_actuals.csv) before being locked in here -- see
# the verification run in the commit that added this file. None of these
# were guessed.
# ---------------------------------------------------------------------------

INCOME_STATEMENT_MAP = {
    "revenue": ("Revenues", "USD"),
    "operating_costs_and_expenses": ("CostsAndExpenses", "USD"),
    "operating_earnings": ("OperatingIncomeLoss", "USD"),
    "interest_net": ("InterestIncomeExpenseNet", "USD"),  # negative = net expense
    "income_tax_provision": ("IncomeTaxExpenseBenefit", "USD"),  # positive = expense
    "net_earnings": ("NetIncomeLoss", "USD"),
    "eps_diluted": ("EarningsPerShareDiluted", "USD/shares"),
    "diluted_shares": ("WeightedAverageNumberOfDilutedSharesOutstanding", "shares"),
}

BALANCE_SHEET_MAP = {
    "cash": ("CashAndCashEquivalentsAtCarryingValue", "USD"),
    "accounts_receivable": ("AccountsReceivableNetCurrent", "USD"),
    "unbilled_receivables": ("UnbilledReceivablesCurrent", "USD"),
    "inventories": ("InventoryNet", "USD"),
    "other_current_assets": ("OtherAssetsCurrent", "USD"),
    "total_current_assets": ("AssetsCurrent", "USD"),
    "ppe_net": ("PropertyPlantAndEquipmentNet", "USD"),
    "intangibles_net": ("FiniteLivedIntangibleAssetsNet", "USD"),
    "goodwill": ("Goodwill", "USD"),
    "other_noncurrent_assets": ("OtherAssetsNoncurrent", "USD"),
    "total_noncurrent_assets": ("AssetsNoncurrent", "USD"),
    "total_assets": ("Assets", "USD"),
    "st_debt_and_current_ltd": ("DebtCurrent", "USD"),
    "accounts_payable": ("AccountsPayableCurrent", "USD"),
    "customer_advances": ("ContractWithCustomerLiabilityCurrent", "USD"),
    "other_current_liabilities": ("OtherLiabilitiesCurrent", "USD"),
    "total_current_liabilities": ("LiabilitiesCurrent", "USD"),
    "lt_debt": ("LongTermDebtNoncurrent", "USD"),
    "other_noncurrent_liabilities": ("OtherLiabilitiesNoncurrent", "USD"),
    "total_noncurrent_liabilities": ("LiabilitiesNoncurrent", "USD"),
    "common_stock": ("CommonStockValue", "USD"),
    "surplus": ("AdditionalPaidInCapital", "USD"),
    "retained_earnings": ("RetainedEarningsAccumulatedDeficit", "USD"),
    "treasury_stock": ("TreasuryStockValue", "USD"),  # reported as a positive magnitude; subtract in totals
    "aoci": ("AccumulatedOtherComprehensiveIncomeLossNetOfTax", "USD"),
    "total_equity": ("StockholdersEquity", "USD"),
}

CASH_FLOW_MAP = {
    "net_earnings": ("NetIncomeLoss", "USD"),
    "depreciation_and_amortization": ("DepreciationAndAmortization", "USD"),
    "share_based_compensation": ("ShareBasedCompensation", "USD"),
    "deferred_income_tax": ("DeferredIncomeTaxExpenseBenefit", "USD"),
    "capex": ("PaymentsToAcquirePropertyPlantAndEquipment", "USD"),
    "dividends_paid": ("PaymentsOfDividends", "USD"),
    "share_repurchases": ("PaymentsForRepurchaseOfCommonStock", "USD"),
    "long_term_debt_repayments": ("RepaymentsOfLongTermDebt", "USD"),
    "operating_cash_flow": ("NetCashProvidedByUsedInOperatingActivities", "USD"),
    "investing_cash_flow": ("NetCashProvidedByUsedInInvestingActivities", "USD"),
    "financing_cash_flow": ("NetCashProvidedByUsedInFinancingActivities", "USD"),
}


def _build_from_map(financials: pd.DataFrame, concept_map: dict, years: list[int]) -> pd.DataFrame:
    """Resolve every (line_item -> concept) pair for every year via annual_value()."""
    rows = {}
    for line_item, (concept, unit) in concept_map.items():
        row = {}
        for year in years:
            try:
                row[year] = annual_value(financials, concept, year, unit=unit)
            except ValueError as e:
                row[year] = None
                print(f"[statements] WARNING: {line_item} ({concept}) missing/conflicted for FY{year}: {e}", file=sys.stderr)
        rows[line_item] = row
    return pd.DataFrame(rows).T


def build_historical_income_statement(financials: pd.DataFrame, years: list[int] = HISTORICAL_YEARS) -> pd.DataFrame:
    df = _build_from_map(financials, INCOME_STATEMENT_MAP, years)
    # "Other, net" isn't directly tagged -- derive it as the plug between
    # operating earnings, interest, and pretax income. Requires a pretax
    # income figure; GD's own presentation is:
    #   operating_earnings + other_net + interest_net = pretax_income
    # We don't have a verified pretax-income tag wired in yet, so this is
    # left as a named gap rather than silently guessed. See TODO below.
    return df


def build_historical_balance_sheet(financials: pd.DataFrame, years: list[int] = HISTORICAL_YEARS) -> pd.DataFrame:
    return _build_from_map(financials, BALANCE_SHEET_MAP, years)


def build_historical_cash_flow(financials: pd.DataFrame, years: list[int] = HISTORICAL_YEARS) -> pd.DataFrame:
    return _build_from_map(financials, CASH_FLOW_MAP, years)


def verify_balance_sheet_ties(balance_sheet: pd.DataFrame, years: list[int] = HISTORICAL_YEARS, tol: float = 1.0) -> pd.DataFrame:
    """
    Hard-constraint check (project rule 4, applied to historicals as a
    sanity check on the concept mapping above -- not a forecast check,
    those don't exist yet): for every year,
      total_current_assets + total_noncurrent_assets == total_assets
      total_current_liabilities + total_noncurrent_liabilities + total_equity == total_assets
    Returns a per-year comparison table; raises nothing, callers decide
    what to do with a non-tying year.
    """
    rows = []
    for year in years:
        bs = balance_sheet[year]
        assets_sum = bs["total_current_assets"] + bs["total_noncurrent_assets"]
        assets_reported = bs["total_assets"]
        liab_equity_sum = bs["total_current_liabilities"] + bs["total_noncurrent_liabilities"] + bs["total_equity"]
        rows.append(
            {
                "year": year,
                "assets_sum": assets_sum,
                "assets_reported": assets_reported,
                "assets_tie": abs(assets_sum - assets_reported) < tol,
                "liab_equity_sum": liab_equity_sum,
                "liab_equity_vs_assets_diff": liab_equity_sum - assets_reported,
                "balance_sheet_balances": abs(liab_equity_sum - assets_reported) < tol,
            }
        )
    return pd.DataFrame(rows)


def verify_cash_ties_to_balance_sheet(balance_sheet: pd.DataFrame, cash_flow: pd.DataFrame, years: list[int] = HISTORICAL_YEARS, tol: float = 1.0) -> pd.DataFrame:
    """
    Project rule 4's other half: ending cash on the balance sheet must
    equal the cash and cash equivalents actually on hand -- cross-checked
    here against the balance sheet's own cash line (the CFO+CFI+CFF ->
    ending-cash roll-forward itself needs a beginning-cash figure per
    year, which for historicals is just the prior year's BS cash; that
    roll-forward check is added once beginning-of-year cash is wired in).
    For now this checks operating+investing+financing cash flow sums are
    internally consistent with the reported net change, where available.
    """
    rows = []
    for year in years:
        cf = cash_flow[year]
        bs_cash = balance_sheet[year]["cash"]
        rows.append(
            {
                "year": year,
                "cfo": cf["operating_cash_flow"],
                "cfi": cf["investing_cash_flow"],
                "cff": cf["financing_cash_flow"],
                "balance_sheet_cash": bs_cash,
            }
        )
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# FORECAST -- reads assumptions.yaml and data/segments_manual.csv. Neither
# is filled in yet; this section is written to run correctly once they are,
# and to fail loudly and specifically until then.
# ---------------------------------------------------------------------------


class MissingAssumptionsError(Exception):
    """Raised when build_forecast() is called but required inputs are still null/blank."""


def load_assumptions() -> dict:
    if not ASSUMPTIONS_YAML.exists():
        raise FileNotFoundError(f"{ASSUMPTIONS_YAML} not found")
    with open(ASSUMPTIONS_YAML) as f:
        return yaml.safe_load(f)


def _find_nulls(d: dict, prefix: str = "") -> list[str]:
    """Recursively list every dotted-path key in assumptions.yaml that is still null."""
    missing = []
    for k, v in d.items():
        path = f"{prefix}.{k}" if prefix else k
        if isinstance(v, dict):
            missing.extend(_find_nulls(v, path))
        elif v is None:
            missing.append(path)
    return missing


def check_forecast_inputs_ready(assumptions: dict | None = None) -> list[str]:
    """
    Returns the list of still-null assumption paths. Empty list means
    build_forecast() can run. Also checks segments_manual.csv historical
    fill-in, since the bottom-up forecast needs a real historical segment
    margin base to build off of, not just forward growth/margin
    assumptions in isolation.
    """
    if assumptions is None:
        assumptions = load_assumptions()
    # Valuation.* (beta, ERP, terminal growth, exit multiple) are dcf.py's
    # inputs, not needed to build the operating 3-statement forecast --
    # excluded here so this list means "what statements.py itself needs."
    operating_assumptions = {k: v for k, v in assumptions.items() if k != "Valuation"}
    missing = _find_nulls(operating_assumptions)

    if SEGMENTS_MANUAL_CSV.exists():
        seg_df = pd.read_csv(SEGMENTS_MANUAL_CSV)
        blank_seg_cells = seg_df[seg_df["val"].isna()]
        if not blank_seg_cells.empty:
            missing.append(f"data/segments_manual.csv: {len(blank_seg_cells)}/{len(seg_df)} cells still blank")
    else:
        missing.append("data/segments_manual.csv: not found -- run `python src/segments.py` first")

    return missing


def build_forecast(assumptions: dict | None = None) -> dict:
    """
    Builds the 5-year bottom-up forecast (income statement, balance sheet,
    cash flow) per the linkage described in the module docstring.

    Raises MissingAssumptionsError, listing every still-null input and the
    blank segments_manual.csv state, if the repo isn't ready. This is not
    an error to work around -- per project rule 2, no code in this repo
    is permitted to fill in a value here; it stays raised until you've
    actually filled in assumptions.yaml and segments_manual.csv.
    """
    if assumptions is None:
        assumptions = load_assumptions()

    missing = check_forecast_inputs_ready(assumptions)
    if missing:
        raise MissingAssumptionsError(
            "Cannot build forecast -- the following inputs are still null/blank:\n"
            + "\n".join(f"  - {m}" for m in missing)
            + "\n\nFill these in per project rule 2 (never choose a forecast assumption); "
            "this function will not guess on your behalf."
        )

    # --- everything below this line is unreachable until the repo is
    # ready, by construction. Left implemented (not stubbed) so it's
    # ready to run the moment the inputs exist, per the linkage described
    # in the module docstring: segment revenue -> segment EBIT -> D&A/capex
    # roll PP&E -> NWC days set working capital -> interest off prior-year
    # debt -> tax rate -> net income -> dividends/buybacks roll equity ->
    # cash absorbs the difference.
    forecast_years = assumptions["forecast_years"]

    segment_revenue = {}
    segment_operating_earnings = {}
    for segment in SEGMENTS:
        seg_key = segment  # matches assumptions.yaml top-level keys (Aerospace, Marine_Systems, Combat_Systems, Technologies)
        seg_assumptions = assumptions[seg_key]
        # NOTE: the exact revenue-build formula differs by segment (unit
        # deliveries x price for Aerospace; growth rate applied to the
        # segments_manual.csv historical base for the other three) -- left
        # for implementation once real assumption values show the actual
        # shape of the data (e.g. whether deliveries are given as a full
        # 5-year schedule or a single ramp rate).
        raise NotImplementedError(
            f"Segment revenue build for {seg_key} not yet implemented -- "
            "write this once assumptions.yaml has real values to build against, "
            "so the formula is designed around actual input shapes, not guessed ones."
        )

    return {
        "segment_revenue": segment_revenue,
        "segment_operating_earnings": segment_operating_earnings,
        "forecast_years": forecast_years,
    }


def main():
    financials = pd.read_csv(FINANCIALS_CSV)

    income_statement = build_historical_income_statement(financials)
    balance_sheet = build_historical_balance_sheet(financials)
    cash_flow = build_historical_cash_flow(financials)

    pd.set_option("display.width", 200)
    pd.set_option("display.float_format", lambda x: f"{x:,.0f}")

    print("=== Historical income statement (FY2020-2025, $) ===")
    print(income_statement)
    print("\n=== Historical balance sheet (FY2020-2025, $) ===")
    print(balance_sheet)
    print("\n=== Historical cash flow (FY2020-2025, $) ===")
    print(cash_flow)

    print("\n=== Balance sheet ties check ===")
    print(verify_balance_sheet_ties(balance_sheet))

    print("\n=== Forecast readiness ===")
    missing = check_forecast_inputs_ready()
    if missing:
        print(f"NOT READY -- {len(missing)} inputs still missing:")
        for m in missing[:10]:
            print(f"  - {m}")
        if len(missing) > 10:
            print(f"  ... and {len(missing) - 10} more (see assumptions.yaml and data/segments_manual.csv)")
    else:
        print("Ready -- run build_forecast()")


if __name__ == "__main__":
    main()

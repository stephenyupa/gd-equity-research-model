"""
Sanity checks on data/financials.csv, the output of src/ingest.py.

These only check that the ingest step produced well-formed, complete data
(right fiscal years, right form types, no nulls in identifying columns).
They do not check any financial value for correctness — that's a manual
verification against the actual 10-K, which the user does themselves.

Further tests (segment operating earnings tying to consolidated, balance
sheet balancing, cash tying to the cash flow statement) get added once
segments.py and statements.py exist.
"""

import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
FINANCIALS_CSV = ROOT / "data" / "financials.csv"

sys.path.insert(0, str(ROOT / "src"))
from ingest import annual_value  # noqa: E402

# The core line items the DCF/statements model will actually be built on.
# These must resolve with zero restatement conflicts across every year —
# if one of these starts conflicting (e.g. after a --refresh pulls a new
# filing), that's a real data problem to stop and look at, not something
# a test should paper over.
CORE_CONCEPTS = [
    "Revenues",
    "CostsAndExpenses",
    "OperatingIncomeLoss",
    "NetIncomeLoss",
    "Assets",
    "LiabilitiesCurrent",
    "LiabilitiesNoncurrent",
    "StockholdersEquity",
    "LongTermDebtNoncurrent",
    "CashAndCashEquivalentsAtCarryingValue",
]
# FY2026 has no 10-K yet (won't file until early 2027) so full-year
# (fp='FY', form='10-K') concepts can't resolve for 2026 -- that's an
# expected absence, not a conflict. Core-concept resolution is checked
# only for years with a completed 10-K.
YEARS_WITH_10K = [2020, 2021, 2022, 2023, 2024, 2025]
YEARS = YEARS_WITH_10K + [2026]


@pytest.fixture(scope="module")
def financials():
    if not FINANCIALS_CSV.exists():
        pytest.skip("data/financials.csv not found — run `python src/ingest.py` first")
    return pd.read_csv(FINANCIALS_CSV)


def test_all_period_years_present(financials):
    expected = {2020, 2021, 2022, 2023, 2024, 2025, 2026}
    assert set(financials["period_year"].unique()) == expected


def test_only_10k_10q_forms_present(financials):
    assert set(financials["form"].unique()) <= {"10-K", "10-Q"}


def test_no_nulls_in_identifying_columns(financials):
    identifying_cols = ["taxonomy", "concept", "unit", "val", "accn", "period_year", "form"]
    for col in identifying_cols:
        assert financials[col].notna().all(), f"unexpected null in column {col}"


def test_core_revenue_concept_present_every_year(financials):
    revenue = financials[
        (financials["concept"] == "Revenues")
        & (financials["fp"] == "FY")
        & (financials["form"] == "10-K")
    ]
    assert set(revenue["period_year"].unique()) == set(YEARS_WITH_10K)


def test_core_concepts_resolve_without_restatement_conflicts(financials):
    """
    Regression guard for the fy-vs-period_year bug: every core statement
    concept must resolve to exactly one value per year via annual_value(),
    with no unresolved restatement conflict, for every year that has a
    filed 10-K.
    """
    for concept in CORE_CONCEPTS:
        for year in YEARS_WITH_10K:
            try:
                annual_value(financials, concept, year)
            except ValueError as e:
                pytest.fail(f"{concept} {year} did not resolve cleanly: {e}")


def test_annual_value_excludes_mislabeled_quarterly_facts(financials):
    """
    Regression guard for the quarterly-facts-tagged-fp=FY gotcha: the
    resolved FY2020 CostsAndExpenses must be the full-year figure
    (~$33.8B), not a quarterly window (~$7-9B).
    """
    val = annual_value(financials, "CostsAndExpenses", 2020)
    assert val > 3e10, f"expected full-year CostsAndExpenses (~$33.8B), got {val:,.0f} — looks like a quarterly window leaked through"

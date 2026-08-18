"""
Tests for src/dcf.py.

historical_cost_of_debt is real, checkable data (GD's own reported
interest expense / debt balance) -- tested against hand-computed values.
The formula functions (CAPM, WACC, unlevered FCF, terminal value) are
tested with arithmetic checks, not against any "real" GD valuation, since
no real valuation can exist until assumptions.yaml is filled in. run_dcf()
is tested only for the fact that it refuses to run, and says why.
"""

import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from dcf import (  # noqa: E402
    MissingValuationInputsError,
    check_valuation_inputs_ready,
    cost_of_equity_capm,
    discount_to_present_value,
    enterprise_value_to_equity_value,
    gross_interest_expense,
    historical_cost_of_debt,
    run_dcf,
    terminal_value_exit_multiple,
    terminal_value_perpetuity_growth,
    total_debt,
    unlevered_fcf,
    wacc,
)
from statements import MissingAssumptionsError  # noqa: E402


@pytest.fixture(scope="module")
def financials():
    path = ROOT / "data" / "financials.csv"
    if not path.exists():
        pytest.skip("data/financials.csv not found")
    return pd.read_csv(path)


def test_interest_expense_tag_splice_matches_in_overlap_years(financials):
    """
    GD used InterestExpense through 2023 and InterestExpenseOperating from
    2022 -- verified identical in the overlap (2022, 2023) before splicing.
    This locks that verification in as a regression check.
    """
    from ingest import annual_value

    for year in [2022, 2023]:
        old_tag = annual_value(financials, "InterestExpense", year)
        new_tag = annual_value(financials, "InterestExpenseOperating", year)
        assert old_tag == new_tag, f"{year}: InterestExpense={old_tag} != InterestExpenseOperating={new_tag}"


def test_historical_cost_of_debt_fy2025_matches_hand_computation(financials):
    """FY2025: $402M interest expense / $8,013M total debt = 5.017%."""
    cod = historical_cost_of_debt(financials, years=[2025])
    row = cod.iloc[0]
    assert row["interest_expense"] == 402_000_000
    assert row["total_debt"] == 8_013_000_000
    assert abs(row["implied_pretax_cost_of_debt"] - 0.050168) < 0.0001


def test_cost_of_debt_rises_across_the_series_as_debt_shrinks_and_rates_rise(financials):
    """
    Not a hard financial law, just documents the observed shape of GD's
    own data (falling debt balance + rising rate environment since 2022)
    -- if a data refresh flips this, worth knowing, not necessarily wrong.
    """
    cod = historical_cost_of_debt(financials)
    assert cod.iloc[0]["implied_pretax_cost_of_debt"] < cod.iloc[-1]["implied_pretax_cost_of_debt"]


def test_cost_of_equity_capm_arithmetic():
    re = cost_of_equity_capm(risk_free_rate=0.0468, beta=0.365, equity_risk_premium=0.0423)
    assert abs(re - (0.0468 + 0.365 * 0.0423)) < 1e-12


def test_wacc_weights_sum_to_one():
    result = wacc(cost_of_equity=0.062, pretax_cost_of_debt=0.05, tax_rate=0.175, market_value_equity=105_830_000_000, market_value_debt=8_013_000_000)
    assert abs(result["weight_equity"] + result["weight_debt"] - 1.0) < 1e-9


def test_wacc_after_tax_cost_of_debt_below_pretax():
    result = wacc(cost_of_equity=0.062, pretax_cost_of_debt=0.05, tax_rate=0.175, market_value_equity=105_830_000_000, market_value_debt=8_013_000_000)
    assert result["after_tax_cost_of_debt"] < result["pretax_cost_of_debt"]
    assert abs(result["after_tax_cost_of_debt"] - 0.05 * (1 - 0.175)) < 1e-9


def test_unlevered_fcf_bridge_arithmetic():
    fcf = unlevered_fcf(ebit=5_000_000_000, tax_rate=0.20, da=900_000_000, capex=1_000_000_000, delta_nwc=200_000_000)
    expected = 5_000_000_000 * 0.80 + 900_000_000 - 1_000_000_000 - 200_000_000
    assert fcf == expected


def test_terminal_value_perpetuity_growth_formula():
    tv = terminal_value_perpetuity_growth(terminal_year_fcf=4_000_000_000, wacc_rate=0.08, terminal_growth_rate=0.03)
    expected = 4_000_000_000 * 1.03 / (0.08 - 0.03)
    assert abs(tv - expected) < 1e-6


def test_terminal_value_perpetuity_growth_rejects_growth_at_or_above_wacc():
    with pytest.raises(ValueError, match="must be below WACC"):
        terminal_value_perpetuity_growth(terminal_year_fcf=4_000_000_000, wacc_rate=0.05, terminal_growth_rate=0.05)
    with pytest.raises(ValueError, match="must be below WACC"):
        terminal_value_perpetuity_growth(terminal_year_fcf=4_000_000_000, wacc_rate=0.05, terminal_growth_rate=0.06)


def test_terminal_value_exit_multiple_arithmetic():
    assert terminal_value_exit_multiple(terminal_year_ebitda=6_000_000_000, exit_ev_ebitda_multiple=13.5) == 81_000_000_000


def test_discount_to_present_value():
    pv = discount_to_present_value({2027: 1_000_000_000, 2028: 1_000_000_000}, wacc_rate=0.10, valuation_year=2026)
    assert abs(pv[2027] - 1_000_000_000 / 1.10) < 1e-6
    assert abs(pv[2028] - 1_000_000_000 / 1.10**2) < 1e-6


def test_enterprise_value_to_equity_value():
    ev = enterprise_value_to_equity_value(enterprise_value=100_000_000_000, net_debt=5_000_000_000)
    assert ev == 95_000_000_000
    ev_with_pension = enterprise_value_to_equity_value(enterprise_value=100_000_000_000, net_debt=5_000_000_000, pension_underfunding=2_000_000_000)
    assert ev_with_pension == 93_000_000_000


def test_valuation_inputs_all_still_null():
    missing = check_valuation_inputs_ready()
    assert set(missing) == {
        "Valuation.beta",
        "Valuation.equity_risk_premium",
        "Valuation.risk_free_rate",
        "Valuation.terminal_growth_rate",
        "Valuation.exit_ev_ebitda_multiple",
    }


def test_run_dcf_refuses_to_run():
    with pytest.raises((MissingValuationInputsError, MissingAssumptionsError)):
        run_dcf()

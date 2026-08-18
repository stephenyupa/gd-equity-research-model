"""
Tests for src/statements.py.

Two things matter here, matching project rules 4 and 2:
  - The historical balance sheet must balance in every year (rule 4),
    which doubles as a regression check on the CONCEPT_MAP -- if a future
    ingest.py change breaks a tag mapping, this fails loudly rather than
    quietly producing a balance sheet that doesn't tie.
  - build_forecast() must refuse to run while assumptions.yaml/
    segments_manual.csv are incomplete (rule 2), and must say exactly
    what's missing rather than silently defaulting anything.
"""

import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from statements import (  # noqa: E402
    HISTORICAL_YEARS,
    MissingAssumptionsError,
    build_forecast,
    build_historical_balance_sheet,
    build_historical_cash_flow,
    build_historical_income_statement,
    check_forecast_inputs_ready,
    verify_balance_sheet_ties,
)


@pytest.fixture(scope="module")
def financials():
    path = ROOT / "data" / "financials.csv"
    if not path.exists():
        pytest.skip("data/financials.csv not found -- run `python src/ingest.py` first")
    return pd.read_csv(path)


@pytest.fixture(scope="module")
def balance_sheet(financials):
    return build_historical_balance_sheet(financials)


@pytest.fixture(scope="module")
def income_statement(financials):
    return build_historical_income_statement(financials)


@pytest.fixture(scope="module")
def cash_flow(financials):
    return build_historical_cash_flow(financials)


def test_balance_sheet_balances_every_historical_year(balance_sheet):
    ties = verify_balance_sheet_ties(balance_sheet)
    failing = ties[~ties["balance_sheet_balances"]]
    assert failing.empty, f"balance sheet does not balance in:\n{failing.to_string(index=False)}"


def test_assets_sum_matches_reported_total_every_year(balance_sheet):
    ties = verify_balance_sheet_ties(balance_sheet)
    failing = ties[~ties["assets_tie"]]
    assert failing.empty, f"current+noncurrent assets don't sum to reported total assets in:\n{failing.to_string(index=False)}"


def test_known_fy2025_figures_regression_lock(balance_sheet, income_statement):
    """
    Spot-checks against the Q2 2026 press release's Dec 31, 2025 column
    (the same figures used to verify CONCEPT_MAP when statements.py was
    built). A future ingest.py/CONCEPT_MAP change that silently breaks
    one of these mappings should fail here, not surface as a wrong number
    in a downstream valuation.
    """
    assert balance_sheet.loc["total_assets", 2025] == 57_249_000_000
    assert balance_sheet.loc["cash", 2025] == 2_333_000_000
    assert balance_sheet.loc["total_equity", 2025] == 25_622_000_000
    assert income_statement.loc["revenue", 2025] == 52_550_000_000
    assert income_statement.loc["operating_earnings", 2025] == 5_356_000_000
    assert abs(income_statement.loc["eps_diluted", 2025] - 15.45) < 0.01


def test_forecast_refuses_to_run_while_assumptions_incomplete():
    with pytest.raises(MissingAssumptionsError) as exc_info:
        build_forecast()
    # every one of the 23 known-null top-level assumption paths should be named
    msg = str(exc_info.value)
    assert "Aerospace.segment_margin" in msg
    assert "Combat_Systems.segment_margin" in msg
    assert "Corporate.tax_rate" in msg


def test_check_forecast_inputs_ready_lists_segments_manual_csv_gap():
    missing = check_forecast_inputs_ready()
    assert any("segments_manual.csv" in m for m in missing)

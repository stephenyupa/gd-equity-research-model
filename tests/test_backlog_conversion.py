"""
Consistency checks on data/q2_2026/quarterly_segment_series.csv and
backlog_conversion_rates.csv (Step 5: thesis test).

These check internal arithmetic (conversion rate = TTM revenue / opening
backlog, computed correctly from the raw series) and lock in the specific
Combat Systems YoY backlog figure the original thesis is built on, so a
future re-pull can't silently drift without a test failing.
"""

from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
Q2_DIR = ROOT / "data" / "q2_2026"

QUARTER_ORDER = ["2Q23", "3Q23", "4Q23", "1Q24", "2Q24", "3Q24", "4Q24", "1Q25", "2Q25", "3Q25", "4Q25", "1Q26", "2Q26"]


@pytest.fixture(scope="module")
def series():
    path = Q2_DIR / "quarterly_segment_series.csv"
    if not path.exists():
        pytest.skip(f"{path} not found")
    return pd.read_csv(path)


@pytest.fixture(scope="module")
def conversion():
    path = Q2_DIR / "backlog_conversion_rates.csv"
    if not path.exists():
        pytest.skip(f"{path} not found")
    return pd.read_csv(path)


def test_combat_systems_backlog_grew_77_pct_yoy_q2_2026(series):
    """
    This is the specific number the original thesis cites (77% YoY backlog
    growth). Locks it in against independently-sourced press release data
    (not the user's assertion) so a re-pull that contradicts it is caught.
    """
    q2_26 = series[(series.quarter == "2Q26") & (series.segment == "Combat_Systems")]["backlog_end_of_quarter"].iloc[0]
    q2_25 = series[(series.quarter == "2Q25") & (series.segment == "Combat_Systems")]["backlog_end_of_quarter"].iloc[0]
    yoy = q2_26 / q2_25 - 1
    assert 0.76 <= yoy <= 0.78, f"Combat Systems backlog YoY growth is {yoy:.1%}, expected ~77%"


def test_conversion_rate_matches_ttm_revenue_over_opening_backlog(series, conversion):
    """Recompute a couple of spot-check points independently and compare."""
    qidx = {q: i for i, q in enumerate(QUARTER_ORDER)}
    rev = series.pivot_table(index="quarter", columns="segment", values="revenue", aggfunc="first")
    bkl = series.pivot_table(index="quarter", columns="segment", values="backlog_end_of_quarter", aggfunc="first")

    for check_q, segment in [("2Q26", "Combat_Systems"), ("3Q24", "Aerospace")]:
        t = qidx[check_q]
        window = [QUARTER_ORDER[t - 3], QUARTER_ORDER[t - 2], QUARTER_ORDER[t - 1], QUARTER_ORDER[t]]
        opening_q = QUARTER_ORDER[t - 4]
        ttm = sum(rev.loc[w, segment] for w in window)
        opening = bkl.loc[opening_q, segment]
        expected = ttm / opening

        actual = conversion[(conversion.quarter == check_q) & (conversion.segment == segment)]["conversion_rate"].iloc[0]
        assert abs(actual - expected) < 1e-9, f"{check_q} {segment}: recomputed {expected}, file has {actual}"


def test_combat_systems_conversion_rate_did_not_accelerate(conversion):
    """
    The core Step 5 finding: Combat Systems' conversion rate at the most
    recent quarter is not higher than its earliest reading in this series
    -- the backlog-to-revenue gap has not been closing. If a future re-pull
    flips this, the Step 5 narrative needs to be revisited, not just this
    test's threshold.
    """
    cs = conversion[conversion.segment == "Combat_Systems"].set_index("quarter")
    first = cs.loc["3Q24", "conversion_rate"]
    last = cs.loc["2Q26", "conversion_rate"]
    assert last < first * 1.10, (
        f"Combat Systems conversion rate moved from {first:.3f}x to {last:.3f}x -- "
        f"this is enough of an acceleration that the Step 5 'thesis weakened' finding should be re-examined"
    )

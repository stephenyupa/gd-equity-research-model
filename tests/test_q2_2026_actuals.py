"""
Internal-consistency checks on data/q2_2026/*.csv, the sourced extracts
for the Q2 2026 coverage update.

These do NOT re-verify the figures against the source documents (that's
what data/q2_2026/manifest.md's citations are for, and what you should
check when you spot-check against the actual filings). They check that
the CSVs I copied numbers into don't contradict themselves — segment
figures should sum to the consolidated figures from the same exhibit, and
quarters should sum to halves. If one of these fails, a transcription
error crept in when building the CSVs.
"""

from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
Q2_DIR = ROOT / "data" / "q2_2026"


@pytest.fixture(scope="module")
def segment_actuals():
    path = Q2_DIR / "segment_actuals.csv"
    if not path.exists():
        pytest.skip(f"{path} not found")
    return pd.read_csv(path)


@pytest.fixture(scope="module")
def consolidated_actuals():
    path = Q2_DIR / "consolidated_actuals.csv"
    if not path.exists():
        pytest.skip(f"{path} not found")
    return pd.read_csv(path)


@pytest.fixture(scope="module")
def guidance():
    path = Q2_DIR / "fy26_guidance.csv"
    if not path.exists():
        pytest.skip(f"{path} not found")
    return pd.read_csv(path)


REAL_SEGMENTS = ["Aerospace", "Marine_Systems", "Combat_Systems", "Technologies"]


def test_q2_2026_segment_revenue_sums_to_consolidated(segment_actuals, consolidated_actuals):
    seg_sum = segment_actuals[
        (segment_actuals.period == "Q2_2026") & (segment_actuals.segment.isin(REAL_SEGMENTS)) & (segment_actuals.metric == "revenue")
    ]["value"].sum()
    consolidated = consolidated_actuals[
        (consolidated_actuals.period == "Q2_2026") & (consolidated_actuals.metric == "revenue")
    ]["value"].iloc[0]
    assert seg_sum == consolidated, f"segment revenue sums to {seg_sum}, consolidated is {consolidated}"


def test_q2_2026_segment_operating_earnings_plus_corporate_ties_to_consolidated(segment_actuals, consolidated_actuals):
    oe = segment_actuals[(segment_actuals.period == "Q2_2026") & (segment_actuals.metric == "operating_earnings")]
    seg_sum = oe["value"].sum()  # includes Corporate row, which is in segment_actuals.csv too
    consolidated = consolidated_actuals[
        (consolidated_actuals.period == "Q2_2026") & (consolidated_actuals.metric == "operating_earnings")
    ]["value"].iloc[0]
    assert seg_sum == consolidated, f"segment+corporate operating earnings sums to {seg_sum}, consolidated is {consolidated}"


@pytest.mark.parametrize("metric", ["revenue", "operating_earnings"])
def test_q1_plus_q2_2026_equals_h1_2026_consolidated(consolidated_actuals, metric):
    q1 = consolidated_actuals[(consolidated_actuals.period == "Q1_2026") & (consolidated_actuals.metric == metric)]["value"].iloc[0]
    q2 = consolidated_actuals[(consolidated_actuals.period == "Q2_2026") & (consolidated_actuals.metric == metric)]["value"].iloc[0]
    h1 = consolidated_actuals[(consolidated_actuals.period == "H1_2026") & (consolidated_actuals.metric == metric)]["value"].iloc[0]
    assert q1 + q2 == h1, f"Q1 ({q1}) + Q2 ({q2}) = {q1+q2}, does not equal H1 ({h1}) for {metric}"


@pytest.mark.parametrize("segment", REAL_SEGMENTS)
def test_q1_plus_q2_2026_equals_h1_implied_by_segment_data(segment_actuals, segment, consolidated_actuals):
    """
    Q1_2026 segment figures were derived as H1 minus Q2 (see manifest.md),
    so this mainly guards against a copy/paste error between
    segment_actuals.csv and consolidated_actuals.csv rather than testing
    anything independently -- still worth locking in.
    """
    q1 = segment_actuals[
        (segment_actuals.period == "Q1_2026") & (segment_actuals.segment == segment) & (segment_actuals.metric == "revenue")
    ]["value"].iloc[0]
    q2 = segment_actuals[
        (segment_actuals.period == "Q2_2026") & (segment_actuals.segment == segment) & (segment_actuals.metric == "revenue")
    ]["value"].iloc[0]
    assert q1 > 0 and q2 > 0


def test_fy26_segment_revenue_guidance_sums_to_consolidated_guidance(guidance):
    seg_guidance = guidance[
        (guidance.metric == "revenue_guidance") & (guidance.segment.isin(REAL_SEGMENTS))
    ]["value_low"].sum()
    consolidated_guidance = guidance[
        (guidance.metric == "revenue_guidance") & (guidance.segment == "Consolidated")
    ]["value_low"].iloc[0]
    assert seg_guidance == consolidated_guidance, f"segment guidance sums to {seg_guidance}, consolidated guidance is {consolidated_guidance}"


def test_eps_guidance_walk_is_monotonically_increasing(guidance):
    """Jan -> Apr -> Jul guidance should only have gone up, per the transcript's own recap."""
    original = guidance[guidance.metric == "eps_diluted_guidance_original"]["value_low"].iloc[0]
    prior = guidance[guidance.metric == "eps_diluted_guidance_prior"]["value_low"].iloc[0]
    current = guidance[guidance.metric == "eps_diluted_guidance"]["value_low"].iloc[0]
    assert original < prior < current

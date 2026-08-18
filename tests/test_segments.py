"""
Tests for src/segments.py.

Two kinds of check here:
  1. Structural checks on the manual-entry template itself (right shape,
     right accession numbers, nothing silently missing a row).
  2. The hard-constraint tie-out check: segment operating earnings (plus
     Corporate_and_Eliminations) must sum to consolidated
     OperatingIncomeLoss in every historical year. This is deliberately
     skipped, not failed, while data/segments_manual.csv is still blank —
     it becomes a real (and required-to-pass) check only once you've
     filled in operating_earnings for every segment/year from the actual
     10-Ks.
"""

import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import segments  # noqa: E402


@pytest.fixture(scope="module")
def manual_df():
    if not segments.SEGMENTS_MANUAL_CSV.exists():
        pytest.skip("data/segments_manual.csv not found — run `python src/segments.py` first")
    return pd.read_csv(segments.SEGMENTS_MANUAL_CSV)


def test_template_covers_all_years_segments_metrics(manual_df):
    expected_rows = len(range(segments.FY_START, segments.FY_END + 1)) * (
        len(segments.SEGMENTS) * len(segments.SEGMENT_METRICS) + len(segments.CORPORATE_METRICS)
    )
    assert len(manual_df) == expected_rows


def test_every_row_has_a_resolved_accession_number(manual_df):
    assert (manual_df["source_filing_accn"] != "UNKNOWN — check data/raw submissions cache").all()


def test_generator_never_prefills_val(tmp_path):
    """
    This is the constraint-1 guardrail: the generator must never write a
    number into `val`. Runs against a fresh copy in a temp dir so it's
    meaningful even after you've started filling in the real template.
    """
    scratch_path = tmp_path / "segments_manual.csv"
    original_path = segments.SEGMENTS_MANUAL_CSV
    try:
        segments.SEGMENTS_MANUAL_CSV = scratch_path
        df = segments.generate_manual_template(force=True)
    finally:
        segments.SEGMENTS_MANUAL_CSV = original_path
    assert df["val"].isna().all()


def test_operating_earnings_tie_out():
    """
    The hard-constraint check from the project spec. Skips while
    operating_earnings entries are still blank; once filled in, must pass
    or it means the segment entry (or the underlying tag mapping in
    ingest.py/statements.py) is wrong.
    """
    if not segments.SEGMENTS_MANUAL_CSV.exists():
        pytest.skip("data/segments_manual.csv not found")
    df = pd.read_csv(segments.SEGMENTS_MANUAL_CSV)
    oe = df[df["metric"] == "operating_earnings"]
    if oe["val"].isna().any():
        pytest.skip("operating_earnings not yet fully entered — tie-out check not yet meaningful")

    result = segments.tie_out_operating_earnings(df)
    assert result["ties"].all(), (
        f"segment operating earnings do not tie to consolidated OperatingIncomeLoss:\n"
        f"{result[~result['ties']].to_string(index=False)}"
    )

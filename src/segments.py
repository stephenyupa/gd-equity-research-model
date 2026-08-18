"""
segments.py — segment-level revenue, operating earnings, margin, and backlog
for GD's four reportable segments (Aerospace, Marine Systems, Combat
Systems, Technologies).

WHY THIS IS A MANUAL-ENTRY MODULE, NOT A PARSER
-------------------------------------------------
Checked directly against the cached companyfacts JSON (see ingest.py):
SEC's XBRL companyfacts API returns only non-dimensional, entity-wide
facts. There is no per-segment breakdown available through it at all —
not for revenue, not for operating earnings, not for backlog. The only
segment-related concepts GD tags are NumberOfOperatingSegments and
NumberOfReportableSegments (just counts, both should read 4).

Segment revenue/operating earnings live in the 10-K's "Segment
Information" footnote; backlog (total, funded, estimated potential
contract value) lives in Item 1 Business, both as HTML tables in the
filing text, not as machine-readable dimensional XBRL facts reliably
across all 6 years. Scraping that HTML and guessing at table structure is
exactly the kind of invented/interpolated figure the project rules forbid
— a mis-parsed table cell would silently corrupt every downstream segment
number with no signal that anything went wrong.

So instead: this module maintains data/segments_manual.csv, a tidy
template with one row per (fiscal year, segment, metric), values left
blank, each row pointing at the exact 10-K accession number to pull it
from. You fill in the `val` column by reading the actual filing. Nothing
here ever writes a number into that column.

WHAT THIS MODULE DOES DO
--------------------------
- Generates the manual-entry template (once — never overwrites an
  existing file, since you'll be editing it by hand).
- Loads it back, reports exactly which cells are still blank.
- Computes segment margin = operating_earnings / revenue, but ONLY for
  (segment, year) pairs where both inputs are already filled in. This is
  arithmetic on numbers you entered, not a new estimate.
- Runs the tie-out check required by the project rules: segment operating
  earnings (plus the Corporate_and_Eliminations line) must sum to
  consolidated OperatingIncomeLoss from data/financials.csv, in every
  historical year. If it doesn't tie, your segment entry (or the tag
  mapping) is wrong and this must fail loudly, not silently pass.

USAGE
-----
    python src/segments.py            # generate template (if missing) + status report
    python src/segments.py --tie-out  # run the consolidated tie-out check
"""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from ingest import ROOT, VALID_FORMS, annual_value, build_filing_index, fetch_submissions

FINANCIALS_CSV = ROOT / "data" / "financials.csv"
SEGMENTS_MANUAL_CSV = ROOT / "data" / "segments_manual.csv"

SEGMENTS = ["Aerospace", "Marine_Systems", "Combat_Systems", "Technologies"]

# Metrics entered per real segment. Margin is NOT listed here — it's derived,
# never entered directly, so there's no way to enter a margin inconsistent
# with its own revenue/operating_earnings.
SEGMENT_METRICS = [
    "revenue",
    "operating_earnings",
    "total_backlog",
    "funded_backlog",
    "estimated_potential_contract_value",
]

# Corporate/eliminations only ever carries an operating-earnings adjustment
# (the reconciling line between summed segment operating earnings and
# consolidated operating income) — it isn't a real segment, no revenue,
# no backlog.
CORPORATE_LABEL = "Corporate_and_Eliminations"
CORPORATE_METRICS = ["operating_earnings"]

FY_START, FY_END = 2020, 2025


def _fy_to_10k_accession() -> dict[int, str]:
    """
    fiscal year -> 10-K accession number, derived from the cached filing
    index (same submissions.json ingest.py already pulled — no re-fetch).
    Used only to annotate the manual template with exactly which filing to
    open; never used to pull a figure automatically.
    """
    submissions = fetch_submissions(refresh=False)
    filings = build_filing_index(submissions)
    tenk = filings[filings["form"] == "10-K"].copy()
    tenk["fy"] = tenk["reportDate"].str[:4].astype(int)
    return dict(zip(tenk["fy"], tenk["accessionNumber"]))


def generate_manual_template(force: bool = False) -> pd.DataFrame:
    """
    Create data/segments_manual.csv if it doesn't already exist. Never
    overwrites an existing file unless force=True is explicitly passed —
    this file is meant to be hand-edited and must not be clobbered by a
    re-run of this script.
    """
    if SEGMENTS_MANUAL_CSV.exists() and not force:
        return pd.read_csv(SEGMENTS_MANUAL_CSV)

    fy_to_accn = _fy_to_10k_accession()
    rows = []
    for fy in range(FY_START, FY_END + 1):
        accn = fy_to_accn.get(fy, "UNKNOWN — check data/raw submissions cache")
        for segment in SEGMENTS:
            for metric in SEGMENT_METRICS:
                rows.append(
                    {
                        "fy": fy,
                        "segment": segment,
                        "metric": metric,
                        "val": None,
                        "unit": "USD",
                        "source_filing_accn": accn,
                        "source_note": f"FY{fy} 10-K, Segment Information footnote (revenue/operating_earnings) "
                        f"or Item 1 Business backlog table (backlog metrics)",
                    }
                )
        for metric in CORPORATE_METRICS:
            rows.append(
                {
                    "fy": fy,
                    "segment": CORPORATE_LABEL,
                    "metric": metric,
                    "val": None,
                    "unit": "USD",
                    "source_filing_accn": accn,
                    "source_note": f"FY{fy} 10-K, Segment Information footnote — reconciliation of segment "
                    f"operating earnings to consolidated operating income",
                }
            )

    df = pd.DataFrame(rows)
    df.to_csv(SEGMENTS_MANUAL_CSV, index=False)
    print(f"[segments] wrote blank template ({len(df)} rows) -> {SEGMENTS_MANUAL_CSV}")
    return df


def load_manual(path: Path = SEGMENTS_MANUAL_CSV) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(f"{path} not found — run generate_manual_template() first")
    return pd.read_csv(path)


def missing_cells(df: pd.DataFrame) -> pd.DataFrame:
    """Rows where val is still blank — exactly what you still need to fill in."""
    return df[df["val"].isna()][["fy", "segment", "metric", "source_filing_accn", "source_note"]]


def segment_table(df: pd.DataFrame) -> pd.DataFrame:
    """
    Pivot manual entries to fy x segment x metric, and add a `margin`
    column computed ONLY where both revenue and operating_earnings are
    already filled in for that (fy, segment). Margin is never itself
    entered by hand — it's arithmetic on entered numbers, so it can never
    silently disagree with them.
    """
    pivot = df.pivot_table(index=["fy", "segment"], columns="metric", values="val", aggfunc="first")
    if "revenue" in pivot.columns and "operating_earnings" in pivot.columns:
        both_present = pivot["revenue"].notna() & pivot["operating_earnings"].notna()
        pivot["margin"] = pd.NA
        pivot.loc[both_present, "margin"] = pivot.loc[both_present, "operating_earnings"] / pivot.loc[both_present, "revenue"]
    return pivot.reset_index()


def tie_out_operating_earnings(df: pd.DataFrame) -> pd.DataFrame:
    """
    For each fiscal year: sum(segment operating_earnings) + Corporate_and_
    Eliminations operating_earnings, compared against consolidated
    OperatingIncomeLoss from data/financials.csv.

    Returns a per-year comparison table with a `ties` boolean column.
    Raises if data/financials.csv or the manual entries needed are missing
    — this check is only meaningful once both sides actually have numbers,
    it must never silently report "ties" on empty data.
    """
    oe = df[df["metric"] == "operating_earnings"]
    if oe["val"].isna().any():
        missing = oe[oe["val"].isna()][["fy", "segment"]]
        raise ValueError(
            "Cannot run tie-out: operating_earnings still blank for:\n" f"{missing.to_string(index=False)}"
        )

    segment_sum = oe.groupby("fy")["val"].sum().rename("segment_plus_corporate_sum")

    if not FINANCIALS_CSV.exists():
        raise FileNotFoundError(f"{FINANCIALS_CSV} not found — run `python src/ingest.py` first")
    financials = pd.read_csv(FINANCIALS_CSV)

    # Use annual_value(), not a naive groupby on financials.csv's `fy` column
    # — that column is SEC's filing-year label, not the period a value
    # covers (see ingest.py's module docstring). annual_value() resolves
    # off `period_year` (derived from `end`) and raises on a genuine
    # restatement conflict instead of silently picking one.
    consolidated = {}
    for fy in segment_sum.index:
        consolidated[fy] = annual_value(financials, "OperatingIncomeLoss", int(fy))
    consolidated = pd.Series(consolidated, name="consolidated_operating_income_loss")

    out = pd.concat([segment_sum, consolidated], axis=1).dropna()
    out["diff"] = out["segment_plus_corporate_sum"] - out["consolidated_operating_income_loss"]
    out["ties"] = out["diff"].abs() < 1  # dollars, allow only rounding-level noise
    return out.reset_index()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tie-out", action="store_true", help="run the consolidated operating-earnings tie-out check")
    args = parser.parse_args()

    df = generate_manual_template()
    missing = missing_cells(df)

    print(f"\n[segments] {len(df)} total cells, {len(missing)} still blank, {len(df) - len(missing)} filled.")
    if not missing.empty:
        print("\n[segments] cells still needing manual entry (fill data/segments_manual.csv):")
        print(missing.to_string(index=False))

    if args.tie_out:
        print("\n[segments] running consolidated operating-earnings tie-out check...")
        try:
            result = tie_out_operating_earnings(df)
        except ValueError as e:
            print(f"[segments] {e}")
            return
        print(result.to_string(index=False))
        if not result["ties"].all():
            print("\n[segments] TIE-OUT FAILED for at least one year — segment entry or tag mapping is wrong.")
        else:
            print("\n[segments] tie-out OK for all years present.")


if __name__ == "__main__":
    main()

"""
ingest.py — pull General Dynamics (CIK 0000040533) filing data from SEC EDGAR.

WHAT THIS FILE DOES
--------------------
1. Fetches two JSON documents from SEC's public data.sec.gov API and caches
   them verbatim to data/raw/ :
     - companyfacts : every XBRL fact GD has ever tagged, by concept
     - submissions  : the filing index (form type, period, accession number,
                       filed date) for every filing GD has made

2. On every subsequent run, if a cached file already exists it is loaded
   from disk instead of re-fetched. SEC's fair-access policy asks for a
   real identifying User-Agent and no more than ~10 req/sec; the bigger risk
   for this project isn't rate limiting, it's re-downloading a multi-MB JSON
   blob every time you re-run a script during development. Pass --refresh
   to force a re-pull.

3. Parses the cached companyfacts JSON into ONE tidy row per
   (concept, unit, period, filing) and writes data/financials.csv.
   This is a long/tidy format, not a income-statement/balance-sheet shape —
   that mapping (which XBRL tag *is* "Revenue" on the model) is a decision
   for statements.py, made with your sign-off, not guessed here.

   No dollar value is computed, derived, or filled in this step. Every row
   in financials.csv is a number SEC has on file, verbatim, with its source
   accession number attached so you can pull the actual filing and check it.

IMPORTANT GOTCHA THIS FILE CORRECTS FOR: SEC's `fy` FIELD IS NOT THE
FISCAL YEAR THE FACT COVERS
----------------------------------------------------------------------
Every 10-K reports ~3 years of comparative figures (current year + 2 prior
years for income statement items; current + 1 prior for balance sheet
items). SEC's companyfacts API tags ALL of those comparative rows with the
SAME `fy` value — the fiscal year of the FILING, not of the period each
row actually describes. E.g. the FY2020 10-K's `fy=2020` rows include the
2018, 2019, AND 2020 income statement figures, all labeled fy=2020.

Grouping naively by `fy` silently mixes up to 3 different fiscal years'
worth of data under one label. This module instead derives `period_year`
from each fact's own `end` date — the period the number actually
describes — and that is the column downstream code should key off of, not
`fy`. `fy`/`fp`/`form`/`filed`/`accn` are kept as-is for provenance (which
filing reported it, when), but never used to determine what year a value
represents.

Because the same period gets reported in multiple filings (as the current
year, then as a comparative in the next 1-2 years' filings), this module
also exposes `annual_value()`, which resolves one concept + one
period_year down to a single number — and explicitly raises if two
filings disagree on it (a real restatement) rather than silently picking
one. It does not raise just because the value repeats identically across
filings; that's the expected, normal case.

WHAT THIS FILE DELIBERATELY DOES NOT DO
----------------------------------------
- It does not decide which tag is "the" revenue line, "the" operating
  income line, etc. Companies change XBRL tags across years (e.g. ASC 606
  adoption moved revenue from SalesRevenueNet to
  RevenueFromContractWithCustomerExcludingAssessedTax around FY2018) and
  picking the "right" one silently would be exactly the kind of invented
  judgment call the project rules forbid. That reconciliation happens in
  statements.py, visibly, against the numbers printed here.
- It does not touch segment data. Segment revenue/operating earnings by
  Aerospace/Marine/Combat/Technologies is often disclosed only in the 10-K
  footnote text/exhibits, not as clean machine-readable XBRL "dimensions" in
  every year. That's segments.py's job, and it is expected to flag gaps
  rather than guess.

USAGE
-----
    python src/ingest.py                # fetch (if needed) + parse
    python src/ingest.py --refresh       # force re-fetch from EDGAR
    python src/ingest.py --list-concepts # print every us-gaap tag GD has used
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import pandas as pd
import requests

# --- project paths -----------------------------------------------------
ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"
FINANCIALS_CSV = ROOT / "data" / "financials.csv"

CIK = "0000040533"  # General Dynamics Corp, zero-padded to 10 digits per SEC convention

COMPANYFACTS_URL = f"https://data.sec.gov/api/xbrl/companyfacts/CIK{CIK}.json"
SUBMISSIONS_URL = f"https://data.sec.gov/submissions/CIK{CIK}.json"

COMPANYFACTS_CACHE = RAW_DIR / f"CIK{CIK}_companyfacts.json"
SUBMISSIONS_CACHE = RAW_DIR / f"CIK{CIK}_submissions.json"

# SEC blocks/throttles requests with no identifying User-Agent. This must be
# a real name + real contact email per SEC's developer guidance
# (https://www.sec.gov/os/webmaster-faq#developers). It is not a secret.
USER_AGENT = "Stephen Yupa stepheny042405@gmail.com"

# Filter window: originally the last 6 full fiscal years (FY2020-FY2025);
# extended to FY2026 to bring in the Q1/Q2 2026 10-Qs for the Q2 2026
# coverage update. This bounds period_year (the year a fact's period
# actually ends in), NOT SEC's `fy` field — see the module docstring for
# why that distinction matters.
FY_START = 2020
FY_END = 2026
VALID_FORMS = {"10-K", "10-Q"}


def _get(url: str) -> dict:
    """Single GET against data.sec.gov with the required User-Agent header."""
    resp = requests.get(url, headers={"User-Agent": USER_AGENT, "Accept-Encoding": "gzip, deflate"})
    resp.raise_for_status()
    return resp.json()


def fetch_companyfacts(refresh: bool = False) -> dict:
    """Return the raw companyfacts JSON, from cache unless refresh=True."""
    if COMPANYFACTS_CACHE.exists() and not refresh:
        print(f"[ingest] using cached companyfacts -> {COMPANYFACTS_CACHE}")
        return json.loads(COMPANYFACTS_CACHE.read_text())

    print(f"[ingest] fetching {COMPANYFACTS_URL}")
    data = _get(COMPANYFACTS_URL)
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    COMPANYFACTS_CACHE.write_text(json.dumps(data))
    print(f"[ingest] cached -> {COMPANYFACTS_CACHE}")
    return data


def fetch_submissions(refresh: bool = False) -> dict:
    """Return the raw submissions JSON (filing index), from cache unless refresh=True."""
    if SUBMISSIONS_CACHE.exists() and not refresh:
        print(f"[ingest] using cached submissions -> {SUBMISSIONS_CACHE}")
        return json.loads(SUBMISSIONS_CACHE.read_text())

    # be polite even though these are two independent one-shot pulls, not a loop
    time.sleep(0.2)
    print(f"[ingest] fetching {SUBMISSIONS_URL}")
    data = _get(SUBMISSIONS_URL)
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    SUBMISSIONS_CACHE.write_text(json.dumps(data))
    print(f"[ingest] cached -> {SUBMISSIONS_CACHE}")
    return data


def parse_companyfacts_to_tidy(companyfacts: dict) -> pd.DataFrame:
    """
    Flatten companyfacts JSON into one row per reported fact:

        taxonomy | concept | label | unit | start | end | period_year | val |
        accn | fy | fp | form | filed | frame

    `period_year` is derived from each fact's own `end` date — the
    fiscal/calendar year the number actually describes. Filtering uses
    period_year in [FY_START, FY_END], NOT SEC's `fy` field (which labels
    the filing, not the period — see module docstring).

    Every (concept, end, accn) combination is kept as its own row, since
    the same period is reported repeatedly across filings (once as the
    current year, then again as a prior-year comparative in the next 1-2
    years' filings). Nothing is collapsed or chosen here — that happens in
    annual_value(), explicitly, with a conflict check.
    """
    rows = []
    facts = companyfacts.get("facts", {})
    for taxonomy, concepts in facts.items():  # "us-gaap", "dei", occasionally others
        for concept, payload in concepts.items():
            label = payload.get("label")
            units = payload.get("units", {})
            for unit, entries in units.items():
                for e in entries:
                    if e.get("form") not in VALID_FORMS:
                        continue
                    end = e.get("end")
                    if not end:
                        continue
                    period_year = int(end[:4])
                    if not (FY_START <= period_year <= FY_END):
                        continue
                    rows.append(
                        {
                            "taxonomy": taxonomy,
                            "concept": concept,
                            "label": label,
                            "unit": unit,
                            "start": e.get("start"),
                            "end": end,
                            "period_year": period_year,
                            "val": e.get("val"),
                            "accn": e.get("accn"),
                            "fy": e.get("fy"),
                            "fp": e.get("fp"),
                            "form": e.get("form"),
                            "filed": e.get("filed"),
                            "frame": e.get("frame"),
                        }
                    )

    df = pd.DataFrame(rows)
    if df.empty:
        return df

    df = df.sort_values(["concept", "period_year", "end", "filed"]).reset_index(drop=True)
    return df


def annual_value(df: pd.DataFrame, concept: str, period_year: int, unit: str = "USD", fp: str = "FY", form: str = "10-K") -> float:
    """
    Resolve ONE number for (concept, period_year) out of financials.csv.

    The same period is typically reported in 2-3 different filings (as the
    current year, then as a comparative in later filings). If all
    occurrences agree, returns that value. If they disagree, raises —
    that's a real restatement and must be surfaced to you, not silently
    resolved by picking "the first one" or "the latest one".

    Raises if there are zero matching rows (figure not found — check the
    concept name and period_year) or if matching rows disagree (flag for
    manual review, per project rule 1: never silently choose).

    GOTCHA: some duration (flow) concepts carry quarterly facts mislabeled
    with fp='FY' in companyfacts (e.g. CostsAndExpenses Q1-Q4 windows all
    tagged fp='FY' alongside the true full-year fact for the same
    period_year — including Q1, whose window also happens to start on
    Jan 1). For any concept that has a `start` date, this only accepts the
    full-year window (start == "{period_year}-01-01" AND
    end == "{period_year}-12-31"); facts with no `start` (point-in-time
    balance sheet items) are unaffected.
    """
    sub = df[
        (df["concept"] == concept)
        & (df["period_year"] == period_year)
        & (df["unit"] == unit)
        & (df["fp"] == fp)
        & (df["form"] == form)
    ]
    has_start = sub["start"].notna()
    full_year_window = (sub["start"] == f"{period_year}-01-01") & (sub["end"] == f"{period_year}-12-31")
    sub = sub[~has_start | full_year_window]
    if sub.empty:
        raise ValueError(f"no rows found for concept={concept!r} period_year={period_year} unit={unit} fp={fp} form={form}")

    distinct_vals = sub["val"].unique()
    if len(distinct_vals) > 1:
        raise ValueError(
            f"conflicting values for concept={concept!r} period_year={period_year}: {sub[['val','accn','filed']].to_string(index=False)}\n"
            f"This looks like a restatement — resolve manually, do not pick one automatically."
        )
    return float(distinct_vals[0])


def build_filing_index(submissions: dict) -> pd.DataFrame:
    """
    Tidy table of every 10-K/10-Q GD has filed, from the submissions index:
    form | filingDate | reportDate | accessionNumber | primaryDocument

    This is what segments.py will use to know which specific 10-K exhibit/
    text to go pull for segment and backlog detail that isn't in XBRL.
    """
    recent = submissions.get("filings", {}).get("recent", {})
    if not recent:
        return pd.DataFrame()

    df = pd.DataFrame(
        {
            "form": recent.get("form", []),
            "filingDate": recent.get("filingDate", []),
            "reportDate": recent.get("reportDate", []),
            "accessionNumber": recent.get("accessionNumber", []),
            "primaryDocument": recent.get("primaryDocument", []),
        }
    )
    df = df[df["form"].isin(VALID_FORMS)]
    df = df[df["reportDate"].str[:4].astype(int).between(FY_START, FY_END)]
    return df.sort_values("filingDate").reset_index(drop=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true", help="force re-fetch from EDGAR instead of using cache")
    parser.add_argument("--list-concepts", action="store_true", help="print every us-gaap concept tag found and exit")
    args = parser.parse_args()

    companyfacts = fetch_companyfacts(refresh=args.refresh)
    submissions = fetch_submissions(refresh=args.refresh)

    tidy = parse_companyfacts_to_tidy(companyfacts)
    filings = build_filing_index(submissions)

    if tidy.empty:
        print("[ingest] WARNING: no facts parsed after filtering. Check FY_START/FY_END and VALID_FORMS.", file=sys.stderr)
        sys.exit(1)

    ROOT.joinpath("data").mkdir(parents=True, exist_ok=True)
    tidy.to_csv(FINANCIALS_CSV, index=False)
    print(f"[ingest] wrote {len(tidy):,} rows -> {FINANCIALS_CSV}")

    # ---- summary for manual eyeballing against the actual 10-K ----
    print("\n[ingest] filings found (10-K/10-Q, FY{}-{}):".format(FY_START, FY_END))
    if not filings.empty:
        print(filings.to_string(index=False))
    else:
        print("  (none — submissions parse returned nothing, investigate before trusting financials.csv)")

    print(f"\n[ingest] distinct concepts parsed: {tidy['concept'].nunique()}")
    print(f"[ingest] period years present (derived from each fact's `end` date): {sorted(tidy['period_year'].unique().tolist())}")
    print(f"[ingest] forms present: {sorted(tidy['form'].unique().tolist())}")

    if args.list_concepts:
        print("\n[ingest] all us-gaap/dei concepts tagged by GD in this window:")
        for c in sorted(tidy["concept"].unique()):
            print(f"  {c}")


if __name__ == "__main__":
    main()

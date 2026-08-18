# Q2 2026 source manifest

Every figure in `segment_actuals.csv`, `consolidated_actuals.csv`, and
`fy26_guidance.csv` traces to one of these primary sources. Fetched
2026-08-17.

| # | Document | URL | Notes |
|---|---|---|---|
| 1 | Q2 2026 earnings press release (Exhibit 99.1 to 8-K) | https://s22.q4cdn.com/891946778/files/doc_financials/2026/q2/GD-2026-07-05-Exhibit-99-1.pdf | Saved locally: `GD_Q2_2026_press_release.pdf`. Consolidated income statement (Exhibits A/B), segment revenue/operating earnings/margin (Exhibits C/D), balance sheet (Exhibit E), cash flow (Exhibit F), FCF/net debt/Aerospace deliveries/book-to-bill (Exhibit G), backlog by segment funded/unfunded (Exhibit H), 10-quarter consolidated backlog trend chart (Exhibit H-1). |
| 2 | Q2 2026 10-Q (SEC EDGAR, accession 0000040533-26-000032, period ended 2026-07-05, filed 2026-07-29) | https://www.sec.gov/Archives/edgar/data/40533/000004053326000032/gd-20260705.htm | Saved locally: `GD_Q2_2026_10Q.htm` (raw) and `GD_Q2_2026_10Q.txt` (plain-text extract). Source for segment-level FY26 outlook language (revenue/margin guidance per segment), effective tax rate guidance, net interest expense guidance, and MD&A driver commentary (Combat Systems: M10 Booker termination, Army recapitalization; Marine: Columbia/Virginia volume; Technologies: program mix, C5ISR). Fetched via `curl` with the required SEC User-Agent header (`Stephen Yupa stepheny042405@gmail.com`) — generic WebFetch is blocked by SEC with HTTP 403. |
| 3 | Q2 2026 earnings call transcript (The Motley Fool) | https://www.fool.com/earnings/call-transcripts/2026/08/07/general-dynamics-gd-q2-2026-earnings-call-transcript/ | Saved locally: `_raw_fool_transcript.html` (raw) and `GD_Q2_2026_transcript.txt` (plain-text extract). Fetched via `curl` directly, NOT via the WebFetch tool — WebFetch summarizes page content through an intermediate model before returning it, which is not reliable for word-for-word quote attribution; the raw text was pulled and grepped directly so every quote in this repo can be checked against the actual source string. Source for full-year guidance walk ($16.10-$16.20 Jan → $16.45-$16.55 Apr → $16.80-$16.90 Jul) and verbatim Q&A on backlog conversion pace. |
| 4 | SEC XBRL companyfacts API (CIK 0000040533), refreshed 2026-08-17 | https://data.sec.gov/api/xbrl/companyfacts/CIK0000040533.json | Re-fetched via `src/ingest.py --refresh` to extend `data/financials.csv` through period_year 2026. Not manually reviewed line-by-line here; consolidated figures in this folder are cross-checked against Exhibit A/B of source #1, not against XBRL, since XBRL for the most recent quarter can lag the press release by hours to days. |

## Step 5 sources (backlog conversion trend, 8-quarter series)

To build the full 8-quarter segment-level conversion series, five additional
quarterly press releases were pulled directly from SEC EDGAR (via `curl`
with the required User-Agent, same as source #2 — generic WebFetch is
blocked), located by cross-referencing 8-K filing dates in the submissions
index against each quarter's earnings date:

| Quarter | Accession | URL |
|---|---|---|
| Q2 2024 | 0000040533-24-000033 | https://www.sec.gov/Archives/edgar/data/40533/000004053324000033/gd-20240630exhibit991.htm |
| Q3 2024 | 0000040533-24-000041 | https://www.sec.gov/Archives/edgar/data/40533/000004053324000041/gd-20240929exhibit991.htm |
| Q4 2024 | 0000040533-25-000003 | https://www.sec.gov/Archives/edgar/data/40533/000004053325000003/gd-20241231exhibit991.htm |
| Q1 2025 | 0000040533-25-000012 | https://www.sec.gov/Archives/edgar/data/40533/000004053325000012/gd-20250330exhibit991.htm |
| Q3 2025 | 0000040533-25-000043 | https://www.sec.gov/Archives/edgar/data/40533/000004053325000043/gd-20250928exhibit9911.htm |
| Q4 2025 | 0000040533-26-000003 | https://www.sec.gov/Archives/edgar/data/40533/000004053326000003/gd-20251231exhibit991.htm |

**Correction, logged for transparency**: a WebSearch for "General Dynamics
fourth quarter 2025 earnings" returned an AI-generated summary that
described this Q4 2024 release as if it were the Q4 2025 release (same
"ended the year" framing, wrong year). Caught by checking the document's
own "December 31, 202X" text before using any figures from it — the file
was initially saved as `GD_Q4_2025_press_release.htm` and had to be
renamed to `GD_Q4_2024_press_release.htm` once the real Q4 2025 release was
located directly via the 8-K filing index instead of search. Lesson
applied: for every subsequent quarter, the source document itself was used
to confirm the period, not the search engine's description of it.

Each release's segment revenue/backlog exhibit typically shows the current
quarter plus two comparative quarters, so the six releases fetched (plus
the two already on hand from Steps 1) gave full segment-level revenue
coverage 4Q23–2Q26 and full segment-level backlog coverage 2Q23–2Q26 with
redundant/cross-checking overlap at most quarter-ends. See
`quarterly_segment_series.csv` for the compiled series (each cell cites its
specific source file) and `backlog_conversion_rates.csv` for the computed
trailing-4-quarter-revenue / opening-backlog ratios. Full writeup:
`STEP5_thesis_test.md`.

## Known gaps — not extracted, not estimated

- **Sell-side consensus for FY26/FY27 revenue and EPS**: no subscription data source (FactSet/Visible Alpha/Bloomberg) available in this environment. The one consensus figure used anywhere in this update (Q2 2026 EPS consensus of ~$3.93 and revenue consensus of ~$13.47B) is sourced to public financial-media reporting (Investing.com/GovConWire-type aggregation of "Wall Street estimates"), not a primary consensus data feed, and should be treated as directionally indicative only, not precise. FY26/FY27 consensus revenue, EPS, and margin are **TODO** — flagged rather than estimated, per project rule 1.
- **GDELS-specific European revenue**: GD does not break this out as a separate reported line; not extracted.
- **Segment-level backlog for quarters prior to Q2 2025**: resolved — see "Step 5 sources" section below. Six additional quarterly press releases were pulled to build the full 8-quarter segment-level series.

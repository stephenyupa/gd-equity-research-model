# Step 5 — thesis test: does the Q2 2026 print support "underpriced Combat Systems conversion"?

**Original variant view**: Combat Systems backlog grew 77% YoY against ~6%
segment revenue growth, implying the market underprices conversion.

**Verdict: the print weakens this thesis, specifically for Combat Systems.**
The headline backlog number is real and independently confirmed. The
conversion story built on top of it is not supported by eight quarters of
actual conversion data, and the quarter's own commentary points to a
structural reason, not just a timing lag.

## What's confirmed, independently

- Combat Systems backlog: $16,577M (2Q25) → $29,350M (2Q26) = **+77.1% YoY**,
  matching the thesis's cited figure exactly (`test_combat_systems_backlog_grew_77_pct_yoy_q2_2026`,
  sourced to `quarterly_segment_series.csv`).
- Combat Systems segment revenue growth has **decelerated since the thesis
  was framed**, not accelerated: +0.3% YoY this quarter, +2.6% for H1 2026.
  Both are below the "~6%" the original thesis cites — the gap between
  backlog growth and revenue growth is wider now, not narrower.

## The conversion-rate trend (the actual test)

If underpriced backlog were about to convert, the trailing-4-quarter
revenue / opening-backlog ratio should be rising. It isn't, for Combat
Systems specifically:

| Quarter | Combat Systems | Aerospace | Marine Systems | Technologies |
|---|---|---|---|---|
| 3Q24 | 0.594x | 0.511x | 0.289x | 1.028x |
| 4Q24 | 0.619x | 0.550x | 0.313x | 1.030x |
| 1Q25 | 0.581x | 0.593x | 0.331x | 0.992x |
| 2Q25 | 0.544x | 0.615x | 0.372x | 1.022x |
| 3Q25 | 0.507x | 0.660x | 0.392x | 0.936x |
| 4Q25 | 0.545x | 0.666x | 0.420x | 0.955x |
| 1Q26 | 0.553x | 0.703x | 0.455x | 0.948x |
| 2Q26 | 0.565x | 0.695x | 0.338x | 0.967x |

Combat Systems opened this series at 0.594x and sits at 0.565x two years
later — lower, not higher, after bottoming at 0.507x in 3Q25. Every other
segment either trended up (Aerospace, Marine Systems through 1Q26) or held
roughly flat near 1x (Technologies). Combat Systems is the one line that
hasn't moved in the direction the thesis needs. Chart:
`backlog_conversion_chart.html` (also published at the artifact link shared
in-conversation).

Note on Marine Systems' 2Q26 drop (0.455x → 0.338x): this is a real,
explainable structural break, not noise — segment backlog jumped from
$38,373M (1Q25) to $52,972M (2Q25), a large new-contract step-up, which
mechanically depresses the ratio until revenue catches up. It is not the
same pattern as Combat Systems, where backlog has grown steadily without a
corresponding step-up in the conversion rate at any point.

## Why, per management's own words (see `management_commentary.md`)

- The 10-Q attributes flat U.S. Army vehicle revenue to **"the termination
  of the M10 Booker program"** and the Army's ongoing "recapitalization
  efforts" — this is a program cancellation and a multi-year budget
  transition, not a supply-chain delay that resolves itself. Revenue that
  was presumably embedded in the original backlog-conversion assumption is
  not coming back.
- Backlog growth is coming from a different mix than what a "Combat
  Systems conversion" thesis would need: international vehicles (Novakovic:
  "double-digit growth at European Land Systems") and munitions, alongside
  a 2.1x quarterly book-to-bill that's encouraging on its own terms but is
  a different growth story than "the U.S. Army backlog everyone's ignoring
  is about to convert."
- Asked directly about backlog-to-revenue conversion pace (Aerospace, but
  illustrative of the company's posture generally), Novakovic's answer was
  explicitly non-committal: "it's just a question of pace... give you some
  real clarity next year." Management is not claiming acceleration is
  imminent.

## What still supports a version of the broader thesis

- Company-wide backlog is genuinely strong: $136.5B total, +32% YoY, 1.4x
  book-to-bill company-wide, defense segments at 1.4x, Aerospace at 1.5x.
- Aerospace's conversion rate has been the standout, rising from 0.511x to
  0.695x — if the original thesis is reframed as "GD's backlog is
  underpriced" rather than specifically "Combat Systems' backlog is
  underpriced," Aerospace is the segment where the print actually supports
  it.
- Combat Systems' backlog composition has shifted toward *funded* backlog
  (funded $16,142M / unfunded $838M at 4Q24 → funded $27,507M / unfunded
  $1,843M at 2Q26), which is a quality signal, even though the pace of
  conversion into revenue hasn't picked up.

## Bottom line

As specifically stated — Combat Systems backlog growth implies underpriced
near-term conversion — the print weakens the thesis. The mechanism the
thesis needs (backlog converting faster) isn't showing up in two years of
data, and the reason a chunk of the expected revenue isn't there (Booker
termination, Army recapitalization) is structural, not a pace-of-execution
issue that resolves on its own. If there's a version of this thesis worth
keeping, it's a company-wide or Aerospace-specific one, not a Combat
Systems-specific one built on the 77% YoY backlog figure.

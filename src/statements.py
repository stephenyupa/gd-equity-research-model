"""
statements.py — NOT YET IMPLEMENTED.

Will build the linked income statement, balance sheet, and cash flow
statement: historicals mapped from data/financials.csv (with any tag-
mapping ambiguity flagged to the user, not resolved silently — see
ingest.py's notes on CostOfRevenue/Liabilities not being directly tagged),
plus a 5-year forecast built bottom-up from segment revenue and segment
margin (segments.py output), not from a consolidated growth rate.

Hard constraints carried over from the project spec:
  - Balance sheet must balance and cash must tie to the cash flow statement
    in every forecast year — tested, not eyeballed.
  - No forecast assumption is chosen here; every input comes from
    assumptions.yaml, which stays null until the user fills it in.

Not started yet — waiting on segments.py.
"""

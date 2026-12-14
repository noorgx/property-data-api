# 1. Open government data, not portal scraping

Date: 2026-12-15. Status: accepted.

## Context
- The product sells property data through an API. Listing portals (Rightmove, Zoopla) forbid scraping in their terms.

## Decision
- HM Land Registry Price Paid Data (monthly update file, A/C/D change records) and the UK House Price Index full file.
  Both under the Open Government Licence v3.0: commercial reuse allowed with attribution.
- The HPI file name changes monthly, so the pipeline discovers it: GOV.UK search API (relevance order, matching
  titles, newest page) -> content API -> the `UK-HPI-full-file-YYYY-MM.csv` link. Ordering the search by date returns
  unrelated data sets, so the pipeline sorts matching pages itself.
- Attribution text in every API response, both feeds and the portal.

## Consequences
- Legal to resell. A weekly CI job checks the live sources still look the same (discovery + HEAD).

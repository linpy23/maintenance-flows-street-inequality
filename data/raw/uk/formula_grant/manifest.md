# manifest.md — 2010-11 formula grant / spending power by English local authority

Retrieved: 2026-11-16. Script: `scripts/acquire/uk_upgrade_download.py`.
Purpose: exposure instrument for the England 2010 austerity DiD (baseline-year
grant dependence).

Two complementary official sources were obtained:

## A. DCLG Local Government Finance Settlement 2010/11 (settlement tables)

Source page (archived):
<http://www.local.communities.gov.uk/finance/1011/grant.htm>
Wayback captures used: page 20101012113746 (post-final-settlement capture;
the page carries no "provisional/final" banner), tables 20101019* — file
sizes are unchanged from the 2009-12-03 captures to within a few bytes, i.e.
the published figures are stable across captures.

Key files: `settlement_tables/brkdwn1011.xls` (Breakdown of Formula Grant,
per authority), `keytab1.xls` (settlement key table), `head1011.xls`
(Headline Allocations: population, taxbase, redistributed business rates),
`chng1011.xls` (changes vs adjusted 2009/10), `tabs1011.htm` (index page for
individual LA data tables).

Content verification (parsed 2026-11-16):
- brkdwn1011.xls: 592 rows; England total formula grant **£28,995.5m**
  (Relative Needs 17,155.2 − Relative Resource 6,156.5 + Central Allocation
  12,543.7 + Principal Formula Police Grant 4,373.5 + floor damping 44.4).
  454 authority rows carry numeric formula grant (includes police and fire
  authorities as separate rows; drop them for the LA universe).
- head1011.xls: England 2010 sub-national population 51,715,250; taxbase
  18,657,273 Band-D equivalents; redistributed business rates £21,500m.
- Authority identifiers in the settlement tables are DCLG R-codes
  (e.g. R606 Hartlepool); the join key to the GSS-coded panel is the
  authority name (or the per-LA tabs table). This is a known merge step.

## B. MHCLG Revenue Account (RA) Budget 2010-11, individual LA data

Source pages (gov.uk):
- <https://www.gov.uk/government/statistics/local-authority-revenue-expenditure-and-financing-england-2010-to-2011-individual-local-authority-data--6>
  (individual LA data; updated 2010-12-09)
- <https://www.gov.uk/government/statistics/local-authority-revenue-expenditure-and-financing-in-england-2010-to-2011-budget>
  (national RA budget release; updated 2011-02-17)

Key files: `1934015.xls` (RA LA Data 2010-11, revised 30 June 2011; three
service blocks, 481 rows x 191 columns), national Table 3 (financing since
2004-05) and Annex A (RA10 national summary).

Content verification:
- 443 authority rows (E-code scheme: UA 56, shire counties 27, shire
  districts 201, metropolitan districts 36, London boroughs 33, other 90).
- Financing columns (row 8 headers): 155 Revenue Support Grant, 156 Police
  grant, 157 General GLA grant, 158 Redistributed non-domestic rates,
  160 Council tax requirement.
- England totals reconcile exactly to the built-in ENGLAND row (row 454):
  RSG −£3,122,131k, police grant −£4,373,500k, GLA grant −£48,136k,
  redistributed NNDR −£21,516,487k; budget requirement £55,379,756k;
  council tax requirement £26,254,157k.
- Cross-source check: settlement formula grant for Hartlepool
  (£51.5222m) equals RA RSG+NNDR (£6,533k + £44,989k = £51,522k) exactly.
  England: RA RSG+police+GLA+NNDR = £29,060.3m vs settlement £28,995.5m
  (difference £64.8m, equal to the RA "Other items" line of −£65.3m). The
  full RA financing identity holds: budget requirement £55,379.8m − grant
  columns £29,060.3m − other items £65.3m = council tax requirement
  £26,254.2m (exact to £3k rounding).

## Files

| file | size (B) | sha256 (16) | status |
|---|---|---|---|
| 1934015.xls | 2,359,296 | 45bbfaa1bfb3f319 | OK |
| 1846296_table3_financing_since_2004-05.xls | 26,112 | 9e644359003d1e4b | OK |
| 1846308_annexA_RA10_summary.xls | 45,056 | 63ed158a6a979a7c | OK |
| settlement_tables/grant1011_page_20101012.html | 17,492 | 49fa7cd33e85be75 | OK |
| settlement_tables/tabs1011_page_20101019.html | 236,502 | b3aebbbf3f1cfc5d | OK |
| settlement_tables/brkdwn1011.xls | 99,328 | 116ec7c7ca4949be | OK |
| settlement_tables/keytab1.xls | 174,080 | 704bb622d19d0724 | OK |
| settlement_tables/keytab2.xls | 197,120 | ac5e8d5519f58055 | OK |
| settlement_tables/keytab3.xls | 172,544 | dde2bd6ea68a5e93 | OK |
| settlement_tables/head1011.xls | 99,328 | 181558dd4ff910a7 | OK |
| settlement_tables/chng1011.xls | 84,992 | fb4913ac970169dd | OK |

Full URLs and sizes: `_download_report.json` in this directory.

## Caveats

- Failed item: `1934018.xls` (Specific and Special Revenue Grants budget
  2010-11) returns HTTP 404 from its gov.uk asset URL as of 2026-11-16
  (still listed on the page). Not needed for formula grant.
- The settlement and RA figures are *budgeted* 2010-11 amounts (RA revised
  30 June 2011), not outturn — the correct baseline for an exposure
  instrument.
- 2010-11 is the final year of the 2008-11 three-year settlement; the same
  archived host carries 2005/06 onward (`finance/0607/grant.htm` … ) if a
  longer grant-baseline series is ever needed.
- Settlement rows include police/fire bodies; the analysis universe must
  exclude them (match on the 163/150-LA panel names).

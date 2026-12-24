# manifest.md — DfT Road Condition Statistics, 2011 vintage (FYE2007–FYE2010)

Retrieved: 2026-11-16. Script: `scripts/acquire/uk_upgrade_download.py`.
Source: Internet Archive copies of the old DfT statistics pages
<http://www.dft.gov.uk/pgr/statistics/datatablespublications/roads/condition/>
(index captured 20110130191749; tables 20110504*; 2010 bulletin 20110313085230).
The current gov.uk RDC page only carries FYE2008 onward; these archived
tables extend the local-authority series back to 2006/07.

## Files

| file | size (B) | sha256 (16) | content |
|---|---|---|---|
| condition_page_20110130.html | 38,884 | 79eb08e34822d0ea | archived index page |
| localauthorityroads/rdc0101.xls | 31,744 | c72b1e6a83794c4c | national HCI, by road class |
| localauthorityroads/rdc0102.xls | 33,792 | 42efcac636e9629f | national RCI RAG shares |
| localauthorityroads/rdc0103.xls | 30,720 | 6d99ef4f74e0aaf7 | national HCI detail |
| localauthorityroads/rdc0104.xls | 33,280 | 7566242757635bbc | national summary |
| localauthorityroads/rdc0105.xls | 46,080 | 2904371a19d93d57 | national |
| localauthorityroads/rdc0106.xls | 260,608 | 174bc584a7855786 | HCI by LA (A / B&C / all, 2006/07–2009/10) |
| localauthorityroads/rdc0107.xls | 201,728 | 7f68123d54408f4f | RCI RAG % of surveyed classified roads by LA |
| localauthorityroads/rdc0120.xls | 65,024 | ab6202d64aa178ce | **BV223/224a & NI16/169: principal (A) and non-principal % by LA** |
| localauthorityroads/rdc0130.xls | 163,840 | aca91d94a5c01475 | unclassified roads % (CVI/DVI) by LA |
| localauthorityroads/rdc0131.xls | 134,656 | 6cc8063faf4c4b29 | unclassified by region |
| localauthorityroads/rdc0140.xls | 134,656 | 2c311d5d5dfa7f6c | skidding resistance by LA |
| trunkroads/rdc0201.xls | 139,776 | 2808d7e7c2578e22 | trunk road condition |
| trunkroads/rdc0210.xls | 138,240 | 9cd87e60fb763758 | trunk road skidding |
| expenditure/rdc0310.xls | 139,264 | 7f4df1a2ce9c9ab2 | maintenance expenditure (national, to 2009/10) |
| expenditure/rdc0320.xls | 140,800 | 4df7a4489439fc70 | road lengths (to 2008/09) |
| factors/rdc0301.xls | 38,912 | 9508b69e54639154 | motor traffic factors |
| technical/roadconditionsguide.pdf | 28,626 | c89e9fb63283c11c | "Road Conditions in England — a basic guide" (4 pp) |
| technical/roadconditionstechnote.pdf | 523,488 | 2f7843b132e7332b | Technical Note: definitions, incl. SCANNER/RCI (35 pp) |
| latest/roadconditions2010.pdf | 128,199 | 0639ca4734c85ebf | Road Conditions in England 2010 bulletin (6 pp) |
| complete/roadcondition.zip | 737,069 | dd5b27da3dc95cfc | all 16 RDC tables of the 2011 vintage |

Direct Wayback URLs (raw `id_` captures) are in `_download_report.json`.

## Content verification (parsed 2026-11-16)

- `rdc0120.xls` (old): 175 rows; 154 LA-coded rows; year columns
  2006/07, 2007/08, 2008/09, 2009/10; block A "Principal (LA maintained A
  roads)", block B "Non-principal (B and C roads)". Column 0 carries GSS
  E-codes (e.g. E09000001 City of London) and column 1 the SNAC code
  (00AA ...), so the table joins directly to the modern GSS-coded series.
- **Cross-vintage validation (this is the key fitness result).** Old
  RDC0120 "Principal" percentages for FYE2008–FYE2010 are identical to the
  modern `data/raw/uk/rdc/rdc0120` A-road %red values for the same years:
  Hartlepool 1/2/1, Kent 6/7/6, Leeds 6/5/5, Norfolk 3/3/3 (old series
  2007/08, 2008/09, 2009/10 = modern FYE2008, FYE2009, FYE2010). The old
  series therefore extends the modern A-road %-red series back to
  **2006/07 (FYE2007)** without a discernible level break at FYE2008.
- `rdc0107.xls`: 163 rows, 151 LA-coded; RAG percentages of *surveyed
  classified* roads (A+B+C combined), 2006/07–2009/10 — not an A-road-only
  measure; use RDC0120 for the A-road analogue.
- `rdc0106.xls`: HCI index by LA (England average = 100), 2006/07–2009/10.
- `rdc0130.xls`: unclassified-road red % by LA, 2006/07–2009/10, CVI/DVI
  method (not comparable with SCANNER).

## Caveats and coverage limits

- **Earliest year = 2006/07 (FYE2007).** FYE2005 and FYE2006 (2004/05,
  2005/06) are NOT present in any archived DfT RDC table found. Searches
  performed 2026-11-16: Wayback CDX prefix sweeps of the dft.gov.uk roads
  paths (only 2011-2012 captures exist for this series); gov.uk "Road
  conditions in England" publications start at 2011; data.gov.uk's 2007/2008
  "Road Conditions, England" entries only point to the collection stub;
  UK Government Web Archive (webarchive.nationalarchives.gov.uk) returns an
  AWS WAF "Human Verification" wall to non-browser clients. Whatever earlier
  BVPI-era tables exist would predate the SCANNER RCI definition and are
  not a like-for-like extension.
- Net gain for the austerity design: the pre-window gains one lead year
  (FYE2007, k=-3) plus a clean overlap check against FYE2008-FYE2010.
- Numbering changed between vintages: old RDC0120 = BV223/NI16 principal
  and non-principal %; modern RDC0120 = A-road % maintenance-should-have-
  been-considered. Do not mix old RDC0120 "Non-principal" with modern B/C
  red without checking definitions.
- The 2011-vintage `rdc0120` uses GSS E-codes in column 0; the modern file
  uses ONS Area Code + Region columns. Check column order before joining.

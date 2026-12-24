# manifest.md — English Indices of Deprivation 2010 (IMD2010)

Retrieved: 2026-11-16. Script: `scripts/acquire/uk_upgrade_download.py`.
Source page (gov.uk): <https://www.gov.uk/government/statistics/english-indices-of-deprivation-2010>
(published 2011-03-24; DCLG statistics migrated to gov.uk asset hosting).

Purpose: pre-shock deprivation confounder for the England 2010 austerity DiD
(IMD2019 is measured nine years after the shock; IMD2010 is contemporaneous
with the baseline).

## Files

| file | size (B) | sha256 (16) | status |
|---|---|---|---|
| 1871689_local_authority_summaries.xls | 109,568 | 4032dcbefd8a1b34 | OK |
| 1871702_all_domains_all_subdomains_supplementary.csv | 7,851,413 | 6a012c014fbc1ec1 | OK |
| 1981232_population_denominators_mid2008.xls | 2,932,225 | e8a21eecabbf7a79 | OK |
| 1871807_indices_and_domains.zip | 7,020,483 | 4e3ac9664644ebcb | OK |
| 1981199_county_summaries.xls | 79,361 | 58c04d8d2e07c9b4 | OK |

Direct asset URLs are listed in `_download_report.json`.

## Content verification (parsed 2026-11-16)

- `1871689` local authority summaries (File 10): sheet "LA Summaries ID 2010",
  327 rows x 14 columns = **326 English lower-tier district rows** + header.
  Columns: LA CODE, LA NAME, Local Concentration + rank, Extent + rank,
  Income Scale + rank, Employment Scale + rank, IMD average score, IMD rank,
  IMD rank change(?), etc. Codes are the pre-GSS district scheme (00AA =
  City of London), not E06/E07 codes.
- `1871702` all domains CSV: 32,483 data rows x 39 columns = **32,482
  LSOAs** (England). Columns include LSOA CODE, PRE 2009 LA CODE/NAME,
  POST 2009 LA CODE/NAME, GOR CODE/NAME, IMD SCORE, IMD RANK, IMD DECILE,
  plus all seven domain scores/ranks and supplementary indices.
- `1981232` population denominators (mid-2008): sheet "Mid_2008", 32,482
  LSOA rows; total population plus age bands (0-15, 16-59, 60+, working
  age).
- `1871807` indices and domains zip: single file
  "ID2010 - IMD and domains.xls" (21,110,784 B) — the complete LSOA-level
  workbook released with the publication.
- `1981199` county summaries (bonus): county-level IMD2010 summary
  (27 English counties), useful for the county observations in the panel.

## Caveats

- Geography: LSOA 2001 boundaries and pre-GSS LA codes. There is **no GSS
  E-code column** in the 2010 files; merging to the GSS-coded austerity
  panel requires a name-based bridge (IMD LA NAME → LAD name/code lookup for
  2010) or the ONS LAD10 names-and-codes product. The LSOA file's PRE/POST
  2009 LA names support district-level aggregation once that bridge exists.
- The 326 LA summaries cover lower-tier districts only; county-level figures
  come from `1981199` or by population-weighted district aggregation.
- Vintage: published 2011 but built on 2008 incomes/benefits and mid-2008
  population — structurally pre-shock for a 2010 baseline.
- File `1981232` triggers a benign xlrd "file size not 512 + multiple of
  sector size" warning (OLE sector padding); parses correctly.

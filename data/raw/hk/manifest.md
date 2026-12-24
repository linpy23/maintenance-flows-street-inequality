# Hong Kong footnote case — data manifest (2026-10-25)

All files downloaded 2026-10-25 by direct connection (no proxy/VPN), per PI instruction hyd.gov.hk etc. are directly reachable from this machine.

## 1. HyD road resurfacing works list

| item | value |
|---|---|
| file | `works_completed.xlsx` (70,553 B); extracted English columns → `data/processed/hk_works_completed_en.csv` (UTF-8-BOM) |
| source page | https://www.hyd.gov.hk/en/our_services/road_resurfacing_works/works_completed.html |
| direct file | https://www.hyd.gov.hk/en/our_services/road_resurfacing_works/works_completed.xlsx |
| title / as-at | "Road Resurfacing Works Completed in Past 3 Years" (as at 30 June 2026) |
| sheet | "Works Completed in Past 3 Yrs"; bilingual: English cols A–G, Chinese cols I–O; a second internal "check" sheet exists |
| data rows | 336 work entries (337 sheet rows incl. title + header + a "Notes" legend footer row, excluded) |
| fields | Location; Area (m²); Road Length (m); Actual Cost (HK$M); Actual Commencement Date (month/year); Actual Completion Date (month/year); Contract No. |
| completion-year coverage | 2023: 54, 2024: 127, 2025: 117, 2026: 38 (2020–2022 strings only appear inside commencement dates) |
| totals | cost 686.84 HK$M (336 priced rows); area 1,211,691 m²; length 129,044 m |
| caveats | location strings include lamp-post (L/P) and chainage (CH) references; some rows are contract-level titles (e.g. two "Cold Milling & Resurfacing …" rows whose Chinese text names the road); English spelling is inconsistent (e.g. "Wa Po Road" = 環保大道 Wan Po Road) |

## 2. 2021 Population Census income data (Census and Statistics Department)

| item | value |
|---|---|
| file | `LTPUG_21C.xlsx` (244,181 B) — Large Tertiary Planning Unit Group level (160 groups with data; 164 rows extracted incl. few sub-total lines) |
| source | https://www.census2021.gov.hk/doc/LTPUG_21C.xlsx (dataset page: https://data.gov.hk/en-data/dataset/hk-censtatd-census_geo-2021-population-census-by-ltpu; alt `LTPUG_21C.zip`) |
| fields used | ltpug code/name, total population, median monthly income from main employment (both sexes; excl. FDH), median monthly domestic household income (HK$), median household income of economically active households |
| income range | median monthly household income 16,800–155,010 HK$, mean 35,822 |
| file | `DC_21C.xlsx` (76,097 B) — District Council District level (18 districts + Land total) |
| source | https://www.census2021.gov.hk/doc/DC_21C.xlsx (dataset page: https://data.gov.hk/en-data/dataset/hk-censtatd-census_geo-2021-population-census-by-dcd) |
| fields used | district code/name, total population, median monthly domestic household income, median household income of economically active households |

**Fine-grained small-TPU income availability**: 2021 census small TPUs (~211–214 units) are NOT available as a static xlsx; they are served via the CSDI interactive Area Profiles / API (`portal.csdi.gov.hk`, dataset `censtatd_rcd_1635934545173_69201` covers District Council district level; SSG level = 2,342 units exists as static file). Per task fallback rule, the 18-district (DCD) table is the primary comparison level here, with LTPU (160 groups) archived for finer analysis.

## 3. Processing outputs

- `data/processed/hk_works_completed_en.csv` — works list English columns (written from raw xlsx by scripts/acquire/hk_roads.py)
- `data/processed/hk_ltpug_2021_income.csv`, `hk_dcd_2021_income.csv` — income tables
- `data/processed/hk_works_by_district.csv` — per-district works aggregation
- `data/processed/hk_precheck_out.txt` — full precheck report
- `scripts/acquire/hk_roads.py` — single script: extraction, street→district keyword mapping, Spearman comparison
- `analysis/19_hongkong_note.md` — analysis note

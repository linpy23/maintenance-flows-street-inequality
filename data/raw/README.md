# Raw data provenance

This repository ships only the small inputs compiled by the authors. Everything else is public and re-downloadable with the acquisition scripts in `scripts/acquire/` (and a few in `scripts/analysis/`); each dataset folder carries a `manifest*.md` recording its source, acquisition date and, where available, URLs and checksums.

## Included here

- `cn/ccgp`, `cn/guangzhou`, `cn/income`, `cn/shenzhen` — China government-procurement announcements (ccgp platform), Guangzhou district income, Beijing/Shanghai district income, Shenzhen contracts, as collected and cleaned by the authors.
- `cn/beijing_hutong/` — compiled CSVs of the Beijing backstreet-alley demotion lists (2025 Q1-Q3, 2020 acceptance, 2021-2024 vintage).
- `acs/` — American Community Survey 2022 block-group income for San Diego County (`acs_income_bg_sandiego.csv`).
- `hk/` — Hong Kong SAR, China resurfacing works and district income.
- `holc/` — Home Owners' Loan Corporation redlining polygons.

## Public sources for the remaining datasets

| Dataset | Source | Acquisition script |
|---|---|---|
| San Francisco PCI panel and treatments | data.sfgov.org (public) | manual SODA API pulls (`data/raw/sf/manifest.md`) |
| NYC pavement ratings, resurfacing schedule and capital reconstruction | NYC Open Data | `scripts/analysis/us/nyc_allocation.py` (see `data/raw/nyc/manifest.md`) |
| Seattle / Denver / Pittsburgh / Austin / LA records | city open-data portals and Socrata | `scripts/acquire/la_download.py` |
| San Diego pavement condition (2016, 2023), paving plan and policy documents | data.sandiego.gov | `scripts/acquire/sandiego_download.py` |
| Crashes (six cities) | city portals / ArcGIS layers | `scripts/acquire/accidents_download.py` |
| ACS and TIGER | US Census Bureau | `scripts/acquire/acs_sandiego_extract.py`, `scripts/acquire/la_acs_extract.py` |
| PMS policy documents | see `scripts/acquire/download_pms_docs.sh` | same |
| England DfT condition/expenditure/road-length | Department for Transport | `scripts/acquire/uk_dft_download.py`, `scripts/analysis/uk/uk_funding_download.py` |
| England Indices of Deprivation 2019 (IoD2019, File 7 ranks, deciles and population denominators) | UK Ministry of Housing, Communities and Local Government | `scripts/acquire/uk_dft_download.py` |
| England formula grant and settlement tables (2010-11, 2015-16), IMD2010, 2015 population, LAD centroids, authority crosswalk, 2011-vintage road-condition archive | gov.uk, ONS, DfT (per-folder `manifest.md`) | `scripts/acquire/uk_upgrade_download.py`, `scripts/acquire/uk_upgrade_crosswalk.py`, `scripts/acquire/uk_upgrade_counties_centroids.py` |
| Japan bridge inventories and prefectural income | MLIT public statistics | `scripts/analysis/jp/jp_precheck.py` |
| Japan road statistics (road length, bridge counts) and prefectural settlement records | MLIT, e-Stat | `scripts/acquire/fetch_jp_settlement.py` |
| Amap geocoding | amap.com API (key required) | `scripts/acquire/amap_geocode.py` |

Amap geocoding needs a personal key: create `config_local.json` next to `amap_geocode.py` with `{"amap_web_key": "<your key>"}`. The geocoded outputs are already in `data/processed/`, so this step is only needed to reproduce the geocoding itself.

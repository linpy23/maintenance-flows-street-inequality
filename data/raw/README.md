# Raw data provenance

This repository ships only the small inputs compiled by the authors. Everything else is public and re-downloadable with the acquisition scripts in `scripts/`; each dataset folder in the working repository also carries a `manifest*.md` recording source URLs, download timestamps and checksums.

## Included here

- `cn/ccgp`, `cn/guangzhou`, `cn/income`, `cn/shenzhen` — China government-procurement announcements (ccgp platform), Guangzhou district income, Beijing/Shanghai district income, Shenzhen contracts, as collected and cleaned by the authors.
- `cn/beijing_hutong/` — compiled CSVs of the Beijing backstreet-alley demotion lists (2025 Q1-Q3, 2020 acceptance, 2021-2024 vintage).
- `hk/` — Hong Kong SAR, China resurfacing works and district income.
- `holc/` — Home Owners' Loan Corporation redlining polygons.

## Public sources for the remaining datasets

| Dataset | Source | Acquisition script |
|---|---|---|
| San Francisco PCI panel and treatments | data.sfgov.org (public) | — |
| NYC pavement ratings and planned work | NYC Open Data | `scripts/nyc_allocation.py` |
| Seattle / Denver / Pittsburgh / Austin / LA records | city open-data portals and Socrata | `scripts/la_download.py`, `scripts/sandiego_download.py` |
| Crashes (six cities) | city portals / ArcGIS layers | `scripts/accidents_download.py` |
| ACS and TIGER | US Census Bureau | `scripts/acs_sandiego_extract.py`, `scripts/la_acs_extract.py` |
| PMS policy documents | see `scripts/download_pms_docs.sh` | same |
| England DfT condition/expenditure/road-length | Department for Transport | `scripts/uk_dft_download.py`, `scripts/uk_funding_download.py` |
| England Indices of Deprivation 2019 (IoD2019, File 7 ranks, deciles and population denominators) | UK Ministry of Housing, Communities and Local Government | `scripts/uk_dft_download.py` |
| Japan bridge inventories and prefectural income | MLIT public statistics | `scripts/jp_precheck.py` |
| Amap geocoding | amap.com API (key required) | `scripts/amap_geocode.py` |

Amap geocoding needs a personal key: create `config_local.json` next to `amap_geocode.py` with `{"amap_web_key": "<your key>"}`. The geocoded outputs are already in `data/processed/`, so this step is only needed to reproduce the geocoding itself.

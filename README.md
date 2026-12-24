# Maintenance rules set the boundaries of street inequality

Code and derived data for the manuscript of the same title. The Supplementary Information describes the analysis behind each result; the scripts are grouped by layer under `scripts/analysis/` and write their outputs to `data/processed/`.

## Layout

- `scripts/figures/` — one generator per manuscript figure. `Fig_2.py`–`Fig_6.py` and `ED_Fig_1.py`–`ED_Fig_10.py` write the PDF of the same name into `figures/`; `Fig_1.pdf` (the phase portrait) is written by `fig_upgrade_w1.py`. Shared machinery lives in `fig_common.py` (styles, fonts, QA checks, PDF export); `romanize_zh.py` holds the Chinese road-name romanization tables.
- `scripts/analysis/` — the analyses that produce every number reported in the main text and the Supplementary Information, grouped by layer:
  - `counterfactual/` — the allocation machines and their validations: San Francisco (`counterfactual_sf.py`, `counterfactual_cost.py`, `counterfactual_durability.py`, `counterfactual_stretch.py`), New York City (`nyc_machine.py`), San Diego (`sd_machine.py`), Japan (`jp_machine.py`), England (`uk_counterfactual_machine.py`), the cross-city check (`crosscity_validation.py`), the scaled-stock gradient (`machine_stock_gradient.py`) and the theory prediction experiments (`prediction_experiments.py`, `p6_durability.py`).
  - `us/` — six-city panels, bond-event and redlining designs, crash monetization, 311 timing, San Diego (`sd_la_policy.py`, `sandiego_income_v2.py`, `sandiego_unify_caliber.py`), NYC allocation (`nyc_allocation.py`).
  - `uk/` — England panels, maintenance-investment intensity (beta), urban–rural decomposition, the 2010 austerity exposure battery (`austerity_did_uk.py`, `austerity_did_uk_v2.py`) and the authority-count recount (`uk_denominator_recount.py`).
  - `cn/` — China procurement, Beijing beta, hutong churn.
  - `jp/` — Japan data prechecks.
- `scripts/acquire/` — downloaders, crawlers and parsers for the public sources (US pavement-management portals, England DfT and funding data, China procurement, Japan bridge statistics and settlement tables, HOLC, ACS), plus geocoding and cohort builders.
- `data/processed/` — derived data: the table and figure inputs used by the manuscript, including the counterfactual-machine outputs and the unit machines (`nyc_machine/`, `sd_machine/`, `jp_machine/`, `w1_predictions/`, `uk_austerity/`, `uk_austerity_v2/`, `uk_denominators/`), the unit table `machine_universe_table.md` (unit classes, data and design limits), geocoded procurement rows, the strict road-name baseline, the backstreet-alley churn matrix, and the England and Japan panels. Several figure scripts also read public raw tables that are not redistributed here; their sources are in `data/raw/README.md`.
- `data/raw/` — small inputs compiled by the authors (China procurement, Hong Kong, HOLC, district income); see `data/raw/README.md` for the public sources of everything else.

## Reproduction

The Supplementary Information gives the analysis behind each result, and its Code availability section names the scripts behind the additional analyses. A full rerun follows: acquire raw data (`scripts/acquire/`, sources in `data/raw/README.md`) -> run the analysis scripts -> regenerate the figures with the `scripts/figures/` scripts above. The four unit-cost sources pricing the dollar-budget layer of the counterfactual machine, with URLs, are documented in `scripts/analysis/counterfactual/counterfactual_cost.py`.

`scripts/figures/fig_common.py` derives `BASE` (the repository root) automatically from its own location, so no path editing is needed; run scripts from the repository root.

## Licence

Code: MIT (`LICENSE`). Derived data: CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/).

## Citation

Please cite the manuscript. A persistent DOI will be added here upon publication.

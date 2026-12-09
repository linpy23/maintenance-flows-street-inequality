# Maintenance flows rather than condition stocks govern street inequality

Code and derived data for the manuscript of the same title. The manuscript and its Supplementary Information name, for every reported number, the script and data file that produced it; those paths resolve inside this repository.

## Layout

- `scripts/figures/` — one generator per manuscript figure, named exactly like the figure file it writes (`Fig_1.py` → `Fig_1.pdf`, `ED_Fig_1.py` → `ED_Fig_1.pdf` through `ED_Fig_8.py` → `ED_Fig_8.pdf`), plus the shared figure machinery (`fig_common.py`: styles, fonts, QA checks, PDF export) and the Chinese road-name romanization tables (`romanize_zh.py`).

- `scripts/analysis/` — the analyses that produce every number reported in the main text and the Supplementary Information, grouped by layer: `counterfactual/` (the allocation machines and their validations: `counterfactual_sf.py`, `counterfactual_cost.py`, `counterfactual_durability.py`, `counterfactual_stretch.py`, the cross-city and UK machines), `us/` (six-city panels, bond-event and redlining designs, crash monetization, 311 timing, San Diego), `uk/` (England panels, β, urban-rural decomposition), `cn/` (China procurement, Beijing β, churn), `jp/` (Japan prechecks). Where early and later scripts disagree, the script named in the Supplementary Information is authoritative.
- `scripts/acquire/` — downloaders, crawlers and parsers for the public sources (US pavement-management portals, England DfT, China procurement, Japan bridge tables, HOLC, ACS), plus geocoding and cohort builders.
- `data/processed/` — derived data: every table and figure input used by the manuscript, including the counterfactual-machine outputs, geocoded procurement rows, the strict road-name baseline, the backstreet-alley churn matrix, and the England and Japan panels.
- `data/raw/` — small inputs compiled by the authors (China procurement, Hong Kong, HOLC, district income); see `data/raw/README.md` for the public sources of everything else.

## Reproduction

The Supplementary Information gives the analysis behind each result (S1-S10) and the exact script per table caption. A full rerun follows: acquire raw data (`scripts/acquire/`, sources in `data/raw/README.md`) -> run the analysis scripts in SI order -> regenerate figures with the `scripts/figures/` scripts above. The four unit-cost sources pricing the dollar-budget layer of the counterfactual machine, with URLs, are documented in `scripts/analysis/counterfactual_cost.py`.

`scripts/figures/fig_common.py` derives `BASE` (the repository root) automatically from its own location, so no path editing is needed; run scripts from the repository root.

## Licence

Code: MIT (`LICENSE`). Derived data: CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/).

## Citation

Please cite the manuscript. A persistent DOI will be added here upon publication.

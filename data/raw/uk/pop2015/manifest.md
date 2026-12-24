# manifest.md — ONS mid-2015 LAD population (2015-16 per-capita denominator)

Retrieved: 2026-11-16 (network session), for the austerity DiD v2 upgrade.
Purpose: population denominator for the 2015-16 Spending Power / SFA endpoint of
D_grant = −Δ(formula-grant-equivalent per capita), 2010-11 → 2015-16. The 2010-11
denominator is the settlement's own 2010 sub-national population (head1011.xls);
the 2015-16 denominator is ONS mid-2015 estimates.

## Source

- Dataset page: <https://www.ons.gov.uk/peoplepopulationandcommunity/populationandmigration/populationestimates/datasets/populationestimatesforukenglandandwalesscotlandandnorthernireland>
- Version page: <https://www.ons.gov.uk/peoplepopulationandcommunity/populationandmigration/populationestimates/datasets/populationestimatesforukenglandandwalesscotlandandnorthernireland/mid2015>
- Download (current version): <https://www.ons.gov.uk/file?uri=/peoplepopulationandcommunity/populationandmigration/populationestimates/datasets/populationestimatesforukenglandandwalesscotlandandnorthernireland/mid2015/ukmye2015.zip>

The ONS page also lists `previous/v1` and `previous/v2` copies of the same zip; the
current (latest) copy was used. The zip contains a correction notice for **MYEB3
(components of change) only** — the MYE2 local-authority estimates used here are
not affected.

## Files

| file | size (B) | sha256 (16) | content |
|---|---|---|---|
| ukmye2015.zip | 10,745,772 | 4a0bcb1cff32b9f9 | full ONS mid-2015 release package |
| MYE2_population_by_sex_and_age_for_local_authorities_UK_2015.xls | 2,270,208 (extracted, exact) | f723c6c7df76328e | MYE2: population by sex and age, UK local authorities, mid-2015 |
| mid2015_lad_population_all_UK.csv | derived | — | tidy extract: `code, name, pop_mid2015` (ALL AGES column of the "Persons UK" sheet, 440 rows: UK/GB/EW/England/regions/counties-of-aggregation + LADs) |

## Verification

- England row (E92000001) ALL AGES = 54,786,327.
- 326 England lower-tier LAD rows (E06/E07/E08/E09) sum to **54,786,327 exactly**
  — equal to the England row.
- Wales/Scotland/NI rows retained in the derived CSV (all 440 rows); England-only
  analyses filter by code prefix.
- Counties (E10) are **not** LADs and do not appear in MYE2; county populations for
  per-capita conversion are formed by summing constituent district rows via the
  ONS LTLA17→UTLA17 lookup frozen in `../centroids/LTLA17_UTLA17_EW_LU_lookup.json`.

## Notes

- `Spending_Power_per_Dwelling.xlsx` (in `../formula_grant_2015_16/`) is the
  prepared fallback denominator; not used because the ONS file was available.
- Vintage: mid-2015 population estimates, published 2016 (current version).

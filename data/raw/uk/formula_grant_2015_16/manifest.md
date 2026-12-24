# manifest.md — Final settlement 2015-16, per-authority funding (follow-up)

Retrieved: 2026-11-16. Script: `scripts/acquire/uk_upgrade_download.py`.
Purpose: second endpoint of the statutory-exposure dose
D_grant = −Δ(formula-grant-equivalent per capita), 2010-11 → 2015-16.

Source pages (gov.uk, all updated 2015-02-03 = final settlement):
- Collection: <https://www.gov.uk/government/collections/final-local-government-finance-settlement-england-2015-to-2016>
- <https://www.gov.uk/government/publications/breakdown-of-settlement-funding-assessment-final-local-government-finance-settlement-2015-to-2016>
- <https://www.gov.uk/government/publications/change-in-spending-power-final-local-government-finance-settlement-2015-to-2016>
- <https://www.gov.uk/government/publications/key-information-for-local-authorities-and-non-domestic-rates-pools-final-local-government-finance-settlement-2015-to-2016>
- <https://www.gov.uk/government/publications/local-government-finance-report-2015-to-2016> (statutory report, HC 1013)

## Which file carries the FINAL per-authority figures

- **`Spending_Power_2015-16_Supporting_Information_FINAL.xlsx`** ('LA Data'
  sheet, 618 rows x 57 cols) is the authoritative FINAL per-authority table:
  class, DCLG R-code, LA name, Council Tax Requirement, Adjusted SFA 2014-15,
  **Settlement Funding Assessment 2015-16** (column 26), SFA adjustment
  2015-16 (column 27), revenue spending power and % change.
- `Breakdown_of_Settlement_funding_assessment.xls` carries an internal title
  "Breakdown of the **Provisional** 2015-16 Settlement Funding Assessment"
  despite sitting in the final collection. Its England SFA total
  (£20,832.5388m) is **identical** to the FINAL workbook's SFA column, i.e.
  the final settlement confirmed the provisional SFA totals and placed its
  changes in the separate SFA-adjustment column (+£165.13m England). It is
  retained as a cross-check, not used silently as the final table.
- The LGFR 2015-16 (HC 1013) statutory report PDF and the RSG derivation
  workbook are included as provenance for the final totals.

## Content verification (parsed 2026-11-16)

- FINAL workbook, England row: SFA 2015-16 **£20,832.539m**; SFA adjustment
  +£165.130m; Council Tax Requirement £21,366.579m; Revenue Spending Power
  £51,558.004m; change in revenue spending power −1.98%.
- Per-authority SFA column sums to **£20,832.539m = England row exactly**.
- Authority rows: 354 general-purpose bodies (201 shire district, 55
  unitary, 27 shire county, 36 metropolitan district, 20 outer London
  borough, 12 inner London borough, 1 City, 1 Isles of Scilly, 1 GLA) plus
  30 fire bodies (24 stand-alone fire authorities + 6 county fire rows).
- Spot values: Hartlepool (R606) SFA £48.543m; Kent (R667) £331.545m.

## Files

| file | size (B) | sha256 (16) |
|---|---|---|
| Breakdown_of_Settlement_funding_assessment.xls | 459,264 | eba3393b8755c910 |
| Settlement_funding_assessment_calculation_model.xls | 777,728 | ddbb057dbdf57050 |
| Spending_Power_2015-16_Supporting_Information_FINAL.xlsx | 453,254 | ce5ae42f7fb6573f |
| Key_Information_for_Local_Authorities.xlsx | 169,201 | 3cdd24fc491bbad4 |
| Derivation_of_RSG_-_PRINT_VERSION.xlsx | 25,159 | dc29c07b28677589 |
| Spending_Power_per_Dwelling.xlsx | 106,653 | e97774fde3fc163e |
| Local_Government_Finance_Report_England_2015-16_HC1013.pdf | 581,420 | 9b8e52eefab75e21 |

Direct asset URLs: `_download_report.json` in this directory.

## Caveats

- The FINAL workbook has no population column. Per-capita conversion needs
  an external 2015-16 population denominator (ONS mid-2015 LAD estimates);
  the 2010-11 population is already in `../formula_grant/settlement_tables/
  head1011.xls`. `Spending_Power_per_Dwelling.xlsx` offers a per-dwelling
  alternative denominator.
- Definitional bridge: 2015-16 SFA = Revenue Support Grant + baseline
  business rates under the 2013-14 business-rates retention reform; it is
  continuous with 2010-11 formula grant (RSG + redistributed NNDR) at the
  reform boundary by construction, but the label changed — state this in
  the SI when defining D_grant.
- Key_Information_for_Local_Authorities.xlsx also carries a "Provisional"
  internal title and the same England SFA; treat it as supporting material.

# manifest.md — Frozen authority crosswalk (2010-11)

Built: 2026-11-16. Script: `scripts/acquire/uk_upgrade_crosswalk.py` (idempotent).
Purpose: one frozen bridge for the austerity DiD —

    DCLG settlement R-code <-> DCLG RA E-code <-> ONS GSS code <-> name

## GSS source (and why it is not a "names and codes" file)

No standalone ONS "Local Authority Districts (December 2010/December 2011)
Names and Codes" product is published any more. Checked 2026-11-16: the
Open Geography Portal search API and the ArcGIS catalog hold LAD
names-and-codes items only for 1991 and 2015-2025; data.gov.uk CKAN returns
no LAD 2010/2011 names-and-codes package; the Wayback CDX shows no such
dataset page. The nearest Dec-2010/Dec-2011 vintage identifiers were
therefore frozen from two ONS-published products:

- 326 England lower-tier LADs (E06/E07/E08/E09): attributes of the ONS
  `Local_Authority_Districts_December_2011_GB_BFE_2022` feature service
  (LAD11CD / LAD11NM) — the same authoritative source used for the
  centroids.
- 27 England shire counties (E10): ONS `LTLA17_UTLA17_EW_LU` lookup
  (UTLA17CD / UTLA17NM); the 2017 county set equals the 2010 set for all
  27 counties (later reorganisations touched other areas).

Both are frozen in `ons_lad_dec2011_gss_names_codes_england.csv`
(353 rows = 326 lower-tier + 27 counties, with a `source` column).

## Inputs

- `../formula_grant/settlement_tables/brkdwn1011.xls` — DCLG R-codes and
  names. Rows used: R-coded authorities only; area aggregates (T-codes,
  DB codes) and the three Government Office Region rows (R801-R803,
  "GOR") excluded; the source table repeats the GLA "all functions" row
  (R570) twice — de-duplicated to one.
- `../formula_grant/1934015.xls` — DCLG RA E-codes, names, classes
  (UA / SC / SD / MD / L / O).

## Matching cascade

1. Normalised exact name (case, "&"->"AND", punctuation, trailing
   "UA/Borough/District/Council/City of/County of/Royal Borough of"
   stripped).
2. Documented override table (in the script): the 16 IMD-era fixes plus
   "The Medway Towns UA"->Medway, "Durham"/"Durham UA"->County Durham
   (2009 structural change), "Derby City UA", "Leicester City UA",
   "City of Nottingham UA", "Greater London Authority"/"GLA - all
   functions"->GLA.
3. Non-LAD bodies are classified (police / fire / other) and left
   unmatched by design — never forced onto a GSS code.

## Coverage statistics (verified 2026-11-16)

| source | authorities in source | matched to exactly one GSS | unmatched |
|---|---|---|---|
| 2010-11 settlement (R-codes, GOR and aggregates excluded, R570 de-duplicated) | 423 | **354** (353 LADs + GLA) | 69 = 38 police + 31 fire (incl. GLA police/fire funding streams R571/R572) |
| RA 2010-11 (E-codes) | 443 | **354** (353 general-purpose + GLA) | 89 = 37 police + 30 fire + 22 other bodies |
| merged on both codes | — | **354** rows carry BOTH an R-code and an E-code | 0 one-sided matched rows |

- General-purpose local-authority coverage is **100%** in both sources:
  353 of 353 GSS LAD codes (56 unitary + 201 district + 36 metropolitan
  district + 33 London borough + 27 county) plus the GLA
  (GSS E61000001, manually pinned, documented).
- Matching methods on the 354 matched rows: 348 name_exact,
  5 name_override (Durham, Derby, Leicester, Nottingham, Medway),
  1 manual_gla.
- Ambiguity check: zero normalised names map to more than one GSS code;
  zero authority resolves to more than one GSS code.
- The 22 RA-only "other bodies" (unmatched, flagged `other_body`):
  Dartmoor / Exmoor / Lake District / New Forest / North York Moors /
  Northumberland / Peak District / Yorkshire Dales National Park
  Authorities, The Broads Authority, Lee Valley Regional Park Authority,
  six waste disposal authorities (East London, Greater Manchester,
  Merseyside, North London, West London, Western Riverside) and six
  passenger transport authorities (Greater Manchester, Merseyside,
  South Yorkshire, Tyne and Wear, West Midlands, West Yorkshire).
  All are non-LAD bodies outside the 2010-11
  general-purpose local authority universe.
- Note: the nine 2009-created unitaries appear in the settlement table as
  a special block R672-R680 (Cornwall, Durham, Northumberland, Shropshire,
  Wiltshire, Cheshire East/West, Bedford, Central Bedfordshire) with flat
  formula grant (zero need/resource/central-allocation components); they
  match normally.

## Files

| file | size (B) | sha256 (16) | content |
|---|---|---|---|
| authority_crosswalk.csv | 41,533 | 6a56c11242f3765f | 512 data rows; columns gss_code, gss_name, gss_type, settlement_rcode, name_settlement, ra_ecode, name_ra, ra_class, matched, match_method, note |
| ons_lad_dec2011_gss_names_codes_england.csv | 29,171 | d6110ec7d5a93fdd | frozen GSS reference, 353 rows |

## Caveats

- GSS codes are the December 2011 vintage; 2010-11 settlement names are
  mapped onto that vintage. No 2010-11 authority in either source failed
  to map except the non-LAD bodies listed above.
- The crosswalk is frozen: any later analysis must read this CSV, not
  re-derive name matches. If ONS eventually publishes a 2010 names-and-
  codes file, it can be added as a check column without changing the keys.

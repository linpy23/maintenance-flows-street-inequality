# manifest.md — LAD centroids (ONS-derived) for Conley spatial standard errors

Retrieved/derived: 2026-11-16. Scripts: `scripts/acquire/uk_upgrade_download.py`
(service query), `scripts/acquire/uk_upgrade_counties_centroids.py` (county
supplement).

## Important acquisition finding

The task target "ONS Local Authority Districts (December 2011/2021)
Centroids CSV on the Open Geography Portal" **does not exist as a published
product**. Checked on 2026-11-16:

- geoportal.statistics.gov.uk search API: centroid datasets exist only for
  LSOA/MSOA/OA 2001/2011/2021, Workplace Zones, Enumeration Districts and
  postcode lookups — no LAD-level centroid dataset.
- ArcGIS Online search of the ONS org (ESMARspQHYMw9BZ9): 31 "Centroids"
  items, none for LADs; LAD items are boundaries (BFC/BFE/BGC/BSC/BUC) and
  names-and-codes only.
- data.gov.uk CKAN: package_show 404 for every LAD-centroid slug; no LAD
  centroid package exists.
- Wayback CDX of geoportal.statistics.gov.uk: no LAD centroid dataset page
  was ever archived.

Therefore centroids are **derived from the ONS-published LAD boundary
product itself** using the ArcGIS REST `returnCentroid` operation (the
service computes the centroid of each published polygon; equivalent to the
geometric centroid of the official boundary).

## Method

1. Service: ONS `Local_Authority_Districts_December_2011_GB_BFE_2022`
   FeatureServer (full-resolution GB boundaries, EPSG:4326 output).
   Query: `where=1=1, outFields=LAD11CD,LAD11NM, returnGeometry=false,
   returnCentroid=true, outSR=4326`.
2. Result: **380 LAD polygons** — England 326 (E06 56 unitary, E07 201
   district, E08 36 metropolitan district, E09 33 London borough), Scotland
   32, Wales 22. County councils (E10) are **not** part of the ONS LAD
   boundary product (upper-tier geography), so they are derived separately.
3. County supplement (27 English shire counties): population-weighted mean
   of constituent district centroids,
   centroid(county) = sum_d pop_d * centroid_d / sum_d pop_d,
   weights = mid-2008 district populations built from the IMD2010 LSOA
   denominators (32,482 LSOAs) and the IMD2010 LSOA file's POST-2009 LA
   names; district->county mapping from the ONS `LTLA17_UTLA17_EW_LU`
   lookup service (34 districts->counties unaffected by 2019+ reorganisation).
   All 326 IMD areas matched to LAD11 codes after a 15-entry name normalisation
   (e.g. "City of Bristol" -> "Bristol, City of").

## Files

| file | size (B) | sha256 (16) | content |
|---|---|---|---|
| service_metadata_lad_dec2011_gb_bfe.json | 9,333 | 138907dd32a504f8 | FeatureServer metadata |
| lad_dec2011_gb_bfe_centroids_raw.json | 50,433 | 4528b55061bd7a29 | raw query response, 380 features + provenance header |
| derived_LAD2011_GB_centroids_wgs84.csv | 15,933 | e4150f01f92310bc | 380 rows: LAD11CD, LAD11NM, longitude, latitude |
| LTLA17_UTLA17_EW_LU_lookup.json | 43,520 | 013685e00877c2ed | ONS district->county lookup (348 rows) |
| derived_England_LAD2011_plus_counties_centroids_wgs84.csv | 31,665 | 156bcbf862a1a9aa | 353 rows = 326 lower-tier + 27 derived counties; columns code,name,longitude,latitude,level,method |

## Verification

- Coordinate sanity: all 380 points inside 49.8-61.0 N, -8.5-2.1 E; zero
  outliers. Spot checks: Hartlepool (-1.2556, 54.6691), City of London
  (-0.0924, 51.5144), Aberdeen (-2.1736, 57.1558), Anglesey (-4.3743,
  53.2857).
- County outputs plausible: Kent (0.732, 51.260), Surrey (-0.428, 51.291),
  Devon (-3.676, 50.739), North Yorkshire (-1.333, 54.155).

## Caveats

- Lower-tier centroids are **geometric** centroids of full-resolution ONS
  boundaries. They are not ONS "population-weighted centroids" (ONS does not
  publish those at LAD level; its PWC products stop at LSOA/OA/MSOA).
  For Conley kernels of 50-200 km the distinction is immaterial, but the
  method should be stated in the SI.
- County centroids are derived (population-weighted mean of districts, mid-
  2008 weights). The LTLA17->UTLA17 mapping predates the 2019-2023
  reorganisations; for the 27 counties concerned it equals the 2010 structure.
- Vintage: December 2011 boundaries (contemporary with the 2010 baseline);
  E06/E07/E08/E09 codes join directly to the austerity panel's GSS codes.

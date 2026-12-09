# Austin — TRANSPORTATION_pw_street_condition_scores (layer 0)

## File
- `austin_condition.csv` — 28,032 rows, UTF-8 (no BOM), LF line endings, 9 columns
  (8 attributes + `WKT`).
- Row count matches the source service count (28,032).

## Columns
OBJECTID, SEGMENT_ID, FULL_STREET_NAME, GRADE, RIDE_COMFORT_INDEX,
INTL_ROUGHNESS_INDEX_AVG, PW_STREET_CONDITION_SCORES_ID, Shape__Length, WKT

## Key field spot checks
- **GRADE** (letter grade): missing 26 (0.09%).
  A 2,486 (8.87%), B 5,576 (19.89%), C 8,197 (29.24%), D 6,312 (22.52%), F 5,435 (19.39%).
- **RIDE_COMFORT_INDEX** (single): 0 missing; range 0.0–10.0; mean 4.927.
- **INTL_ROUGHNESS_INDEX_AVG** (integer, in/mi): 0 missing; range 0–2,982; mean 335.6.
- **WKT**: all 28,032 rows are `LINESTRING` in EPSG:4326 (lon lat), 0 empty.
  Sample: `LINESTRING (-97.7519199846089 30.2435317965402,-97.7507700362313 30.2429420495843)`

## Method
- REST query pagination: `where=1=1&outFields=*&returnGeometry=true&outSR=4326&f=geojson
  &resultRecordCount=2000&resultOffset={0,2000,...}` (15 pages), geometries converted to WKT.
- Downloaded via local proxy (127.0.0.1:7897).

## Source
`https://services.arcgis.com/0L95CJ0VTaxqcmED/arcgis/rest/services/TRANSPORTATION_pw_street_condition_scores/FeatureServer/0/query`

## Download time
2026-09-28 13:31–13:33 (UTC+8)

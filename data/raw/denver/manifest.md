# Denver — Denver Pavement Treatments (layer 428, ASSET_PAVEMENT_L)

## File
- `denver_treatments.csv` — 29,728 rows, UTF-8 (no BOM), LF line endings, 32 columns
  (31 attributes + `WKT`).
- Row count matches the source service count (29,728).

## Columns
OBJECTID, MASTER_ID, GIS_FULLNAME, FROMNAME, TONAME, VOLCLASS, LRSBGN, NEW_dTims_ID,
PavementClassification, Jurisdiction, Maintenance, Lane_Miles, Committed_Year, CCD_Treatment,
YR_LSTWK, MORATORIUM_THRU, MORATORIUM_THRU_YEAR, SMDWorkOrder, SMDCrew, AsphaltType,
AsphaltOverlayDepth, TreatmentComment, CartegraphID, created_user, created_date,
last_edited_user, last_edited_date, GlobalID, Retired, EstimatedOCR, Shape__Length, WKT

## Key field spot checks
- **EstimatedOCR** (string): missing 5,824 (19.59%).
  Fair 10,060 (33.84%), Good 8,197 (27.57%), Excellent 1,736 (5.84%), Poor 1,728 (5.81%),
  Failed 1,287 (4.33%), Very Poor 896 (3.01%).
- **Committed_Year** (small int): missing 12,626 (42.46%). Observed range 2017–2031.
  Top values: 2026 → 1,956 (6.58%), 2030 → 1,876 (6.31%), 2029 → 1,816 (6.11%),
  2027 → 1,612 (5.42%), 2031 → 1,600 (5.38%), 2028 → 1,302 (4.38%), 2024 → 1,245 (4.19%),
  2025 → 1,218 (4.10%).
- **VOLCLASS** (functional class): LOCAL 20,302 (68.29%), ARTERIAL 4,950 (16.65%),
  COLLECTOR 4,453 (14.98%), OUTSIDECCD 21 (0.07%); 2 missing (0.01%).
- **WKT**: all 29,728 rows are `LINESTRING` in EPSG:4326 (lon lat), 0 empty.
  Sample: `LINESTRING (-104.774363373863 39.8018949806176,-104.774344454298 39.8037142012546)`

## Method
- REST query pagination: `where=1=1&outFields=*&returnGeometry=true&outSR=4326&f=geojson
  &resultRecordCount=2000&resultOffset={0,2000,...}` (15 pages), geometries converted to WKT.
- Date fields (MORATORIUM_THRU, created_date, last_edited_date, Retired) were converted
  from ArcGIS epoch milliseconds (UTC) to `YYYY-MM-DD` (UTC).
- Downloaded via local proxy (127.0.0.1:7897).

## Source
`https://services1.arcgis.com/zdB7qR0BtYrg0Xpl/arcgis/rest/services/Denver_Pavement_Treatments/FeatureServer/428/query`

## Download time
2026-09-28 13:30–13:31 (UTC+8)

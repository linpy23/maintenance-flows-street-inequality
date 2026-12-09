# Seattle — Seattle Streets

## File
- `seattle_streets.csv` — 23,888 rows, UTF-8 (no BOM), LF line endings, 54 columns (53 attributes + `WKT`).
- Row count matches the source service count (23,888).

## Columns
OBJECTID, COMPKEY, UNITID, UNITID2, UNITIDSORT, UNITDESC, STNAME_ORD, ONSTREET, STATUS,
PRIMARYDISTRICTCD, SECONDARYDISTRICTCD, OVERRIDEYN, XSTRLO, XSTRHI, ARTCLASS, ARTDESCRIPT,
OWNER, BLOCKNBR, SPEEDLIMIT, SEGDIR, ONEWAY, ONEWAYDIR, FLOW, SEGLENGTH, SURFACEWIDTH,
SURFACETYPE_1, SURFACEDATE_1, SURFACETYPE_2, SURFACEDATE_2, INTRLO, DIRLO, INTKEYLO, INTRHI,
DIRHI, INTKEYHI, GIS_MID_X, GIS_MID_Y, SE_ANNO_CAD_DATA, SGNDBKROUTE, NGHBRHDGRNWY,
NATIONHWYSYS, STREETTYPE, MJTRK_STR_FLAG, PVMTCONDINDX1, PVMTCONDINDX2, TRANCLASS,
TRANDESCRIPT, OVERRIDECOMMENT, BLOCK_URL, SLOPE_PCT, PVMTCATEGORY, PARKBOULEVARD,
Shape__Length, WKT

## Key field spot checks
- **PVMTCONDINDX1** (PCI 0–100): 5 missing (0.02%). Value 0: 4,420 rows (18.50%) — plausibly
  "no condition data" coded as 0. Non-zero values (19,463 rows) range 1–100; top values:
  100 → 718 (3.01%), 83 → 393 (1.65%), 69 → 365 (1.53%), 84 → 359 (1.50%).
- **PVMTCONDINDX2**: 5 missing (0.02%). Value 0: 23,201 (97.12%); non-zero (682 rows)
  ranges 3–100 (e.g. 98 → 41, 100 → 38, 91 → 34).
- **ARTCLASS** (functional class): 0 → 16,985 (71.10%), 1 → 2,238 (9.37%), 2 → 2,470
  (10.34%), 3 → 1,891 (7.92%), 4 → 38 (0.16%), 5 → 260 (1.09%), 9 → 1; 5 missing (0.02%).
- **WKT**: all 23,888 rows are `LINESTRING` in EPSG:4326 (lon lat), 0 empty.
  Sample: `LINESTRING (-122.33428108231 47.6025553296177,-122.334934565995 47.6032685577635)`

## Method
- Attributes: ArcGIS Hub download API CSV export (kept as-is, readable date strings).
  Note: the hub CSV export contains **no geometry** (only midpoint GIS_MID_X/Y and
  Shape__Length), so geometry was fetched separately from the REST endpoint.
- Geometry: REST query, `where=1=1&outFields=OBJECTID&returnGeometry=true&outSR=4326
  &f=geojson&resultRecordCount=2000&resultOffset={0,2000,...}` (12 pages), converted to
  WKT text, joined to the hub CSV on OBJECTID (0 unmatched).
- Downloaded via local proxy (127.0.0.1:7897).

## Sources
- Hub item: https://data-seattlecitygis.opendata.arcgis.com/datasets/.../about (item id `f91318f1cc43489fb0e7aca2fde22899`)
- Attributes: `https://data-seattlecitygis.opendata.arcgis.com/api/download/v1/items/f91318f1cc43489fb0e7aca2fde22899/csv?layers=0` (302 → Azure presigned URL)
- Geometry: `https://services.arcgis.com/ZOyb2t4B0UYuYNYH/arcgis/rest/services/Seattle_Streets_1/FeatureServer/0/query`

## Download time
2026-09-28 13:20–13:30 (UTC+8)

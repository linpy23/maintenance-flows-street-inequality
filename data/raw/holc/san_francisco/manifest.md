# Manifest: San Francisco, CA

## Source
- Project: Mapping Inequality - Redlining in New Deal America
  (University of Richmond Digital Scholarship Lab, Virginia Tech, University of Maryland, Johns Hopkins University)
- Download page: https://dsl.richmond.edu/panorama/redlining/data/
- Project page: https://dsl.richmond.edu/panorama/redlining/
- Per-city GeoJSON URL pattern: https://dsl.richmond.edu/panorama/redlining/static/citiesData/{city_id}/geojson.json
- CityID (dirName) rule: state abbreviation + city name + survey year, non-alphanumeric characters removed (e.g. San Francisco 1937 -> CASanFrancisco1937; Austin's undated survey -> TXAustin19xx).
- Shapefile status: the official shapefile downloads were removed in the 2023 site revamp (legacy /static/downloads/shapefile(s)/ paths now return the site's SPA fallback page and the Wayback Machine only ever archived two unrelated cities).  The shapefiles in this folder were therefore generated from the official GeoJSON by scripts/acquire/holc_download.py with geometry and attributes unchanged; MultiPolygon features are split into individual Polygon records (shapefile format cannot hold multiple outer rings per record).
- License: Creative Commons Attribution-NonCommercial-ShareAlike 4.0 International (CC BY-NC-SA 4.0)
- Downloaded: 2026-10-17T17:37:23+08:00 (local time) / 2026-10-17T09:37:23+00:00 (UTC)
- Proxy used: http://127.0.0.1:7897

## Files

| file | format | records/features | size (bytes) |
|------|--------|------------------|--------------|
| CASanFrancisco1937.geojson | GeoJSON | 98 | 136480 |
| CASanFrancisco1937.shp | shapefile | 119 | 80348 |
| CASanFrancisco1937.shx | shapefile | - | 1052 |
| CASanFrancisco1937.dbf | shapefile | - | 33380 |
| CASanFrancisco1937.prj | shapefile | - | 131 |
| CASanFrancisco1937.cpg | shapefile | - | 5 |

## 1. San Francisco (CASanFrancisco1937)

- State: CA; survey year: 1937
- Polygon bounds (survey polygon extent): SW [-122.51085, 37.70801] - NE [-122.36268, 37.80868] (lon, lat)
- Coverage: 1937 HOLC survey of San Francisco. Polygons cover the pre-war built-up city: roughly the north-eastern urban core from the Richmond / Presidio area in the north-west to Bayview and Visitation Valley in the south-east (about 37.71-37.81N, 122.51-122.36W).
- GeoJSON features: 98
- Grade distribution: A=13, B=36, C=31, D=17, E=0, ungraded=1
- Note: grades are per HOLC area (feature).  The shapefile splits MultiPolygon features into individual polygon records, so record-level grade counts in the DBF are higher than these feature counts.
- Fields (GeoJSON properties): area_id, city_id, grade, fill, label, name, category_id, sheets, area, bounds, label_coords, residential, commercial, industrial
- Fields (shapefile DBF): area_id, city_id, grade, label, name, cat_id, resid, commercial, industrial, fill, sheets, area (DBF field names are capped at 10 bytes: cat_id = category_id, resid = residential; bounds and label_coords are GeoJSON-only)
- Note on fields: the per-city GeoJSON does not carry the city/state/category string columns of the site's master mappinginequality.json; city and state are identified by the file's CityID and city_id, and category_id maps to: 1=Best (grade A); 2=Still Desirable (grade B); 3=Definitely Declining (grade C); 4=Hazardous (grade D); 276=Industrial and Commercial (ungraded).
- CRS: WGS 84 geographic (EPSG:4326), unprojected lon/lat
- Source URL: https://dsl.richmond.edu/panorama/redlining/static/citiesData/CASanFrancisco1937/geojson.json

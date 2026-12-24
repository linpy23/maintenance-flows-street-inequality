# Manifest: Pittsburgh, PA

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
| PAPittsburgh1937.geojson | GeoJSON | 116 | 186796 |
| PAPittsburgh1937.shp | shapefile | 140 | 118784 |
| PAPittsburgh1937.shx | shapefile | - | 1220 |
| PAPittsburgh1937.dbf | shapefile | - | 39197 |
| PAPittsburgh1937.prj | shapefile | - | 131 |
| PAPittsburgh1937.cpg | shapefile | - | 5 |

## 1. Pittsburgh (PAPittsburgh1937)

- State: PA; survey year: 1937
- Polygon bounds (survey polygon extent): SW [-80.23442, 40.35722] - NE [-79.83460, 40.60678] (lon, lat)
- Coverage: 1937 HOLC survey of Pittsburgh, covering the city and the immediately adjacent developed areas along the rivers (about 40.36-40.61N, 80.23-79.83W).
- GeoJSON features: 116
- Grade distribution: A=11, B=27, C=42, D=34, E=0, ungraded=2
- Note: grades are per HOLC area (feature).  The shapefile splits MultiPolygon features into individual polygon records, so record-level grade counts in the DBF are higher than these feature counts.
- Fields (GeoJSON properties): area_id, city_id, grade, fill, label, name, category_id, sheets, area, bounds, label_coords, residential, commercial, industrial
- Fields (shapefile DBF): area_id, city_id, grade, label, name, cat_id, resid, commercial, industrial, fill, sheets, area (DBF field names are capped at 10 bytes: cat_id = category_id, resid = residential; bounds and label_coords are GeoJSON-only)
- Note on fields: the per-city GeoJSON does not carry the city/state/category string columns of the site's master mappinginequality.json; city and state are identified by the file's CityID and city_id, and category_id maps to: 1=Best (grade A); 2=Still Desirable (grade B); 3=Definitely Declining (grade C); 4=Hazardous (grade D); 276=Industrial and Commercial (ungraded).
- CRS: WGS 84 geographic (EPSG:4326), unprojected lon/lat
- Source URL: https://dsl.richmond.edu/panorama/redlining/static/citiesData/PAPittsburgh1937/geojson.json

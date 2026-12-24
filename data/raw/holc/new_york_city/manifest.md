# Manifest: New York City, NY (five borough surveys)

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
| NYBronx1938.geojson | GeoJSON | 46 | 70711 |
| NYBronx1938.shp | shapefile | 52 | 44396 |
| NYBronx1938.shx | shapefile | - | 516 |
| NYBronx1938.dbf | shapefile | - | 14821 |
| NYBronx1938.prj | shapefile | - | 131 |
| NYBronx1938.cpg | shapefile | - | 5 |
| NYBrooklyn1938.geojson | GeoJSON | 67 | 101618 |
| NYBrooklyn1938.shp | shapefile | 94 | 64592 |
| NYBrooklyn1938.shx | shapefile | - | 852 |
| NYBrooklyn1938.dbf | shapefile | - | 26455 |
| NYBrooklyn1938.prj | shapefile | - | 131 |
| NYBrooklyn1938.cpg | shapefile | - | 5 |
| NYManhattan1937.geojson | GeoJSON | 54 | 56759 |
| NYManhattan1937.shp | shapefile | 59 | 31728 |
| NYManhattan1937.shx | shapefile | - | 572 |
| NYManhattan1937.dbf | shapefile | - | 16760 |
| NYManhattan1937.prj | shapefile | - | 131 |
| NYManhattan1937.cpg | shapefile | - | 5 |
| NYQueens1938.geojson | GeoJSON | 169 | 277910 |
| NYQueens1938.shp | shapefile | 231 | 178852 |
| NYQueens1938.shx | shapefile | - | 1948 |
| NYQueens1938.dbf | shapefile | - | 64404 |
| NYQueens1938.prj | shapefile | - | 131 |
| NYQueens1938.cpg | shapefile | - | 5 |
| NYStatenIsland1940.geojson | GeoJSON | 67 | 72084 |
| NYStatenIsland1940.shp | shapefile | 79 | 40252 |
| NYStatenIsland1940.shx | shapefile | - | 732 |
| NYStatenIsland1940.dbf | shapefile | - | 22300 |
| NYStatenIsland1940.prj | shapefile | - | 131 |
| NYStatenIsland1940.cpg | shapefile | - | 5 |

## 1. Bronx (NYBronx1938)

- State: NY; survey year: 1938
- Polygon bounds (survey polygon extent): SW [-73.93316, 40.79781] - NE [-73.78127, 40.91325] (lon, lat)
- Coverage: 1938 HOLC survey of the Bronx, covering the developed central/western portion of the borough (about 40.80-40.91N, 73.93-73.78W).
- GeoJSON features: 46
- Grade distribution: A=2, B=11, C=23, D=7, E=1, ungraded=2
- Note: grades are per HOLC area (feature).  The shapefile splits MultiPolygon features into individual polygon records, so record-level grade counts in the DBF are higher than these feature counts.
- Fields (GeoJSON properties): area_id, city_id, grade, fill, label, name, category_id, sheets, area, bounds, label_coords, residential, commercial, industrial
- Fields (shapefile DBF): area_id, city_id, grade, label, name, cat_id, resid, commercial, industrial, fill, sheets, area (DBF field names are capped at 10 bytes: cat_id = category_id, resid = residential; bounds and label_coords are GeoJSON-only)
- Note on fields: the per-city GeoJSON does not carry the city/state/category string columns of the site's master mappinginequality.json; city and state are identified by the file's CityID and city_id, and category_id maps to: 1=Best (grade A); 2=Still Desirable (grade B); 3=Definitely Declining (grade C); 4=Hazardous (grade D); 276=Industrial and Commercial (ungraded).
- CRS: WGS 84 geographic (EPSG:4326), unprojected lon/lat
- Source URL: https://dsl.richmond.edu/panorama/redlining/static/citiesData/NYBronx1938/geojson.json

## 2. Brooklyn (NYBrooklyn1938)

- State: NY; survey year: 1938
- Polygon bounds (survey polygon extent): SW [-74.04091, 40.57099] - NE [-73.85664, 40.73925] (lon, lat)
- Coverage: 1938 HOLC survey of Brooklyn, covering the built-up western portion of the borough (about 40.57-40.74N, 74.04-73.86W).
- GeoJSON features: 67
- Grade distribution: A=1, B=17, C=25, D=23, E=0, ungraded=1
- Note: grades are per HOLC area (feature).  The shapefile splits MultiPolygon features into individual polygon records, so record-level grade counts in the DBF are higher than these feature counts.
- Fields (GeoJSON properties): area_id, city_id, grade, fill, label, name, category_id, sheets, area, bounds, label_coords, residential, commercial, industrial
- Fields (shapefile DBF): area_id, city_id, grade, label, name, cat_id, resid, commercial, industrial, fill, sheets, area (DBF field names are capped at 10 bytes: cat_id = category_id, resid = residential; bounds and label_coords are GeoJSON-only)
- Note on fields: the per-city GeoJSON does not carry the city/state/category string columns of the site's master mappinginequality.json; city and state are identified by the file's CityID and city_id, and category_id maps to: 1=Best (grade A); 2=Still Desirable (grade B); 3=Definitely Declining (grade C); 4=Hazardous (grade D); 276=Industrial and Commercial (ungraded).
- CRS: WGS 84 geographic (EPSG:4326), unprojected lon/lat
- Source URL: https://dsl.richmond.edu/panorama/redlining/static/citiesData/NYBrooklyn1938/geojson.json

## 3. Manhattan (NYManhattan1937)

- State: NY; survey year: 1937
- Polygon bounds (survey polygon extent): SW [-74.01769, 40.70047] - NE [-73.90724, 40.87872] (lon, lat)
- Coverage: 1937 HOLC survey of Manhattan, covering most of the island except the far southern tip (about 40.70-40.88N, 74.02-73.91W).
- GeoJSON features: 54
- Grade distribution: A=8, B=12, C=6, D=27, E=0, ungraded=1
- Note: grades are per HOLC area (feature).  The shapefile splits MultiPolygon features into individual polygon records, so record-level grade counts in the DBF are higher than these feature counts.
- Fields (GeoJSON properties): area_id, city_id, grade, fill, label, name, category_id, sheets, area, bounds, label_coords, residential, commercial, industrial
- Fields (shapefile DBF): area_id, city_id, grade, label, name, cat_id, resid, commercial, industrial, fill, sheets, area (DBF field names are capped at 10 bytes: cat_id = category_id, resid = residential; bounds and label_coords are GeoJSON-only)
- Note on fields: the per-city GeoJSON does not carry the city/state/category string columns of the site's master mappinginequality.json; city and state are identified by the file's CityID and city_id, and category_id maps to: 1=Best (grade A); 2=Still Desirable (grade B); 3=Definitely Declining (grade C); 4=Hazardous (grade D); 276=Industrial and Commercial (ungraded).
- CRS: WGS 84 geographic (EPSG:4326), unprojected lon/lat
- Source URL: https://dsl.richmond.edu/panorama/redlining/static/citiesData/NYManhattan1937/geojson.json

## 4. Queens (NYQueens1938)

- State: NY; survey year: 1938
- Polygon bounds (survey polygon extent): SW [-73.96187, 40.56741] - NE [-73.69995, 40.80224] (lon, lat)
- Coverage: 1938 HOLC survey of Queens, covering the developed western/central portion of the borough (about 40.57-40.80N, 73.96-73.70W).
- GeoJSON features: 169
- Grade distribution: A=1, B=17, C=111, D=39, E=0, ungraded=1
- Note: grades are per HOLC area (feature).  The shapefile splits MultiPolygon features into individual polygon records, so record-level grade counts in the DBF are higher than these feature counts.
- Fields (GeoJSON properties): area_id, city_id, grade, fill, label, name, category_id, sheets, area, bounds, label_coords, residential, commercial, industrial
- Fields (shapefile DBF): area_id, city_id, grade, label, name, cat_id, resid, commercial, industrial, fill, sheets, area (DBF field names are capped at 10 bytes: cat_id = category_id, resid = residential; bounds and label_coords are GeoJSON-only)
- Note on fields: the per-city GeoJSON does not carry the city/state/category string columns of the site's master mappinginequality.json; city and state are identified by the file's CityID and city_id, and category_id maps to: 1=Best (grade A); 2=Still Desirable (grade B); 3=Definitely Declining (grade C); 4=Hazardous (grade D); 276=Industrial and Commercial (ungraded).
- CRS: WGS 84 geographic (EPSG:4326), unprojected lon/lat
- Source URL: https://dsl.richmond.edu/panorama/redlining/static/citiesData/NYQueens1938/geojson.json

## 5. Staten Island (NYStatenIsland1940)

- State: NY; survey year: 1940
- Polygon bounds (survey polygon extent): SW [-74.25518, 40.49942] - NE [-74.05675, 40.64851] (lon, lat)
- Coverage: 1940 HOLC survey of Staten Island, covering the north-eastern developed portion of the borough (about 40.50-40.65N, 74.26-74.06W).
- GeoJSON features: 67
- Grade distribution: A=4, B=15, C=24, D=23, E=0, ungraded=1
- Note: grades are per HOLC area (feature).  The shapefile splits MultiPolygon features into individual polygon records, so record-level grade counts in the DBF are higher than these feature counts.
- Fields (GeoJSON properties): area_id, city_id, grade, fill, label, name, category_id, sheets, area, bounds, label_coords, residential, commercial, industrial
- Fields (shapefile DBF): area_id, city_id, grade, label, name, cat_id, resid, commercial, industrial, fill, sheets, area (DBF field names are capped at 10 bytes: cat_id = category_id, resid = residential; bounds and label_coords are GeoJSON-only)
- Note on fields: the per-city GeoJSON does not carry the city/state/category string columns of the site's master mappinginequality.json; city and state are identified by the file's CityID and city_id, and category_id maps to: 1=Best (grade A); 2=Still Desirable (grade B); 3=Definitely Declining (grade C); 4=Hazardous (grade D); 276=Industrial and Commercial (ungraded).
- CRS: WGS 84 geographic (EPSG:4326), unprojected lon/lat
- Source URL: https://dsl.richmond.edu/panorama/redlining/static/citiesData/NYStatenIsland1940/geojson.json

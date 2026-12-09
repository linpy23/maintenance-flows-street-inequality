# Traffic Accidents (Offenses) — City and County of Denver — manifest

- City: denver
- Source: https://www.arcgis.com/home/item.html?id=db00bd99ea534d8987e0913a191ebe19
- Download URL: https://services1.arcgis.com/zdB7qR0BtYrg0Xpl/arcgis/rest/services/ODC_CRIME_TRAFFICACCIDENTS5YR_P/FeatureServer/325/query?where=1%3D1&outFields=*&returnGeometry=false&f=json&resultOffset={offset}&resultRecordCount={page}
- Local file: denver_traffic_accidents.csv (142.7 MB, 293,334 rows)
- Downloaded at (UTC): 2026-10-17T09:39:01+00:00
- Download method: curl through local proxy http://127.0.0.1:7897

## Key fields

- Rows: 293,334
- Coordinates: `geo_lat`, `geo_lon` (missing 11,641 of 293,334 rows, 3.97%)
- Time field: `first_occurrence_date` (parsed 293,334 values; range 2013-01-01 .. 2026-10-15)
- Severity-ish field: `top_traffic_accident_offense`
- Record id: `incident_id`

## All columns

```
object_id
incident_id
offense_id
offense_code
offense_code_extension
top_traffic_accident_offense
first_occurrence_date
last_occurrence_date
reported_date
incident_address
geo_x
geo_y
geo_lon
geo_lat
district_id
precinct_id
neighborhood_id
bicycle_ind
pedestrian_ind
HARMFUL_EVENT_SEQ_1
HARMFUL_EVENT_SEQ_2
HARMFUL_EVENT_SEQ_3
road_location
ROAD_DESCRIPTION
ROAD_CONTOUR
ROAD_CONDITION
LIGHT_CONDITION
TU1_VEHICLE_TYPE
TU1_TRAVEL_DIRECTION
TU1_VEHICLE_MOVEMENT
TU1_DRIVER_ACTION
TU1_DRIVER_HUMANCONTRIBFACTOR
TU1_PEDESTRIAN_ACTION
TU2_VEHICLE_TYPE
TU2_TRAVEL_DIRECTION
TU2_VEHICLE_MOVEMENT
TU2_DRIVER_ACTION
TU2_DRIVER_HUMANCONTRIBFACTOR
TU2_PEDESTRIAN_ACTION
SERIOUSLY_INJURED
FATALITIES
FATALITY_MODE_1
FATALITY_MODE_2
SERIOUSLY_INJURED_MODE_1
SERIOUSLY_INJURED_MODE_2
POINT_X
POINT_Y
```

## Notes

Successor of Socrata dataset cpfw-cznk. 5-year rolling window. SERIOUSLY_INJURED / FATALITIES columns carry severity counts. Download method: ArcGIS REST JSON paging (147 pages x 2000).

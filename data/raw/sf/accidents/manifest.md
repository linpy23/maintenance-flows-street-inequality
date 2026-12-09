# Traffic Crashes Resulting in Injury — manifest

- City: sf
- Source: https://data.sf.gov/d/ubvf-ztfx
- Download URL: https://data.sf.gov/api/views/ubvf-ztfx/rows.csv?accessType=DOWNLOAD
- Local file: sf_traffic_crashes_injury.csv (58.0 MB, 66,384 rows)
- Downloaded at (UTC): 2026-10-17T09:20:15+00:00
- Download method: curl through local proxy http://127.0.0.1:7897

## Key fields

- Rows: 66,384
- Coordinates: `tb_latitude`, `tb_longitude` (missing 205 of 66,384 rows, 0.31%)
- Time field: `collision_datetime` (parsed 66,384 values; range 2005-01-01 .. 2026-08-31)
- Severity-ish field: `collision_severity`
- Record id: `unique_id`

## All columns

```
unique_id
cnn_intrsctn_fkey
cnn_sgmt_fkey
case_id_pkey
tb_latitude
tb_longitude
geocode_source
geocode_location
collision_datetime
collision_date
collision_time
accident_year
month
day_of_week
time_cat
juris
officer_id
reporting_district
beat_number
primary_rd
secondary_rd
distance
direction
weather_1
weather_2
collision_severity
type_of_collision
mviw
ped_action
road_surface
road_cond_1
road_cond_2
lighting
control_device
intersection
vz_pcf_code
vz_pcf_group
vz_pcf_description
vz_pcf_link
number_killed
number_injured
street_view
dph_col_grp
dph_col_grp_description
party_at_fault
party1_type
party1_dir_of_travel
party1_move_pre_acc
party2_type
party2_dir_of_travel
party2_move_pre_acc
point
data_as_of
data_updated_at
data_loaded_at
analysis_neighborhood
supervisor_district
police_district
Current Police Districts
Current Supervisor Districts
Analysis Neighborhoods
Neighborhoods
SF Find Neighborhoods
```

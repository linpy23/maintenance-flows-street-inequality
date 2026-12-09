# Austin Crash Report Data - Crash Level Records — manifest

- City: austin
- Source: https://data.austintexas.gov/d/y2wy-tgr5
- Download URL: https://data.austintexas.gov/api/views/y2wy-tgr5/rows.csv?accessType=DOWNLOAD
- Local file: austin_crash_level_records.csv (81.4 MB, 234,468 rows)
- Downloaded at (UTC): 2026-10-17T09:21:19+00:00
- Download method: curl through local proxy http://127.0.0.1:7897

## Key fields

- Rows: 234,468
- Coordinates: `latitude`, `longitude` (missing 1,861 of 234,468 rows, 0.79%)
- Time field: `Crash timestamp (US/Central)` (parsed 234,468 values; range 2010-01-01 .. 2026-10-02)
- Severity-ish field: `crash_sev_id`

## All columns

```
ID
Crash ID
crash_fatal_fl
case_id
rpt_block_num
rpt_street_name
rpt_street_sfx
crash_speed_limit
road_constr_zone_fl
latitude
longitude
crash_sev_id
sus_serious_injry_cnt
nonincap_injry_cnt
poss_injry_cnt
non_injry_cnt
unkn_injry_cnt
tot_injry_cnt
death_cnt
units_involved
point
motor_vehicle_death_count
motor_vehicle_serious_injury_count
bicycle_death_count
bicycle_serious_injury_count
pedestrian_death_count
pedestrian_serious_injury_count
motorcycle_death_count
motorcycle_serious_injury_count
other_death_count
other_serious_injury_count
onsys_fl
private_dr_fl
micromobility_serious_injury_count
micromobility_death_count
Crash timestamp (US/Central)
Crash timestamp
Is deleted
Is temporary record
Law enforcement fatality count
Reported street prefix
Estimated Maximum Comprehensive Cost
Estimated Total Comprehensive Cost
Location ID
Location group
Address
Collision type
```

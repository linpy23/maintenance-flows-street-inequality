# NYC 开放数据下载清单

- 下载日期：2026-09-28 13:34–13:39（本地时间，UTC+8）
- 数据源：data.cityofnewyork.us（Socrata API），经本机代理（http://127.0.0.1:7897）访问
- 文件格式：UTF-8 CSV，逗号分隔，字段内换行与逗号按 RFC 4180 引号包裹
- 几何字段：Socrata CSV 导出直接输出 WKT 文本（如 MULTILINESTRING (...)），已按文本列保存，无需二次转换
- 下载方式：$limit=50000 分页 + $order=:id，逐页校验；各文件最终行数与 API count(*) 核对一致

## 1. nyc_ratings.csv — 道路路面评级（Street Pavement Ratings，数据集 6yyb-pb25）

- 行数：519,413；大小：131.3 MiB（137,683,275 字节）
- 来源 URL：https://data.cityofnewyork.us/resource/6yyb-pb25.csv?$limit=50000&$offset=N&$order=:id
- 列名（13 列）：the_geom, oftcode, boroughname, onstreetna, fromstreet, tostreetna, ismultipass, direction, road_type, systemrating, nonratingreason, inspection, locationgeometry_stlength
- the_geom：519,413 行全部非空，均为 MULTILINESTRING WKT
- systemrating 区间分布：0 分 73,089；1–2 分 704；2–3 分 2,871；3–4 分 9,222；4–5 分 21,111；5–6 分 42,550；6–7 分 66,412；7–8 分 60,423；8–9 分 53,404；9–10 分 136,411；10 分 53,216。取值带两位小数（如 9.93 有 45,256 行）
- 评级年份（inspection 字段取年份）：2018 年 60,585；2019 年 72,947；2020 年 47,664；2021 年 65,093；2022 年 74,192；2023 年 63,794；2024 年 54,113；2025 年 47,116；2026 年 33,840；另有 68 行落在 2006–2017 年（历史残留）
- road_type：空值 474,350；Main 42,282；Service 2,700；UnderPass 59；OverPass 22
- boroughname：Queens 195,023；Brooklyn 133,430；Bronx 73,063；Staten Island 69,849；Manhattan 47,990；空值 58

## 2. nyc_capital_reconstruction.csv — 资本重建项目街区版（jvk9-k4re）

- 行数：0；大小：337 字节（仅表头）
- 来源 URL：https://data.cityofnewyork.us/resource/jvk9-k4re.csv
- 说明：源数据集当前为空表。API count(*) 返回 0，CSV 仅表头，JSON 查询亦为空；数据集更新时间戳为 2026-08 前后，但行数据已被清空，疑似 DOT 调整发布流程。项目成本字段 projectcos 无法从本数据集获取，改由路口版补充（见第 3 节）
- 列名（27 列）：the_geom, projectid, projtitle, fmsid, fmsagencyi, leadagency, managingag, projectdes, projecttyp, projectt_1, projectsta, constructi, designstar, construc_2, currentfun, projectcos, overallsco, otherscope, projectjus, onstreetna, fromstreet, tostreetna, boroughnam, oftcode, location_1, designfy, safetyscop

## 3. nyc_capital_reconstruction_intersection.csv — 资本重建项目路口版（97nd-ff3i，补充下载）

- 行数：7,888；大小：4.1 MiB（4,297,499 字节）
- 来源 URL：https://data.cityofnewyork.us/resource/97nd-ff3i.csv?$limit=50000&$offset=N&$order=:id
- 列名（30 列）：the_geom, projectid, projtitle, fmsid, fmsagencyi, leadagency, managingag, projectdes, projecttyp, projectt_1, projectsta, constructi, designstar, construc_2, currentfun, projectcos, overallsco, safetyscop, otherscope, projectjus, onstreetna, fromstreet, tostreetna, boroughnam, oftcode, designfy, latitude, longitude, x, y
- 成本字段 projectcos：非空 7,888（100%）；最小值 0，最大值 83,161,910 美元，合计约 508.7 亿美元，共 449 个不同取值
- designfy（设计财年）：0（未标注）6,447 行，其余分布在 2001–2019 年

## 4. nyc_resurfacing.csv — 街道重铺计划（Street Resurfacing Schedule，xnfm-u3k5）

- 行数：330,090；大小：93.1 MiB（97,624,192 字节）
- 来源 URL：https://data.cityofnewyork.us/resource/xnfm-u3k5.csv?$where=date>=%272018-01-01T00:00:00%27&$limit=50000&$offset=N&$order=:id
- 说明：筛选条件为 date >= 2018-01-01；数据集最早日期是 2019-11-04，筛选未截掉任何行，实际为全量
- 列名（16 列）：workscheduleprojectlocationid, boroughname, day, date, onstreetname, fromstreetname, tostreetname, communityboard, area, worktype, crewtype, shifttype, oftcode, location_segment_id, location_wkt, location_node_id
- 几何：location_wkt 列本身就是 WKT 文本，非空 329,802 / 330,090（99.9%）
- 年份分布（date 字段）：2019 年 3,736；2020 年 54,633；2021 年 60,416；2022 年 47,816；2023 年 45,131；2024 年 42,829；2025 年 40,399；2026 年 35,130（含未来排期，最远 2026-10-09）
- worktype：PAVING 171,199；MILLING 158,891
- boroughname：BROOKLYN 107,086；QUEENS 90,193；STATEN ISLAND 52,179；MANHATTAN 45,812；BRONX 34,757；CITYWIDE 63

## 5. nyc_cscl_fcc.csv — 街道中心线标识与功能分级（CSCL，inkn-q76z）

- 行数：122,311；大小：5.8 MiB（6,122,943 字节）
- 来源 URL：https://data.cityofnewyork.us/resource/inkn-q76z.csv?$select=physicalid,objectid,fcc,rw_type,boroughcode,street_name,full_street_name&$limit=50000&$offset=N&$order=:id
- 列名（7 列）：physicalid, objectid, fcc, rw_type, boroughcode, street_name, full_street_name
- 注意：fcc 列几乎全空（仅 8 行非空），源数据的功能分级实际由 rw_type 表达
- rw_type 分布：1（street）99,359；6 5,989；2 4,127；10 3,836；9 3,570；3 3,367；8 809；14 425；13 304；7 246；4 171；5 100；12 8
- boroughcode：1（Manhattan）14,107；2（Bronx）18,580；3（Brooklyn）27,675；4（Queens）45,235；5（Staten Island）16,714

## 6. nyc_311_sample.csv — 311 道路类投诉 2022 年子集（erm2-nwe9）

- 行数：224,430；大小：136.3 MiB（142,918,017 字节）
- 来源 URL：https://data.cityofnewyork.us/resource/erm2-nwe9.csv?$where=created_date>=%272022-01-01T00:00:00.000%27%20AND%20created_date<%272023-01-01T00:00:00.000%27%20AND%20complaint_type%20in(...)&$limit=50000&$offset=N&$order=:id
- 官方名称：311 Service Requests from 2020 to Present
- 列名（45 列）：unique_key, created_date, closed_date, agency, agency_name, complaint_type, descriptor, descriptor_2, location_type, incident_zip, incident_address, street_name, cross_street_1, cross_street_2, intersection_street_1, intersection_street_2, address_type, city, landmark, facility_type, status, due_date, resolution_description, resolution_action_updated_date, community_board, council_district, police_precinct, bbl, borough, x_coordinate_state_plane, y_coordinate_state_plane, open_data_channel_type, park_facility_name, park_borough, vehicle_type, taxi_company_borough, taxi_pick_up_location, bridge_highway_name, bridge_highway_direction, road_ramp, bridge_highway_segment, latitude, longitude, location
- complaint_type 分布：Street Condition 79,125；Street Light Condition 57,179；Traffic Signal Condition 42,232；Sidewalk Condition 22,227；Curb Condition 6,501；Street Sign - Damaged 5,051；Street Sign - Missing 4,240；Highway Condition 4,138；Street Sign - Dangling 3,619；Highway Sign - Damaged 118
- created_date 范围：2022-01-01T00:11:06 至 2022-12-31T23:52:00（完整自然年）
- borough：QUEENS 68,924；BROOKLYN 60,346；MANHATTAN 37,487；BRONX 37,440；STATEN ISLAND 19,526；Unspecified 707
- 注意：Pothole、Manhole Cover、Street Sweeping 在该数据集 2022 年为 0 行；Pothole 在 2019–2023 各年份均为 0（该类型不在此数据集内，已移出 311），故本子集未包含

## 7. nyc_capital_budget.csv — 资本预算（Capital Budget，46m8-77gv）

- 行数：16,491；大小：2.0 MiB（2,121,440 字节）
- 来源 URL：https://data.cityofnewyork.us/resource/46m8-77gv.csv
- 列名（11 列）：pub_date, proj_type, proj_type_name, budline, budline_title, funding, yr1_fy, year1_amt, year2_amt, year3_amt, year4_amt
- yr1_fy 分布：2019 年 1,925；2020 年 1,965；2021 年 1,913；2022 年 1,827；2023 年 1,757；2024 年 1,804；2025 年 1,705；2026 年 1,816；2027 年 1,779
- funding 分布：C 13,304；F 1,150；E 881；S 844；P 312
- year1_amt：最小值 0，最大值 5,687,739,970 美元，合计约 4,108.3 亿美元
- 道路相关 proj_type_name 行数：HIGHWAYS 1,431；HIGHWAY BRIDGES 1,239；TRAFFIC 261；WATERWAY BRIDGES 103

## 数据质量问题汇总

1. jvk9-k4re 为空表：街区版资本重建项目当前无数据，成本字段 projectcos 改由路口版 97nd-ff3i（7,888 行）提供
2. CSCL 的 fcc 列 99.99% 为空：功能分级请改用 rw_type
3. 311 数据集不含 Pothole 投诉（2019–2023 各年均无）：2022 年道路类子集由 Street Condition 等 10 类构成，共 224,430 行，低于 30 万行目标
4. 路面评级存在少量历史残留：inspection 年份有 68 行落在 2006–2017 年
5. 重铺计划含未来排期：date 字段最远到 2026-10-09
6. 全部文件 UTF-8 严格解码通过，无编码异常

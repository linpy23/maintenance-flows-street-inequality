# Pittsburgh 原始数据下载清单 (manifest)

下载时间：2026-09-28 13:30–13:40（UTC+8）
下载方式：curl / Python urllib，通过本机代理 `http://127.0.0.1:7897`
说明：本目录仅保存原始数据，未做任何分析或清洗；所有 CSV 均为 UTF-8 编码（无 BOM）。
几何字段以 WKT 文本列 `geometry_wkt` 保存，坐标参考系 EPSG:4326（WGS84）。

---

## 1. pgh_pavementpublic.csv（Pittsburgh 路面状况主数据源）

- 行数：19,683（含表头共 19,684 行）
- 大小：14,415,307 字节（约 13.7 MB）
- 列数：120（119 个属性字段 + geometry_wkt）
- 来源：City of Pittsburgh ArcGIS Hub（pghgishub-pittsburghpa.opendata.arcgis.com）"PavementPublic" 数据集
- FeatureService URL：https://services1.arcgis.com/YZCmUqbcsUpOKfj7/arcgis/rest/services/PavementPublic/FeatureServer/0
  - 服务名 "City of Pittsburgh Street Centerline"，图层 "Pavement"，geometryType esriGeometryPolyline，原生 SR 102729/2272（PA State Plane South），下载时以 outSR=4326 输出
- Hub 数据集页：https://pghgishub-pittsburghpa.opendata.arcgis.com/search?q=PavementPublic（数据集 id db12137760a64e86bc4ea74574c4dd30）
- 下载方式：query 端点分页，where=1=1，resultRecordCount=2000，resultOffset 0–18000 共 10 页（9×2000+1683=19683），服务端 maxRecordCount=2000
- 关键字段：
  - estimatedoci：OCI 估计值，0–100。有效 18,102 条，缺失 1,581 条（8.03%）。取值 0.0–100.0，均值 49.71；十分位数 [11, 21, 25, 31, 41, 62, 74, 82, 89, 100]
  - paser_score：PASER 评分，1–10。有效 16,110 条，缺失 3,573 条（18.15%）。分布：1:77, 2:395, 3:1613, 4:4263, 5:2946, 6:4257, 7:949, 8:51, 9:0, 10:1559
  - domi_class：道路等级。分布：Local 11,624 / Alley 3,521 / Collector 2,277 / Minor Arterial 1,166 / Private 518 / Principal Arterial 456 / Park Road 64 / Unknown 50 / Private Road 7
  - geometry_wkt：LINESTRING 19,677 条，MULTILINESTRING 6 条，缺失 0
- 列名清单（按表头顺序）：
  OBJECTID_1, objectid_2, objectid, length, streetcl_i, prefix, name, type, suffix, dir, streetname, alternaten, lleft, hleft, lrgt, hrgt, fromstreet, tostreet, zipl, zipr, mcdl, mcdr, owner, beltway, majorrd, no_lanes, cfcc, gdtlink, oneway, stcl_code, unique_id, route_no, std_rng, cltype, halfvac, cen20lt, cen20rg, zone_left, zone_right, hood_left, hood_right, dpw_zon_lt, dpw_zon_rt, fire_zn_lt, fire_zn_rt, ward_lt, ward_rg, nh_l, nh_r, council_lt, council_rt, vote_dt_lt, vote_dt_rt, class, paveddate, strtfromto, measurlgth, roadwidth, cdbg, roadclass, paveclass, segpavclas, segname, pghdb_sde_Pavement_len, uniqueidse, shape_leng, carteid, cen2010lt, cen2010rg, council201, council2_1, saltroute, saltrte, test, cwsaltrte, saltrtediv, retired, areasqft, rsroadclas, rsleft_not, rsright_no, rsft_penal, rstf_penal, rsfromutur, rstouturnr, rsleftno_l, rsrightno_, rsclass, created_user, created_date, last_edited_user, last_edited_date, sweep_left, sweep_right, estimatedoci, olddpw_div_l, olddpw_div_r, bikelanetype1, bikelanetype2, bikelaneinstalled, speedlimit, num_lanes, class_snow, snowresponse, replaced, truckroutes, route_type, route_num, roadclosure, roadclosure_fromdate, roadclosure_todate, update_es, update_sr, update_addr, domi_class, GlobalID, future_pave_date, paser_score, Shape__Length, geometry_wkt
- 注意：日期型字段（paveddate、retired、created_date、last_edited_date、replaced、roadclosure_fromdate、roadclosure_todate、future_pave_date）为 ArcGIS REST 原生返回的 epoch 毫秒整数，未做格式转换。

---

## 2. pgh_311_sample.csv（Pittsburgh 311 道路相关投诉子集，2021–2023）

- 行数：72,498（含表头共 72,499 行）
- 大小：21,188,401 字节（约 20.2 MB）
- 列数：28
- 来源：WPRDC（Western Pennsylvania Regional Data Center，CKAN 平台 data.wprdc.org）
- 数据集：`311-data` "311 Data Archive"（旧系统存档，2025-02-04 停止更新）
  - 所用 resource id：`29462525-62a6-45bf-9b5e-ad2e1c06348d`（name "311 Data"，datastore_active=True，覆盖 2015-04-20 至 2025-03-10，共 815,417 行）
  - 备选旧格式 resource id：`76fda9d0-69be-4dd5-8108-0de7907fc5a4`（"311 Data (old format, 2015-2022)"，仅 2015-02 至 2022-12-21，X/Y 州平面坐标，未使用）
  - 新系统（2025-02-04 起）在数据集 `pittsburgh-311-data`，resource id `5202679a-d243-402e-b82a-63189995a942`，不在本子集时间范围内
- 查询方式：CKAN datastore_search_sql，POST 提交 sql（GET 形式被 CloudFront WAF 拦截 403；POST 正常）。SQL 条件：
  `create_date_et >= '2021-01-01' AND create_date_et < '2024-01-01' AND request_type_name IN (道路相关类型清单，共 66 个)`
  按 create_date_et、group_id 排序，LIMIT 32000 OFFSET 分页（服务端每请求上限 32000 行），3 页取齐，总数与 COUNT 查询一致（72,498）。
- 道路相关类型清单（精确匹配，避免 LIKE 误包含非道路类型）：
  Potholes、Potholes (DO NOT USE)、Paving Request、Paving Concern/Problem、Sinkhole、Utility Cut - Other、Utility Cut - PWSA、Road、Concrete Slab Repair、Brick or Block Repair、Street Obstruction/Closure、Barricades、Tree Fallen Across Road、Tree Fallen Across Sidewalk、Catch Basin, Clogged、Collapsed Catch Basin、Manhole Cover、Manhole Covers, PWSA、Missing Grate、Grate, Stormwater、Curb/Request for Asphalt Windrow、Curb Paint, Maintenance、Curb Painting, New、Curb Cuts、Street Cleaning/Sweeping、Leaves/Street Cleaning、Snow/Ice removal（含另两种大小写/废弃拼写变体）、Street Light - Repair、Street Light - Request、Street Light - Increased Wattage、Replace/Repair a Sign（含变体）、Request New Sign、Sign、Traffic or Pedestrian Signal, Repair / Request、Traffic Signal Request、Pedestrian Signal Maintenance / Request、Traffic Signals Surtrac、Crosswalk and Street Markings, Maintenance、Crosswalk, New、Pavement Marking, New、Guide Rail、Angle Iron、Bike Lane Bollard、Broken Sidewalk、Blocked or Closed Sidewalks、Sidewalk has Ice or Litter、Sidewalk/Curb/ADA Ramp Maintenance、Sidewalk, Lack of Snow/Ice Removal、ADA Ramp, Installation、Traffic Calming、Traffic Improvement、Traffic Shop、Bicycle/Pedestrian Concerns、Bridge Maintenance、Water Runoff in ROW、Stormwater Runoff
- 年份分布：2021 年 22,281；2022 年 29,832；2023 年 20,385
- 类型 TOP 15（条数）：Snow/Ice removal 13,034；Potholes 12,592；Street Light - Repair 5,958；Replace/Repair a Sign 3,868；Street Cleaning/Sweeping 3,009；Broken Sidewalk 2,785；Paving Request 2,413；Utility Cut - Other 2,052；Traffic or Pedestrian Signal, Repair 1,949；Request New Sign 1,695；Sinkhole 1,491；Catch Basin, Clogged 1,468；Traffic Calming 1,339；Utility Cut - PWSA 1,317；Sidewalk has Ice or Litter 1,231
- 不同 request_type 实际出现 62 种
- 本数据集无几何字段，位置信息为 latitude/longitude（WGS84）列，缺失 154 条（0.21%）
- 列名清单（按表头顺序）：
  group_id, num_requests, parent_closed, status_name, status_code, dept, request_type_name, request_type_id, create_date_et, create_date_utc, last_action_et, last_action_utc, closed_date_et, closed_date_utc, origin, street, cross_street, street_id, cross_street_id, city, neighborhood, census_tract, council_district, ward, police_zone, latitude, longitude, geo_accuracy
- 注意：新格式将重复投诉合并为 group（group_id + num_requests），行数指投诉组数。

---

## 3. 年度铺路图层（pgh_paving_YYYY.csv）

未找到。在 City of Pittsburgh ArcGIS Hub 上以 paving、paving program、resurfacing、street resurfacing、paving 2022 / 2025 / 2026 等关键词检索（hub search v1 dataset 集合），均无对应年份铺路图层（仅命中 PavementPublic 与一个停车场 overlay 图层）。WPRDC 上的 `paving-schedule` 数据集（Paving Schedule，resource id f2eff713-dcdb-4ddd-8090-607d2d1f6eeb）官方标注 2021 年起数据流中断不再更新，不属于 2022/2025/2026 年度图层，故未下载。按任务约定跳过，特此说明。

---

## 下载操作备忘（可复现性）

- ArcGIS 平台（pghgishub / services1.arcgis.com）与 WPRDC（data.wprdc.org）在中国大陆直连不稳定，均通过本机代理 127.0.0.1:7897 访问。
- WPRDC datastore_search_sql 的 GET 形式（sql 在查询串中）会被 CloudFront WAF 以 403 "Request blocked" 拦截；将 sql 放入 POST 表单体即可正常返回。
- ArcGIS REST query 单次上限 2000 行（maxRecordCount），CKAN datastore_search_sql 单次上限 32000 行，均已分页。

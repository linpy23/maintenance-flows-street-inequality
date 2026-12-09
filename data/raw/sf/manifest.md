# SF Open Data 下载清单（data/raw/sf）

- 下载时间：2026-09-28 13:38–13:43（UTC+8，本地时间）
- 下载方式：Socrata SODA API（`data.sf.gov/resource/{id}.json`），经本机代理 `http://127.0.0.1:7897` 访问；分页参数 `$limit=50000&$offset=N&$order=:id`
- 存储格式：UTF-8（无 BOM）CSV，逗号分隔，首行为列名
- 几何字段处理：JSON 返回的 GeoJSON 几何（`line`、`point`、`point_geom`）与 location 类型字段均转换为 WKT 文本列（`POINT (lon lat)` / `LINESTRING (lon lat, ...)` 等）；缺几何的行对应列为空字符串
- 注意：该门户 SoQL `LIKE` **大小写敏感**；数字列在 JSON 中为字符串，已按原值转换回整数/浮点输出

## 1. sf_pci_current.csv — 路面状况现势表（全量）

- 数据集：Streets Data - Pavement Condition Index (PCI) Scores
- 来源：https://data.sf.gov/City Infrastructure/Streets-Data---Pavement-Condition-Index-PCI-Scores/5aye-4rtt
- API：`https://data.sf.gov/resource/5aye-4rtt.json`
- 平台数据更新时间：2026-09-25 12:13 UTC
- 行数：19,453；大小：4.98 MB
- 列（15）：`cnn, street_name, pci_score, from_street, to_street, pci_change_date, treatment_or_survey, street_accepted_for_maintenance, functional_class, x, y, latitude, longitude, line(WKT), point(WKT)`
  - （元数据中 5 个 `:@computed_region_*` 列不在 API 返回中，故未包含）
- 取值域抽查：
  - pci_score：min 4，max 100
  - pci_change_date 年份分布：1992–2024 每年数十至数百行（历次调查残留），2025 年 12,276 行（最近一轮全城调查），2026 年 498 行
  - treatment_or_survey：Survey 13,496 / Treatment 5,957
  - functional_class：Residential 8,104 / Arterial 3,516 / Collector 1,396（其余为空）
  - 几何覆盖：14,266 行有 `line`，4,861 行有 `point`，326 行两者皆无
- 数据质量：部分路段 pci_change_date 停留于 1992–2024 年（长期未复测）；约 1.7% 行无几何

## 2. sf_pci_history.csv — 路面状况历史面板（全量，分页 7 页）

- 数据集：Streets Data - Historical Pavement Condition Index (PCI) Scores
- 来源：https://data.sf.gov/City Infrastructure/Streets-Data--Historical-Pavement-Condition-Index-PCI-Scores/78va-8dhi
- API：`https://data.sf.gov/resource/78va-8dhi.json`
- 平台数据更新时间：2026-09-25 12:17 UTC
- 行数：307,482（与 `count(*)` 查询结果一致，分页无重漏）；大小：81.67 MB
- 列（15）：同 sf_pci_current.csv
- 取值域抽查：
  - pci_score：min 0，max 100（存在 PCI=0 的记录）
  - pci_change_date 年份分布：1947–2026；1992–1997 年各 1.3–1.4 万行（数字化初期批量录入），1998(254)/1999(185)/2000(360)/2001(314)/2003(594)/2006(364) 为明显低值年份；2014 年起稳定在每年 1.2–1.7 万行；2026 年 672 行（未完整）
  - treatment_or_survey：Survey 272,167 / Treatment 35,315
  - 几何覆盖：300,536 行有 `line`，6,946 行有 `point`（point 与 line 互补，无 line 的行以 point 定位）
- 数据质量：1998–2001、2003、2006 年记录稀少（调查间歇期）；`point` 列仅部分行有值

## 3. sf_spending.csv — 预算支出与收入（道路维护相关子集）

- 数据集：Spending and Revenue
- 来源：https://data.sf.gov/City Management and Ethics/Spending-and-Revenue/bpnb-jwfb
- API：`https://data.sf.gov/resource/bpnb-jwfb.json`
- 平台数据更新时间：2026-09-21 10:22 UTC
- 行数：111,492（全库 776,841 行中按关键词过滤）；大小：38.04 MB
- 列（24）：`fiscal_year, related_govt_units, organization_group_code, organization_group, department_code, department, program_code, program, character_code, character, object_code, object, sub_object_code, sub_object, fund_type_code, fund_type, fund_code, fund, fund_category_code, fund_category, revenue_or_spending, amount, data_as_of, data_loaded_at`（无几何字段）
- 过滤条件（SoQL，LIKE 大小写敏感，故关键词用 lower()）：
  ```
  (department like '%Public Works%' OR lower(department) like '%dpw%'
   OR lower(program) like '%street%' OR lower(program) like '%pavement%' OR lower(program) like '%dpw%'
   OR lower(object) like '%street%' OR lower(object) like '%pavement%'
   OR lower(sub_object) like '%street%' OR lower(sub_object) like '%pavement%'
   OR lower(fund) like '%street%' OR lower(fund) like '%pavement%')
  AND program NOT IN ('Street Artists','1660 Mission Street Building','555 Seventh Street Building')
  ```
  （已排除与道路维护无关的街头艺人/楼宇项目；关键词含 street/pavement/dpw）
- 取值域抽查：
  - fiscal_year：1999–2027 全覆盖，每年 2,662–5,101 行（2027 为在期年度 2,850 行）
  - revenue_or_spending：Spending 100,777 / Revenue 10,715
  - department：DPW GSA - Public Works 58,888 / DPW Public Works 38,784 / MTA Municipal Transprtn Agncy 10,787（经项目/基金关键词进入）/ PUC 684 / 其余少量
  - amount：min −1,422,498,012.29，max 2,673,070,232.17
- 数据质量：amount 存在数十亿级正负值（应为跨基金转账/清算行，分析时需甄别）；两代 DPW 部门名称并存

## 4. sf_311_sample.csv — 311 投诉道路类子集（2022–2023）

- 数据集：311 Cases
- 来源：https://data.sf.gov/City Infrastructure/311-Cases/vw6y-z8j6
- API：`https://data.sf.gov/resource/vw6y-z8j6.json`
- 平台数据更新时间：2026-09-27 10:22 UTC
- 行数：28,769（全库 8,948,360 行中按条件过滤）；大小：14.09 MB
- 列（24）：`service_request_id, requested_datetime, closed_date, updated_datetime, status_description, status_notes, agency_responsible, service_name, service_subtype, service_details, address, street, supervisor_district, neighborhoods_sffind_boundaries, analysis_neighborhood, police_district, lat, long, source, media_url, data_as_of, data_loaded_at, point(WKT), point_geom(WKT)`
  - （未包含 10 余个 `:@computed_region_*` 及 DELETE-* 遗留计算列）
- 过滤条件（SoQL）：
  ```
  requested_datetime >= '2022-01-01T00:00:00' AND requested_datetime < '2024-01-01T00:00:00'
  AND lower(service_name) like '%street%' AND service_name NOT LIKE '%Cleaning%'
  ```
  说明：category（service_name）含 street 的两年合计 715,622 行，其中 "Street and Sidewalk Cleaning"（人行道清洁类，非道路病害）占 9 成以上；为满足 <30 万行目标，排除 Cleaning 类后为 28,769 行。service_name/subtype 全库不含 Paving/Pothole 字样（大小写不敏感检索命中 0），旧金山 311 的坑洞类投诉归在 "Street Defects" 类目下。
- 取值域抽查：
  - requested_datetime 年份：2022 年 12,876 行，2023 年 15,893 行
  - service_name：Street Defects 15,144 / Streetlights 7,740 / Blocked Street or SideWalk 5,885
  - status_description：Closed 24,585 / Open 4,184
  - 几何覆盖：28,769/28,769 行（100%，point 与 point_geom 均已转 WKT）
- 数据质量：
  - service_details 为长文本，含换行与逗号（CSV 中已正确加引号转义）；Open 状态案件占 14.5%
  - **9,962/28,769 行（34.6%）的坐标为 (0,0)**（源数据 lat/long 即为 0，未定位案件的占位符），空间分析前需剔除

## 数据来源与许可

全部来自 San Francisco Open Data（data.sf.gov），官方公开数据。下载仅作研究用途。

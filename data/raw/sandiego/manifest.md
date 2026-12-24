# San Diego 铺路数据与公平政策 — 下载清单 (manifest)

- 下载时间（本次生成）：2026-10-17 22:05
- 下载方式：经本机代理 http://127.0.0.1:7897；脚本 `scripts/acquire/sandiego_download.py`
- 平台说明：data.sandiego.gov 已由 Socrata 迁移为 Hugo 静态目录 + seshat.datasd.org 文件托管（2026-10 观察）；文件清单以各数据集页为准，无 Socrata rows API。

## 1. Pavement Condition Assessment（路面状况，PCI）

- 门户：https://data.sandiego.gov/datasets/pavement-condition-assessment/（季度更新；实际公开 2016 与 2023 两份快照，2026-10-17 检查为最新）
- 关键字段：seg_id（路段唯一标识）、pci（0–100，可空）、pci_desc（Good/Satisfactory/Fair/Poor/Very Poor/Serious/Failed）
- seg_id 覆盖：两快照各 32,492 个 seg_id，集合完全一致；与 gis-streets-repair-segs 的 iamfloc 交集 32,475。

### pavement_condition_assessment_2023_datasd.csv
- 大小：923,467 bytes；数据行数：32,492（含表头 +1）；URL：https://seshat.datasd.org/pavement_condition_assessment/pavement_condition_assessment_2023_datasd.csv
- PCI 取值：n=31,462（空白 1,030，异常 0）; 域 [0, 100]; p5=17.16 p25=48.11 中位=73.67 p75=85.01 p95=99.2

### pavement_condition_assessment_2016_datasd.csv
- 大小：860,537 bytes；数据行数：32,492（含表头 +1）；URL：https://seshat.datasd.org/pavement_condition_assessment/pavement_condition_assessment_2016_datasd.csv
- PCI 取值：n=31,027（空白 1,465，异常 0）; 域 [0, 100]; p5=22.94 p25=52.72 中位=75.33 p75=95 p95=100

### pavement_condition_assessment_dictionary_datasd.csv
- 大小：317 bytes；数据行数：3（含表头 +1）；URL：https://seshat.datasd.org/pavement_condition_assessment/pavement_condition_assessment_dictionary_datasd.csv

## 2. GIS Streets Repair Segments（路段几何，32,745 条）

- 门户：https://data.sandiego.gov/datasets/gis-streets-repair-segs/
- 关键字段：objectid、roadsegid、iamfloc（对应 pavement 表 seg_id）、rd20full（路名）、xstrt1/xstrt2（起止交叉路）、pv_*lowaddr/pv_*highaddr（门牌）、zip、pwidth、pav_length、lane_no、paveclass、funclass、cpname（社区规划区）、pci23、pci23_d
- 几何：LineString；坐标 NAD_1983_StatePlane_California_VI_FIPS_0406_Feet（EPSG:2230，US survey foot）
- 时间覆盖：pci23 为 2023 年评估值。

### sd_paving_segs_datasd.csv
- 大小：5,409,896 bytes；数据行数：32,745（含表头 +1）；URL：https://seshat.datasd.org/gis_streets_repair_segs/sd_paving_segs_datasd.csv
- pci23 取值：n=31,460（空白 1,285，异常 0）; 域 [0, 100]; p5=17.16 p25=48.11 中位=73.67 p75=85.01 p95=99.2

### sd_paving_segs_datasd.geojson
- 大小：24,147,615 bytes；32,745 个 LineString feature；URL：https://seshat.datasd.org/gis_streets_repair_segs/sd_paving_segs_datasd.geojson

### sd_paving_segs_datasd.topo.json
- 大小：15,491,264 bytes；URL：https://seshat.datasd.org/gis_streets_repair_segs/sd_paving_segs_datasd.topo.json

### sd_paving_segs_datasd.zip
- 大小：38,938,613 bytes；shapefile 五件套（.shp/.shx/.dbf/.prj/.cpg），已解压至 gis_streets_repair_segs_shapefile/data/prod/；URL：https://seshat.datasd.org/gis_streets_repair_segs/sd_paving_segs_datasd.zip

### sd_paving_segs_dictionary_datasd.csv
- 大小：2,986 bytes；数据行数：19（含表头 +1）；URL：https://seshat.datasd.org/gis_streets_repair_segs/sd_paving_segs_dictionary_datasd.csv

## 3. Streets Planned Repair Projects（计划维修项目）

- 门户：https://data.sandiego.gov/datasets/streets-planned-repair-projects/
- 关键字段：segment_id、project_name、project_type（Overlay/Surface Seal）、status_of_funding（Funded/Unfunded）、construction_start_fiscal_yr（财政年度，7/1–6/30）、street_name、cross_street_from/to、council_district、community_planning_area、pci_score_2016、pci_score_2016_desc、pci_score_2023、pci_score_2023_desc、date_last_overlay、date_last_slurry。**无成本字段**（单位成本见 FY24 PMP：Overlay $1.7M/英里）。
### street_paving_plan_datasd.csv
- 大小：4,731,776 bytes；数据行数：32,746（含表头 +1）；URL：https://seshat.datasd.org/streets_planned_repair_projects/street_paving_plan_datasd.csv
- 含项目记录 2,034 行（Funded 1,966 / Unfunded 68；Overlay 466 / Surface Seal 1,568；42 个项目名）；construction_start_fiscal_yr 2021–2028（FY2027 最多，1,745 行）
- pci_score_2023 取值：n=31,460（空白 1,286，异常 0）; 域 [0, 100]; p5=17.16 p25=48.11 中位=73.67 p75=85.01 p95=99.2
- pci_score_2016 取值：n=31,014（空白 1,732，异常 0）; 域 [0, 100]; p5=22.94 p25=52.72 中位=75.355 p75=95 p95=100
- date_last_overlay 覆盖 1965-06-01 至 2026-08-03；date_last_slurry 覆盖 1957-06-01 至 2026-07-10。

### streets_planned_repair_projects_dictionary.csv
- 大小：2,411 bytes；数据行数：16（含表头 +1）；字段字典；URL：https://seshat.datasd.org/streets_planned_repair_projects/streets_planned_repair_projects_dictionary.csv

## 4. 公平政策文件

### policy/council_policy_800-14_draft.pdf
- 大小：440,150 bytes；URL：https://www.sandiego.gov/sites/default/files/draft-cp-800-14.pdf
- Council Policy 800-14 'Prioritizing Capital Improvement Program Projects'（draft，含 2022-12 更新内容）。p.1 生效日期行（Nov 13, 2013 TBD）；p.21 因子 3 'Equity Community Investment and Economic Prosperity' 打分细则（k: 低收入/低参与/低可达 census tract；l: CDBG 或 Promise Zone；n: 历史欠服务区域）；p.23 各资产类别权重表（Streets/Sidewalks/Bicycle Facilities 的 Equity 权重 25；Bridges 等 20）。2022-12-12 市议会通过该更新（见 cip_prioritization_adoption_2022-12-12.pdf）。

### policy/cip_prioritization_adoption_2022-12-12.pdf
- 大小：542,905 bytes；URL：https://www.sandiego.gov/sites/default/files/2022-12-12_cip_project_prioritization_adoption.pdf
- 市府新闻稿（2022-12-12）：市议会通过 CP 800-14 更新，新增 'Equal and Equitable Community Investment' 因子（p.1）。

### policy/pmp_fy24_council_presentation_2024-04-09.pdf
- 大小：3,845,177 bytes；URL：https://sandiego.hylandcloud.com/211agendaonlinecouncil/Documents/ViewDocument/Item%20333%20Pavement%20Management%20Plan%20CC%204-9-24.pptx.pdf?meetingId=5987&documentType=Agenda&itemId=232205&publishId=838811&isSection=false
- FY24 Pavement Management Plan 市议会议题 333 演示（2024-04-09）。p.7 'Inclusion of Equity in Street Prioritization'：FY24 引入 Equitable Community Investment Factor；p.8 PCI 状况分级（100-85 Good / 84-70 Satisfactory / 69-55 Fair / 54-40 Poor / 39-25 Very Poor / 24-10 Serious / <10 Failed）与全市平均 PCI 71(2016)→63(2023)；p.16 选段因子定义：Equitable Community Investment = 邻近 Structurally Excluded Community（CDBG eligible area、Promise Zone、Climate Equity Index Community of Concern）。注意：正式 FY24 PMP 全文文档未在门户公开，此为市议会通过版本演示。

### policy/pmp_fy25_update_2025-04-30.pdf
- 大小：4,647,267 bytes；URL：https://www.sandiego.gov/sites/default/files/2025-04/2025.04.30-final-pmp-update.pdf
- FY25 PMP Update（2025-04-30）。p.9-10：全市 43% 街道位于 Communities with Equity Needs（图 3-2）；确立年度目标——每年至少 43% 入选铺路路段须位于公平需求社区，自 FY26 选段起适用，下次路面状况评估后重估。

### policy/pmp_fy26_update_2026-04.pdf
- 大小：6,406,564 bytes；URL：https://www.sandiego.gov/sites/default/files/2026-04/fy2026-pmp-update.pdf
- FY26 PMP Update（2026-04）。p.9 第 2.3 节 Equity Performance：'In FY25, 52% of streets were selected within communities with equity needs for FY26 construction, which exceeds the annual goal of 43%.'（即 FY26 项目入选路段的 52% 位于公平需求社区，超过 43% 目标）；p.12 第 3.3 节 Equity Goals：FY24 引入公平选段、FY25 确立 43% 年度目标并延续至 FY26。

## 关键数字出处速查

- **52% vs 43%**：FY26 PMP Update p.9（2.3 Equity Performance）——FY25 年为 FY26 施工选段，52% 位于公平需求社区，超过 43% 年度目标。注意口径：52% 是「FY25 选段（供 FY26 施工）」比例，非 FY26 已完工路段比例；43% 目标由 FY25 Update p.9-10 确立（全市 43% 街道位于公平需求社区）。
- **Equity 权重 25（街道类）**：CP 800-14 draft p.23 权重表。
- **公平选段因子定义**：FY24 PMP p.7/p.16（CDBG、Promise Zone、Climate Equity Index）。

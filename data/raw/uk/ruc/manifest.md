# manifest.md — RUC2011 城乡分类（DEFRA/ONS）

- 下载时间：2026-10-19 22:07 中国标准时间（本会话；直连 gov.uk 成功，未用代理）
- 发布页（gov.uk 统计发布，含全部附件）：
  - 主发布（LAD 分类）：https://www.gov.uk/government/statistics/2011-rural-urban-classification-of-local-authority-and-other-higher-level-geographies-for-statistical-purposes
  - lookup 表发布：https://www.gov.uk/government/statistics/2011-rural-urban-classification-lookup-tables-for-all-geographies
- 归属：DEFRA/ONS 官方 RUC2011 产品，Open Government Licence v3.0
- 分类命名（官方 RUC_Names 表）：
  | 6 档 | 短名 | 3 档 |
  |---|---|---|
  | Mainly Rural (rural incl. hub towns ≥80%) | Mainly Rural | Predominantly Rural |
  | Largely Rural (rural incl. hub towns 50-79%) | Largely Rural | Predominantly Rural |
  | Urban with Significant Rural (26-49%) | — | Urban with Significant Rural |
  | Urban with City and Town | — | Predominantly Urban |
  | Urban with Minor Conurbation | — | Predominantly Urban |
  | Urban with Major Conurbation | — | Predominantly Urban |

## 文件清单

| 文件 | 内容 | 行数/关键事实 |
|---|---|---|
| RUC11_LAD11_ENv2.ods | 主表：2011 边界 326 个 LAD（区级）分类 + 乡村人口数 | 单 sheet RUC11_LAD11_EN；326 行，无重复码；6 档分布：Mainly Rural 50 / Largely Rural 41 / Sig Rural 54 / City&Town 97 / Minor Conurb 9 / Major Conurb 75 |
| RUC2011_lookup_LA_areas.ods | LA 边界联动 lookup | LAD11_LAD13（326 行，2011/13 边界）、LAD19（317）、LAD20（316）、LAD21（311）、LAD_lookups（2011→2013→2019→2020→2021 码映射）、LAD_Changes |
| RUC2011_lookup_higher_level.ods | 高级地理 lookup（2023-10-17 更新） | **UpperTierLA**（152 行，郡+UA 层面分类，2021 边界）、PCon 533、NUTS3 133、NUTS2 33、FireAuth 44、CSP 288、PFA 39、Sub-ICB 106、STP 42、RUC_Names |
| ruc_govuk_page.html | 主发布页快照 | 93 KB |
| ruc_lookup_page.html | lookup 发布页快照 | — |
| geoportal_page.html | ONS Open Geography 门户页（备选来源验证用） | 355 KB |

## 下载来源 URL 与校验

| 文件 | URL | SHA-256（前 16 位） |
|---|---|---|
| RUC11_LAD11_ENv2.ods | https://assets.publishing.service.gov.uk/media/5a7f5a8c40f0b62305b86a20/RUC11_LAD11_ENv2.ods | 26115b18425b99f6 |
| RUC2011_lookup_LA_areas.ods | https://assets.publishing.service.gov.uk/media/611bc08b8fa8f53dc88ae8c7/Rural_Urban_Classification_2011_lookup_tables_for_local_authority_areas.ods | e357d5945559dc4f |
| RUC2011_lookup_higher_level.ods | https://assets.publishing.service.gov.uk/media/652d4f8c697260000dccf8e6/17_10_2023_-_Rural-Urban_Classification_2011_lookup_tables_for_higher_level_geographies.ods | a443a8b7fcbef1e8 |

## 与 RDC 面板 join 的映射口径（scripts/analysis/uk/uk_ruc_v2.py 内实现）

- RDC 表为高速公路当局层面（郡+UA+met+London），故主 join 用 **UpperTierLA(2021)**，而非区级主表
- 2023 新 UA → 前身郡（RDC0120 note 11 等）：E06000063 Cumberland / E06000064 Westmorland and Furness ← Cumbria（Largely Rural）；E06000065 North Yorkshire ← E10000023（Largely Rural）；E06000066 Somerset ← E10000027（Largely Rural）
- DfT 自用码别名（原始 ODS 即如此）：E08000038 Barnsley = E08000016（Minor Conurbation）、E08000039 Sheffield = E08000019（Minor Conurbation）
- 历史行（仅 FYE≤2021 数据，Panel A 已剔除）：E06000028 Bournemouth UA / E06000029 Poole UA → BCP（City and Town）；E10000004 Cheshire → Cheshire East（两后继同档 Sig Rural）；E10000021 Northamptonshire → 两后继同档 Sig Rural
- 未分类 1 行：E10000001 Bedfordshire（历史郡，仅 FYE2008-09 有数据，两后继不同档，官方郡级 RUC11 未在手头文件内）

## 已知问题/提示

- ONS Open Geography 门户（geoportal）对华直连 403，本次未依赖它；gov.uk 直连畅通
- 官方 note（RDC0120 note 12）：Derbyshire FYE2019-2026 用非 SCANNER 技术、数据被官方剔除出 England 汇总——本分析 Panel C 同样剔除
- 2011 与 2021 RUC 方法不可直接比较（hub town 处理不同），本文用 2011 版

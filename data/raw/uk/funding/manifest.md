# manifest.md — 英国地方当局道路资金与路长数据（UK funding/lengths，β 反事实可行性）

- 下载时间：2026-10-25（脚本：scripts/analysis/uk/uk_funding_download.py，直连 gov.uk，失败自动回退本机代理）
- 下载明细（文件名→URL→SHA-256→sheet 结构）：本目录 `_download_report.json`（机器可读）
- 目的：评估能否构造英国版 β（当局级维护投资 ÷ 重置价值）。**结论：可以**（见文末）。

## 三个目标数据集一览

| # | 数据集 | 可得性 | 时间覆盖 | 当局数 | 口径 |
|---|---|---|---|---|---|
| 1 | 道路资本支出（逐当局逐年） |  完整 | 2008/09–2024/25（17 年） | ~150 英格兰当局/年 | MHCLG Capital Outturn Return（COR）；2009/10 起有独立"expenditure on roads"表（新建/结构维修/桥梁/道路安全/路灯分列），2008/09 需从 COR1/COR4 服务分类表提取 |
| 2 | 公路维护收入支出（逐当局逐年） |  完整 | 2008/09–2025/26（18 年） | ~150 英格兰当局/年 | DLUHC/MHCLG Revenue Outturn RO2（Highways and Transport Services），含维修线 11/31/32/33/41/44/48/49 |
| 3 | 道路长度（逐当局按等级） | ️ 缺 2024 | 2005–2020 + 2021/2022/2023 + 2025 | ~206 大不列颠当局/年 | DfT Road Length Statistics RDL0102（英里/公里，按等级：Motorway/Trunk A/Principal A/B/C/未分级） |

## 目录结构

```
data/raw/uk/funding/
├── ro2/                  # 数据集 2：RO2 逐当局收入支出（18 文件 + 每 sheet 导出 CSV）
├── cor/                  # 数据集 1：COR 道路资本支出（18 文件，年份前缀命名 + CSV）
├── rdl/                  # 数据集 3：RDL 路长（6 当前 ods + 4 zip 解压目录 + CSV）
├── ro_multiyear/         # RO 多年时间序列（2017/18–2025/26 tidy CSV + 数据字典 ods）
├── docs/                 # rdc0310.ods（DfT 全国维修支出校验表）+ 口径指南 HTML
└── _download_report.json # 全部文件：URL、SHA-256、sheet 名、行/列数、表头预览
```

## 数据集 1：道路资本支出（cor/，MHCLG Capital Outturn Return）

来源 collection：<https://www.gov.uk/government/collections/local-authority-capital-expenditure-receipts-and-financing>
逐年发布页 = "Local authority capital expenditure and receipts in England: YYYY to YYYY individual local authority data"（URL 逐条见 _download_report.json）。

| 年份段 | 文件形态 | 关键 sheet | 结构（行=当局） |
|---|---|---|---|
| 2008-09 | 2008-09_1719204.xls（COR1，按服务与类别）、2008-09_1719274.xls（COR4，宽服务级） | COR1 0809 LA dropdown / All Data(1-3)；COR4 LA dropdown / Data_col1-2 | 502–590 行 × 34–234 列；道路资本支出在服务分类列内，需列映射提取 |
| 2009-10–2011-12 | `YYYY-YY` 专用文件（1821122.xls / 2016380.xls / Capital_Expenditure_on_Roads...xls） | "YY-YY expenditure on roads" | 459–469 行 × 12 列：New construction/improvement、Structural maintenance（principal/other）、Bridges、Road safety、Street lighting、合计等 |
| 2012-13–2015-16 | LA_drop-down_capital_expenditure_on_roads__street_lighting_YYYY-YY.xls | "LA data" / "roads street lighting data" | 461–463 行 × 11–12 列，同上科目 |
| 2016-17 | 2016-17_CORSUPP_Gross_expenditure_Roads_Lighting___Safety.xlsx | "Roads Lighting & Safety" | 460 行 × 11 列 |
| 2017-18–2024-25 | COR_A2 系列（xlsx/ods） | `roads_dropdown`（交互下拉）+ `roads_sup`（全部当局） | roads_sup：944 行 × ~10 列 = LGF Code/ONS Code/LA Name/Class/Subclass + **New Construction or Improvement / Structural Maintenance (principal & other) / Expenditure on Bridges / Road Safety (new + capital maintenance) / Street Lighting (new + capital maintenance) / Roads, Street Lighting & Road Safety 合计** |

- 单位：£ thousand。资本维护 vs 新建分列 → β 分子可只取"资本维护"部分。
- 注意：2017-18 起 COR_A2 表内还残留 MHCLG 内部 Sharepoint 引用 sheet（乱名空表），已随解析导出，分析时忽略。

## 数据集 2：公路运输收入支出（ro2/，Revenue Outturn RO2）

来源 collection：<https://www.gov.uk/government/collections/local-authority-revenue-expenditure-and-financing>
逐年发布页 = "Local authority revenue expenditure and financing England: YYYY to YYYY individual local authority data - outturn"。

| 年份段 | 文件形态 | 数据 sheet | 结构 |
|---|---|---|---|
| 2008-09–2014-15 | .xls（2009-10 文件名为 RO2.xls） | "RO2 LA Data YYYY-YY (1)(2)(3)"（支出/收入/其他三块） | 400–432 行 × 129–146 列；行=当局，列=服务线 ×（Employees / Running Expenses / TOTAL EXPENDITURE / Sales Fees / Other Income） |
| 2015-16–2016-17 | .xlsx | "RO2 LA Data YYYY-YY" | 469–471 行 × 202 列 |
| 2017-18–2023-24 | .ods | "RO2_LA_Data_YYYY-YY" | 976–1073 行 × 703–1002 列 |
| 2024-25 | RO2_LA_Data_2024-25_data_by_LA.ods | RO2_LA_Data_202425 | 931 行 × 705 列 |
| 2025-26 | RO2_LA_Data_2025-26_data_by_LA.ods | RO2_LA_Data_202526 | 934 行 × 733 列（**first release，非最终口径**） |

- 单位：£ thousand。每文件另有 "LA drop-down" 交互 sheet（按当局筛选视图）。
- RO2 维修相关线（官方线号，见 docs/rdc0310_guidance.html）：**11** Highways maintenance planning, policy and strategy；**31** Structural maintenance – principal roads；**32** Structural maintenance – other LA roads；**33** Structural maintenance – bridges；**41** ESRM – principal roads；**44** ESRM – other LA roads；**48** Winter service；**49** Street lighting。β 分子收入部分 = 上述线的净经常支出（net current expenditure）合计。

### 捷径：RO 多年时间序列（ro_multiyear/）

- `Revenue_Outturn_time_series_data_v4.csv`：**3,930 行** tidy 格式；`year_ending` 覆盖 **2018-03–2026-03（2017/18–2025/26 共 9 年）**，每年 424–452 行当局；列含 `RO2_transpln_hghwys_mnt_*`（线 11）、`RO2_transrdsmnt_prn_rds_*`（线 31）、`RO2_transrdsmnt_oth_rds_*`（线 32）等 233 个维修/公路相关列，每线带 empl/run_exp/tot_exp/sfc/oth_inc/tot_inc/**net_cur_exp** 分解 → 2017/18 起可直接用此 CSV，不必拆 ods。
- 配套 `Revenue_Outturn_metadata.ods`（数据字典 + 发布日志）。
- 来源：<https://www.gov.uk/government/statistics/local-authority-revenue-expenditure-and-financing-england-revenue-outturn-multi-year-data-set>

## 数据集 3：道路长度（rdl/，DfT Road Length Statistics）

来源数据表页：<https://www.gov.uk/government/statistical-data-sets/road-length-statistics-rdl>

| 文件 | 内容 | 年份 |
|---|---|---|
| pre-2021-tables_extracted/ | 每表按年分 sheet：RDL0102a_(2005)…RDL0102a_(2020)（a=全部路长，b=双幅路长） | **2005–2020 共 16 年** |
| 2021_extracted/、2022_extracted/、2023_extracted/ | 各年 RDL0101–0103、RDL0201–0203 | 2021、2022、2023 |
| rdl0101–0103.ods、rdl0201–0203.ods（当前，封面"…Great Britain 2025"，Last updated 2026-02-12） | 当年表 | **2025** |
| — | **2024 年该页未发布（缺口）** | 2024 |

- 关键表 **RDL0102a**：行 = ~206 个大不列颠地方当局（ONS Area Code | Region | Local Authority），列 = Motorway（trunk/principal/all）、rural/urban 'A'、Major roads、B、C、Minor roads、All roads（英里；RDL0202 为公里版）。RDL0102b = 双幅路长；RDL0102c = 未分级路（current 版）。
- 用于 β 分母：重置价值 ≈ Σ_class 路长 × 该类单位重置成本（单价用项目既有 β 文献）。

## 辅助（docs/）

- `rdc0310.ods`：DfT"Maintenance expenditure by road class in England"（RDC0310），2006–2025 × 道路等级（trunk motorway、LA A、minor 等）× 资本/收入拆分——RO2+COR 汇编的官方英格兰汇总，可用于 β 面板加总校验。来源：<https://www.gov.uk/government/statistical-data-sets/road-condition-statistics-data-tables-rdc>
- `rdc0310_guidance.html`：RDC0310 口径指南（明确列出从 COR A2 与 RO2 提取哪些表/列）——变量定义的一手依据。来源：<https://www.gov.uk/government/publications/road-network-size-and-condition-statistics-guidance/guidance-to-maintenance-expenditure-table-rdc0310>

## 缺口与注意事项

1. **RDL 2024 缺失**：数据表页只有 pre-2021/2021/2022/2023/当前（2025）。β 面板 2024 年路长用 2023 与 2025 插值或取其一。
2. **RO2 2025-26 为 first release**（含预算成分，后续会修订）；2024-25 为最终 outturn。
3. **COR 2008-09** 无独立道路表，需从 COR1（按服务分类）映射"Highways and transport"列；2009-10 起独立道路表齐全。
4. 全部支出数据为**英格兰**口径；RDL 为大不列颠（含苏格兰/威尔士）。苏格兰支出见 Scottish Transport Statistics（<https://www.transport.gov.scot/statistics/>）"Local authority road maintenance expenditure"（逐议会）；威尔士见 StatsWales RO returns。β 主体按英格兰构建（与既有 M2 英格兰 121-LA 面板同口径），苏/威如需再做。
5. 2017-18 起 COR_A2/RO2 的 ods 表内残留来源工作簿引用 sheet（乱名空表），分析时按 sheet 名过滤。

## β 构造可行性结论

**可以构造英国版 β（英格兰口径）。**
- 分子（年度维护投资/当局）：资本维护 = COR 道路表"Structural maintenance + Bridges + Road safety(资本维护) + Street lighting(资本维护)"；收入维护 = RO2 线 11/31/32/33/41/44/48/49 净经常支出。2008/09–2025/26 连续 18 年 × ~150 当局，无缺口（2017/18 起直接用 RO 多年 CSV）。
- 分母（重置价值/当局）：Σ RDL0102a 各等级路长 × 单位重置成本；路长 2005–2023+2025，仅 2024 插值。
- 与既有面板（RDC 路况 %red、IMD 剥夺）共享 ONS 当局码 → 可直接拼出"维护投资/重置价值 × 状况 × 剥夺"18 年面板，支持 β 阈值对照与英美对比。

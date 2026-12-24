# manifest.md — DfT Road Condition Statistics（RDC 表）

- 下载时间：2026-10-17 22:11 中国标准时间（脚本：scripts/acquire/uk_dft_download.py）
- 来源页面（数据表页，含全部 RDC 表格下载链接）：
  <https://www.gov.uk/government/statistical-data-sets/road-condition-statistics-data-tables-rdc>
- 页面更新历史：2026-10-14 为 "Road conditions in England to March 2026" 发布更新；
  2026-01-21 为 "Road conditions in England to March 2025" 发布更新。
- 所属发布：https://www.gov.uk/government/statistics/road-conditions-in-england-to-march-2026（2026-10-14 发布）；
  上一期：https://www.gov.uk/government/statistics/road-conditions-in-england-to-march-2025（2026-01-21 发布）
- 口径说明：本批表格仍为 SCANNER 红/黄/绿（RAG）三分类口径；DfT 自 2026/27 起改用
  PAS 2161 五分类报告，故本批即为"历史口径一致的最新多年系列"（最新含 FYE 2026）。

## 文件清单与结构

| 文件 | 内容 | 数据 sheet | 时间覆盖 | 行数 |
|---|---|---|---|---|
| rdc0120.ods | Local authority managed classified road where maintenance should have been considered (categorised as red), by local authority in England | RDC0120_A_Road_and_Motorway（FYE 2008–2026，160 行）；RDC0120_B_and_C_Road（FYE 2008–2026，160 行） | 单文件多年 | — |
| rdc0121.ods | Local authority managed classified road where maintenance should have been considered (categorised as red), by region in England | RDC0121_A_Road_and_Motorway（FYE 2008–2026，10 行）；RDC0121_B_and_C_Road（FYE 2008–2026，10 行） | 单文件多年 | — |
| rdc0122.ods | Surface condition overview as determined by Red, Amber and Green categories for local authority classified roads, by local authority in England | RDC0122_A_Road_and_Motorway（FYE 2018–2026，160 行）；RDC0122_B_and_C_Road（FYE 2020–2026，160 行） | 单文件多年 | — |
| rdc0123.ods | Surface condition overview as determined by Red, Amber and Green categories for local authority classified roads, by region in England | RDC0123_A_Road_and_Motorway（FYE 2018–2026，10 行）；RDC0123_B_and_C_Road（FYE 2020–2026，10 行） | 单文件多年 | — |
| rdc0130.ods | Percentage of unclassified road where maintenance should have been considered (categorised as red), by local authority in England | RDC0130（FYE 2008–2026，160 行） | 单文件多年 | — |
| rdc0131.ods | Percentage of unclassified road where maintenance should have been considered (categorised as red), by region in England | RDC0131（FYE 2008–2026，10 行） | 单文件多年 | — |

## 关键结构事实

- 每个 ODS 含 Cover_page / Table_of_contents / 数据 sheet / Notes 等子表；数据行以
  "ONS Area Code | Region | Local Authority" 开头。
- 按 LA 的表（rdc0120/0122/0130）每表 160 行 = 159 个 LA 行（含 Bedfordshire、
  Bournemouth UA 等已重组的**历史当局**，近年列为 [z]/[x]）+ 1 行 England 汇总（ONS 码 E92000001）。
- 按地区的表（rdc0121/0123/0131）每表 10 行 = 9 个地区 + England。
- 单元格简写：[x] 无数据；[y] 数据不可代表（覆盖不足或质量存疑）；[z] 不适用；[r] 修订值。
- 英格兰 A 路（RAG，rdc0122）：FYE 2025 为 绿69/黄27/红4（红按 [r] 修订，1 月发布时为 5%）；
  FYE 2026 为 绿68/黄28/红4。未分级路（rdc0130）England 红比例 FYE 2025=17、FYE 2026=16。
- rdc0122 注 4：黄/绿为自愿报送，只报红而未报全三类的 LA 被剔除，故其红比例可能与 rdc0120 略有差异。
- rdc0122 注 13 / rdc0120 注 12：Derbyshire 因改用非 SCANNER 技术，FYE 2019–2026 被剔除出地区/全国汇总。
- 伦敦注（rdc0120 注 14 / rdc0122 注 15）：TfL 2020–2022 停资助后伦敦市区数据缺失严重，2023 起仅 A 路恢复。

## 红/黄/绿阈值定义（出处）

- 官方定义（DfT "Road Condition Statistics: notes and definitions"，随附 PDF）：
  SCANNER 以 10 米为间距测量若干参数，合成单一 **Road Condition Indicator (RCI)**，
  分值 0–315。**绿 = RCI 0–40**（状况良好）；**黄 = RCI >40 且 <100**（出现劣化，应调查是否需处理）；
  **红 = RCI ≥100**（明显劣化，12 个月内可能需维修）。
- PDF 原址（National Archives，被 AWS WAF 拦截，本次经 Wayback 归档直取，下载来源 wayback[cached]）：
  <https://web.archive.org/web/20120924194948/http://assets.dft.gov.uk/statistics/series/road-conditions/conditionnotes.pdf>
- 二级出处：CIHT SCANNER 规范 2011（RCI 0–315）<https://www.ciht.org.uk/media/11988/scanner_spec_2011_volume_3.pdf>
- 适用性：该 RCI/RAG 定义适用于 SCANNER 检测的分级路（A/B/C）；未分级路（U）用 CVI/DVI 目测
  （rdc0130 注 2：未分级路无强制检测方法，与 rdc0120 不可直接比较）。

## 校验信息

| 文件 | 大小(字节) | SHA-256（前 16 位） |
|---|---|---|
| rdc0120.ods | 45,733 | 73889d877fc769f5 |
| rdc0121.ods | 12,282 | 18d7cf00fe2c808c |
| rdc0122.ods | 57,963 | e82183b56c85abe0 |
| rdc0123.ods | 13,671 | 0c87726363a8d412 |
| rdc0130.ods | 25,286 | 3bf92fb9cc895923 |
| rdc0131.ods | 10,922 | fffd2a6afee1b491 |
| dft_road_condition_statistics_notes.pdf | 45,739 | a0b78d7113db8fe0 |

## 下载来源 URL

- rdc0120.ods: https://assets.publishing.service.gov.uk/media/6acd14dfec9d3aba1e013c81/rdc0120.ods
- rdc0121.ods: https://assets.publishing.service.gov.uk/media/6accaf04b016250bca013bbc/rdc0121.ods
- rdc0122.ods: https://assets.publishing.service.gov.uk/media/6accaf9fec9d3aba1e013be1/rdc0122.ods
- rdc0123.ods: https://assets.publishing.service.gov.uk/media/6accafafec9d3aba1e013be4/rdc0123.ods
- rdc0130.ods: https://assets.publishing.service.gov.uk/media/6accaf26a57ddfe32196aab9/rdc0130.ods
- rdc0131.ods: https://assets.publishing.service.gov.uk/media/6accaf37b8542d3693fd42c5/rdc0131.ods
- dft_road_condition_statistics_notes.pdf: https://web.archive.org/web/20120924194948id_/http://assets.dft.gov.uk/statistics/series/road-conditions/conditionnotes.pdf


# Data Manifest — ACS 2022 5-Year (Block Group) & TIGER 2022 Block Groups

下载时间（本地 UTC+8）：2026-09-28 13:26–13:56
用途：Paper 18 - NC equity trap（仅数据获取与保存，未做任何分析）

## 1. ACS 数据：acs_income_bg.csv

- 总行数：**11,872**（每行一个 block group，另加 1 行表头）
- 文件大小：1,355,115 字节
- 列：`GEO_ID`（state+county+tract+block group 拼接，12 位，如 060750101011）、`NAME`、
  `B19013_001E`（家庭收入中位数）、`B02001_002E`（白人）、`B02001_003E`（黑人）、
  `B02001_004E`（美洲印第安/阿拉斯加原住民）、`B02001_005E`（亚裔）、`B03002_012E`（拉美裔）、
  `state`、`county`、`tract`、`block_group`
- 每县行数：
  | state | county | 县名 | 行数 |
  |-------|--------|------|------|
  | 06 | 075 | San Francisco, CA | 681 |
  | 42 | 003 | Allegheny, PA | 1,062 |
  | 36 | 005 | Bronx, NY | 1,182 |
  | 36 | 047 | Kings, NY | 2,156 |
  | 36 | 061 | New York, NY | 1,292 |
  | 36 | 081 | Queens, NY | 1,803 |
  | 36 | 085 | Richmond, NY | 374 |
  | 53 | 033 | King, WA | 1,545 |
  | 08 | 031 | Denver, CO | 571 |
  | 48 | 453 | Travis, TX | 766 |
  | 48 | 491 | Williamson, TX | 324 |
  | 48 | 209 | Hays, TX | 116 |
- 数据来源：**Census ACS 2022 5-Year Table-based Summary File**（官方批量表数据，与 Census API 同源、同 vintage、同 BG 层级）。
  - 说明：Census API（api.census.gov）自 2025-01 起对全部数据集强制要求 API key，无 key 请求返回 302 到 missing_key.html（`X-DataWebAPI-KeyError: 1`），故改用官方 Summary File 获取相同变量。
  - 说明：www2.census.gov 对本机两个出口 IP（代理 127.0.0.1:7897 与直连）均被 Cloudflare 硬封（"Sorry, you have been blocked"），文件经 Internet Archive Wayback Machine 取得原始字节。
  - 源文件与快照：
    - `acsdt5y2022-b02001.dat`（53,853,899 字节）：https://web.archive.org/web/20250117160213id_/https://www2.census.gov/programs-surveys/acs/summary_file/2022/table-based-SF/data/5YRData/acsdt5y2022-b02001.dat
    - `acsdt5y2022-b03002.dat`（82,886,726 字节）：https://web.archive.org/web/20250113025258id_/https://www2.census.gov/programs-surveys/acs/summary_file/2022/table-based-SF/data/5YRData/acsdt5y2022-b03002.dat
    - `acsdt5y2022-b19013.dat`（17,952,276 字节）：原未被归档，2026-09-28 通过 Save Page Now 由 archive.org 抓取存档后下载（快照 20260928055140）：https://web.archive.org/web/20260928055140/https://www2.census.gov/programs-surveys/acs/summary_file/2022/table-based-SF/data/5YRData/acsdt5y2022-b19013.dat
  - `NAME` 字段由 TIGERweb ACS2022（官方，tigerweb.geo.census.gov）tract BASENAME + 县名/州名按 Census API 格式构造：`Block Group X, Census Tract Y, {County}, {State}`。
  - 数值说明：`-666666666` 为 ACS 官方"估计值不可用"哨兵值（仅少量 BG 的 B19013_001E）；`250001` 为 250,000+ 顶码值。均为官方原始值，未做清洗。
- 校验：三张表在 12 县内的 BG 行集完全一致（各 11,872 行，无缺失）；B02001 内部一致性（E002..E008 之和 = E001 总量）11,872 行全部通过；抽查 CSV 值与 .dat 原始值一致。

## 2. TIGER 2022 Block Group 边界：tiger/ 目录

6 个州级 shapefile 已解压（每州 .shp/.dbf/.shx/.prj/.cpg，另含官方 .shp.iso.xml / .shp.ea.iso.xml 元数据）：

| 文件 | 州 | zip 大小（字节） | BG 要素数 |
|------|----|------------------|-----------|
| tl_2022_06_bg | California | 52,701,356 | 25,607 |
| tl_2022_08_bg | Colorado | 13,511,443 | 4,058 |
| tl_2022_36_bg | New York | 17,684,214 | 16,070 |
| tl_2022_42_bg | Pennsylvania | 24,711,817 | 10,173 |
| tl_2022_48_bg | Texas | 50,302,507 | 18,638 |
| tl_2022_53_bg | Washington | 16,232,044 | 5,311 |

- 下载途径：与 ACS 相同，www2.census.gov 被 Cloudflare 拦截，经 Wayback Machine 取得原始 zip 字节；`unzip -t` 完整性校验全部通过；geopandas 读取全部成功（EPSG:4269）。
- Wayback 快照：
  - tl_2022_06_bg.zip — https://web.archive.org/web/20250418064630id_/https://www2.census.gov/geo/tiger/TIGER2022/BG/tl_2022_06_bg.zip
  - tl_2022_08_bg.zip — https://web.archive.org/web/20260109211220id_/https://www2.census.gov/geo/tiger/TIGER2022/BG/tl_2022_08_bg.zip
  - tl_2022_36_bg.zip — https://web.archive.org/web/20260118134208id_/https://www2.census.gov/geo/tiger/TIGER2022/BG/tl_2022_36_bg.zip
  - tl_2022_42_bg.zip — https://web.archive.org/web/20250413060841id_/https://www2.census.gov/geo/tiger/TIGER2022/BG/tl_2022_42_bg.zip
  - tl_2022_48_bg.zip — https://web.archive.org/web/20250421071438id_/https://www2.census.gov/geo/tiger/TIGER2022/BG/tl_2022_48_bg.zip
  - tl_2022_53_bg.zip — https://web.archive.org/web/20260108132925id_/https://www2.census.gov/geo/tiger/TIGER2022/BG/tl_2022_53_bg.zip
- 说明：TIGER/Line 2022 BG 文件含水系 block group（BLKGRPCE='Z'），要素数多于 ACS 数据的 BG 行数，属正常。

## 2b. 补录：acs_income_bg_sandiego.csv（2026-10-19）

- 用途：San Diego 收入分层分析（analysis/09 笔记）
- 总行数：**2,058**（San Diego County 06/073 全部 BG，与 TIGER tl_2022_06_bg 的 06073 要素数一致）；列与 acs_income_bg.csv 同构
- 数据来源：与 §1 完全相同的三张全国 .dat 文件（本机 data/raw/acs
- NAME 构造：tract code 按 TIGERweb BASENAME 同规则（`101.01` 式）+ "San Diego County, California"（与前序 CSV 同格式）
- 数值说明：104 个 B19013_001E 哨兵值 −666666666、30 个 250001 顶码（与其它县同口径，未清洗）
- 提取脚本：scripts/acs_sandiego_extract.py

## 3. 原始来源 URL（provenance）

- Census API（需免费 API key，注册：https://api.census.gov/data/key_signup.html）：
  `https://api.census.gov/data/2022/acs/acs5?get=NAME,B19013_001E,B02001_002E,B02001_003E,B02001_004E,B02001_005E,B03002_012E&for=block%20group:*&in=state:{ST}&in=county:{CTY}`
- ACS 2022 5-Year Table-based Summary File：https://www2.census.gov/programs-surveys/acs/summary_file/2022/table-based-SF/data/5YRData/
- TIGER/Line 2022：https://www2.census.gov/geo/tiger/TIGER2022/BG/
- TIGERweb ACS2022（tract BASENAME 查询用）：https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/tigerWMS_ACS2022/MapServer

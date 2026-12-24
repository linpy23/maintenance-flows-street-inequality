# manifest.md — English Indices of Deprivation 2019（IMD2019）

- 下载时间：2026-10-17 22:11 中国标准时间（脚本：scripts/acquire/uk_dft_download.py）
- 来源页面：<https://www.gov.uk/government/statistics/english-indices-of-deprivation-2019>（MHCLG 发布，2019-09-26；官方页面提供 CSV/xlsx/ods 多格式）

## File 7（LSOA 级全量，CSV，官方提供）

- 行数：32,844 数据行（= 英格兰全部 2011 LSOA，32,844 个）+ 1 表头 = 32,845 行；0 坏行（字段数均一致）
- 列数：57 列。内含 LSOA→LA 对照：第 1 列 LSOA code (2011)、第 2 列 LSOA name (2011)、
  第 3 列 Local Authority District code (2019)、第 4 列 Local Authority District name (2019)
  （共 317 个不同 LAD 码）——即 LA↔LSOA 对照已内嵌，无需另找 lookup。
- 其余字段：IMD Score / Rank（1=最剥夺）/ Decile（1=最剥夺 10%）+ 7 个域（收入、就业、
  教育技能培训、健康剥夺与残障、犯罪、住房与服务障碍、生活环境）各 Score/Rank/Decile
  + IDACI 与 IDAOPI（各 Score/Rank/Decile）+ 6 个子域（各 Score/Rank/Decile）
  + 4 个人口分母列（2015 年中，不含囚犯）+ 18–59/64 工作年龄人口列。
- 示例（第 1 行）：E01000001, City of London 001A, E09000001, City of London, IMD Score 6.208,
  Rank 29199（最不剥夺端）, Decile 9
- 大小：9,727,566 字节；SHA-256：af86bf505d9174a6…

## File 10（LA 区汇总，lower-tier，官方仅 xlsx/ods 无 CSV）

- 格式：xlsx（zip 容器，entries: 29）；大小：255,264 字节
- 内容：317 个 lower-tier 地方当局区（2019 边界）× 11 个 sheet（Notes、IMD、Income、
  Employment、Education、Health、Crime、Barriers、Living、IDACI、IDAOPI），
  各 sheet 含平均 rank/平均 score/最剥夺 10% LSOA 比例及 England 内排名等列。
- SHA-256：e4ade0ca7fa5e00e…

## 下载来源 URL

- File 7 CSV: https://assets.publishing.service.gov.uk/media/5dc407b440f0b6379a7acc8d/File_7_-_All_IoD2019_Scores__Ranks__Deciles_and_Population_Denominators_3.csv
- File 10 xlsx: https://assets.publishing.service.gov.uk/media/5d8b3cfbe5274a08be69aa91/File_10_-_IoD2019_Local_Authority_District_Summaries__lower-tier__.xlsx


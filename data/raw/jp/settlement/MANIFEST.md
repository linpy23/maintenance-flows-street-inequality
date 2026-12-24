# MANIFEST — 日本 都道府県決算データ（Japan aggregate machine）

- 下载日期：2026-11-16
- 来源：e-Stat 地方財政状況調査（政府統計コード 00200251，都道府県分・調査表）
  与 総務省 都道府県決算状況調（公開 XLSX）；均为公开下载，无需注册/API key。
- 结构验证：本脚本下载后即时执行（列名/決算年度/47 都道府県/工作表名）；
  深度解析与跨源对账见 scripts/analysis/counterfactual/jp_machine.py 输出 data/processed/jp_machine/。

## e-Stat 調査表 CSV（Shift-JIS，单位千円）

| FY | 表 | statInfId | 文件 | 字节 | sha256 | 验证 |
|---|---|---|---|---|---|---|
| FY2019 | t07_4 (歳出内訳及び財源内訳（その4）) | 000032091873 | estat/FY2019/t07_4.csv | 302,866 | 02ba91cea5af6884… | 2112 rows, 決算年度=2019, 47 prefectures, header ok |
| FY2020 | t07_4 (歳出内訳及び財源内訳（その4）) | 000032188835 | estat/FY2020/t07_4.csv | 303,046 | d541cd7efb4b77b5… | 2112 rows, 決算年度=2020, 47 prefectures, header ok |
| FY2021 | t07_4 (歳出内訳及び財源内訳（その4）) | 000040045069 | estat/FY2021/t07_4.csv | 302,813 | b3005fbaa70476ef… | 2112 rows, 決算年度=2021, 47 prefectures, header ok |
| FY2022 | t07_4 (歳出内訳及び財源内訳（その4）) | 000040171283 | estat/FY2022/t07_4.csv | 302,726 | fd92611d9956e889… | 2112 rows, 決算年度=2022, 47 prefectures, header ok |
| FY2023 | t07_4 (歳出内訳及び財源内訳（その4）) | 000040231727 | estat/FY2023/t07_4.csv | 302,876 | f844a00331c43070… | 2112 rows, 決算年度=2023, 47 prefectures, header ok |
| FY2024 | t07_4 (歳出内訳及び財源内訳（その4）) | 000040374267 | estat/FY2024/t07_4.csv | 303,811 | 58154d7999292135… | 2112 rows, 決算年度=2024, 47 prefectures, header ok |
| FY2019 | t20 (維持補修費及び受託事業費の目的別の状況) | 000032091884 | estat/FY2019/t20.csv | 318,335 | 6603fba52ae2404b… | 2544 rows, 決算年度=2019, 47 prefectures, header ok |
| FY2020 | t20 (維持補修費及び受託事業費の目的別の状況) | 000032188846 | estat/FY2020/t20.csv | 318,356 | 5df526398c7a00a1… | 2544 rows, 決算年度=2020, 47 prefectures, header ok |
| FY2021 | t20 (維持補修費及び受託事業費の目的別の状況) | 000040045080 | estat/FY2021/t20.csv | 318,256 | 2d669cdba8986a35… | 2544 rows, 決算年度=2021, 47 prefectures, header ok |
| FY2022 | t20 (維持補修費及び受託事業費の目的別の状況) | 000040171294 | estat/FY2022/t20.csv | 318,210 | c205be9128c704ca… | 2544 rows, 決算年度=2022, 47 prefectures, header ok |
| FY2023 | t20 (維持補修費及び受託事業費の目的別の状況) | 000040231738 | estat/FY2023/t20.csv | 318,151 | 92c103c603e423ad… | 2544 rows, 決算年度=2023, 47 prefectures, header ok |
| FY2024 | t20 (維持補修費及び受託事業費の目的別の状況) | 000040374298 | estat/FY2024/t20.csv | 318,834 | 39dacbfc8abb728c… | 2544 rows, 決算年度=2024, 47 prefectures, header ok |
| FY2019 | t80 (道路関係経費の状況) | 000032091908 | estat/FY2019/t80.csv | 61,421 | 45bd19e219e8bc78… | 672 rows, 決算年度=2019, 47 prefectures, header ok |
| FY2020 | t80 (道路関係経費の状況) | 000032188870 | estat/FY2020/t80.csv | 61,540 | 5425876985b5dec5… | 672 rows, 決算年度=2020, 47 prefectures, header ok |
| FY2021 | t80 (道路関係経費の状況) | 000040045104 | estat/FY2021/t80.csv | 61,440 | 8856fb5f1063beba… | 672 rows, 決算年度=2021, 47 prefectures, header ok |
| FY2022 | t80 (道路関係経費の状況) | 000040171318 | estat/FY2022/t80.csv | 61,265 | 09e99f39f894093a… | 672 rows, 決算年度=2022, 47 prefectures, header ok |
| FY2023 | t80 (道路関係経費の状況) | 000040231762 | estat/FY2023/t80.csv | 61,103 | 6150806ce967c52b… | 672 rows, 決算年度=2023, 47 prefectures, header ok |
| FY2024 | t80 (道路関係経費の状況) | 000040374322 | estat/FY2024/t80.csv | 62,156 | e69efb05025ec6e7… | 672 rows, 決算年度=2024, 47 prefectures, header ok |

下载模板：https://www.e-stat.go.jp/stat-search/file-download?statInfId=<id>&fileKind=1
年度页模板：https://www.e-stat.go.jp/stat-search/files?page=1&layout=datalist&cycle=7&toukei=00200251&tstat=000001077755&tclass1=000001078091&tclass2=000001078092&tclass3val=0&year=<2020-2025>0&month=0

## 総務省 都道府県決算状況調 XLSX

| 年度 | 表 | main_content id | 文件 | 字节 | sha256 | 验证 |
|---|---|---|---|---|---|---|
| R01 | 5_2 | 000734647 | jokyo/table5-2_R01.xlsx | 62,764 | 3c00389f78c1cbfc… | sheet "第5表 目的別歳出内訳 5-2 都道府県別内訳" |
| R01 | 6_3 | 000734650 | jokyo/table6-3_R01.xlsx | 14,396 | ce7c83e254b66191… | sheet "第6表 性質別歳出内訳 6-3 維持補修費及び受託事業費" |
| R02 | 5_2 | 000795140 | jokyo/table5-2_R02.xlsx | 63,410 | dc0f49d9da77171d… | sheet "第5表 目的別歳出内訳 5-2 都道府県別内訳" |
| R02 | 6_3 | 000795143 | jokyo/table6-3_R02.xlsx | 14,880 | 97248adf05d7f50d… | sheet "第6表 性質別歳出内訳 6-3 維持補修費及び受託事業費" |
| R03 | 5_2 | 000865088 | jokyo/table5-2_R03.xlsx | 63,329 | 23ab19fe689f557c… | sheet "10 第5表 目的別歳出内訳 5-2 都道府県別内訳" |
| R03 | 6_3 | 000865091 | jokyo/table6-3_R03.xlsx | 14,866 | 5cc6fcbc27b1cf98… | sheet "13 第6表 性質別歳出内訳 6-3 維持補修費及び受託事業費" |
| R04 | 5_2 | 000930129 | jokyo/table5-2_R04.xlsx | 63,293 | ad3cc07314b2d8ad… | sheet "10 第5表 目的別歳出内訳 5-2 都道府県別内訳" |
| R04 | 6_3 | 000930132 | jokyo/table6-3_R04.xlsx | 14,863 | c7fc8f4fec5740f2… | sheet "13 第6表 性質別歳出内訳 6-3 維持補修費及び受託事業費" |
| R05 | 5_2 | 000994261 | jokyo/table5-2_R05.xlsx | 61,259 | ff932d2874943e0d… | sheet "10 第5表 目的別歳出内訳 5-2 都道府県別内訳" |
| R05 | 6_3 | 000994267 | jokyo/table6-3_R05.xlsx | 17,464 | c262ccc09d660417… | sheet "13 第6表 性質別歳出内訳 6-3 維持補修費及び受託事業費" |
| R06 | 5_2 | 001056128 | jokyo/table5-2_R06.xlsx | 61,822 | 55d07a63f1fb89ee… | sheet "10 第5表 目的別歳出内訳 5-2 都道府県別内訳" |
| R06 | 6_3 | 001056131 | jokyo/table6-3_R06.xlsx | 17,798 | 785a3c2077428fdf… | sheet "13 第6表 性質別歳出内訳 6-3 維持補修費及び受託事業費" |

索引页：https://www.soumu.go.jp/iken/zaisei/card.html；各年度页见 data/raw/jp/settlement/jokyo 文件名。
说明：5-2 为 目的別歳出内訳 都道府県別（道路橋りょう費 独立对账源）；
6-3 为 維持補修費及ひ受託事業費の目的別内訳（全国総括，道路/橋りょう维持 独立对账源）。

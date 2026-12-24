# -*- coding: utf-8 -*-
"""Fetch Japanese prefectural fiscal / road-stock data for the Japan 47-prefecture
aggregate counterfactual machine (2026-11-16).

Sources (all public downloads, no registration, no API key):
  1. e-Stat 地方財政状況調査, 都道府県分 > 調査表, fiscal years 2019-2024
     (e-Stat "year" 2020-2025; the FY2024 settlement is the latest published,
     FY2025 settlement not yet out as of 2026-11-16).
       Table 07-4  歳出内訳及び財源内訳（その4）   -> 性質 x 道路橋りょう費
       Table 20   維持補修費及び受託事業費の目的別の状況 -> maintenance road/bridge
       Table 80   道路関係経費の状況              -> road & bridge expenditure total
     Download via /stat-search/file-download?statInfId=...&fileKind=1 (CSV, Shift-JIS).
  2. 総務省 都道府県決算状況調 (settlement-status tables, XLSX):
       第5表5-2 目的別歳出内訳 都道府県別内訳   -> independent check of 道路橋りょう費
       第6表6-3 維持補修費及び受託事業費の目的別内訳 -> national road/bridge maintenance
     for 令和元年度-令和6年度 (FY2019-FY2024).
  3. 国土交通省 道路統計年報2025 (as-published XLSX):
       表4  都道府県別道路現況《合計》 -> road 実延長 for per-km normalization
       表41 橋梁形式別・都道府県別橋梁の現況《合計》 -> bridge counts / lengths

Files are downloaded into data/raw/jp/settlement/ and data/raw/jp/roadstats/.
Each directory receives a MANIFEST.md with URLs, download date, sha256 and the
structural verification result produced by this script.

The script only downloads and structurally verifies; all analysis lives in
scripts/analysis/counterfactual/jp_machine.py. Downloaded files are data, never executed.
"""

import hashlib
import io
import os
import sys
import time
import zipfile

import requests

sys.stdout.reconfigure(encoding='utf-8')

BASE = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
RAW = os.path.join(BASE, 'data', 'raw', 'jp')
SETT = os.path.join(RAW, 'settlement')
RS = os.path.join(RAW, 'roadstats')
DATE = '2026-11-16'

UA = {'User-Agent': 'jp-fiscal-fetch/1.0 (academic research data acquisition)'}

# ---------------------------------------------------------------- source maps
ESTAT_PAGE = ('https://www.e-stat.go.jp/stat-search/files?page=1&layout=datalist'
              '&cycle=7&toukei=00200251&tstat=000001077755&tclass1=000001078091'
              '&tclass2=000001078092&tclass3val=0&year={y}0&month=0')

# fiscal year -> e-Stat statInfId per table
ESTAT = {
    't07_4': {2019: '000032091873', 2020: '000032188835', 2021: '000040045069',
              2022: '000040171283', 2023: '000040231727', 2024: '000040374267'},
    't20':   {2019: '000032091884', 2020: '000032188846', 2021: '000040045080',
              2022: '000040171294', 2023: '000040231738', 2024: '000040374298'},
    't80':   {2019: '000032091908', 2020: '000032188870', 2021: '000040045104',
              2022: '000040171318', 2023: '000040231762', 2024: '000040374322'},
}
ESTAT_TITLES = {
    't07_4': '歳出内訳及び財源内訳（その4）',
    't20': '維持補修費及び受託事業費の目的別の状況',
    't80': '道路関係経費の状況',
}

# 総務省 都道府県決算状況調 xlsx ids (main_content)
JOKYO = {
    'R01': {'page': 'https://www.soumu.go.jp/iken/zaisei/r01_todohuken.html',
            '5_2': '000734647', '6_3': '000734650'},
    'R02': {'page': 'https://www.soumu.go.jp/iken/zaisei/r02_todohuken.html',
            '5_2': '000795140', '6_3': '000795143'},
    'R03': {'page': 'https://www.soumu.go.jp/iken/zaisei/r03_todohuken.html',
            '5_2': '000865088', '6_3': '000865091'},
    'R04': {'page': 'https://www.soumu.go.jp/iken/zaisei/r04_todohuken.html',
            '5_2': '000930129', '6_3': '000930132'},
    'R05': {'page': 'https://www.soumu.go.jp/iken/zaisei/r05_todohuken.html',
            '5_2': '000994261', '6_3': '000994267'},
    'R06': {'page': 'https://www.soumu.go.jp/iken/zaisei/r06_todohuken.html',
            '5_2': '001056128', '6_3': '001056131'},
}
JOKYO_BASE = 'https://www.soumu.go.jp/main_content/{id}.xlsx'
JOKYO_INDEX = 'https://www.soumu.go.jp/iken/zaisei/card.html'

RS_BASE = 'https://www.mlit.go.jp/road/ir/ir-data/tokei-nen/2025/xlsx/{f}'
RS_FILES = {
    'roadstat2025_t04_roads.xlsx': ('d_genkyou04.xlsx',
                                    '都道府県別道路現況《合計》（実延長等）'),
    'roadstat2025_t41_bridges.xlsx': ('k_genkyou41.xlsx',
                                      '橋梁形式別・都道府県別橋梁の現況《合計》（橋数・延長）'),
    'roadstat2025_t47_natl_outside_bridges.xlsx': ('k_genkyou47.xlsx',
                                                   '橋梁形式別・都道府県別橋梁の現況（一般国道・指定区間外；都道府県管理）'),
    'roadstat2025_t48_prefroad_bridges.xlsx': ('k_genkyou48.xlsx',
                                               '橋梁形式別・都道府県別橋梁の現況《都道府県道》'),
}
RS_INDEX = ('https://www.mlit.go.jp/road/ir/ir-data/tokei-nen/2025/nenpo02.html '
            '(道路の現況) / https://www.mlit.go.jp/road/ir/ir-data/tokei-nen/2025/nenpo03.html '
            '(橋梁の現況)')

PREF_EXPECT = 47


def fetch(url, timeout=120):
    last = None
    for attempt in range(4):
        try:
            r = requests.get(url, headers=UA, timeout=timeout)
            r.raise_for_status()
            return r.content
        except Exception as e:  # noqa: BLE001 - network flake retry
            last = e
            time.sleep(2 + 3 * attempt)
    raise RuntimeError(f'failed after retries: {url}: {last}')


def sha256(b):
    return hashlib.sha256(b).hexdigest()


def verify_estat_csv(content, fy):
    import csv
    txt = content.decode('shift_jis')
    rows = list(csv.reader(io.StringIO(txt)))
    assert '決算年度' in rows[0], 'missing 決算年度 header'
    body = [r for r in rows[1:] if len(r) > 9 and r[0].isdigit()]
    assert body, 'no data rows'
    years = {r[0] for r in body}
    assert years == {str(fy)}, f'unexpected 決算年度 {sorted(years)[:5]}'
    prefs = {r[4] for r in body if r[4]}
    assert len(prefs) >= PREF_EXPECT, f'prefecture count {len(prefs)}'
    return f'{len(body)} rows, 決算年度={fy}, {len(prefs)} prefectures, header ok'


def verify_jokyo_xlsx(content, slot):
    z = zipfile.ZipFile(io.BytesIO(content))
    import openpyxl
    import warnings
    warnings.filterwarnings('ignore')
    wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True)
    names = wb.sheetnames
    wb.close()
    name = names[0]
    if slot == '5_2':
        assert '目的別歳出' in name and ('5-2' in name or '５－２' in name), name
    else:
        assert '維持補修費' in name, name
    return f'sheet "{name}"'


def verify_roadstat_xlsx(content, fname):
    import openpyxl
    import warnings
    warnings.filterwarnings('ignore')
    wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True)
    names = wb.sheetnames
    wb.close()
    return f'sheet "{names[0]}"'


def main():
    os.makedirs(os.path.join(SETT, 'estat'), exist_ok=True)
    os.makedirs(os.path.join(SETT, 'jokyo'), exist_ok=True)
    os.makedirs(RS, exist_ok=True)

    est_rows, jok_rows, rs_rows = [], [], []

    # --- e-Stat tables -----------------------------------------------------
    for tab, by_fy in ESTAT.items():
        for fy, sid in sorted(by_fy.items()):
            outdir = os.path.join(SETT, 'estat', f'FY{fy}')
            os.makedirs(outdir, exist_ok=True)
            url = ('https://www.e-stat.go.jp/stat-search/file-download?'
                   f'statInfId={sid}&fileKind=1')
            content = fetch(url)
            vt = verify_estat_csv(content, fy)
            fn = os.path.join(outdir, f'{tab}.csv')
            with open(fn, 'wb') as f:
                f.write(content)
            est_rows.append((fy, tab, sid, url, sha256(content), len(content), vt))
            print(f'[estat] FY{fy} {tab}: {len(content):,} B  {vt}')

    # --- 総務省 決算状況調 ------------------------------------------------
    for ry, spec in JOKYO.items():
        for slot in ('5_2', '6_3'):
            url = JOKYO_BASE.format(id=spec[slot])
            content = fetch(url)
            vt = verify_jokyo_xlsx(content, slot)
            fn = os.path.join(SETT, 'jokyo', f'table{slot.replace("_", "-")}_{ry}.xlsx')
            with open(fn, 'wb') as f:
                f.write(content)
            jok_rows.append((ry, slot, spec[slot], url, spec['page'],
                             sha256(content), len(content), vt))
            print(f'[jokyo] {ry} table{slot}: {len(content):,} B  {vt}')

    # --- 道路統計年報 ------------------------------------------------------
    for fn, (src, label) in RS_FILES.items():
        url = RS_BASE.format(f=src)
        content = fetch(url)
        vt = verify_roadstat_xlsx(content, fn)
        out = os.path.join(RS, fn)
        with open(out, 'wb') as f:
            f.write(content)
        rs_rows.append((label, url, sha256(content), len(content), vt))
        print(f'[roadstats] {fn}: {len(content):,} B  {vt}')

    # --- manifests ---------------------------------------------------------
    lines = [f'# MANIFEST — 日本 都道府県決算データ（Japan aggregate machine）',
             '',
             f'- 下载日期：{DATE}',
             '- 来源：e-Stat 地方財政状況調査（政府統計コード 00200251，都道府県分・調査表）',
             '  与 総務省 都道府県決算状況調（公開 XLSX）；均为公开下载，无需注册/API key。',
             '- 结构验证：本脚本下载后即时执行（列名/決算年度/47 都道府県/工作表名）；',
             f'  深度解析与跨源对账见 scripts/analysis/counterfactual/jp_machine.py 输出 data/processed/jp_machine/。',
             '',
             '## e-Stat 調査表 CSV（Shift-JIS，单位千円）',
             '',
             '| FY | 表 | statInfId | 文件 | 字节 | sha256 | 验证 |',
             '|---|---|---|---|---|---|---|']
    for fy, tab, sid, url, h, n, vt in est_rows:
        lines.append(f'| FY{fy} | {tab} ({ESTAT_TITLES[tab]}) | {sid} | '
                     f'estat/FY{fy}/{tab}.csv | {n:,} | {h[:16]}… | {vt} |')
    lines += ['', '下载模板：https://www.e-stat.go.jp/stat-search/file-download?statInfId=<id>&fileKind=1',
              '年度页模板：' + ESTAT_PAGE.format(y='<2020-2025>'),
              '', '## 総務省 都道府県決算状況調 XLSX',
              '', '| 年度 | 表 | main_content id | 文件 | 字节 | sha256 | 验证 |',
              '|---|---|---|---|---|---|---|']
    for ry, slot, sid, url, page, h, n, vt in jok_rows:
        lines.append(f'| {ry} | {slot} | {sid} | jokyo/table{slot.replace("_", "-")}_{ry}.xlsx | '
                     f'{n:,} | {h[:16]}… | {vt} |')
    lines += ['', f'索引页：{JOKYO_INDEX}；各年度页见 data/raw/jp/settlement/jokyo 文件名。',
              '说明：5-2 为 目的別歳出内訳 都道府県別（道路橋りょう費 独立对账源）；',
              '6-3 为 維持補修費及ひ受託事業費の目的別内訳（全国総括，道路/橋りょう维持 独立对账源）。']
    with open(os.path.join(SETT, 'MANIFEST.md'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')

    lines = [f'# MANIFEST — 道路統計年報2025（MLIT）',
             '',
             f'- 下载日期：{DATE}',
             f'- 索引页：{RS_INDEX}',
             '- 用途：prefecture 路长（表4 実延長）与 桥数/桥长（表41 全道路桥、表48 都道府县道桥、'
             '表47 一般国道指定区间外桥=都道府县管理），作为聚合机器的几何分母。',
             '',
             '| 内容 | 文件 | 字节 | sha256 | 验证 | 下载 URL |',
             '|---|---|---|---|---|---|']
    for label, url, h, n, vt in rs_rows:
        lines.append(f'| {label} | {os.path.basename(url)} | {n:,} | {h[:16]}… | {vt} | {url} |')
    with open(os.path.join(RS, 'MANIFEST.md'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')

    print('\n[done] manifests written:')
    print(' ', os.path.join(SETT, 'MANIFEST.md'))
    print(' ', os.path.join(RS, 'MANIFEST.md'))


if __name__ == '__main__':
    main()

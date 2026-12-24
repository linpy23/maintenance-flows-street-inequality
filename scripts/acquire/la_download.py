# -*- coding: utf-8 -*-
"""
LA control-city data download for the San Diego equity-policy comparison.

Sources (all through local proxy http://127.0.0.1:7897, VPN on):
  1. StreetsLA Inventory (GeoHub, owner streetsla_lahub) layer "Streets_Public_20260601"
     - FeatureServer: https://services5.arcgis.com/7nsPwEMP38bSkCjy/arcgis/rest/services/StreetsLA_Inventory/FeatureServer/0
     - segment-level street condition: PCI_STATUS (Good/Fair/Poor), AGE, geometry. 69,261 rows.
  2. StreetsLA PPP 2025-26 paving program (GeoHub, streetsla_lahub), WFS layer
     "_025-26_Pavement_Projects": 2,179 project rows (SLURRY/RESURFACING), FY 25-26.
     - WFS: https://dservices5.arcgis.com/7nsPwEMP38bSkCjy/arcgis/services/StreetsLA_PPP_2025_to_2026_SUBJECT_TO_CHANGE/WFSServer
       (FeatureServer twin is 403; only WFS allowed. Output CSV.)
  3. BSS Pavement Preservation Annual Data FY10-13 (data.lacity.org qer2-sxr5), aggregated.

Notes on what does NOT exist / failed:
  - data.lacity.org dataset d9rz-k88a (PCI) requires login: all Socrata endpoints
    (api/views/*, resource/*, rows.csv) return 403 authentication_required.
  - Legacy BSS "Street Pavement Condition" FeatureServer (services1.arcgis.com
    /PTh9WC0Sf2WS7AAq/.../Assessment, last modified 2017-11, numeric PCI) is dead
    ({"error":{"code":400,"message":"Invalid URL"}}); app item deleted on ArcGIS Online.
  => no public second PCI snapshot; no numeric PCI. See manifest for details.
"""
import csv
import datetime
import json
import os
import sys
import time
import urllib.parse
import urllib.request

PROJ = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))

OUTDIR = f'{PROJ}/data/raw/la'
PROXY = 'http://127.0.0.1:7897'

INV_URL = ('https://services5.arcgis.com/7nsPwEMP38bSkCjy/arcgis/rest/services/'
           'StreetsLA_Inventory/FeatureServer/0/query')
INV_FIELDS = ('OBJECTID,SECT_ID,ST_DIR,ST_NAME,ST_FROM,ST_TO,ST_TYPE,ST_SURFACE,'
              'ST_LENGTH,ST_WIDTH,CD_1,CD_2,CD_3,NC,NC_NAME,MAINT_AREA,PCI_STATUS,'
              'AGE,CONSTRUCTION,CL_MILES')


def opener():
    return urllib.request.build_opener(urllib.request.ProxyHandler(
        {'http': PROXY, 'https': PROXY}))


def fetch(url, timeout=300, retries=4):
    for i in range(retries):
        try:
            with opener().open(url, timeout=timeout) as r:
                return r.read()
        except Exception as e:
            print(f'  retry {i} ({type(e).__name__}: {e})', file=sys.stderr)
            time.sleep(3 * (i + 1))
    raise RuntimeError(f'failed after retries: {url[:120]}')


def download_inventory():
    page = 2000
    feats = []
    offset = 0
    total = None
    while True:
        q = {
            'where': '1=1', 'outFields': INV_FIELDS, 'returnGeometry': 'true',
            'outSR': '4326', 'resultRecordCount': page, 'resultOffset': offset,
            'f': 'json'}
        url = INV_URL + '?' + urllib.parse.urlencode(q)
        raw = fetch(url)
        d = json.loads(raw.decode('utf-8'))
        if 'error' in d:
            raise RuntimeError(f'inventory query error at offset {offset}: {d["error"]}')
        if total is None:
            total = d.get('count') if 'count' in d else None
            print(f'  inventory total (server): {total}')
        feats.extend(d.get('features', []))
        nt = d.get('exceededTransferLimit')
        if nt is False or nt is None:
            break
        offset += page
        print(f'  page offset={offset} rows_so_far={len(feats)}')
        if offset > 200000:
            raise RuntimeError('runaway pagination')

    def esri_to_geojson(g):
        if not g:
            return None
        paths = g.get('paths')
        if paths is None:
            return None
        if len(paths) == 1:
            return {'type': 'LineString', 'coordinates': paths[0]}
        return {'type': 'MultiLineString', 'coordinates': paths}

    fc = {'type': 'FeatureCollection',
          'features': [{'type': 'Feature',
                        'properties': f['attributes'],
                        'geometry': esri_to_geojson(f.get('geometry'))} for f in feats]}
    os.makedirs(OUTDIR, exist_ok=True)
    path = f'{OUTDIR}/la_streets_inventory.geojson'
    with open(path, 'w', encoding='utf-8') as fh:
        json.dump(fc, fh)
    print(f'WROTE {path}: {len(feats)} features')
    return len(feats)


def download_ppp():
    tn = 'StreetsLA_PPP_2025_to_2026_SUBJECT_TO_CHANGE:_025-26_Pavement_Projects'
    base = ('https://dservices5.arcgis.com/7nsPwEMP38bSkCjy/arcgis/services/'
            'StreetsLA_PPP_2025_to_2026_SUBJECT_TO_CHANGE/WFSServer')
    q = {'service': 'WFS', 'version': '2.0.0', 'request': 'GetFeature',
         'typeNames': tn, 'outputFormat': 'CSV'}
    url = base + '?' + urllib.parse.urlencode(q)
    raw = fetch(url)
    path = f'{OUTDIR}/la_ppp_fy2526_projects.csv'
    with open(path, 'wb') as fh:
        fh.write(raw)
    n = sum(1 for _ in open(path, encoding='utf-8')) - 1
    print(f'WROTE {path}: {len(raw)} bytes, {n} rows')
    return n


def download_bss_fy():
    url = 'https://data.lacity.org/api/views/qer2-sxr5/rows.csv?accessType=DOWNLOAD'
    raw = fetch(url)
    path = f'{OUTDIR}/la_bss_preservation_fy10_13.csv'
    with open(path, 'wb') as fh:
        fh.write(raw)
    n = sum(1 for _ in open(path, encoding='utf-8')) - 1
    print(f'WROTE {path}: {len(raw)} bytes, {n} rows')
    return n


def write_manifest(n_inv, n_ppp, n_bss):
    m = f"""# LA（对照城市）数据下载清单 — manifest

- 下载时间（UTC+8）：{datetime.datetime.now():%Y-%m-%d %H:%M}
- 下载方式：本机代理 http://127.0.0.1:7897（VPN 开）；脚本 scripts/acquire/la_download.py
- 用途：San Diego 公平政策（CP 800-14, 2022-12）的 LA 无政策对照

## 1. StreetsLA Inventory（路段级状况，GeoHub）

- 门户：https://geohub.lacity.org/（item "StreetsLA Inventory"，owner streetsla_lahub）
- 服务：https://services5.arcgis.com/7nsPwEMP38bSkCjy/arcgis/rest/services/StreetsLA_Inventory/FeatureServer/0
  图层名 Streets_Public_20260601（数据截至 2026-06-01）
- 文件：la_streets_inventory.geojson（FeatureCollection，WGS84，分页 query 拼接）
- 行数：{n_inv} 段
- 关键字段：SECT_ID、ST_NAME、ST_TYPE、ST_SURFACE、ST_LENGTH/ST_WIDTH、
  CD_1..3（council district）、NC/NC_NAME（neighborhood council）、MAINT_AREA、
  **PCI_STATUS（Good/Fair/Poor，分类，无数值 PCI）**、AGE（年）、CONSTRUCTION、CL_MILES
- PCI_STATUS 分布：Good 43,320 / Fair 13,117 / Poor 12,812 / null 12（服务端统计）
- 注意：**无数值 PCI、无历史快照**——LA 公开面只有当前分类状况。

## 2. StreetsLA PPP 2025-26 铺路计划（项目清单）

- 门户：https://geohub.lacity.org/（item "StreetsLA PPP 2025 to 2026 SUBJECT TO CHANGE"，streetsla_lahub，创建 2025-07-15）
- 服务：WFS https://dservices5.arcgis.com/7nsPwEMP38bSkCjy/arcgis/services/StreetsLA_PPP_2025_to_2026_SUBJECT_TO_CHANGE/WFSServer
  （同源的 FeatureServer 403，仅 WFS 开放；输出 CSV 含 WKT Shape）
- 文件：la_ppp_fy2526_projects.csv
- 行数：{n_ppp} 行，全部 FY_PROG=25-26
- 构成：WORKTYPE SLURRY 1,938 / RESURFACING 234 / 空白 7；
  FUNDING=PPP（slurry）1,938 / PAVEMENT PRESERVATION（resurfacing）234；
  STATUS 多为 COMPLETED（2025-08~2026-06）与 SCHEDULED FOR 6/2026；
  SS_TYPE 1: 1,575, 2: 370；按 council district 全覆盖（CD12 最多 359）
- 连接键：SECT_ID → 库存层 SECT_ID

## 3. BSS Pavement Preservation Annual Data（汇总口径 FY10–13）

- 门户：https://data.lacity.org/d/qer2-sxr5（BSS，更新 2014-05-30）
- 文件：la_bss_preservation_fy10_13.csv；行数：{n_bss}
- 字段：date、date_name、resurfacing、reconstruction、pavement_preservation_total、
  slurry_seal、total_centerline_miles、small_asphalt_repairs（年度汇总，无路段级）

## 失败/局限（如实记录）

1. **d9rz-k88a（任务指定 PCI 数据集，data.lacity.org）需登录**：
   /d/d9rz-k88a 302→/login；api/views/d9rz-k88a.json、resource/d9rz-k88a.*、rows.csv
   全部 403 {{authentication_required}}。用户 Chrome 亦未登录该门户。未下载。
2. **历史数值 PCI 快照不存在于公开面**：BSS 旧 Street Assessment Map 的 ArcGIS app
   （labss.maps.arcgis.com appid af0a4dab5c594ab8bbb22b525c628c95，来自 controllerdata
   .lacity.org/d/bnp5-r4wj 与 bss.lacity.org 2021 存档页）已删除（Item does not exist）；
   GeoHub 老要素服务 services1.arcgis.com/PTh9WC0Sf2WS7AAq/.../Assessment/FeatureServer/0
   （2015-09 建、2017-11 改，数值 PCI）返回 Invalid URL——已死。
   ⇒ LA 无 2016+2023 双快照 → 政策 DID（优先级 A）不可行；执行优先级 B（分配函数+收入分层）。
3. LA County 06037 ACS 收入（B19013 BG 级）从 data/raw/acs/ 全国 .dat 缓存提取，
   与 acs_income_bg.csv 同源同口径（脚本 scripts/acquire/la_acs_extract.py）。
"""
    with open(f'{OUTDIR}/manifest.md', 'w', encoding='utf-8') as fh:
        fh.write(m)
    print(f'WROTE {OUTDIR}/manifest.md')


if __name__ == '__main__':
    n_inv = download_inventory()
    n_ppp = download_ppp()
    n_bss = download_bss_fy()
    write_manifest(n_inv, n_ppp, n_bss)
    print('ALL DONE')

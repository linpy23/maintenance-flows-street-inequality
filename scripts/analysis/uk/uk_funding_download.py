# -*- coding: utf-8 -*-
"""Paper 18 第二波补强：英国地方当局道路资金与路长数据下载（评估英国版 beta 的可行性）

三个数据集（全部英格兰口径，逐当局逐年）：
  1. RO2 收入支出（Highways and Transport Services，含各维修科目线）：
     DLUHC/MHCLG "Revenue Outturn"，来源页 "individual local authority data - outturn"
     2008/09–2025/26（18 年）。2025/26 为 first release（非最终口径，manifest 中已标注）。
  2. COR 道路资本支出（roads / street lighting / road safety）：
     MHCLG "Capital Outturn Return"，来源页 "individual local authority data"
     2008/09–2024/25（17 年）。早年（2008/09–2011/12）无独立的道路专项文件时，
     回退下载该页全部 COR1/COR4 等文件（道路资本支出包含在"按服务分类"表内）。
  3. RDL 路长（逐当局按等级，英里+公里）：DfT Road Length Statistics
     当年 6 表 ods + 2021/2022/2023/pre-2021 四个 zip（zip 内含各年全部 RDL 表）。
  辅助：RO 多年时间序列 CSV（Revenue Outturn time series v4）+ 元数据 ods；
        RDC0310（DfT 维修支出表，全国口径参考）+ 其口径指南页 HTML。

下载策略：直连 gov.uk；失败自动回退本机代理 127.0.0.1:7897。
产出目录：data/raw/uk/funding/ 下 ro2/ cor/ rdl/ ro_multiyear/ docs/，
并生成 _download_report.json（文件大小、SHA-256、sheet 结构、行数、表头预览）。
ODS 用纯标准库解析（沿用 uk_dft_download.py 的 parse_ods）；旧 .xls 用 xlrd；
RO2/COR 数据 sheet 顺带导出同名 CSV（沿用 data/raw/uk/rdc/ 的 __<sheet>.csv 约定）。
"""
import csv
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import zipfile
import xml.etree.ElementTree as ET
from datetime import datetime, timezone


def retry_open(fn, tries=4, delay=2.0):
    """ShareCache 同步/杀软会对刚写入的文件瞬时加锁，读失败重试。"""
    for i in range(tries):
        try:
            return fn()
        except PermissionError:
            if i == tries - 1:
                raise
            time.sleep(delay)

BASE = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..')), 'data\\raw\\uk\\funding'

PROXY = "http://127.0.0.1:7897"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Paper18-uk-funding/1.0"
GOV = "https://www.gov.uk"

# ---------------- 来源页清单（从 collections 页面人工核对，2026-10-25） ----------------
RO_PAGES = {  # DLUHC Revenue Outturn — individual local authority data - outturn
    "2008-09": "/government/statistics/local-authority-revenue-expenditure-and-financing-england-2008-to-2009-individual-local-authority-data",
    "2009-10": "/government/statistics/local-authority-revenue-expenditure-and-financing-england-2009-to-2010-individual-local-authority-data-outturn",
    "2010-11": "/government/statistics/local-authority-revenue-expenditure-and-financing-england-2010-to-2011-individual-local-authority-data--5",
    "2011-12": "/government/statistics/local-authority-revenue-expenditure-and-financing-england-2011-to-2012-individual-local-authority-data--2",
    "2012-13": "/government/statistics/local-authority-revenue-expenditure-and-financing-england-2012-to-2013-individual-local-authority-data-outturn",
    "2013-14": "/government/statistics/local-authority-revenue-expenditure-and-financing-england-2013-to-2014-individual-local-authority-data-outturn",
    "2014-15": "/government/statistical-data-sets/local-authority-revenue-expenditure-and-financing-england-2014-to-2015-individual-local-authority-data-outturn",
    "2015-16": "/government/statistics/local-authority-revenue-expenditure-and-financing-england-2015-to-2016-individual-local-authority-data-outturn",
    "2016-17": "/government/statistics/local-authority-revenue-expenditure-and-financing-england-2016-to-2017-individual-local-authority-data-outturn",
    "2017-18": "/government/statistics/local-authority-revenue-expenditure-and-financing-england-2017-to-2018-individual-local-authority-data-outturn",
    "2018-19": "/government/statistics/local-authority-revenue-expenditure-and-financing-england-2018-to-2019-individual-local-authority-data-outturn",
    "2019-20": "/government/statistics/local-authority-revenue-expenditure-and-financing-england-2019-to-2020-individual-local-authority-data-outturn",
    "2020-21": "/government/statistics/local-authority-revenue-expenditure-and-financing-england-2020-to-2021-individual-local-authority-data-outturn",
    "2021-22": "/government/statistics/local-authority-revenue-expenditure-and-financing-england-2021-to-2022-individual-local-authority-data-outturn",
    "2022-23": "/government/statistics/local-authority-revenue-expenditure-and-financing-england-2022-to-2023-individual-local-authority-data-outturn",
    "2023-24": "/government/statistics/local-authority-revenue-expenditure-and-financing-england-2023-to-2024-individual-local-authority-data-outturn",
    "2024-25": "/government/statistics/local-authority-revenue-expenditure-and-financing-england-2024-to-2025-individual-local-authority-data-outturn",
    "2025-26": "/government/statistics/local-authority-revenue-expenditure-and-financing-england-2025-to-2026-individual-local-authority-data-outturn",
}
COR_PAGES = {  # MHCLG Capital Outturn Return — individual local authority data
    "2008-09": "/government/statistics/local-authority-capital-expenditure-and-financing-in-england-2008-to-2009-individual-local-authority-data",
    "2009-10": "/government/statistics/local-authority-capital-expenditure-and-financing-in-england-2009-to-2010-individual-local-authority-data",
    "2010-11": "/government/statistics/local-authority-capital-expenditure-and-financing-to-england-2010-to-2011-individual-local-authority-data",
    "2011-12": "/government/statistics/local-authority-capital-expenditure-and-financing-in-england-2011-to-2012-individual-local-authority-data",
    "2012-13": "/government/statistics/local-authority-capital-expenditure-and-financing-in-england-2012-to-2013-individual-local-authority-data",
    "2013-14": "/government/statistics/local-authority-capital-expenditure-and-financing-in-england-2013-to-2014-individual-local-authority-data",
    "2014-15": "/government/statistics/local-authority-capital-expenditure-and-financing-in-england-2014-to-2015-individual-local-authority-data",
    "2015-16": "/government/statistics/local-authority-capital-expenditure-and-financing-in-england-2015-to-2016-individual-local-authority-data",
    "2016-17": "/government/statistics/local-authority-capital-expenditure-and-financing-in-england-2016-to-2017-individual-local-authority-data",
    "2017-18": "/government/statistics/local-authority-capital-expenditure-and-financing-in-england-2017-to-2018-individual-local-authority-data",
    "2018-19": "/government/statistics/local-authority-capital-expenditure-and-receipts-in-england-2018-to-2019-individual-local-authority-data",
    "2019-20": "/government/statistics/local-authority-capital-expenditure-and-receipts-in-england-2019-to-2020-individual-local-authority-data",
    "2020-21": "/government/statistics/local-authority-capital-expenditure-and-receipts-in-england-2020-to-2021-individual-local-authority-data",
    "2021-22": "/government/statistics/local-authority-capital-expenditure-and-receipts-in-england-2021-to-2022-individual-local-authority-data",
    "2022-23": "/government/statistics/local-authority-capital-expenditure-and-receipts-in-england-2022-to-2023-individual-local-authority-data",
    "2023-24": "/government/statistics/local-authority-capital-expenditure-and-receipts-in-england-2023-to-2024-individual-local-authority-data",
    "2024-25": "/government/statistics/local-authority-capital-expenditure-and-receipts-in-england-2024-to-2025-individual-local-authority-data",
}
RDL_PAGE = "/government/statistical-data-sets/road-length-statistics-rdl"
RDC_PAGE = "/government/statistical-data-sets/road-condition-statistics-data-tables-rdc"
RO_MULTI_PAGE = "/government/statistics/local-authority-revenue-expenditure-and-financing-england-revenue-outturn-multi-year-data-set"
GUIDANCE_PAGE = "https://www.gov.uk/government/publications/road-network-size-and-condition-statistics-guidance/guidance-to-maintenance-expenditure-table-rdc0310"

ASSET_RE = re.compile(r'<a[^>]+href="(https://assets\.publishing\.service\.gov\.uk[^"]+)"[^>]*>(.*?)</a>', re.S)
TITLE_RE = re.compile(r"<title>(.*?)</title>", re.S)


def http_get(url, out_path, timeout=300):
    """直连下载；失败回退本机代理。返回 (ok, label, bytes)。"""
    for label, extra in [("direct", []), ("proxy", ["-x", PROXY])]:
        try:
            r = subprocess.run(
                ["curl", "-s", "--max-time", str(timeout), "-A", UA, "-L",
                 "-o", out_path, *extra, url],
                capture_output=True, text=True, timeout=timeout + 30)
            if r.returncode == 0 and os.path.exists(out_path) and os.path.getsize(out_path) > 0:
                return True, label, os.path.getsize(out_path)
        except Exception as e:  # noqa: BLE001
            print(f"  [{label}] failed: {e}", file=sys.stderr)
    return False, None, 0


def download(url, out_path, force=False, min_bytes=500):
    if not force and os.path.exists(out_path) and os.path.getsize(out_path) > min_bytes:
        return True, "cached", os.path.getsize(out_path)
    ok, label, size = http_get(url, out_path)
    if ok:
        print(f"  OK  [{label}] {os.path.basename(out_path)} ({size:,} B)")
    else:
        print(f"  FAIL {os.path.basename(out_path)} <- {url}", file=sys.stderr)
    return ok, label, size


def fetch_page(page_url):
    """抓取 gov.uk 页面 HTML，返回 (标题, [(链接文本, assets href), ...], 更新时间)。"""
    html = subprocess.run(
        ["curl", "-s", "--max-time", "60", "-A", UA, "-L", page_url],
        capture_output=True, text=True, timeout=90).stdout
    title = TITLE_RE.search(html)
    title = title.group(1).strip() if title else ""
    m = re.search(r'<time datetime="([^"]+)"', html)
    updated = m.group(1) if m else ""
    links = []
    for am in ASSET_RE.finditer(html):
        txt = re.sub(r"<[^>]+>", "", am.group(2)).strip()
        txt = txt.replace("&amp;", "&")
        links.append((txt, am.group(1)))
    return title, links, updated


# ---------------- ODS 解析（纯标准库，沿用 uk_dft_download.py） ----------------
NS = {
    "table": "urn:oasis:names:tc:opendocument:xmlns:table:1.0",
    "office": "urn:oasis:names:tc:opendocument:xmlns:office:1.0",
    "text": "urn:oasis:names:tc:opendocument:xmlns:text:1.0",
}


def parse_ods(path):
    """返回 {sheet: [ [cell,...], ... ]}（展开 repeated 行列）。"""
    def _do():
        z = zipfile.ZipFile(path)
        root = ET.fromstring(z.read("content.xml"))
        return z, root
    z, root = retry_open(_do)
    out = {}
    for tbl in root.iter(f"{{{NS['table']}}}table"):
        name = tbl.get(f"{{{NS['table']}}}name")
        rows = []
        for tr in tbl.iter(f"{{{NS['table']}}}table-row"):
            rep_r = int(tr.get(f"{{{NS['table']}}}number-rows-repeated", "1") or 1)
            cells = []
            for tc in tr.iter(f"{{{NS['table']}}}table-cell"):
                rep_c = int(tc.get(f"{{{NS['table']}}}number-columns-repeated", "1") or 1)
                v = tc.get(f"{{{NS['office']}}}value")
                if v is None:
                    v = "".join(p.text or "" for p in tc.iter(f"{{{NS['text']}}}p"))
                cells.extend([v] * min(rep_c, 500))
            for _ in range(min(rep_r, 500)):
                rows.append(cells)
        out[name] = rows
    return out


def parse_xls(path):
    """旧 .xls：xlrd 解析，返回 {sheet: rows}。python -I 下用户 site-packages
    不在 sys.path，xlrd 装在那里时手动补回。"""
    def _do():
        try:
            import xlrd  # noqa: PLC0415
        except ImportError:
            import site  # noqa: PLC0415
            sys.path.append(site.getusersitepackages())
            import xlrd  # noqa: PLC0415
        wb = xlrd.open_workbook(path)
        out = {}
        for sh in wb.sheets():
            rows = []
            for i in range(sh.nrows):
                rows.append([sh.cell_value(i, j) for j in range(sh.ncols)])
            out[sh.name] = rows
        return out
    return retry_open(_do)


def sha256(path):
    h = hashlib.sha256()
    with retry_open(lambda: open(path, "rb")) as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def export_sheet_csv(dirpath, fname, sheet, rows, max_cols=80):
    stem = fname.rsplit(".", 1)[0]
    safe = re.sub(r'[<>:"/\\|?*\'%#]+', "_", sheet).replace(" ", "_")[:60]
    out = os.path.join(dirpath, f"{stem}__{safe}.csv")
    with open(out, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        for r in rows:
            w.writerow([str(c) for c in r[:max_cols]])
    return out


def parse_xlsx(path):
    """.xlsx：pandas+openpyxl 解析，返回 {sheet: rows}。"""
    def _do():
        import pandas as pd  # noqa: PLC0415
        sheets = pd.read_excel(path, sheet_name=None, header=None, dtype=object)
        out = {}
        for sn, df in sheets.items():
            rows = []
            for r in df.values.tolist():
                rows.append(["" if pd.isna(c) else c for c in r])
            out[sn] = rows
        return out
    return retry_open(_do)


def parse_any(path):
    if path.endswith(".ods"):
        return parse_ods(path)
    if path.endswith(".xls"):
        return parse_xls(path)
    if path.endswith(".xlsx"):
        return parse_xlsx(path)
    raise ValueError(f"unsupported: {path}")


def describe(dirpath, fname, sheets):
    """产出每 sheet 的行列数与表头预览，写入 report。"""
    info = {}
    for sn, rows in sheets.items():
        info[sn] = {
            "rows": len(rows),
            "cols": max((len(r) for r in rows), default=0),
            "head": [str(c)[:40] for c in (rows[0] if rows else [])[:12]],
        }
    return info


def main():
    os.makedirs(BASE, exist_ok=True)
    subdirs = {k: os.path.join(BASE, v) for k, v in
               {"ro2": "ro2", "cor": "cor", "rdl": "rdl", "multi": "ro_multiyear", "docs": "docs"}.items()}
    for d in subdirs.values():
        os.makedirs(d, exist_ok=True)
    report = {"downloaded_at": datetime.now(timezone.utc).astimezone().isoformat(),
              "pages": {}, "files": {}}

    # ---- 1. RO2 收入支出 ----
    print("== RO2 (Revenue Outturn highways and transport services) ==")
    for yr, slug in RO_PAGES.items():
        page = GOV + slug
        title, links, updated = fetch_page(page)
        report["pages"][page] = {"title": title, "updated": updated}
        cands = [(t, u) for t, u in links if "RO2" in os.path.basename(u).upper()]
        if not cands:
            cands = [(t, u) for t, u in links if "highways and transport" in t.lower()]
        if not cands:
            print(f"  !! {yr}: no RO2 attachment found on page", file=sys.stderr)
            continue
        t, u = cands[0]
        fname = os.path.basename(u)
        out = os.path.join(subdirs["ro2"], fname)
        ok, label, size = download(u, out)
        if not ok:
            continue
        # 解析 + CSV 导出（导出前 20 个 sheet 的数据表；跳过封面类）
        skip = {"Cover_page", "Table_of_contents", "Contents", "Notes", "Definitions"}
        try:
            sheets = parse_any(out)
        except Exception as e:  # noqa: BLE001
            print(f"  !! parse fail {fname}: {e}", file=sys.stderr)
            sheets = {}
        for sn, rows in sheets.items():
            if sn in skip or not rows:
                continue
            export_sheet_csv(subdirs["ro2"], fname, sn, rows)
        report["files"][out] = {"url": u, "page": page, "page_title": title,
                                "year": yr, "kind": "ro2", "size": size,
                                "sha256": sha256(out), "sheets": describe(subdirs["ro2"], fname, sheets)}

    # ---- 2. COR 道路资本支出 ----
    print("== COR (Capital Outturn Return — roads) ==")
    # 清理早期版本导出的无年份前缀 CSV（本脚本可完全再生，保证幂等）
    for _f in os.listdir(subdirs["cor"]):
        if _f.endswith(".csv") and not re.match(r"\d{4}-\d{2}_", _f):
            os.remove(os.path.join(subdirs["cor"], _f))
    for yr, slug in COR_PAGES.items():
        page = GOV + slug
        title, links, updated = fetch_page(page)
        report["pages"][page] = {"title": title, "updated": updated}
        cands = [(t, u) for t, u in links
                 if re.search(r"(roads|COR_A2|A2)", os.path.basename(u) + " " + t, re.I)]
        fallback = bool(cands)
        if not cands:  # 早年无独立道路文件：整页 COR 文件全下
            cands = links
        for t, u in cands:
            fname = os.path.basename(u)
            if not fname.lower().endswith((".ods", ".xls", ".xlsx")):
                continue
            # 近年 COR_A2 等附件跨年同名，保存时加年份前缀防止相互覆盖
            pfx_fname = f"{yr}_{fname}"
            out = os.path.join(subdirs["cor"], pfx_fname)
            ok, label, size = download(u, out)
            if not ok:
                continue
            try:
                sheets = parse_any(out)
            except Exception as e:  # noqa: BLE001
                print(f"  !! parse fail {fname}: {e}", file=sys.stderr)
                sheets = {}
            for sn, rows in sheets.items():
                if sn in {"Cover_page", "Table_of_contents", "Contents"} or not rows:
                    continue
                export_sheet_csv(subdirs["cor"], pfx_fname, sn, rows)
            report["files"][out] = {"url": u, "page": page, "page_title": title,
                                    "year": yr, "kind": "cor",
                                    "fallback_all": not fallback, "size": size,
                                    "sha256": sha256(out),
                                    "sheets": describe(subdirs["cor"], fname, sheets)}

    # ---- 3. RDL 路长 ----
    print("== RDL (road lengths) ==")
    title, links, updated = fetch_page(GOV + RDL_PAGE)
    report["pages"][GOV + RDL_PAGE] = {"title": title, "updated": updated}
    zips = [u for t, u in links if u.endswith(".zip")]
    odss = [u for t, u in links if u.endswith(".ods")]
    for u in odss:
        fname = os.path.basename(u)
        out = os.path.join(subdirs["rdl"], fname)
        ok, label, size = download(u, out)
        if ok:
            try:
                sheets = parse_ods(out)
            except Exception as e:  # noqa: BLE001
                print(f"  !! parse fail {fname}: {e}", file=sys.stderr)
                sheets = {}
            for sn, rows in sheets.items():
                if sn in {"Cover_page", "Table_of_contents", "Contents"} or not rows:
                    continue
                export_sheet_csv(subdirs["rdl"], fname, sn, rows)
            report["files"][out] = {"url": u, "page": GOV + RDL_PAGE, "year": "current",
                                    "kind": "rdl", "size": size, "sha256": sha256(out),
                                    "sheets": describe(subdirs["rdl"], fname, sheets)}
    for u in zips:
        fname = os.path.basename(u)
        out = os.path.join(subdirs["rdl"], fname)
        ok, label, size = download(u, out)
        if not ok:
            continue
        zdir = os.path.join(subdirs["rdl"], fname.replace(".zip", "_extracted"))
        os.makedirs(zdir, exist_ok=True)
        with zipfile.ZipFile(out) as z:
            names = z.namelist()
            z.extractall(zdir)
        report["files"][out] = {"url": u, "page": GOV + RDL_PAGE, "year": "zip",
                                "kind": "rdl_zip", "size": size, "sha256": sha256(out),
                                "entries": names[:60], "n_entries": len(names),
                                "extracted_to": zdir}

    # ---- 4. RO 多年时间序列 ----
    print("== RO multi-year time series ==")
    title, links, updated = fetch_page(GOV + RO_MULTI_PAGE)
    report["pages"][GOV + RO_MULTI_PAGE] = {"title": title, "updated": updated}
    for t, u in links:
        fname = os.path.basename(u)
        if fname.endswith(".csv"):
            out = os.path.join(subdirs["multi"], fname)
            ok, label, size = download(u, out)
            if ok:
                import pandas as pd  # noqa: PLC0415
                try:
                    df = pd.read_csv(out, low_memory=False, nrows=5)
                    n = sum(1 for _ in open(out, encoding="utf-8", errors="ignore"))
                    report["files"][out] = {"url": u, "page": GOV + RO_MULTI_PAGE,
                                            "kind": "ro_multi_csv", "size": size,
                                            "sha256": sha256(out), "n_lines": n,
                                            "cols": list(df.columns)[:40]}
                except Exception as e:  # noqa: BLE001
                    print(f"  !! csv preview fail: {e}", file=sys.stderr)
                    report["files"][out] = {"url": u, "kind": "ro_multi_csv", "size": size,
                                            "sha256": sha256(out)}
        elif fname.endswith(".ods"):
            out = os.path.join(subdirs["multi"], fname)
            ok, label, size = download(u, out)
            if ok:
                try:
                    sheets = parse_ods(out)
                except Exception as e:  # noqa: BLE001
                    print(f"  !! parse fail {fname}: {e}", file=sys.stderr)
                    sheets = {}
                report["files"][out] = {"url": u, "kind": "ro_multi_meta", "size": size,
                                        "sha256": sha256(out),
                                        "sheets": describe(subdirs["multi"], fname, sheets)}

    # ---- 5. RDC0310 参考表 + 指南页 ----
    print("== RDC0310 + guidance ==")
    title, links, updated = fetch_page(GOV + RDC_PAGE)
    for t, u in links:
        if "rdc0310" in os.path.basename(u).lower():
            out = os.path.join(subdirs["docs"], os.path.basename(u))
            ok, label, size = download(u, out)
            if ok:
                try:
                    sheets = parse_ods(out)
                except Exception as e:  # noqa: BLE001
                    print(f"  !! parse fail: {e}", file=sys.stderr)
                    sheets = {}
                for sn, rows in sheets.items():
                    if sn in {"Cover_page", "Table_of_contents", "Contents"} or not rows:
                        continue
                    export_sheet_csv(subdirs["docs"], os.path.basename(out), sn, rows)
                report["files"][out] = {"url": u, "kind": "rdc0310", "size": size,
                                        "sha256": sha256(out),
                                        "sheets": describe(subdirs["docs"], os.path.basename(out), sheets)}
    out = os.path.join(subdirs["docs"], "rdc0310_guidance.html")
    ok, label, size = download(GUIDANCE_PAGE, out)
    if ok:
        report["files"][out] = {"url": GUIDANCE_PAGE, "kind": "guidance_html", "size": size,
                                "sha256": sha256(out)}

    rp = os.path.join(BASE, "_download_report.json")
    with open(rp, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1, default=str)
    print(f"\n报告写入 {rp}；共 {len(report['files'])} 个文件")


if __name__ == "__main__":
    main()

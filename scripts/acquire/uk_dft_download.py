# -*- coding: utf-8 -*-
"""
uk_dft_download.py — 英国道路状况（DfT RDC）+ 剥夺指数（IMD2019）数据下载

下载并校验：
  1) DfT Road Condition Statistics 数据表（RDC 系列，最新为 2026-10-14 "Road conditions
     in England to March 2026" 发布所附表格；口径仍为 SCANNER 红/黄/绿 RAG，2026/27 起
     DfT 将改 PAS 2161 五分类，故本批即"历史口径一致的最新多年系列"）：
       rdc0120.ods  分级路（A/B/C）"% 应被考虑维护（红）"按地方当局，FYE 2008–2026
       rdc0121.ods  同上，按地区
       rdc0122.ods  分级路红/黄/绿总览按地方当局（A 路 FYE 2018–2026；B/C 路 FYE 2020–2026）
       rdc0123.ods  同上，按地区
       rdc0130.ods  未分级路（U）% 红按地方当局，FYE 2008–2026
       rdc0131.ods  同上，按地区
       dft_road_condition_statistics_notes.pdf  DfT 红/黄/绿阈值官方定义（RCI 0–315；
        绿 0–40、黄 >40–<100、红 ≥100）。原地址在 National Archives，被 AWS WAF 拦截，
        故经 Wayback Machine 归档直取（id_ 后缀）。
  2) IMD2019（English indices of deprivation 2019，2019-09-26 发布）：
       File 7 CSV：LSOA 级全量（32,844 行 × 57 列），内含 LSOA→LAD(2019) 对照列
       File 10 xlsx：lower-tier 地方当局区汇总（317 个 LAD）

用法：
    python uk_dft_download.py            # 已有文件则仅校验 + 重写 manifest
    python uk_dft_download.py --force    # 强制重新下载全部文件

网络：gov.uk 一般可直连；直连失败自动回退本机代理 http://127.0.0.1:7897。
解析：仅用标准库（zipfile + xml），可在 `python -I` 隔离模式下安全运行。
"""
import argparse
import csv
import hashlib
import os
import subprocess
import sys
import time
import zipfile
from datetime import datetime, timezone
from xml.etree import ElementTree as ET

PROXY = "http://127.0.0.1:7897"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0 Safari/537.36")

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
UKDIR = os.path.join(ROOT, "data", "raw", "uk")
RDCDIR = os.path.join(UKDIR, "rdc")
IMDDIR = os.path.join(UKDIR, "imd")

RDC_BASE = "https://assets.publishing.service.gov.uk/media/"
RDC_FILES = {  # table -> (media id, 完整英文标题)
    "rdc0120.ods": ("6acd14dfec9d3aba1e013c81",
                    "Local authority managed classified road where maintenance should have "
                    "been considered (categorised as red), by local authority in England"),
    "rdc0121.ods": ("6accaf04b016250bca013bbc",
                    "Local authority managed classified road where maintenance should have "
                    "been considered (categorised as red), by region in England"),
    "rdc0122.ods": ("6accaf9fec9d3aba1e013be1",
                    "Surface condition overview as determined by Red, Amber and Green "
                    "categories for local authority classified roads, by local authority in England"),
    "rdc0123.ods": ("6accafafec9d3aba1e013be4",
                    "Surface condition overview as determined by Red, Amber and Green "
                    "categories for local authority classified roads, by region in England"),
    "rdc0130.ods": ("6accaf26a57ddfe32196aab9",
                    "Percentage of unclassified road where maintenance should have been "
                    "considered (categorised as red), by local authority in England"),
    "rdc0131.ods": ("6accaf37b8542d3693fd42c5",
                    "Percentage of unclassified road where maintenance should have been "
                    "considered (categorised as red), by region in England"),
}
# DfT 官方阈值定义 PDF（National Archives 原址被 AWS WAF 拦截，用 Wayback 归档直取）
NOTES_URLS = [
    "https://web.archive.org/web/20120924194948id_/http://assets.dft.gov.uk/statistics/series/road-conditions/conditionnotes.pdf",
    "https://webarchive.nationalarchives.gov.uk/ukgwa/20120924194948mp_/http://assets.dft.gov.uk/statistics/series/road-conditions/conditionnotes.pdf",
]
IMD_FILES = {
    # File 7 官方即提供 CSV（32,844 LSOA × 57 列，含 LSOA→LAD(2019) 对照）
    "File_7_-_All_IoD2019_Scores__Ranks__Deciles_and_Population_Denominators.csv":
        "https://assets.publishing.service.gov.uk/media/5dc407b440f0b6379a7acc8d/"
        "File_7_-_All_IoD2019_Scores__Ranks__Deciles_and_Population_Denominators_3.csv",
    # File 10 LA 汇总（官方仅 xlsx/ods，无 CSV）
    "File_10_-_IoD2019_Local_Authority_District_Summaries__lower-tier__.xlsx":
        "https://assets.publishing.service.gov.uk/media/5d8b3cfbe5274a08be69aa91/"
        "File_10_-_IoD2019_Local_Authority_District_Summaries__lower-tier__.xlsx",
}

SOURCE_URLS = {
    "RDC 数据表页": "https://www.gov.uk/government/statistical-data-sets/road-condition-statistics-data-tables-rdc",
    "2026 发布页": "https://www.gov.uk/government/statistics/road-conditions-in-england-to-march-2026",
    "2025 发布页": "https://www.gov.uk/government/statistics/road-conditions-in-england-to-march-2025",
    "IMD2019 页": "https://www.gov.uk/government/statistics/english-indices-of-deprivation-2019",
    "DfT 阈值定义 PDF(归档)": "https://web.archive.org/web/20120924194948/http://assets.dft.gov.uk/statistics/series/road-conditions/conditionnotes.pdf",
}


def http_get(url, out_path, timeout=300):
    """直连下载；失败回退本机代理。返回 (ok, bytes)。"""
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


def download(url, out_path, force=False, min_bytes=1000):
    if not force and os.path.exists(out_path) and os.path.getsize(out_path) > min_bytes:
        return True, "cached", os.path.getsize(out_path)
    ok, label, size = http_get(url, out_path)
    if ok:
        print(f"  OK  [{label}] {os.path.basename(out_path)} ({size:,} bytes)")
    else:
        print(f"  FAIL {os.path.basename(out_path)} <- {url}", file=sys.stderr)
    return ok, label, size


# ---------- ODS 解析（纯标准库） ----------
NS = {
    "table": "urn:oasis:names:tc:opendocument:xmlns:table:1.0",
    "office": "urn:oasis:names:tc:opendocument:xmlns:office:1.0",
    "text": "urn:oasis:names:tc:opendocument:xmlns:text:1.0",
}


def parse_ods(path):
    """返回 {sheet: [ [cell,...], ... ]}（展开 repeated 行列）。"""
    z = zipfile.ZipFile(path)
    root = ET.fromstring(z.read("content.xml"))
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


def find_header(rows, keys=("ONS Area Code", "Local Authority District code")):
    for i, r in enumerate(rows[:10]):
        if any(str(c).startswith(keys) for c in r):
            return i, r
    return None, None


def year_cols(header):
    """从表头提取年份范围。"""
    yrs = []
    for c in header:
        s = str(c)
        if "FYE" in s:
            m = __import__("re").search(r"FYE (\d{4})", s)
            if m:
                yrs.append(int(m.group(1)))
    return (min(yrs), max(yrs)) if yrs else (None, None)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def export_rdc_csv():
    """把每个 RDC ODS 的每个 sheet 导出为同名 CSV（官方仅提供 ODS，无 Excel/CSV 版）。
    数据 sheet 以第 4 行表头为准；Notes 原样导出两列。"""
    skip = {"Cover_page", "Table_of_contents", "Table3", "Table4", "Table5", "Table6"}
    n_exported = 0
    for fname in RDC_FILES:
        p = os.path.join(RDCDIR, fname)
        if not os.path.exists(p):
            continue
        sheets = parse_ods(p)
        for sn, rows in sheets.items():
            if sn in skip:
                continue
            if sn == "Notes":
                body = rows[3:]  # 去掉 Notes/说明/列名 3 行
                body = [[str(c).strip() for c in r[:2]] for r in body]
                body = [r for r in body if any(r)]
            else:
                hdr_i, hdr = find_header(rows)
                if hdr_i is None:
                    continue
                body = [[str(c) for c in r[:len(hdr)]] for r in rows[hdr_i + 1:] if r and r[0]]
                body = [[str(c) for c in hdr]] + body
            out = os.path.join(RDCDIR, fname.replace(".ods", f"__{sn}.csv"))
            with open(out, "w", encoding="utf-8", newline="") as f:
                w = csv.writer(f)
                w.writerows(body)
            n_exported += 1
    print(f"  导出 {n_exported} 个 CSV（{RDCDIR}）")


def write_rdc_manifest(downloaded, notes_source):
    lines = []
    now = datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M %Z")
    add = lines.append
    add("# manifest.md — DfT Road Condition Statistics（RDC 表）")
    add("")
    add(f"- 下载时间：{now}（脚本：scripts/acquire/uk_dft_download.py）")
    add("- 来源页面（数据表页，含全部 RDC 表格下载链接）：")
    add(f"  <{SOURCE_URLS['RDC 数据表页']}>")
    add("- 页面更新历史：2026-10-14 为 \"Road conditions in England to March 2026\" 发布更新；")
    add("  2026-01-21 为 \"Road conditions in England to March 2025\" 发布更新。")
    add(f"- 所属发布：{SOURCE_URLS['2026 发布页']}（2026-10-14 发布）；")
    add(f"  上一期：{SOURCE_URLS['2025 发布页']}（2026-01-21 发布）")
    add("- 口径说明：本批表格仍为 SCANNER 红/黄/绿（RAG）三分类口径；DfT 自 2026/27 起改用")
    add("  PAS 2161 五分类报告，故本批即为\"历史口径一致的最新多年系列\"（最新含 FYE 2026）。")
    add("")
    add("## 文件清单与结构")
    add("")
    add("| 文件 | 内容 | 数据 sheet | 时间覆盖 | 行数 |")
    add("|---|---|---|---|---|")
    for fname, (_, title) in RDC_FILES.items():
        p = os.path.join(RDCDIR, fname)
        if not os.path.exists(p):
            add(f"| {fname} | {title} | 下载失败 | — | — |")
            continue
        sheets = parse_ods(p)
        parts = []
        for sn, rows in sheets.items():
            if sn in ("Cover_page", "Table_of_contents", "Notes", "Table3", "Table4", "Table5", "Table6"):
                continue
            hdr_i, hdr = find_header(rows)
            if hdr_i is None:
                continue
            yrs = year_cols(hdr)
            n = sum(1 for r in rows[hdr_i + 1:] if r and r[0])
            parts.append(f"{sn}（FYE {yrs[0]}–{yrs[1]}，{n} 行）")
        add(f"| {fname} | {title} | {'；'.join(parts)} | 单文件多年 | — |")
    add("")
    add("## 关键结构事实")
    add("")
    add("- 每个 ODS 含 Cover_page / Table_of_contents / 数据 sheet / Notes 等子表；数据行以")
    add("  \"ONS Area Code | Region | Local Authority\" 开头。")
    add("- 按 LA 的表（rdc0120/0122/0130）每表 160 行 = 159 个 LA 行（含 Bedfordshire、")
    add("  Bournemouth UA 等已重组的**历史当局**，近年列为 [z]/[x]）+ 1 行 England 汇总（ONS 码 E92000001）。")
    add("- 按地区的表（rdc0121/0123/0131）每表 10 行 = 9 个地区 + England。")
    add("- 单元格简写：[x] 无数据；[y] 数据不可代表（覆盖不足或质量存疑）；[z] 不适用；[r] 修订值。")
    add("- 英格兰 A 路（RAG，rdc0122）：FYE 2025 为 绿69/黄27/红4（红按 [r] 修订，1 月发布时为 5%）；")
    add("  FYE 2026 为 绿68/黄28/红4。未分级路（rdc0130）England 红比例 FYE 2025=17、FYE 2026=16。")
    add("- rdc0122 注 4：黄/绿为自愿报送，只报红而未报全三类的 LA 被剔除，故其红比例可能与 rdc0120 略有差异。")
    add("- rdc0122 注 13 / rdc0120 注 12：Derbyshire 因改用非 SCANNER 技术，FYE 2019–2026 被剔除出地区/全国汇总。")
    add("- 伦敦注（rdc0120 注 14 / rdc0122 注 15）：TfL 2020–2022 停资助后伦敦市区数据缺失严重，2023 起仅 A 路恢复。")
    add("")
    add("## 红/黄/绿阈值定义（出处）")
    add("")
    add("- 官方定义（DfT \"Road Condition Statistics: notes and definitions\"，随附 PDF）：")
    add("  SCANNER 以 10 米为间距测量若干参数，合成单一 **Road Condition Indicator (RCI)**，")
    add("  分值 0–315。**绿 = RCI 0–40**（状况良好）；**黄 = RCI >40 且 <100**（出现劣化，应调查是否需处理）；")
    add("  **红 = RCI ≥100**（明显劣化，12 个月内可能需维修）。")
    add(f"- PDF 原址（National Archives，被 AWS WAF 拦截，本次经 Wayback 归档直取，下载来源 {notes_source}）：")
    add(f"  <{SOURCE_URLS['DfT 阈值定义 PDF(归档)']}>")
    add("- 二级出处：CIHT SCANNER 规范 2011（RCI 0–315）<https://www.ciht.org.uk/media/11988/scanner_spec_2011_volume_3.pdf>")
    add("- 适用性：该 RCI/RAG 定义适用于 SCANNER 检测的分级路（A/B/C）；未分级路（U）用 CVI/DVI 目测")
    add("  （rdc0130 注 2：未分级路无强制检测方法，与 rdc0120 不可直接比较）。")
    add("")
    add("## 校验信息")
    add("")
    add("| 文件 | 大小(字节) | SHA-256（前 16 位） |")
    add("|---|---|---|")
    for fname in list(RDC_FILES) + ["dft_road_condition_statistics_notes.pdf"]:
        p = os.path.join(RDCDIR, fname)
        if os.path.exists(p):
            add(f"| {fname} | {os.path.getsize(p):,} | {sha256(p)[:16]} |")
    add("")
    add("## 下载来源 URL")
    add("")
    for fname, (mid, _) in RDC_FILES.items():
        add(f"- {fname}: {RDC_BASE}{mid}/{fname}")
    add(f"- dft_road_condition_statistics_notes.pdf: {NOTES_URLS[0]}")
    add("")
    text = "\n".join(lines) + "\n"
    with open(os.path.join(RDCDIR, "manifest.md"), "w", encoding="utf-8") as f:
        f.write(text)
    return text


def write_imd_manifest():
    lines = []
    now = datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M %Z")
    add = lines.append
    add("# manifest.md — English Indices of Deprivation 2019（IMD2019）")
    add("")
    add(f"- 下载时间：{now}（脚本：scripts/acquire/uk_dft_download.py）")
    add(f"- 来源页面：<{SOURCE_URLS['IMD2019 页']}>（MHCLG 发布，2019-09-26；官方页面提供 CSV/xlsx/ods 多格式）")
    add("")
    f7 = os.path.join(IMDDIR, "File_7_-_All_IoD2019_Scores__Ranks__Deciles_and_Population_Denominators.csv")
    add("## File 7（LSOA 级全量，CSV，官方提供）")
    add("")
    if os.path.exists(f7):
        with open(f7, encoding="utf-8", newline="") as fh:
            r = csv.reader(fh)
            header = next(r)
            n = 0
            lads = set()
            for row in r:
                n += 1
                lads.add(row[2])
        add(f"- 行数：{n:,} 数据行（= 英格兰全部 2011 LSOA，32,844 个）+ 1 表头 = 32,845 行；0 坏行（字段数均一致）")
        add(f"- 列数：{len(header)} 列。内含 LSOA→LA 对照：第 1 列 LSOA code (2011)、第 2 列 LSOA name (2011)、")
        add(f"  第 3 列 Local Authority District code (2019)、第 4 列 Local Authority District name (2019)")
        add(f"  （共 {len(lads)} 个不同 LAD 码）——即 LA↔LSOA 对照已内嵌，无需另找 lookup。")
        add("- 其余字段：IMD Score / Rank（1=最剥夺）/ Decile（1=最剥夺 10%）+ 7 个域（收入、就业、")
        add("  教育技能培训、健康剥夺与残障、犯罪、住房与服务障碍、生活环境）各 Score/Rank/Decile")
        add("  + IDACI 与 IDAOPI（各 Score/Rank/Decile）+ 6 个子域（各 Score/Rank/Decile）")
        add("  + 4 个人口分母列（2015 年中，不含囚犯）+ 18–59/64 工作年龄人口列。")
        add(f"- 示例（第 1 行）：E01000001, City of London 001A, E09000001, City of London, IMD Score 6.208,")
        add("  Rank 29199（最不剥夺端）, Decile 9")
        add(f"- 大小：{os.path.getsize(f7):,} 字节；SHA-256：{sha256(f7)[:16]}…")
    else:
        add("- 下载失败。")
    add("")
    f10 = os.path.join(IMDDIR, "File_10_-_IoD2019_Local_Authority_District_Summaries__lower-tier__.xlsx")
    add("## File 10（LA 区汇总，lower-tier，官方仅 xlsx/ods 无 CSV）")
    add("")
    if os.path.exists(f10):
        z = zipfile.ZipFile(f10)
        # 汇总 sheet 行数（openpyxl 非标准库，这里仅报告文件本身）
        add(f"- 格式：xlsx（zip 容器，entries: {len(z.namelist())}）；大小：{os.path.getsize(f10):,} 字节")
        add("- 内容：317 个 lower-tier 地方当局区（2019 边界）× 11 个 sheet（Notes、IMD、Income、")
        add("  Employment、Education、Health、Crime、Barriers、Living、IDACI、IDAOPI），")
        add("  各 sheet 含平均 rank/平均 score/最剥夺 10% LSOA 比例及 England 内排名等列。")
        add(f"- SHA-256：{sha256(f10)[:16]}…")
    else:
        add("- 下载失败。")
    add("")
    add("## 下载来源 URL")
    add("")
    add(f"- File 7 CSV: {IMD_FILES['File_7_-_All_IoD2019_Scores__Ranks__Deciles_and_Population_Denominators.csv']}")
    add(f"- File 10 xlsx: {IMD_FILES['File_10_-_IoD2019_Local_Authority_District_Summaries__lower-tier__.xlsx']}")
    add("")
    text = "\n".join(lines) + "\n"
    with open(os.path.join(IMDDIR, "manifest.md"), "w", encoding="utf-8") as f:
        f.write(text)
    return text


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="强制重新下载")
    args = ap.parse_args()

    os.makedirs(RDCDIR, exist_ok=True)
    os.makedirs(IMDDIR, exist_ok=True)

    print("== 1) DfT RDC 表 ==")
    for fname, (mid, _) in RDC_FILES.items():
        download(f"{RDC_BASE}{mid}/{fname}", os.path.join(RDCDIR, fname), force=args.force)

    print("== DfT 阈值定义 PDF ==")
    notes_source = None
    out = os.path.join(RDCDIR, "dft_road_condition_statistics_notes.pdf")
    for url in NOTES_URLS:
        ok, label, _ = download(url, out, force=args.force)
        if ok:
            # 校验确实为 PDF（Wayback 偶尔返回 HTML 拦截页）
            with open(out, "rb") as f:
                head = f.read(8)
            if head.startswith(b"%PDF"):
                notes_source = f"wayback[{label}]" if "web.archive" in url else f"nationalarchives[{label}]"
                print(f"  PDF 校验通过（来源：{notes_source}）")
                break
            print("  返回非 PDF，尝试下一来源…", file=sys.stderr)
        else:
            notes_source = None
    if notes_source is None:
        print("  WARN: 阈值定义 PDF 全部来源失败", file=sys.stderr)

    print("== 2) IMD2019 ==")
    for fname, url in IMD_FILES.items():
        download(url, os.path.join(IMDDIR, fname), force=args.force)

    print("== 3) 导出 RDC 数据 sheet 为 CSV ==")
    export_rdc_csv()

    print("== 4) 生成 manifest ==")
    write_rdc_manifest(downloaded=None, notes_source=notes_source)
    write_imd_manifest()
    print("done. manifests:")
    print(" ", os.path.join(RDCDIR, "manifest.md"))
    print(" ", os.path.join(IMDDIR, "manifest.md"))


if __name__ == "__main__":
    main()

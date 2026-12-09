# -*- coding: utf-8 -*-
"""
beijing_budget_scout.py — 北京区级道路养护预算侦察脚本（可复现）
Paper 18（NC equity trap）第三波中国层配套，2026-10-25 初版。

用途：从北京三区（东城/海淀/朝阳）预决算公开专栏下载城管委/道路养护中心
部门预算与决算附件，并提取"道路养护类"项目支出行。

已验证站点经验（详见 data/raw/cn/beijing_budget/manifest.md）：
- bjdch.gov.cn：专栏 URL 形如 /ztzl/bmyjsgkzl/bmysgkzl/{year}nys/（预算）、
  /ztzl/bmyjsgkzl/bmjsgkzl/{year}njs/（决算）；部门条目为文章页，附件为
  文字版或扫描版 PDF（2024 预算表格页为扫描图，需 OCR，脚本只提文字层）。
- zyk.bjhd.gov.cn：预决算文章页附件为 14 表 xlsx，机器可读。
- bjchy.gov.cn：GBK 编码（解析用 gbk）；专栏 /ztzl/chyysgk{year}/ 下分
  qjjg（区级机构）/sydw（事业单位），"道路养护中心"在 sydw；每个部门有
  落地页（hash 目录）→ 文章页（.html）→ 附件 xlsx（大文件会断流，需 -C -
  断点续传；UserFiles 附件无防盗链，UA 用浏览器）。
- 检索科目关键词：道路养护 / 养护维修 / 道路巡查 / 桥梁维护 / 道路挖掘修复。
- 功能科目：2120399（其他城乡社区公共设施支出）、2120303（小城镇基础设施建设）。

运行：python scripts/beijing_budget_scout.py
依赖：requests, pdfplumber, openpyxl（无 requests 可换 curl，见 DOWNLOAD 配置）
网络：国内直连（VPN 关）。
"""
import io
import os
import re
import sys
import time
import zipfile
from urllib.parse import urljoin

import requests  # 若环境无 requests，改 DOWNLOAD_MODE = "curl"（用 subprocess 调 curl -C -）

DOWNLOAD_MODE = "requests"  # 或 "curl"（Windows 下断点续传更稳）
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
      "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36")
OUT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "data", "raw", "cn", "beijing_budget")
ROAD_KWS = ["道路养护", "养护维修", "道路巡查", "桥梁维护", "道路挖掘修复",
            "区管城市道路", "区属道路", "道路、桥梁养护"]

# ---------------------------------------------------------------- 基础抓取
def fetch(url, enc=None, timeout=60):
    """返回 (text, final_url)。enc 用于 GBK 页面。"""
    if DOWNLOAD_MODE == "curl":
        import subprocess
        out = subprocess.run(
            ["curl", "-s", "-L", "--ipv4", "--max-time", str(timeout), "-A", UA, url],
            capture_output=True)
        raw = out.stdout
    else:
        r = requests.get(url, headers={"User-Agent": UA}, timeout=timeout)
        raw = r.content
    text = raw.decode(enc or "utf-8", errors="ignore")
    return text, url


def download_file(url, dst):
    """带断点续传的下载，返回最终字节数。"""
    if DOWNLOAD_MODE == "curl":
        import subprocess
        for _ in range(5):
            subprocess.run(["curl", "-s", "-L", "-C", "-", "--ipv4",
                            "--max-time", "300", "-A", UA, url, "-o", dst],
                           check=False)
            if os.path.exists(dst) and os.path.getsize(dst) > 0:
                time.sleep(1)
                continue_ok = True
                # 校验 zip 完整性（xlsx 为 zip）
                try:
                    with zipfile.ZipFile(dst):
                        pass
                    return os.path.getsize(dst)
                except zipfile.BadZipFile:
                    pass
        return os.path.getsize(dst) if os.path.exists(dst) else 0
    r = requests.get(url, headers={"User-Agent": UA}, timeout=120)
    with open(dst, "wb") as f:
        f.write(r.content)
    return len(r.content)


def extract_attachments(html, base_url):
    return [urljoin(base_url, h) for h in
            re.findall(r'href="([^"]+\.(?:pdf|PDF|doc|docx|xls|xlsx))"', html)]


def extract_links(html, base_url):
    return [(urljoin(base_url, h), re.sub(r"\s+", " ", t).strip())
            for h, t in re.findall(r'<a[^>]+href="([^"]+)"[^>]*>([^<]{2,150})</a>', html)]


# ---------------------------------------------------------------- 东城区
def dongcheng(year, kind="ys"):
    """kind: ys=预算专栏, js=决算专栏。返回城管委文章页附件 URL 列表。"""
    base = f"https://www.bjdch.gov.cn/ztzl/bmyjsgkzl/bm{kind}sgkzl/{year}n{kind}/"
    html, _ = fetch(base)
    for href, title in extract_links(html, base):
        if "城管委" in title or "城市管理" in title:
            art, _ = fetch(href)
            atts = extract_attachments(art, href)
            print(f"[东城 {year} {kind}] {title} -> {len(atts)} attachments")
            return atts
    print(f"[东城 {year} {kind}] 未找到城管委条目")
    return []


# ---------------------------------------------------------------- 海淀区
def haidian(year):
    """海淀城管委预算文章页附件（xlsx）。2024/2025 已核 URL。"""
    pages = {
        2024: "https://zyk.bjhd.gov.cn/zwdt/xxgk/ygcz/202401/t20240129_4638679.shtml",
        2025: "https://zyk.bjhd.gov.cn/zwdt/xxgk/ygcz/202501/t20250121_4755088.shtml",
    }
    html, _ = fetch(pages[year])
    atts = extract_attachments(html, pages[year])
    print(f"[海淀 {year} 预算] {len(atts)} attachments")
    return atts


# ---------------------------------------------------------------- 朝阳区
def chaoyang(year, unit="ylzx"):
    """unit: ylzx=道路养护中心, cgw=城管委。GBK 页面。"""
    col = f"http://www.bjchy.gov.cn/ztzl/chyysgk{year}/"
    html, _ = fetch(col, enc="gbk")
    for href, title in extract_links(html, col):
        target = ("道路养护中心" if unit == "ylzx" else "城市管理委员会")
        if target in title and "执法" not in title and "指挥" not in title:
            land, _ = fetch(href, enc="gbk")           # 落地页 -> 文章链接
            m = re.search(r"href='([^']+\.html)'", land)
            if not m:
                continue
            art_url = urljoin(col, m.group(1))
            art, _ = fetch(art_url, enc="gbk")
            atts = extract_attachments(art, art_url)
            print(f"[朝阳 {year} {title}] {len(atts)} attachments")
            return atts
    print(f"[朝阳 {year} {unit}] 未找到条目")
    return []


# ---------------------------------------------------------------- 提取
def extract_xlsx_road_rows(path):
    """返回 [(项目名, 金额元)]，来自 04项目支出/表四 项目支出表。"""
    import openpyxl
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    ws = next((s for s in wb.worksheets
               if "项目支出" in s.title), None)
    rows = []
    if ws is None:
        return rows
    for row in ws.iter_rows(values_only=True):
        vals = [str(c) for c in row if c is not None]
        joined = " ".join(vals)
        if any(k in joined for k in ROAD_KWS):
            try:
                amt = float(row[7])          # 金额列（万元），列序随模板微调
            except Exception:
                amt = None
            rows.append((vals[2] if len(vals) > 2 else joined, amt))
    return rows


def extract_pdf_road_rows(path):
    """返回 [(项目名, 金额万元)]，宽松匹配项目支出明细行。"""
    import pdfplumber
    rows = []
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            t = page.extract_text() or ""
            for line in t.split("\n"):
                if not any(k in line for k in ROAD_KWS):
                    continue
                if len(line) > 250:
                    continue
                m = re.search(r"([\d,]+\.\d{2})\s+([\d,]+\.\d{2})\s*$", line)
                amt = m.group(1).replace(",", "") if m else None
                rows.append((line.strip()[:80], amt))
    return rows


# ---------------------------------------------------------------- 主流程
def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    jobs = []  # (名称, 附件URL列表, 输出目录)

    dch_ys25 = dongcheng(2025, "ys")
    jobs.append(("dongcheng/2025ys", dch_ys25))
    dch_js24 = dongcheng(2024, "js")
    jobs.append(("dongcheng/2024js", dch_js24))
    jobs.append(("haidian", haidian(2025)))
    jobs.append(("haidian", haidian(2024)))
    jobs.append(("chaoyang", chaoyang(2025, "ylzx")))
    jobs.append(("chaoyang", chaoyang(2024, "ylzx")))
    jobs.append(("chaoyang", chaoyang(2025, "cgw")))

    report = []
    for sub, atts in jobs:
        d = os.path.join(OUT_DIR, sub)
        os.makedirs(d, exist_ok=True)
        for i, u in enumerate(atts):
            ext = os.path.splitext(u)[1].lower()
            dst = os.path.join(d, f"{i + 1:02d}_attachment{ext}")
            download_file(u, dst)
            if ext == ".xlsx":
                rows = extract_xlsx_road_rows(dst)
            elif ext == ".pdf":
                rows = extract_pdf_road_rows(dst)
            else:
                rows = []
            report.append((sub, os.path.basename(dst), rows))
            print(f"  {sub}/{os.path.basename(dst)}: {len(rows)} road rows")
            for name, amt in rows[:10]:
                print(f"     - {name} | {amt}")

    out = os.path.join(OUT_DIR, "extracted_road_rows.txt")
    with io.open(out, "w", encoding="utf-8") as f:
        for sub, fn, rows in report:
            f.write(f"== {sub}/{fn} ==\n")
            for name, amt in rows:
                f.write(f"{name}\t{amt}\n")
    print(f"\n提取结果写入 {out}")


if __name__ == "__main__":
    sys.exit(main())

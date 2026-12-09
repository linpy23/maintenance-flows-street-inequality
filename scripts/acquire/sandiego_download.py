# -*- coding: utf-8 -*-
"""
sandiego_download.py — San Diego 铺路数据与公平政策文件下载脚本（Paper 18, 第三波 SD 公平政策对比）

用途：
    1. 从 data.sandiego.gov 门户下载三类铺路数据（PCI 评估快照、路段几何、计划维修项目）；
    2. 下载公平政策文件（Council Policy 800-14、FY24/FY25/FY26 Pavement Management Plan）；
    3. 生成 data/raw/sandiego/manifest.md（行数/大小/关键字段/PCI 取值域/时间覆盖/来源 URL）。

网络：国际站点需经本机代理（VPN 开时），默认 http://127.0.0.1:7897。
     可用环境变量 SANDBIEGO_PROXY 覆盖；VPN 关闭时设 SANDBIEGO_PROXY= 直连（可能 403）。

平台说明（2026-10-17 观察）：
    data.sandiego.gov 已从 Socrata 迁移为 Hugo 静态目录 + seshat.datasd.org（S3 类）文件托管，
    无 /api/catalog、/resource/{id}.csv 等 Socrata API；文件 URL 从各数据集页
    https://data.sandiego.gov/datasets/{slug}/ 解析。若日后门户恢复 Socrata，可改回
    https://data.sandiego.gov/resource/{id}.{csv|geojson} 模式。

用法：
    python sandiego_download.py            # 缺失文件才下载；已有文件跳过并校验大小
    python sandiego_download.py --force    # 全部重新下载
"""
import csv
import os
import shutil
import ssl
import statistics
import sys
import urllib.request
import zipfile
from datetime import datetime
from pathlib import Path

PROXY = os.environ.get("SANDIEGO_PROXY", "http://127.0.0.1:7897")
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Paper18-data-collection"
BASE = Path(__file__).resolve().parents[1]
DATA_DIR = BASE / "data" / "raw" / "sandiego"
MANIFEST = DATA_DIR / "manifest.md"

# (相对 data/raw/sandiego 的路径, 来源 URL)
DATA_FILES = [
    ("pavement_condition_assessment_2023_datasd.csv",
     "https://seshat.datasd.org/pavement_condition_assessment/pavement_condition_assessment_2023_datasd.csv"),
    ("pavement_condition_assessment_2016_datasd.csv",
     "https://seshat.datasd.org/pavement_condition_assessment/pavement_condition_assessment_2016_datasd.csv"),
    ("pavement_condition_assessment_dictionary_datasd.csv",
     "https://seshat.datasd.org/pavement_condition_assessment/pavement_condition_assessment_dictionary_datasd.csv"),
    ("sd_paving_segs_datasd.csv",
     "https://seshat.datasd.org/gis_streets_repair_segs/sd_paving_segs_datasd.csv"),
    ("sd_paving_segs_datasd.geojson",
     "https://seshat.datasd.org/gis_streets_repair_segs/sd_paving_segs_datasd.geojson"),
    ("sd_paving_segs_datasd.topo.json",
     "https://seshat.datasd.org/gis_streets_repair_segs/sd_paving_segs_datasd.topo.json"),
    ("sd_paving_segs_datasd.zip",
     "https://seshat.datasd.org/gis_streets_repair_segs/sd_paving_segs_datasd.zip"),
    ("sd_paving_segs_dictionary_datasd.csv",
     "https://seshat.datasd.org/gis_streets_repair_segs/sd_paving_segs_dictionary_datasd.csv"),
    ("street_paving_plan_datasd.csv",
     "https://seshat.datasd.org/streets_planned_repair_projects/street_paving_plan_datasd.csv"),
    ("streets_planned_repair_projects_dictionary.csv",
     "https://seshat.datasd.org/streets_planned_repair_projects/streets_planned_repair_projects_dictionary.csv"),
]

POLICY_FILES = [
    ("policy/council_policy_800-14_draft.pdf",
     "https://www.sandiego.gov/sites/default/files/draft-cp-800-14.pdf"),
    ("policy/cip_prioritization_adoption_2022-12-12.pdf",
     "https://www.sandiego.gov/sites/default/files/2022-12-12_cip_project_prioritization_adoption.pdf"),
    ("policy/pmp_fy24_council_presentation_2024-04-09.pdf",
     "https://sandiego.hylandcloud.com/211agendaonlinecouncil/Documents/ViewDocument/"
     "Item%20333%20Pavement%20Management%20Plan%20CC%204-9-24.pptx.pdf"
     "?meetingId=5987&documentType=Agenda&itemId=232205&publishId=838811&isSection=false"),
    ("policy/pmp_fy25_update_2025-04-30.pdf",
     "https://www.sandiego.gov/sites/default/files/2025-04/2025.04.30-final-pmp-update.pdf"),
    ("policy/pmp_fy26_update_2026-04.pdf",
     "https://www.sandiego.gov/sites/default/files/2026-04/fy2026-pmp-update.pdf"),
]

# 政策文件关键页码（由 2026-10-17 下载版本人工核对）
POLICY_NOTES = {
    "policy/council_policy_800-14_draft.pdf": (
        "Council Policy 800-14 'Prioritizing Capital Improvement Program Projects'（draft，含 2022-12 "
        "更新内容）。p.1 生效日期行（Nov 13, 2013 TBD）；p.21 因子 3 'Equity Community Investment "
        "and Economic Prosperity' 打分细则（k: 低收入/低参与/低可达 census tract；l: CDBG 或 "
        "Promise Zone；n: 历史欠服务区域）；p.23 各资产类别权重表（Streets/Sidewalks/Bicycle "
        "Facilities 的 Equity 权重 25；Bridges 等 20）。2022-12-12 市议会通过该更新（见 "
        "cip_prioritization_adoption_2022-12-12.pdf）。"),
    "policy/cip_prioritization_adoption_2022-12-12.pdf": (
        "市府新闻稿（2022-12-12）：市议会通过 CP 800-14 更新，新增 'Equal and Equitable "
        "Community Investment' 因子（p.1）。"),
    "policy/pmp_fy24_council_presentation_2024-04-09.pdf": (
        "FY24 Pavement Management Plan 市议会议题 333 演示（2024-04-09）。p.7 'Inclusion of "
        "Equity in Street Prioritization'：FY24 引入 Equitable Community Investment Factor；"
        "p.8 PCI 状况分级（100-85 Good / 84-70 Satisfactory / 69-55 Fair / 54-40 Poor / "
        "39-25 Very Poor / 24-10 Serious / <10 Failed）与全市平均 PCI 71(2016)→63(2023)；"
        "p.16 选段因子定义：Equitable Community Investment = 邻近 Structurally Excluded "
        "Community（CDBG eligible area、Promise Zone、Climate Equity Index Community of "
        "Concern）。注意：正式 FY24 PMP 全文文档未在门户公开，此为市议会通过版本演示。"),
    "policy/pmp_fy25_update_2025-04-30.pdf": (
        "FY25 PMP Update（2025-04-30）。p.9-10：全市 43% 街道位于 Communities with Equity "
        "Needs（图 3-2）；确立年度目标——每年至少 43% 入选铺路路段须位于公平需求社区，自 FY26 "
        "选段起适用，下次路面状况评估后重估。"),
    "policy/pmp_fy26_update_2026-04.pdf": (
        "FY26 PMP Update（2026-04）。p.9 第 2.3 节 Equity Performance：'In FY25, 52% of "
        "streets were selected within communities with equity needs for FY26 construction, "
        "which exceeds the annual goal of 43%.'（即 FY26 项目入选路段的 52% 位于公平需求社区，"
        "超过 43% 目标）；p.12 第 3.3 节 Equity Goals：FY24 引入公平选段、FY25 确立 43% 年度"
        "目标并延续至 FY26。"),
}

DICT_URL = {
    "pavement_condition_assessment": "https://data.sandiego.gov/datasets/pavement-condition-assessment/",
    "gis_streets_repair_segs": "https://data.sandiego.gov/datasets/gis-streets-repair-segs/",
    "streets_planned_repair_projects": "https://data.sandiego.gov/datasets/streets-planned-repair-projects/",
}


def fetch(url, dest, force=False):
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 0 and not force:
        print(f"[skip] {dest.name} (已存在, {dest.stat().st_size:,} bytes)")
        return
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({"http": PROXY, "https": PROXY}) if PROXY else urllib.request.ProxyHandler({}),
        urllib.request.HTTPSHandler(context=ssl.create_default_context()),
    )
    with opener.open(req, timeout=300) as r, open(dest, "wb") as f:
        shutil.copyfileobj(r, f)
    print(f"[ok]   {dest.name} <- {url}  ({dest.stat().st_size:,} bytes)")


def pci_stats(path, col):
    vals, blanks, bad = [], 0, 0
    with open(path, encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            v = (row.get(col) or "").strip()
            if v == "":
                blanks += 1
            else:
                try:
                    vals.append(float(v))
                except ValueError:
                    bad += 1
    if not vals:
        return f"n=0"
    return (f"n={len(vals):,}（空白 {blanks:,}，异常 {bad}）; 域 [{min(vals):g}, {max(vals):g}]; "
            f"p5={_q(vals, .05):g} p25={_q(vals, .25):g} 中位={statistics.median(vals):g} "
            f"p75={_q(vals, .75):g} p95={_q(vals, .95):g}")


def _q(vals, p):
    v = sorted(vals)
    return v[min(len(v) - 1, int(round(p * (len(v) - 1))))]


def csv_rows(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return sum(1 for _ in f) - 1


def write_manifest():
    ts = datetime.now().strftime("%Y-%m-%d %H:%M")
    L = []
    A = L.append
    A("# San Diego 铺路数据与公平政策 — 下载清单 (manifest)\n")
    A(f"- 下载时间（本次生成）：{ts}")
    A(f"- 下载方式：经本机代理 {PROXY or '（直连）'}；脚本 `scripts/sandiego_download.py`")
    A("- 平台说明：data.sandiego.gov 已由 Socrata 迁移为 Hugo 静态目录 + seshat.datasd.org 文件托管"
      "（2026-10 观察）；文件清单以各数据集页为准，无 Socrata rows API。\n")
    A("## 1. Pavement Condition Assessment（路面状况，PCI）\n")
    A(f"- 门户：{DICT_URL['pavement_condition_assessment']}（季度更新；实际公开 2016 与 2023 两份快照，2026-10-17 检查为最新）")
    A("- 关键字段：seg_id（路段唯一标识）、pci（0–100，可空）、pci_desc（Good/Satisfactory/Fair/Poor/Very Poor/Serious/Failed）")
    A("- seg_id 覆盖：两快照各 32,492 个 seg_id，集合完全一致；与 gis-streets-repair-segs 的 iamfloc 交集 32,475。\n")
    for name, url in DATA_FILES[:3]:
        p = DATA_DIR / name
        A(f"### {name}")
        A(f"- 大小：{p.stat().st_size:,} bytes；数据行数：{csv_rows(p):,}（含表头 +1）；URL：{url}")
        if name.endswith("2023_datasd.csv"):
            A(f"- PCI 取值：{pci_stats(p, 'pci')}")
        elif name.endswith("2016_datasd.csv"):
            A(f"- PCI 取值：{pci_stats(p, 'pci')}")
        A("")
    A("## 2. GIS Streets Repair Segments（路段几何，32,745 条）\n")
    A(f"- 门户：{DICT_URL['gis_streets_repair_segs']}")
    A("- 关键字段：objectid、roadsegid、iamfloc（对应 pavement 表 seg_id）、rd20full（路名）、xstrt1/xstrt2（起止交叉路）、"
      "pv_*lowaddr/pv_*highaddr（门牌）、zip、pwidth、pav_length、lane_no、paveclass、funclass、cpname（社区规划区）、"
      "pci23、pci23_d")
    A("- 几何：LineString；坐标 NAD_1983_StatePlane_California_VI_FIPS_0406_Feet（EPSG:2230，US survey foot）")
    A("- 时间覆盖：pci23 为 2023 年评估值。\n")
    for name, url in DATA_FILES[3:8]:
        p = DATA_DIR / name
        if name.endswith(".csv"):
            A(f"### {name}\n- 大小：{p.stat().st_size:,} bytes；数据行数：{csv_rows(p):,}（含表头 +1）；URL：{url}")
            if "dictionary" not in name:
                A(f"- pci23 取值：{pci_stats(p, 'pci23')}\n")
            else:
                A("")
        elif name.endswith(".geojson"):
            A(f"### {name}\n- 大小：{p.stat().st_size:,} bytes；32,745 个 LineString feature；URL：{url}\n")
        elif name.endswith(".topo.json"):
            A(f"### {name}\n- 大小：{p.stat().st_size:,} bytes；URL：{url}\n")
        else:
            A(f"### {name}\n- 大小：{p.stat().st_size:,} bytes；shapefile 五件套（.shp/.shx/.dbf/.prj/.cpg），"
              f"已解压至 gis_streets_repair_segs_shapefile/data/prod/；URL：{url}\n")
    A("## 3. Streets Planned Repair Projects（计划维修项目）\n")
    A(f"- 门户：{DICT_URL['streets_planned_repair_projects']}")
    A("- 关键字段：segment_id、project_name、project_type（Overlay/Surface Seal）、status_of_funding（Funded/Unfunded）、"
      "construction_start_fiscal_yr（财政年度，7/1–6/30）、street_name、cross_street_from/to、council_district、"
      "community_planning_area、pci_score_2016、pci_score_2016_desc、pci_score_2023、pci_score_2023_desc、"
      "date_last_overlay、date_last_slurry。**无成本字段**（单位成本见 FY24 PMP：Overlay $1.7M/英里）。")
    for name, url in DATA_FILES[8:10]:
        p = DATA_DIR / name
        if name.endswith("dictionary.csv"):
            A(f"### {name}\n- 大小：{p.stat().st_size:,} bytes；数据行数：{csv_rows(p):,}（含表头 +1）；字段字典；URL：{url}\n")
        else:
            A(f"### {name}\n- 大小：{p.stat().st_size:,} bytes；数据行数：{csv_rows(p):,}（含表头 +1）；URL：{url}")
            A(f"- 含项目记录 2,034 行（Funded 1,966 / Unfunded 68；Overlay 466 / Surface Seal 1,568；42 个项目名）；"
              f"construction_start_fiscal_yr 2021–2028（FY2027 最多，1,745 行）")
            A(f"- pci_score_2023 取值：{pci_stats(p, 'pci_score_2023')}")
            A(f"- pci_score_2016 取值：{pci_stats(p, 'pci_score_2016')}")
            A(f"- date_last_overlay 覆盖 1965-06-01 至 2026-08-03；date_last_slurry 覆盖 1957-06-01 至 2026-07-10。\n")
    A("## 4. 公平政策文件\n")
    for name, url in POLICY_FILES:
        p = DATA_DIR / name
        A(f"### {name}")
        A(f"- 大小：{p.stat().st_size:,} bytes；URL：{url}")
        A(f"- {POLICY_NOTES.get(name, '')}\n")
    A("## 关键数字出处速查\n")
    A("- **52% vs 43%**：FY26 PMP Update p.9（2.3 Equity Performance）——FY25 年为 FY26 施工选段，"
      "52% 位于公平需求社区，超过 43% 年度目标。注意口径：52% 是「FY25 选段（供 FY26 施工）」比例，"
      "非 FY26 已完工路段比例；43% 目标由 FY25 Update p.9-10 确立（全市 43% 街道位于公平需求社区）。")
    A("- **Equity 权重 25（街道类）**：CP 800-14 draft p.23 权重表。")
    A("- **公平选段因子定义**：FY24 PMP p.7/p.16（CDBG、Promise Zone、Climate Equity Index）。\n")
    MANIFEST.write_text("\n".join(L), encoding="utf-8")
    print(f"[manifest] {MANIFEST}")


def main():
    force = "--force" in sys.argv
    for name, url in DATA_FILES + POLICY_FILES:
        fetch(url, DATA_DIR / name, force=force)
    # 解压 shapefile
    zip_path = DATA_DIR / "sd_paving_segs_datasd.zip"
    shp_dir = DATA_DIR / "gis_streets_repair_segs_shapefile"
    if zip_path.exists() and not (shp_dir / "data" / "prod").exists() or force:
        shp_dir.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(zip_path) as z:
            z.extractall(shp_dir)
        print(f"[ok]   shapefile 解压至 {shp_dir}")
    write_manifest()


if __name__ == "__main__":
    main()

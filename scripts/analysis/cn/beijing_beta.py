# -*- coding: utf-8 -*-
"""
beijing_beta.py — 北京 16 区维护投资强度（β）全量构造与动态检验
Paper 18（NC equity trap）第三波中国层，2026-10-25。

输入（采集于 2026-10-25，网络 VPN 关/国内直连，见 data/raw/cn/beijing_budget/manifest.md）：
  data/raw/cn/beijing_budget/{district}/extract_{district}.csv  各区预算/决算科目行
  data/raw/cn/beijing_budget/roadcounts/roadcounts_{urban,suburban}.csv  区管道路条数
  data/raw/cn/beijing_hutong/beijing_2021_2024_jiangdang.csv + beijing_2025_q1_q2_q3_jiangdang.csv  降档名单
  data/raw/cn/beijing_hutong/beijing_2020_batch2_acceptance.csv  背街小巷暴露量（2020 验收）

输出：
  data/processed/beijing_district_budget.csv  合并科目行 + 类别标注
  data/processed/beijing_beta_out.txt         β 矩阵 + 分母矩阵 + 动态检验全量结果

纪律：数字真实；口径差异逐区记录；缺失如实列。
"""
import csv
import io
import os
import re

import numpy as np
from scipy import stats

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUDGET_DIR = os.path.join(ROOT, "data", "raw", "cn", "beijing_budget")
HUTONG_DIR = os.path.join(ROOT, "data", "raw", "cn", "beijing_hutong")
OUT_DIR = os.path.join(ROOT, "data", "processed")

DISTRICTS16 = ["东城", "西城", "朝阳", "海淀", "丰台", "石景山", "通州",
               "顺义", "昌平", "大兴", "房山", "门头沟", "怀柔", "平谷", "密云", "延庆"]

# ---------------------------------------------------------------- 科目分类
# 优先级：① 类别前缀（"类别|科目"，采集器标注）② 精确覆盖（区,科目前缀）③ 关键词
PREFIX_MAP = {
    "路面养护": "养护", "路面养护(结转)": "尾款质保",
    "桥": "桥梁", "道路检测": "检测", "照明": "路灯", "照明(结转)": "路灯",
    "环卫清扫": "环卫", "环卫清扫(结转)": "环卫", "应急": "应急",
    "新建建设": "建设", "新建建设(政府性基金)": "建设",
    "交通设施": "交通设施", "绿化": "绿化", "绿化(结转)": "绿化",
    "井盖": "井盖", "排水": "泵站排水", "地下通道": "其他",
    "背街小巷整治": "其他", "其他": "其他",
}

# (区, 科目前缀) → 类别。科目前缀已剥离"类别|"前缀。
OVERRIDES = [
    ("海淀", "区管道路、桥梁养护经费", "养护(含桥梁)"),
    ("海淀", "道路桥梁应急抢险抢修", "应急"),
    ("大兴", "养护项目经费-市政中心", "养护(含桥)"),
    ("大兴", "项目支出合计5项3883.66万元", "养护(近似5项合计)"),
    ("怀柔", "市政设施维护费用", "养护(打包)"),
    ("平谷", "市政设施维护费及城市基础设施维护费", "养护(打包)"),
    ("平谷", "2023、2024应急电源车维护费", "其他"),
    ("门头沟", "道路、桥梁、路灯、景观灯养护费", "养护(打包)"),
    ("门头沟", "桥梁、道路、路灯、景观灯养护费", "养护(打包)"),
    ("门头沟", "2120399其他城乡社区公共设施支出决算", "其他(科目级)"),
    ("东城", "科目级2120399合计", "其他(科目级)"),
    ("海淀", "科目级2120399合计", "其他(科目级)"),
    ("密云", "密云区普通公路日常养护作业", "养护(公路招投标)"),
    ("平谷", "平谷城区中部片区道路大修工程", "大修(招投标)"),
    ("通州", "路面养护(科目级2120399项目支出，含桥梁)", "养护(科目级)"),
    ("通州", "路面养护+照明+交通设施+道路工程(科目级", "其他(科目级)"),
    ("丰台", "通久路临时路", "其他"),
]

def classify(district, item):
    """返回 (类别, 备注)。"""
    name = str(item)
    note = ""
    # ① 前缀（最长键优先，保证"路面养护(结转)"先于"路面养护"命中）
    if "|" in name:
        pref, rest = name.split("|", 1)
        for key in sorted(PREFIX_MAP, key=len, reverse=True):
            if pref.startswith(key):
                base = PREFIX_MAP[key]
                if base == "养护":
                    # 前缀“路面养护”内再细分大小修
                    if "大修" in rest:
                        return ("大修", "")
                    if any(k in rest for k in ["中小修", "中修"]):
                        return ("中小修", "")
                    if any(k in rest for k in ["结转", "尾款"]):
                        return ("尾款质保", "")
                    return ("养护", "")
                if base == "尾款质保":
                    return (base, "")
                return (base, "")
    # ② 精确覆盖
    for d, pref, cat in OVERRIDES:
        if d == district and name.startswith(pref):
            return (cat, "")
    # ③ 关键词（先排除后纳入）
    if any(k in name for k in ["路灯", "照明", "景观"]):
        return ("路灯", "")
    if any(k in name for k in ["环卫", "清扫", "保洁", "小广告", "尘土", "扬尘", "融雪"]):
        return ("环卫", "")
    if any(k in name for k in ["绿化"]):
        return ("绿化", "")
    if any(k in name for k in ["井盖"]):
        return ("井盖", "")
    if any(k in name for k in ["交通设施", "附属设施", "标志", "标线", "护栏", "交通管理",
                               "停车", "交通整治", "交通智能"]):
        return ("交通设施", "")
    if any(k in name for k in ["排水", "泵站", "管网", "雨污水"]):
        return ("泵站排水", "")
    if any(k in name for k in ["征地", "拆迁", "新建", "道路工程", "微循环", "改造工程",
                               "开通", "前期", "规划", "大修补助", "建设", "配套工程",
                               "接驳工程", "提升改造"]):
        return ("建设", "")
    if any(k in name for k in ["租金", "保险", "评估", "普查", "智慧市政", "奖励",
                               "临时路", "监测"]):
        return ("其他", "")
    if any(k in name for k in ["水毁"]):
        return ("水毁", "")
    if any(k in name for k in ["尾款", "质保", "结转"]):
        return ("尾款质保", "")
    if any(k in name for k in ["桥梁", "天桥", "涵洞", "桥隧", "桥涵", "隧道"]):
        return ("桥梁", "")
    if any(k in name for k in ["大修"]):
        return ("大修", "")
    if any(k in name for k in ["中小修", "中修"]):
        return ("中小修", "")
    if any(k in name for k in ["挖掘修复", "掘路"]):
        return ("挖掘修复", "")
    if any(k in name for k in ["养护", "维护养护", "维护费", "道路维护", "维修保养", "修复"]):
        return ("养护", "")
    if any(k in name for k in ["巡查"]):
        return ("巡查", "")
    if any(k in name for k in ["检测"]):
        return ("检测", "")
    if any(k in name for k in ["应急", "抢险", "抢修", "防汛"]):
        return ("应急", "")
    return ("其他", "")


def norm_district(s):
    s = s.strip().rstrip("区")
    m = {"东城": "东城", "西城": "西城", "朝阳": "朝阳", "海淀": "海淀", "丰台": "丰台",
         "石景山": "石景山", "通州": "通州", "顺义": "顺义", "昌平": "昌平", "大兴": "大兴",
         "房山": "房山", "门头沟": "门头沟", "怀柔": "怀柔", "平谷": "平谷", "密云": "密云",
         "延庆": "延庆"}
    return m.get(s, s)


# ---------------------------------------------------------------- 读预算行
def load_budget_rows():
    rows = []
    for d in sorted(os.listdir(BUDGET_DIR)):
        f = os.path.join(BUDGET_DIR, d, f"extract_{d}.csv")
        if not os.path.exists(f):
            continue
        with io.open(f, encoding="utf-8-sig") as fh:
            for r in csv.DictReader(fh):
                if r.get("科目") is None:
                    continue
                dist = norm_district(r.get("区", ""))
                amt = None
                try:
                    amt = float(r.get("金额万元", "").strip())
                except (ValueError, AttributeError):
                    amt = None
                cat, _ = classify(dist, r["科目"])
                rows.append({
                    "区": dist, "年": int(r["年"]), "类型": r.get("类型", ""),
                    "单位": r.get("单位", ""), "科目": r["科目"],
                    "金额万元": amt, "来源URL": r.get("来源URL", ""), "类别": cat})
    return rows


def load_road_counts():
    """返回 {区: {年: (条数, 桥数, 口径)}}；顺义尘土口径单独标记。"""
    rc = {}
    for fn in ["roadcounts_urban.csv", "roadcounts_suburban.csv"]:
        f = os.path.join(BUDGET_DIR, "roadcounts", fn)
        if not os.path.exists(f):
            continue
        with io.open(f, encoding="utf-8-sig") as fh:
            for r in csv.DictReader(fh):
                dist = norm_district(r.get("区", ""))
                if dist not in DISTRICTS16:
                    continue
                try:
                    year = int(r["年"])
                except ValueError:
                    continue
                n = r.get("道路条数", "").strip()
                b = r.get("桥数", "").strip()
                rc.setdefault(dist, {})[year] = (
                    int(n) if n else None, int(b) if b else None,
                    (r.get("口径引用原文", "") or "")[:60])
    return rc


# 绩效表/预算文件中的条数与面积分母（2026-10-25 采集，来源见 beijing_beta_out.txt 备注）
PERF_DENOM = {
    # 区: {年: {"条": n, "面积万m2": a, "km": k, "口径": str}}
    "怀柔": {2025: {"条": 74, "口径": "74条区管道路巡查养护（2025预算项目说明）"}},
    "门头沟": {2025: {"条": 183, "口径": "183条城市道路及附属设施、照明景观设施（2025预算14项目支出绩效表）"}},
    "通州": {2025: {"面积万m2": 712.92, "口径": "路面维护养护面积≥712.92万㎡（2025预算13项目支出绩效表）"}},
    "延庆": {2025: {"面积万m2": 253.56, "口径": "区管道路养护维修253.56万㎡（2025预算项目说明）"}},
    "大兴": {2025: {"面积万m2": 450.0, "口径": "大兴新城道路养护面积450万㎡（2025预算绩效目标）"}},
    "顺义": {2025: {"km": 272.61, "口径": "272.61公里行车道（2025顺义区城市道路检测中标公告，ggzyfw 2025-08-14）"}},
    "海淀": {2025: {"km": 1801.96, "口径": "2019年海淀全路网1801.96km（规划口径一次性，仅校准用）"}},
}

# 2023Q2 官方分区降档数（名单缺失，官方文字载明；来源 manifest.md）
Q2_2023_OFFICIAL = {"东城": 11, "西城": 12, "朝阳": 8, "海淀": 7, "丰台": 9, "石景山": 4,
                    "房山": 3, "通州": 8, "顺义": 3, "昌平": 2, "大兴": 3, "门头沟": 2,
                    "怀柔": 3, "平谷": 4, "密云": 3, "延庆": 2}


# ---------------------------------------------------------------- 读胡同
def load_hutong():
    """返回 {区: {年: {n降档, 得分list}}} 及 2020 验收各区条数。"""
    per = {d: {} for d in DISTRICTS16}
    for fn in ["beijing_2021_2024_jiangdang.csv", "beijing_2025_q1_q2_q3_jiangdang.csv"]:
        f = os.path.join(HUTONG_DIR, fn)
        with io.open(f, encoding="utf-8-sig") as fh:
            for r in csv.DictReader(fh):
                if r.get("类型", "").strip() != "降档":
                    continue
                dist = norm_district(r.get("区", ""))
                if dist not in DISTRICTS16:
                    continue
                y = int(r["批次"].replace("Q", "").strip()[:4])
                per[dist].setdefault(y, {"n": 0, "scores": []})
                per[dist][y]["n"] += 1
                try:
                    per[dist][y]["scores"].append(float(r["检查得分(十无)"]))
                except (ValueError, KeyError):
                    pass
    expo = {d: 0 for d in DISTRICTS16}
    f = os.path.join(HUTONG_DIR, "beijing_2020_batch2_acceptance.csv")
    with io.open(f, encoding="utf-8-sig") as fh:
        for r in csv.DictReader(fh):
            dist = norm_district(r.get("所属区", ""))
            if dist in expo:
                expo[dist] += 1
    return per, expo


# ---------------------------------------------------------------- β 汇总
CORE_CATS = {"养护", "大修", "中小修"}   # 含打包/含桥等变体（startswith 判定）
BROAD_CATS = CORE_CATS | {"巡查", "检测", "应急", "挖掘修复", "水毁"}


def cat_in(cat, catset):
    for c in catset:
        if cat.startswith(c):
            return True
    return False


def build_beta(rows):
    """返回 {区: {年: {类型: {core, broad, 明细列表}}}}。类型=预算/决算/招标/采购。"""
    beta = {d: {} for d in DISTRICTS16}
    for r in rows:
        cat = r["类别"]
        if cat in ("其他", "其他(科目级)"):
            continue
        if "中标合同额" in r["科目"]:
            continue  # 西城：与“公开招标预算”同一笔，去重（保留预算行）
        amt = r["金额万元"]
        if amt is None:
            continue
        y = beta[r["区"]].setdefault(r["年"], {})
        t = y.setdefault(r["类型"], {"core": 0.0, "broad": 0.0, "rows": []})
        t["rows"].append((cat, amt, r["科目"][:40]))
        if cat_in(cat, BROAD_CATS):
            t["broad"] += amt
        if cat_in(cat, CORE_CATS):
            t["core"] += amt
    return beta


def spearman(x, y):
    x = np.array(x, dtype=float)
    y = np.array(y, dtype=float)
    if len(x) < 3:
        return None
    rho, p = stats.spearmanr(x, y)
    return rho, p


def beta_t(beta, d, y):
    """取 (区,年) 的 β 类型：预算为主；西城2025 用采购(代理)口径；无养护科目行→None。"""
    t = beta[d].get(y, {}).get("预算")
    if t is None and d == "西城" and y == 2025:
        t = beta[d].get(y, {}).get("采购(代理)")
    if t is None:
        return None
    if not any(cat_in(c, BROAD_CATS) for c, _a, _n in t["rows"]):
        return None  # 仅有建设/交通设施等行 → 该年养护科目缺失，不当作 0
    return t


# ---------------------------------------------------------------- 主流程
def main():
    rows = load_budget_rows()
    rc = load_road_counts()
    hutong, expo = load_hutong()

    # ① 合并科目 CSV
    os.makedirs(OUT_DIR, exist_ok=True)
    out_csv = os.path.join(OUT_DIR, "beijing_district_budget.csv")
    with io.open(out_csv, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["区", "年", "类型", "单位", "科目", "金额万元", "类别", "来源URL"])
        for r in sorted(rows, key=lambda r: (r["区"], r["年"], r["类型"])):
            w.writerow([r["区"], r["年"], r["类型"], r["单位"], r["科目"],
                        "" if r["金额万元"] is None else f"{r['金额万元']:.4f}",
                        r["类别"], r["来源URL"]])

    beta = build_beta(rows)
    out = io.StringIO()
    w = out.write

    # ② 预算覆盖矩阵
    w("=" * 78 + "\n北京16区道路养护预算 β 构造与动态检验（2026-10-25）\n")
    w("数据：区级预决算公开（挂靠单位逐区确认）+ 招标/采购代理口径；条数：检测招标公告+预算绩效表\n")
    w("β口径：core=日常养护+大修+中小修（当年安排，不含尾款/质保/结转；含打包含桥变体并逐区标注）；\n"
      "broad=core+巡查+检测+应急+挖掘修复+水毁；桥梁/路灯/环卫/建设类单列不进 β。\n")
    w("=" * 78 + "\n\n## 一、2023–2025 预算 β 矩阵（万元；core/broad）\n\n")
    w(f"{'区':<6}{'2023 core':>10}{'2023 broad':>12}{'2024 core':>10}{'2024 broad':>12}"
      f"{'2025 core':>10}{'2025 broad':>12}  备注\n")
    for d in DISTRICTS16:
        line = f"{d:<6}"
        for y in (2023, 2024, 2025):
            t = beta_t(beta, d, y)
            if t is None:
                line += f"{'—':>10}{'—':>12}"
            else:
                line += f"{t['core']:>10.2f}{t['broad']:>12.2f}"
        w(line + "  " + notes_for(d) + "\n")
    w("\n备注：西城2025=采购代理口径（养护经费公开招标预算9851.98）；密云/房山区级预算无养护科目（结构性缺口，"
      "疑似政府采购直付，密云公路养护走公路分局招投标口径）；昌平=门户JS渲染未采到；\n"
      "怀柔/平谷/门头沟=打包口径（含泵站/井盖/排水或路灯等，见 audit 明细）；"
      "海淀'道路桥梁养护经费'含桥梁；大兴2024为5项合计近似；2023Q2降档名单缺口不影响 β。\n")

    # ③ 决算/招标补充表
    w("\n## 二、决算执行数与招标口径补充（万元；不计入 β 矩阵）\n\n")
    for d in DISTRICTS16:
        for y, tt in sorted(beta[d].items()):
            for typ in ("决算", "招标", "采购(代理)"):
                t = tt.get(typ)
                if t and t["broad"] > 0:
                    w(f"{d} {y} {typ}: core={t['core']:.2f} broad={t['broad']:.2f}\n")

    # ④ 分母：条数矩阵
    w("\n## 三、区管道路条数覆盖矩阵（检测公告/预算绩效表；—=无条数口径）\n\n")
    w(f"{'区':<6}{'2023':>8}{'2024':>8}{'2025':>8}  口径\n")
    for d in DISTRICTS16:
        line = f"{d:<6}"
        for y in (2023, 2024, 2025):
            v = rc.get(d, {}).get(y)
            pd_ = PERF_DENOM.get(d, {}).get(y, {})
            n = None
            if v and v[0] is not None:
                n = v[0]
            if pd_.get("条") is not None:
                n = pd_["条"]
            line += f"{('—' if n is None else str(n)):>8}"
        line += "  " + denom_note(d)
        w(line + "\n")
    w("\n海淀2023=840（招标2023-07-14+中标2023-08-09公告原文，纠正此前'745'记录）；"
      "顺义876=尘土残存量检测口径（非技术状况，不作β分母）；平谷628/624/617=乡村公路（乡+村道）；"
      "门头沟2025=187条乡村公路（招标）+183条城市道路（预算绩效表）；怀柔74=区管道路（预算说明）。\n")

    # ⑤ β 强度分布（万元/条、万元/万㎡、万元/km）
    w("\n## 四、区级强度分布\n\n### 4.1 条数标准化 β（万元/条·年）\n\n")
    for d, y, n, src in [
        ("海淀", 2023, 840, "检测公告"), ("海淀", 2024, 840, "检测公告"),
        ("海淀", 2025, 735, "检测公告"), ("怀柔", 2025, 74, "预算项目说明"),
        ("门头沟", 2025, 183, "预算绩效表(含照明景观附属)")]:
        t = beta[d].get(y, {}).get("预算")
        if t:
            w(f"{d} {y}: β_core={t['core']:.2f}/{n} = {t['core']/n:.2f} 万元/条；"
              f"β_broad={t['broad']:.2f}/{n} = {t['broad']/n:.2f} 万元/条  [{src}]\n")
    w("\n### 4.2 面积/里程标准化 β\n\n")
    for d, y, a, unit, src in [
        ("通州", 2025, 712.92, "万元/万㎡", "万㎡路面"), ("延庆", 2025, 253.56, "万元/万㎡", "万㎡区管道路"),
        ("大兴", 2025, 450.0, "万元/万㎡", "万㎡大兴新城路面"),
        ("顺义", 2025, 272.61, "万元/km", "km城市道路行车道"),
        ("海淀", 2025, 1801.96, "万元/km", "km全路网(2019规划口径,仅校准)")]:
        t = beta[d].get(y, {}).get("预算")
        if t:
            w(f"{d} {y}: β_core={t['core']:.2f}/{a} = {t['core']/a:.2f} {unit}；"
              f"β_broad={t['broad']:.2f}/{a} = {t['broad']/a:.2f} {unit}  [{src}]\n")

    # ⑥ 动态检验
    w("\n## 五、动态检验：区级养护强度 × 背街小巷降档动态\n\n")
    w("降档来源：2023Q1–2025Q3 季度降档名单（2023Q2 名单缺失=84条，仅官方分区数入账；2025Q4 未发布不采）。\n")
    w("得分：检查得分（十无）<90 即降档；分数越低越差。\n\n")

    # 分区降档与得分表
    w(f"{'区':<6}{'2023降档':>8}{'2024降档':>8}{'2025降档':>8}{'2023-25合计':>11}"
      f"{'得分均值':>9}{'得分n':>7}{'2020验收巷数':>12}\n")
    htab = {}
    for d in DISTRICTS16:
        n23 = hutong[d].get(2023, {}).get("n", 0)
        n24 = hutong[d].get(2024, {}).get("n", 0)
        n25 = hutong[d].get(2025, {}).get("n", 0)
        scores = [s for y in (2023, 2024, 2025)
                  for s in hutong[d].get(y, {}).get("scores", [])]
        htab[d] = dict(n23=n23, n24=n24, n25=n25, tot=n23 + n24 + n25,
                       mean=np.mean(scores) if scores else None, ns=len(scores),
                       expo=expo[d])
        m = htab[d]["mean"]
        w(f"{d:<6}{n23:>8}{n24:>8}{n25:>8}{htab[d]['tot']:>11}"
          f"{('—' if m is None else f'{m:.2f}'):>9}{htab[d]['ns']:>7}{expo[d]:>12}\n")
    w("\n注：2023 栏为已采集名单计数（2023Q1+Q3+Q4）；含官方 2023Q2 分区数的 2023 完整口径见 5.3。\n")

    # 5.1 截面检验（2025 β × 2025 降档 / 累计 / 得分）
    w("\n### 5.1 截面检验（β_2025 预算 × 2025 及累计降档、得分）\n\n")
    for key in ("core", "broad"):
        xs = []
        for d in DISTRICTS16:
            t = beta_t(beta, d, 2025)
            if t is None:
                continue
            xs.append((d, t[key], htab[d]["n25"], htab[d]["tot"], htab[d]["mean"]))
        for lab, xi, xj in [("2025降档数", 2, 1), ("2023-25累计降档数", 3, 1),
                            ("2023-25得分均值", 4, 1)]:
            pairs = [(v[xi], v[xj]) for v in xs if v[xi] is not None and v[xj] is not None]
            r = spearman([p[0] for p in pairs], [p[1] for p in pairs])
            if r:
                w(f"β_{key}_2025 × {lab}: ρ={r[0]:+.3f}, p={r[1]:.3f}, n={len(pairs)}"
                  f"（含区：{','.join(v[0] for v in xs)}）\n")
        w("\n")

    # 5.2 逐年面板式
    w("### 5.2 逐年检验（β_year 预算 × 当年降档数）\n\n")
    for y in (2023, 2024, 2025):
        for key in ("core", "broad"):
            xs = [(d, t[key], hutong[d].get(y, {}).get("n", 0))
                  for d in DISTRICTS16 if (t := beta_t(beta, d, y)) is not None]
            r = spearman([v[1] for v in xs], [v[2] for v in xs])
            if r:
                w(f"{y} β_{key} × 降档: ρ={r[0]:+.3f}, p={r[1]:.3f}, n={len(xs)}"
                  f"（{','.join(v[0] for v in xs)}）\n")
        w("\n")
    # 混合池（区-年面板，含年哑元的部分相关不设，直接报池化+逐年）
    pool = []
    for y in (2023, 2024, 2025):
        for d in DISTRICTS16:
            t = beta_t(beta, d, y)
            if t is None:
                continue
            pool.append((d, y, t["core"], hutong[d].get(y, {}).get("n", 0)))
    r = spearman([v[2] for v in pool], [v[3] for v in pool])
    w(f"池化（区-年，n={len(pool)}）β_core × 降档: ρ={r[0]:+.3f}, p={r[1]:.3f}"
      f"（截面混杂未控制：大区路多巷多）\n")

    # 5.3 暴露量标准化（2020 验收巷数）与 2023 完整口径
    w("\n### 5.3 暴露量标准化与 2023Q2 完整口径稳健性\n\n")
    pairs = []
    for d in DISTRICTS16:
        t = beta_t(beta, d, 2025)
        if t is None or expo[d] == 0:
            continue
        pairs.append((d, t["core"], htab[d]["tot"] / expo[d]))
    r = spearman([v[1] for v in pairs], [v[2] for v in pairs])
    if r:
        w(f"β_core_2025 × (2023-25累计降档/2020验收巷数): ρ={r[0]:+.3f}, p={r[1]:.3f}, "
          f"n={len(pairs)}（{','.join(v[0] for v in pairs)}）\n")
    # 双侧均按巷数暴露量标准化（β/巷 vs 降档/巷）
    pairs_b = []
    for d in DISTRICTS16:
        t = beta_t(beta, d, 2025)
        if t is None or expo[d] == 0:
            continue
        pairs_b.append((d, t["core"] / expo[d], htab[d]["tot"] / expo[d]))
    r = spearman([v[1] for v in pairs_b], [v[2] for v in pairs_b])
    if r:
        w(f"β_core_2025/巷数 × 降档/巷数（双侧暴露量标准化）: ρ={r[0]:+.3f}, p={r[1]:.3f}, "
          f"n={len(pairs_b)}\n")
    # 敏感性：剔除西城(代理口径)、房山/密云(区级科目结构缺口)
    drop = {"西城", "房山", "密云"}
    pairs_c = [(d, t["core"], htab[d]["tot"]) for d in DISTRICTS16
               if (t := beta_t(beta, d, 2025)) is not None and d not in drop]
    r = spearman([v[1] for v in pairs_c], [v[2] for v in pairs_c])
    if r:
        w(f"敏感性（剔除西城/房山/密云）β_core_2025 × 累计降档: ρ={r[0]:+.3f}, p={r[1]:.3f}, "
          f"n={len(pairs_c)}（{','.join(v[0] for v in pairs_c)}）\n")
    pairs2 = []
    for d in DISTRICTS16:
        t = beta_t(beta, d, 2025)
        if t is None:
            continue
        tot_full = htab[d]["tot"] + Q2_2023_OFFICIAL.get(d, 0)
        pairs2.append((d, t["core"], tot_full))
    r = spearman([v[1] for v in pairs2], [v[2] for v in pairs2])
    w(f"β_core_2025 × 2023-25累计降档（含官方2023Q2分区数）: ρ={r[0]:+.3f}, "
      f"p={r[1]:.3f}, n={len(pairs2)}\n")
    # 海淀条数强度 × 海淀逐年降档（n=3，描述性）
    w("\n海淀 β(万元/条) × 海淀降档数（n=3，仅描述；2023 另给含官方2023Q2=7条的口径）：\n")
    for y, n in [(2023, 840), (2024, 840), (2025, 735)]:
        t = beta_t(beta, "海淀", y)
        if t:
            nq = hutong["海淀"].get(y, {}).get("n", 0)
            full = nq + (Q2_2023_OFFICIAL.get("海淀", 0) if y == 2023 else 0)
            w(f"  {y}: {t['core']/n:.2f} 万元/条（core）、{t['broad']/n:.2f}（broad）"
              f"；降档 {nq} 条" + (f"（含2023Q2官方数={full}）" if y == 2023 else "") + "\n")

    # ⑦ 分类审计表
    w("\n## 六、科目分类审计（全部行；核对分类正确性）\n\n")
    for r in sorted(rows, key=lambda r: (r["区"], r["年"], r["类型"], r["类别"])):
        w(f"{r['区']} {r['年']} {r['类型']:<10} [{r['类别']:<14}] "
          f"{r['金额万元'] if r['金额万元'] is not None else '—':>10}  {r['科目'][:52]}\n")

    with io.open(os.path.join(OUT_DIR, "beijing_beta_out.txt"), "w", encoding="utf-8") as fh:
        fh.write(out.getvalue())
    print(f"合并科目行: {len(rows)}；输出: {out_csv} / beijing_beta_out.txt")
    return 0


def notes_for(d):
    n = {
        "东城": "", "西城": "2025=采购代理口径", "朝阳": "", "海淀": "养护经费含桥梁",
        "丰台": "", "石景山": "", "通州": "", "顺义": "", "昌平": "缺（JS门户）",
        "大兴": "2024为5项合计近似", "房山": "区级无养护科目(结构缺口)", "门头沟": "打包含路灯桥梁",
        "怀柔": "打包含泵站井盖", "平谷": "打包含排水交通设施", "密云": "区级仅挖掘修复10(结构缺口)",
        "延庆": "",
    }
    return n.get(d, "")


def denom_note(d):
    n = {
        "海淀": "区管道路（检测公告）", "顺义": "尘土检测口径，不作分母",
        "平谷": "乡村公路", "门头沟": "乡村公路187/城市道路183(绩效)",
        "怀柔": "74条区管道路（预算说明）",
    }
    return n.get(d, "无条数口径")


if __name__ == "__main__":
    raise SystemExit(main())

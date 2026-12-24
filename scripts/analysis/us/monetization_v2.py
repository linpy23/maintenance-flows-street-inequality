# -*- coding: utf-8 -*-
"""事故货币化 v2：PCI→IRI 换算 + 路面归因份额（2026-10-19）

流程（任务链式口径）:
  1. 输入: 各十分位状况差距 —— 有 PCI 0–100 的城（SF、Seattle）取 rq1_decile_{city}.csv 的 mean_raw
           （D1 vs D10）；其余五城（NYC 评级 1–10、Denver 序数等级、Austin RCI 0–10）无公开换算，不进入计算
  2. PCI → IRI 换算（两条有出处的文献关系，IRI 单位 m/km，乘 63.36 转 in/mi）:
     A. Dewan & Smith (2002), TRR 1816: 65–72, DOI 10.3141/1816-08
        IRI = 0.0171 × (153 − PCI), R²=0.53（旧金山湾区本地街道，为 MTC PMS 构建）
     B. Park, Thomas & Lee (2007), ASCE J. Transp. Eng. 133(12): 706–709,
        DOI 10.1061/(ASCE)0733-947X(2007)133:12(706)
        log10(PCI) = 2 − 0.436·log10(IRI)  ⇔  PCI = 100·IRI^(−0.436), R²=0.59
        （LTPP 北美 9 州/省，标定域 IRI 0.725–2 m/km）
  3. IRI 差距 → IRI 相对百分比（以 D10 为基准）→ 乘 JUE 2025 弹性区间 [+0.074, +0.154] %/1%IRI
     → 路面可归因份额（口径 A：任务链式，份额 = 弹性 × IRI 相对差，直接乘 v1 超额成本）
  4. 口径 B（严格超额归一化，另报）: 份额 = 弹性 × IRI 相对差 ÷ (rate_D1/rate_D10 − 1)，
     即"观测事故超额中路面可归因的份额"——等价于直接因果算式 mi × rate_D10 × 弹性 × IRI 相对差 × $28,500
  5. 敏感性: 换第二条换算（B）重算；两换算 × 弹性两端取并集区间
  6. 只报区间，不报点值

输出: data/processed/monetization_v2_out.txt
"""
import csv
import os

PROJ = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))

PROC = os.path.join(PROJ, "data", "processed")

M_PER_KM_TO_IN_PER_MI = 63.36  # 1 m/km = 63.36 in/mi
E_LO, E_HI = 0.074, 0.154      # JUE 2025 弹性区间: IRI +1% → 事故率 +0.074%~+0.154%

CONVERSIONS = {
    "DewanSmith2002": {
        "name": "Dewan & Smith (2002)",
        "eq": "IRI[m/km] = 0.0171 x (153 - PCI)",
        "fn": lambda pci: 0.0171 * (153.0 - pci),
        "src": ("Dewan, S.A. & Smith, R.E. (2002). Estimating International Roughness Index from "
                "Pavement Distresses to Calculate Vehicle Operating Costs for the San Francisco Bay Area. "
                "Transportation Research Record 1816: 65-72. DOI 10.3141/1816-08. R2=0.53. "
                "方程转引自 Arhin & Noel (2014), DDOT-RDT-14-03 文献综述 "
                "(https://rosap.ntl.bts.gov/view/dot/28282)"),
    },
    "Park2007": {
        "name": "Park, Thomas & Lee (2007)",
        "eq": "log10(PCI) = 2 - 0.436 x log10(IRI)   [IRI m/km]",
        "fn": lambda pci: (pci / 100.0) ** (-1.0 / 0.436),
        "src": ("Park, K., Thomas, N.E. & Lee, K.W. (2007). Applicability of the International Roughness "
                "Index as a Predictor of Asphalt Pavement Condition. ASCE Journal of Transportation "
                "Engineering 133(12): 706-709. DOI 10.1061/(ASCE)0733-947X(2007)133:12(706). R2=0.59. "
                "标定域 IRI 0.725-2 m/km (约 46-127 in/mi)"),
    },
}

# 六城十分位状况（mean_raw，D1 与 D10）——按各城自身口径
DECILE_GAP = {
    "SF":      (74.42697822120472, 76.9535902297024),  # PCI 0-100
    "Seattle": (60.694508748976894, 61.97317918277613),  # PCI 0-100
    "NYC":     (7.8075674670557635, 7.888623135903166),  # DOT rating 1-10，无公开 IRI 换算
    "Denver":  (4.264367471052647, 4.241454422114976),   # EstimatedOCR 序数等级，无逐段数值 PCI
    "Austin":  (4.985872030947258, 5.222499423810246),   # RCI 0-10（源于 IRI 但公式未公开）
}
PCI_CITIES = ["SF", "Seattle"]  # 有 PCI 0-100、可换算的城
ELASTICITY_SRC = (
    "Bock, Cardazzi & Humphreys (2025), Journal of Urban Economics 149: 103786. "
    "DOI 10.1016/j.jue.2025.103786. 事故率弹性区间 [+0.074 (Table 3, parallel-segment 下界), "
    "+0.154 (Table 4, IV 上界)] % per 1% IRI; 事故单价 $28,500/起 (论文 Section 5)。"
    "详见 analysis/05_jue_elasticity_notes.md"
)


def read_v1():
    rows = {}
    with open(os.path.join(PROC, "crash_monetization_v1.csv"), newline="", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            rows[r["city"]] = {
                "rate_D1": float(r["rate_D1"]),
                "rate_D10": float(r["rate_D10"]),
                "cost_M": float(r["cost_"]),  # $M/年, v1 口径
            }
    return rows


def compute_city(city, pci_d1, pci_d10, v1):
    """返回该城在两换算 × 弹性两端下的归因结果。"""
    rate_d1, rate_d10, cost_M = v1["rate_D1"], v1["rate_D10"], v1["cost_M"]
    ratio = rate_d1 / rate_d10
    out = {"city": city, "pci_d1": pci_d1, "pci_d10": pci_d10,
           "pci_gap": pci_d1 - pci_d10, "ratio": ratio, "v1_cost_M": cost_M,
           "conv": {}}
    for key, conv in CONVERSIONS.items():
        iri1_mkm = conv["fn"](pci_d1)   # D1 更差 → IRI 更高
        iri10_mkm = conv["fn"](pci_d10)
        rel_pct = (iri1_mkm - iri10_mkm) / iri10_mkm * 100.0  # IRI 相对差（D10 为基准）
        # 口径 A（任务链式）: 份额 = 弹性(%) × IRI 相对差(%)，直接乘 v1 超额成本
        shareA_lo, shareA_hi = E_LO * rel_pct, E_HI * rel_pct       # 单位 %
        costA_lo, costA_hi = cost_M * shareA_lo / 100.0, cost_M * shareA_hi / 100.0
        # 口径 B（严格超额归一化）: 份额 = 弹性 × IRI 相对差 ÷ 观测超额倍数
        shareB_lo = shareA_lo / (ratio - 1.0) if ratio > 1 else None
        shareB_hi = shareA_hi / (ratio - 1.0) if ratio > 1 else None
        costB_lo = cost_M * shareB_lo / 100.0 if shareB_lo is not None else None
        costB_hi = cost_M * shareB_hi / 100.0 if shareB_hi is not None else None
        out["conv"][key] = {
            "iri_d1_mkm": iri1_mkm, "iri_d10_mkm": iri10_mkm,
            "iri_gap_in_mi": (iri1_mkm - iri10_mkm) * M_PER_KM_TO_IN_PER_MI,
            "iri_d10_in_mi": iri10_mkm * M_PER_KM_TO_IN_PER_MI,
            "rel_pct": rel_pct,
            "shareA_pct": (shareA_lo, shareA_hi),
            "costA_M": (costA_lo, costA_hi),
            "shareB_pct": (shareB_lo, shareB_hi),
            "costB_M": (costB_lo, costB_hi),
        }
    # 并集区间（两换算 × 弹性两端取 min/max）
    costA = [out["conv"][k]["costA_M"] for k in CONVERSIONS]
    costB = [out["conv"][k]["costB_M"] for k in CONVERSIONS]
    out["merged_costA_M"] = (min(c[0] for c in costA), max(c[1] for c in costA))
    out["merged_costB_M"] = (min(c[0] for c in costB), max(c[1] for c in costB))
    out["merged_shareA_pct"] = (min(out["conv"][k]["shareA_pct"][0] for k in CONVERSIONS),
                                max(out["conv"][k]["shareA_pct"][1] for k in CONVERSIONS))
    out["merged_shareB_pct"] = (min(out["conv"][k]["shareB_pct"][0] for k in CONVERSIONS),
                                max(out["conv"][k]["shareB_pct"][1] for k in CONVERSIONS))
    out["merged_iri_gap_in_mi"] = (min(out["conv"][k]["iri_gap_in_mi"] for k in CONVERSIONS),
                                   max(out["conv"][k]["iri_gap_in_mi"] for k in CONVERSIONS))
    out["merged_rel_pct"] = (min(out["conv"][k]["rel_pct"] for k in CONVERSIONS),
                             max(out["conv"][k]["rel_pct"] for k in CONVERSIONS))
    return out


def fmt_M(t):
    return f"${t[0]:.3f}–{t[1]:.3f}M"


def main():
    v1 = read_v1()
    results = {}
    for city in PCI_CITIES:
        d1, d10 = DECILE_GAP[city]
        results[city] = compute_city(city, d1, d10, v1[city])

    lines = []
    A = lines.append
    A("=" * 78)
    A("事故货币化 v2 —— PCI→IRI 路面归因（2026-10-19）")
    A("脚本: scripts/analysis/us/monetization_v2.py | 事实源: analysis/06_crash_layer_notes.md")
    A("=" * 78)
    A("")
    A("## 1. 采用的 PCI→IRI 换算关系（均有文献出处）")
    A("")
    for key, conv in CONVERSIONS.items():
        A(f"[{key}] {conv['name']}: {conv['eq']}")
        A(f"    来源: {conv['src']}")
        A("")
    A("弹性与事故单价来源:")
    A(f"    {ELASTICITY_SRC}")
    A("")
    A("未采用的其他文献关系及原因:")
    A("  - Arhin & Noel (2014, DDOT-RDT-14-03, 华盛顿 DC): 分功能等级 OLS, R2 仅 0.008-0.073, 作者自评不适用, 不用")
    A("  - Dewan & Smith (2002) 文中所引埃及模型 IRI=0.15x(100-PCI): 在 PCI 61-77 区间给出 3.5-5.9 m/km, 与本数据集域(城市良好路面)不符, 仅作上下文")
    A("  - 印度尼西亚/伊朗等模型 (PCI=113.49-5.71IRI 等): 标定域为高 IRI 农村路网, 外推到 PCI 61-77 无依据, 不用")
    A("")
    A("换算一致性核查: Dewan-Smith 在 JUE 城市样本均值 IRI 92 in/mi (=1.452 m/km) 处")
    A("对应 PCI = 153 - 1.452/0.0171 = 68.1, 与 SF 2014 全市均值 PCI 68.2 (analysis/01) 一致")
    A("——两条文献关系与本研究两套独立数据域自洽。")
    A("")
    A("## 2. 各十分位状况差距与 IRI 差距（可换算两城; IRI 已转 in/mi）")
    A("")
    A("  city      metric      D1      D10   D1-D10(更差为负)")
    A("  ----      ------      --      ---   ----------------")
    for city in PCI_CITIES:
        r = results[city]
        A(f"  {city:8} PCI 0-100 {r['pci_d1']:7.2f} {r['pci_d10']:7.2f}  {r['pci_gap']:+.2f}")
        A(f"    换算并集: IRI 差距 {r['merged_iri_gap_in_mi'][0]:.1f}–{r['merged_iri_gap_in_mi'][1]:.1f} in/mi; "
          f"IRI 相对差（D10 为基准）{r['merged_rel_pct'][0]:.1f}–{r['merged_rel_pct'][1]:.1f}%")
        for key in CONVERSIONS:
            c = r["conv"][key]
            A(f"      {key:16} IRI D1={c['iri_d1_mkm']*63.36:6.1f} in/mi  D10={c['iri_d10_mkm']*63.36:6.1f}  "
              f"gap={c['iri_gap_in_mi']:5.1f}  (相对 {c['rel_pct']:.2f}%)")
    A("")
    A("三城不可换算（无公开 PCI 或 IRI 换算，按纪律不使用无出处换算）:")
    A("  - NYC: systemrating 1-10 (D1 7.808 vs D10 7.889, 差 0.081 = 满量程 0.8%)；")
    A("    检索未见任何公开发表的 NYC 评级→IRI 换算（1998 Fund for NYC 的 City Roughness")
    A("    Index 为定性分类, 非公式）→ 不计算")
    A("  - Denver: EstimatedOCR 序数等级 (D1 4.264 vs D10 4.241, 差 0.023 = 6 级量程 0.4%, 方向取决于等级编码顺序)；")
    A("    官方 PCI→等级映射仅见于 DPW 2015 演示 (Pat Kennedy, 'Denver Street Network',")
    A("    https://gallery.mailchimp.com/52bfcc8099cf3aaaf3a340b3f/files/PatKennedy_DPW_Pavement_201509INCTransp.pdf),")
    A("    无逐段数值 PCI；D1 与 D10 均落同一等级带内 → 不计算")
    A("  - Austin: RIDE_COMFORT_INDEX 0-10 (D1 4.986 vs D10 5.222, 差 0.237 = 满量程 2.4%)；")
    A("    官方数据层含 IRI 字段 (INTL_ROUGHNESS_INDEX_AVG) 但 RCI↔IRI 公式未公开 → 不计算")
    A("")
    A("## 3. 路面可归因份额与可归因成本区间（弹性 × IRI 相对差; 两换算并集）")
    A("")
    A("口径 A（任务链式）: 可归因份额 = JUE 弹性(%) × IRI 相对差(%)，直接乘 v1 各城超额事故成本")
    A("口径 B（严格超额归一化）: 份额再 ÷ (rate_D1/rate_D10 − 1)，即观测超额中路面可归因的份额")
    A("")
    A(f"{'city':8} {'rate D1/D10':>11} {'v1成本$M':>9} | {'份额A':>8} {'成本A($M/年)':>14} | {'份额B':>8} {'成本B($M/年)':>14}")
    totA = [0.0, 0.0]
    totB = [0.0, 0.0]
    for city in PCI_CITIES:
        r = results[city]
        sA, cA = r["merged_shareA_pct"], r["merged_costA_M"]
        sB, cB = r["merged_shareB_pct"], r["merged_costB_M"]
        A(f"{city:8} {r['ratio']:11.2f} {r['v1_cost_M']:9.1f} | {sA[0]:6.2f}–{sA[1]:<6.2f}% "
          f"{cA[0]:6.3f}–{cA[1]:<7.3f} | {sB[0]:6.2f}–{sB[1]:<6.2f}% {cB[0]:6.3f}–{cB[1]:<7.3f}")
        totA[0] += cA[0]; totA[1] += cA[1]
        totB[0] += cB[0]; totB[1] += cB[1]
    A("-" * 78)
    A(f"{'合计(两城)':8} {'':11} {'':9} | {'':8} {totA[0]:6.3f}–{totA[1]:<7.3f} | "
      f"{'':8} {totB[0]:6.3f}–{totB[1]:<7.3f}")
    A("")
    A("## 4. 总可归因区间与 v1 对照")
    A("")
    v1_total = sum(x["cost_M"] for c, x in v1.items() if x["cost_M"] > 0)
    A(f"v1 五城超额事故成本合计: ${v1_total:.1f}M/年（路面归因前, 上界口径）")
    A(f"v2 总可归因区间（口径 A, 两换算 × 弹性两端并集）: ${totA[0]:.3f}–{totA[1]:.3f}M/年")
    A(f"v2 总可归因区间（口径 B, 同上并集）:             ${totB[0]:.3f}–{totB[1]:.3f}M/年")
    A(f"  即路面状况渠道解释 v1 超额成本的份额: 口径 A {totA[0]/v1_total*100:.2f}–{totA[1]/v1_total*100:.2f}%; "
      f"口径 B {totB[0]/v1_total*100:.2f}–{totB[1]/v1_total*100:.2f}%")
    A("")
    A("五城示意外推（仅量级参考, 非计算值）: 若把两城合成份额外推到五城 v1 总额 $%.1fM，" % v1_total)
    A(f"  口径 A 示意约 ${totA[0]/ (results['SF']['v1_cost_M']+results['Seattle']['v1_cost_M']) * v1_total:.2f}–"
      f"{totA[1]/ (results['SF']['v1_cost_M']+results['Seattle']['v1_cost_M']) * v1_total:.2f}M/年; "
      f"口径 B 示意约 ${totB[0]/ (results['SF']['v1_cost_M']+results['Seattle']['v1_cost_M']) * v1_total:.2f}–"
      f"{totB[1]/ (results['SF']['v1_cost_M']+results['Seattle']['v1_cost_M']) * v1_total:.2f}M/年。"
      "该外推未使用任何换算依据，不进入正式数字。")
    A("")
    A("## 5. 敏感性")
    A("")
    A("S1 换算关系切换（Dewan-Smith → Park 2007）:")
    for city in PCI_CITIES:
        r = results[city]
        A(f"    {city}: 成本A {r['conv']['DewanSmith2002']['costA_M'][0]:.3f}–{r['conv']['DewanSmith2002']['costA_M'][1]:.3f}M "
          f"→ {r['conv']['Park2007']['costA_M'][0]:.3f}–{r['conv']['Park2007']['costA_M'][1]:.3f}M "
          f"(约 {r['conv']['Park2007']['rel_pct']/r['conv']['DewanSmith2002']['rel_pct']:.1f} 倍); "
          f"IRI 相对差 {r['conv']['DewanSmith2002']['rel_pct']:.1f}% → {r['conv']['Park2007']['rel_pct']:.1f}%")
    A("S2 口径切换（A 链式 → B 超额归一化）: 总区间 %.3f–%.3fM → %.3f–%.3fM（%s）" % (
        totA[0], totA[1], totB[0], totB[1],
        "各城除以观测超额倍数 rate_D1/rate_D10−1 后自然收窄/变化"))
    A("S3 Park 2007 标定域为 IRI 0.725–2 m/km (46–127 in/mi); SF 换算值 1.82–1.97 m/km 在域内, "
      "Seattle 换算值 3.00–3.14 m/km 超出标定域（外推, 已并入区间并标注）")
    A("S4 JUE 弹性本身基于加州 FAHS 城市高速路段, 外推到城市街道为 v1 已声明的假设（见 06 笔记）")
    A("S5 弹性区间两端 [0.074, 0.154] 已在所有区间内取并集, 未报任何点值")
    A("")
    A("## 6. 结论一句话")
    A("")
    A("路面状况渠道对最穷十分位超额事故成本的可归因份额极小（口径 A 0.03–0.17%、口径 B 0.01–0.06% "
      "of v1 五城总额），总量级 $0.02–0.30M/年——与 RQ1 弱存量梯度一致：事故暴露不平等主要由 "
      "交通暴露等其他渠道驱动，而非路面状况。v1 的 $174.2M 是超额事故成本的上界口径，"
      "其中路面可归因部分按现有文献换算是该总量的极小份额。")
    A("")

    out_path = os.path.join(PROC, "monetization_v2_out.txt")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print("written:", out_path)
    print(f"total A: {totA[0]:.3f}–{totA[1]:.3f}M; total B: {totB[0]:.3f}–{totB[1]:.3f}M")


if __name__ == "__main__":
    main()

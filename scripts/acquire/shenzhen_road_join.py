# -*- coding: utf-8 -*-
"""
shenzhen_road_join.py — 深圳 ccgp 合同 × 深圳道路名录 join（道路等级轴）
Paper 18 / 中国层道路等级轴（2026-10-25）

输入：
  data/raw/cn/shenzhen/ccgp_shenzhen.csv          （ccgp_shenzhen.py 采集，17 列）
  data/raw/cn/shenzhen/shenzhen_roads_directory.csv（城市道路信息，10,000 行截断版）
输出：
  data/raw/cn/shenzhen/ccgp_shenzhen.csv           （写回 严格道路名_v2/严格道路数_v2/等级匹配 列）
  data/raw/cn/shenzhen/ccgp_shenzhen_grade_flow.csv（按等级 × 合同行级流量）
  data/raw/cn/shenzhen/join_report.txt

规则：严格道路名提取复用 strict_road_v2.strict_names（京沪终口径）；
      join = 合同严格道路名 ∩ 名录唯一路名（精确匹配）。
"""
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import pandas as pd

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "scripts"))
from strict_road_v2 import strict_names, amount_wan  # noqa: E402

RAW = BASE / "data" / "raw" / "cn" / "shenzhen"
CCGP_CSV = RAW / "ccgp_shenzhen.csv"
DIR_CSV = RAW / "shenzhen_roads_directory.csv"
OUT_FLOW = RAW / "ccgp_shenzhen_grade_flow.csv"
OUT_REPORT = RAW / "join_report.txt"

# 名录等级归并（数据噪声清理）
GRADE_MAP = {"次干道": "次干路"}


def main():
    lines = []
    lines.append("=" * 78)
    lines.append("深圳：ccgp 道路维修合同 × 城市道路名录 join（2026-10-25）")
    lines.append("=" * 78)

    ccgp = pd.read_csv(CCGP_CSV, encoding="utf-8-sig", dtype=str)
    dirdf = pd.read_csv(DIR_CSV, encoding="utf-8-sig", dtype=str)
    lines.append(f"\n合同行数: {len(ccgp)}（2024: {(ccgp['年份']=='2024').sum()} / 2025: {(ccgp['年份']=='2025').sum()}）")
    lines.append(f"名录行数: {len(dirdf)}（全量 11,686 的平台截断版；唯一路名 {dirdf['路名'].nunique()}）")

    # 1) 严格道路名提取（京沪终口径）：标题通道 + 标题∪摘要通道
    names_list = ccgp["标题"].fillna("").astype(str).map(strict_names)
    text_list = (ccgp["标题"].fillna("") + " " + ccgp["摘要"].fillna("")).map(strict_names)
    ccgp["严格道路名_v2"] = ["|".join(ns) for ns in names_list]
    ccgp["严格道路数_v2"] = [len(ns) for ns in names_list]
    ccgp["严格道路名_v2_含摘要"] = ["|".join(ns) for ns in text_list]
    has = ccgp["严格道路数_v2"] > 0
    has_t = ccgp["严格道路名_v2_含摘要"].ne("")
    simple_has = ccgp["道路名提取"].fillna("").astype(str).ne("")
    lines.append(f"\n严格道路名提取 v2（仅标题）: {int(has.sum())}/{len(ccgp)} = {has.mean():.1%}")
    lines.append(f"严格道路名提取 v2（标题∪摘要）: {int(has_t.sum())}/{len(ccgp)} = {has_t.mean():.1%}")
    lines.append(f"简单规则（道路名提取列）对照: {int(simple_has.sum())}/{len(ccgp)} = {simple_has.mean():.1%}")
    flat = [n for ns in names_list for n in ns]
    flat_t = [n for ns in text_list for n in ns]
    lines.append(f"仅标题严格路名: 条次 {len(flat)}，唯一 {len(set(flat))}")
    lines.append(f"标题∪摘要严格路名: 条次 {len(flat_t)}，唯一 {len(set(flat_t))}")

    # 2) 名录字典
    dirdf["等级_归并"] = dirdf["等级"].replace(GRADE_MAP)
    seg = dirdf.groupby("路名").agg(
        段数=("ID", "size"),
        等级=("等级_归并", lambda s: s.mode().iloc[0] if not s.mode().empty else ""),
        等级_次要=("等级_归并", lambda s: (s.value_counts().index[1] if len(s.value_counts()) > 1 else "")),
        区属=("区属", lambda s: s.mode().iloc[0] if not s.mode().empty else ""),
        总长度_m=("长度", lambda s: pd.to_numeric(s, errors="coerce").sum()),
        总路段面积_m2=("路段面积", lambda s: pd.to_numeric(s, errors="coerce").sum()),
    ).reset_index()
    name2seg = seg.set_index("路名")

    # 3) join（标题∪摘要通道）：行 × 严格路名 → 等级
    rows = []
    for idx, r in ccgp.iterrows():
        ns = text_list[idx]
        amt = amount_wan(r.get("金额", ""))
        for n in ns:
            if n in name2seg.index:
                g = name2seg.loc[n]
                rows.append({
                    "原行号": idx + 1, "标题": r["标题"], "年份": r["年份"],
                    "采购人": r.get("采购人", ""), "公告类型": r.get("公告类型", ""),
                    "通道": "标题" if n in names_list[idx] else "摘要",
                    "严格道路名": n, "等级": g["等级"], "等级_次要": g["等级_次要"],
                    "区属": g["区属"], "段数": int(g["段数"]),
                    "总长度_m": round(float(g["总长度_m"]), 1),
                    "总路段面积_m2": round(float(g["总路段面积_m2"]), 1),
                    "金额万元": amt,
                })
    flow = pd.DataFrame(rows)
    if len(flow):
        lines.append(f"\n匹配结果（标题∪摘要通道）: {len(flow)} 条（行×路名）命中名录；"
                     f"涉及合同行 {flow['原行号'].nunique()}；涉及唯一路名 {flow['严格道路名'].nunique()}")
    else:
        lines.append("\n匹配结果（标题∪摘要通道）: 0 条命中名录")
    all_names_t = set(flat_t)
    matched_names = set(flow["严格道路名"]) if len(flow) else set()
    lines.append(f"严格路名（标题∪摘要）能匹配名录的比例: {len(matched_names)}/{len(all_names_t)}"
                 if all_names_t else "无严格路名")

    # 4) 按等级流量
    by_grade = pd.DataFrame()
    if len(flow):
        f2 = flow.drop_duplicates(["原行号", "严格道路名"])
        by_grade = f2.groupby("等级").agg(
            合同条目数=("原行号", "size"),
            合同公告数=("原行号", "nunique"),
            唯一道路数=("严格道路名", "nunique"),
            金额万元=("金额万元", lambda s: s.fillna(0).sum()),
            金额万元_有值=("金额万元", lambda s: s.notna().sum()),
        ).reset_index().sort_values("合同公告数", ascending=False)
        lines.append("\n[按等级维修流量（去重 (合同行,路名)，n 极小仅供参考）]")
        lines.append(by_grade.to_string(index=False))
    lines.append("\n[名录侧：各等级规模（10,000 行截断版）]")
    dir_grade = dirdf.groupby("等级_归并").agg(
        路段数=("ID", "size"),
        唯一路名=("路名", "nunique"),
        总长度_m=("长度", lambda s: pd.to_numeric(s, errors="coerce").sum()),
        总路段面积_m2=("路段面积", lambda s: pd.to_numeric(s, errors="coerce").sum()),
    ).reset_index().sort_values("路段数", ascending=False)
    lines.append(dir_grade.to_string(index=False))

    # 4b) 补充层：采购人 → 区 流量（合同行级）
    DISTRICTS = ("深汕", "龙岗", "南山", "福田", "罗湖", "宝安", "坪山", "光明",
                 "龙华", "盐田", "大鹏", "前海")

    def buyer_district(s):
        s = str(s)
        m = re.search(r"(" + "|".join(DISTRICTS) + r")(?:区|管理局|街道|合作|特别)", s)
        return m.group(1) if m else ""
    ccgp["采购人区"] = ccgp["采购人"].map(buyer_district)
    lines.append("\n[补充层：采购人 → 区 合同流量]")
    dflow = ccgp.groupby("采购人区").agg(
        合同公告数=("链接", "size"),
        金额万元=("金额", lambda s: s.apply(amount_wan).fillna(0).sum()),
        金额有值=("金额", lambda s: s.apply(amount_wan).notna().sum()),
    ).reset_index().sort_values("合同公告数", ascending=False)
    lines.append(dflow.to_string(index=False))

    # 5) 落盘
    ccgp["等级匹配"] = ccgp.index.map(
        lambda i: "|".join(sorted({r["等级"] for r in rows if r["原行号"] == i + 1})) if len(rows) else "")
    ccgp.to_csv(CCGP_CSV, index=False, encoding="utf-8-sig")
    flow.to_csv(OUT_FLOW, index=False, encoding="utf-8-sig")
    lines.append(f"\n写回 ccgp_shenzhen.csv（+严格道路名_v2/_v2_含摘要/采购人区/等级匹配 列）")
    lines.append(f"流量表: {OUT_FLOW.name}")
    OUT_REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    print("\n[完成] report:", OUT_REPORT)


if __name__ == "__main__":
    main()

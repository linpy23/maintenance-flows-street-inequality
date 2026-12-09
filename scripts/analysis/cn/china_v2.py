# -*- coding: utf-8 -*-
"""
china_v2.py — 中国层 v2 补全分析（Paper 18 第三波，2026-10-18）

任务 A（阻断项 A1）：ccgp 区县识别补全
  - 读 data/raw/cn/ccgp/ccgp_full_collection.csv（895 行）
  - 区县_v1 基线 = 标题中第一个 "X区/X新区"（amap_geocode.py 唯一存续的 v1 规则；
    v1 汇总表 counts 无法从现行 895 行全量复现，见 analysis/15_china_v2_notes.md）
  - 区县为空的行的「采购人」解析补全（北京市海淀区××× → 海淀；上海同理）
  - 重算区县合同分布，更新 data/processed/ccgp_district_contracts.csv
    （保留原始 4 列，新增 区县_补全 / 合同数_补全 / 金额万元_补全 / 来源标记）
  - 重跑双城 Spearman（合同数×收入、金额×收入），与补全前对比
任务 B：北京背街小巷名单空间分析（分区聚合 + 东/西城 vs 其他区 t 检验）
任务 C：ccgp 道路热点 top20 + 重复率统计

输出：data/processed/china_v2_out.txt、ccgp_row_district_v2.csv、更新后的
      ccgp_district_contracts.csv
"""
import re
import sys
from pathlib import Path

import pandas as pd
from scipy import stats

BASE = Path(__file__).resolve().parent.parent
RAW_CCGP = BASE / "data" / "raw" / "cn" / "ccgp" / "ccgp_full_collection.csv"
RAW_HUTONG_J = BASE / "data" / "raw" / "cn" / "beijing_hutong" / "beijing_2025_q1_q2_q3_jiangdang.csv"
RAW_HUTONG_F = BASE / "data" / "raw" / "cn" / "beijing_hutong" / "beijing_2025_q2_q3_fudang.csv"
RAW_INCOME = BASE / "data" / "raw" / "cn" / "income" / "beijing_shanghai_district_income.csv"
PROC_DISTRICT = BASE / "data" / "processed" / "ccgp_district_contracts.csv"
PROC_INCOME_MERGED = BASE / "data" / "processed" / "ccgp_district_income_merged.csv"
PROC_HUTONG_GEO = BASE / "data" / "processed" / "beijing_hutong_geocoded.csv"
PROC_CCGP_GEO = BASE / "data" / "processed" / "ccgp_geocoded.csv"
OUT_TXT = BASE / "data" / "processed" / "china_v2_out.txt"
OUT_ROWS = BASE / "data" / "processed" / "ccgp_row_district_v2.csv"

BJ_DISTRICTS = ["东城", "西城", "朝阳", "海淀", "丰台", "石景山", "门头沟", "房山", "通州",
                "顺义", "昌平", "大兴", "怀柔", "平谷", "密云", "延庆"]
SH_DISTRICTS = ["黄浦", "徐汇", "长宁", "静安", "普陀", "虹口", "杨浦", "闵行", "宝山", "嘉定",
                "浦东", "金山", "松江", "青浦", "奉贤", "崇明"]
DISTRICTS = BJ_DISTRICTS + SH_DISTRICTS
DIST_STR = "|".join(DISTRICTS)

# v1 文档化规则（amap_geocode.py：标题中的第一个 "X区/X新区" 作为区名）
TITLE_DIST_RE = re.compile("(" + DIST_STR + ")(区|新区)")
# 采购人解析规则（v2 补全）
P_CITY_DIST = re.compile(r"(?:北京市|上海市)(" + DIST_STR + r")(?:区|新区)")   # 北京市海淀区×××
P_LEAD_DIST = re.compile(r"^(" + DIST_STR + r")(?:区|新区)")                    # 青浦区练塘镇×××
P_JU_DIST = re.compile(r"(" + DIST_STR + r")分局")                              # 北京市公安局昌平分局
P_PAREN_DIST = re.compile(r"[（(](" + DIST_STR + r")[）)]")                     # 临空经济区（大兴）管委会
P_INDUST_DIST = re.compile(r"^上海(" + DIST_STR + r")工业区")                   # 上海嘉定工业区管委会


def read_csv(path):
    return pd.read_csv(path, encoding="utf-8-sig")


def amount_wan(s):
    """金额字符串 → 万元数值；缺失/不可解析返回 None。"""
    if s is None or (isinstance(s, float) and pd.isna(s)) or str(s).strip() == "":
        return None
    t = str(s).strip()
    m = re.search(r"([0-9][0-9,\.]*)", t)
    if not m:
        return None
    v = float(m.group(1).replace(",", ""))
    if "万元" in t:
        return v
    if "元" in t:
        return v / 1e4
    return v  # 无单位，按万元（与 v1 表口径一致）


def parse_purchaser_district(pur, city):
    """从采购人解析区名；按城市白名单校验。"""
    if not isinstance(pur, str) or not pur.strip():
        return ""
    for pat in (P_CITY_DIST, P_LEAD_DIST, P_JU_DIST, P_PAREN_DIST, P_INDUST_DIST):
        m = pat.search(pur)
        if m:
            d = m.group(1)
            whitelist = BJ_DISTRICTS if city == "北京" else SH_DISTRICTS
            return d if d in whitelist else ""
    return ""


def spearman_table(df, xcol, ycol, label):
    rho, p = stats.spearmanr(df[xcol], df[ycol])
    return f"{label}: n={len(df)}, rho={rho:+.3f}, p={p:.3f}"


def spearman_group(merged, group_city=None):
    """merged: 城市/区县/合同数/金额万元/人均可支配收入_元 → 组内两个 Spearman。"""
    sub = merged if group_city is None else merged[merged["城市"] == group_city]
    if len(sub) < 3:
        return None
    return (
        spearman_table(sub, "合同数", "人均可支配收入_元", "合同数×收入"),
        spearman_table(sub, "金额万元", "人均可支配收入_元", "金额×收入"),
    )


def main():
    lines = []
    lines.append("=" * 78)
    lines.append("中国层 v2 补全分析（2026-10-18）china_v2.py")
    lines.append("=" * 78)

    # ============================ 任务 A ============================
    lines.append("\n" + "#" * 78)
    lines.append("# 任务 A：ccgp 区县识别补全 + 双城 Spearman 检验重跑")
    lines.append("#" * 78)

    raw = read_csv(RAW_CCGP)
    raw["金额万元"] = raw["金额"].apply(amount_wan)
    # v1 基线：标题第一个 X区/X新区
    def title_dist(t):
        m = TITLE_DIST_RE.search(str(t))
        return m.group(1) if m else ""
    raw["区县_v1"] = raw["标题"].apply(title_dist)
    raw["区县_采购人"] = [parse_purchaser_district(p, c) for p, c in zip(raw["采购人"], raw["城市"])]
    raw["区县_补全"] = raw["区县_v1"].where(raw["区县_v1"] != "", raw["区县_采购人"])
    raw["来源标记"] = raw.apply(
        lambda r: ("标题(v1规则)" if r["区县_v1"] else "采购人(v2补全)") if r["区县_补全"] else "未识别",
        axis=1,
    )
    raw.loc[raw["区县_补全"] == "", "区县_补全"] = "未识别"
    # 两源分歧统计
    both = raw[(raw["区县_v1"] != "") & (raw["区县_采购人"] != "")]
    disagree = both[both["区县_v1"] != both["区县_采购人"]]

    n_all = len(raw)
    n_v1 = (raw["区县_v1"] != "").sum()
    n_pur = (raw["区县_采购人"] != "").sum()
    n_new = ((raw["区县_v1"] == "") & (raw["区县_采购人"] != "")).sum()
    n_comp = (raw["区县_补全"] != "").sum()
    n_missing_amount = raw["金额万元"].isna().sum()

    lines.append(f"原始行数: {n_all}（北京 {(raw['城市']=='北京').sum()} / 上海 {(raw['城市']=='上海').sum()}）")
    lines.append(f"v1 基线（标题规则）识别: {n_v1} 行（{n_v1/n_all:.1%}）")
    lines.append(f"采购人可解析区名: {n_pur} 行")
    lines.append(f"其中 标题为空且采购人可解析（本次补全）: {n_new} 行")
    lines.append(f"补全后识别: {n_comp} 行（{n_comp/n_all:.1%}；补全前 45.4% 为 v1 表口径，v1 表不可复现说明见 notes 15）")
    lines.append(f"标题与采购人两源均有且分歧: {len(disagree)} 行（保持 v1 标题口径）")
    if len(disagree):
        lines.append("  分歧示例: " + "; ".join(
            f"{r['区县_v1']}≠{r['区县_采购人']}({r['采购人'][:24]})" for _, r in disagree.head(6).iterrows()))
    lines.append(f"金额缺失（无金额/更正废标类）: {n_missing_amount} 行（金额聚合按 0 计）")

    # 行级结果落盘
    row_out = raw[["标题", "城市", "采购人", "区县_v1", "区县_采购人", "区县_补全", "来源标记",
                   "金额万元", "公告类型"]].copy()
    row_out.insert(0, "行号", raw.index + 1)
    row_out.to_csv(OUT_ROWS, index=False, encoding="utf-8-sig")

    # v2 区县合同分布
    agg_v2 = (raw.groupby(["城市", "区县_补全", "来源标记"], dropna=False)
              .agg(合同数=("标题", "size"), 金额万元=("金额万元", lambda s: s.fillna(0).sum()))
              .reset_index())
    agg_v2 = agg_v2.sort_values(["城市", "来源标记", "区县_补全"])

    # 更新 ccgp_district_contracts.csv：保留原始 4 列 + 新增补全列
    old_table = read_csv(PROC_DISTRICT)
    old_table["金额万元"] = pd.to_numeric(old_table["金额万元"], errors="coerce")
    old_map = {(r["城市"], r["区县"]): (r["合同数"], r["金额万元"])
               for _, r in old_table.iterrows() if isinstance(r["区县"], str)}

    def v2_stats(city, dist, src):
        sub = agg_v2[(agg_v2["城市"] == city) & (agg_v2["区县_补全"] == dist)]
        if sub.empty:
            return 0, 0.0, "—"
        n = int(sub["合同数"].sum())
        amt = float(sub["金额万元"].sum())
        marks = "+".join(sub["来源标记"].tolist())
        return n, amt, marks

    new_rows = []
    for city in ["上海", "北京"]:
        city_v2 = agg_v2[agg_v2["城市"] == city]
        districts_sorted = sorted(city_v2["区县_补全"].unique(), key=lambda d: (d != "未识别", d))
        for d in districts_sorted:
            n_old, amt_old = old_map.get((city, d), (None, None))
            n2, amt2, mark = v2_stats(city, d, "")
            new_rows.append({"城市": city, "区县": d if (city, d) in old_map else "",
                             "合同数": n_old, "金额万元": amt_old,
                             "区县_补全": d, "合同数_补全": n2, "金额万元_补全": round(amt2, 6),
                             "来源标记": mark})
    new_table = pd.DataFrame(new_rows)
    new_table.to_csv(PROC_DISTRICT, index=False, encoding="utf-8-sig")

    lines.append("\n[v2 区县合同分布（区县_补全口径）]")
    for city in ["上海", "北京"]:
        sub = agg_v2[agg_v2["城市"] == city]
        lines.append(f"-- {city}（合计 {int(sub['合同数'].sum())} 条 / {sub['金额万元'].sum():.1f} 万元）--")
        for _, r in sub.iterrows():
            lines.append(f"   {r['区县_补全']:<5} [{r['来源标记']:<10}] {int(r['合同数']):>4} 条  {r['金额万元']:>12.2f} 万元")

    lines.append("\n[补全后仍未识别（未识别行）采购人构成 top12（多为市本级/无区名机构）]")
    unrec = raw[raw["来源标记"] == "未识别"]
    for pur, n in unrec["采购人"].value_counts().head(12).items():
        lines.append(f"  {str(pur)[:46]:<46} {n} 条")
    lines.append(f"  其余未识别采购人: {unrec['采购人'].nunique() - min(12, unrec['采购人'].nunique())} 种 / "
                 f"{len(unrec) - int(unrec['采购人'].value_counts().head(12).sum())} 条")

    # ============ Spearman 重跑 ============
    lines.append("\n[Spearman 区县检验（合同数×收入、金额×收入）]")
    income = read_csv(RAW_INCOME)
    income["区县"] = income["区县"].str.replace(r"(区|新区)$", "", regex=True)

    # S1：v1 表口径（用 v1 生成的收入合并表直接复算）
    v1_merged = read_csv(PROC_INCOME_MERGED)
    lines.append("\nS1 补全前（v1 表口径，= ccgp_district_income_merged.csv 复算）:")
    for city in [None, "北京", "上海"]:
        res = spearman_group(v1_merged, city)
        if res:
            lines.append("  [" + ("双城合并" if city is None else city) + "] " + res[0] + " | " + res[1])
    lines.append("  （注：v1 汇总表 26 行中 24 区有收入；北京 13 区、上海 11 区）")

    # S2/S3：v2 补全口径
    v2_dist = (raw[raw["区县_补全"] != "未识别"].groupby(["城市", "区县_补全"])
               .agg(合同数=("标题", "size"), 金额万元=("金额万元", lambda s: s.fillna(0).sum()))
               .reset_index().rename(columns={"区县_补全": "区县"}))
    v2_merged = v2_dist.merge(income, on=["城市", "区县"], how="inner")

    v1_24 = set(zip(v1_merged["城市"], v1_merged["区县"]))
    v2_same = v2_merged[v2_merged.apply(lambda r: (r["城市"], r["区县"]) in v1_24, axis=1)]

    lines.append("\nS2 补全后·同 24 区样本（仅保留 v1 有收入的 24 区，隔离重划归效应）:")
    for city in [None, "北京", "上海"]:
        res = spearman_group(v2_same, city)
        if res:
            lines.append("  [" + ("双城合并" if city is None else city) + "] " + res[0] + " | " + res[1])
    lines.append("\nS3 补全后·全样本（所有 ≥1 合同且有收入的区）:")
    for city in [None, "北京", "上海"]:
        res = spearman_group(v2_merged, city)
        if res:
            lines.append("  [" + ("双城合并" if city is None else city) + "] " + res[0] + " | " + res[1])
    new_districts = [f"{c}{d}" for c, d in zip(v2_merged["城市"], v2_merged["区县"])
                     if (c, d) not in v1_24]
    lines.append(f"  补全后新增进入检验的区: {sorted(new_districts) if new_districts else '无'}")

    # ============================ 任务 B ============================
    lines.append("\n" + "#" * 78)
    lines.append("# 任务 B：北京背街小巷名单 分区聚合 + 老城核心得分检验")
    lines.append("#" * 78)

    hutong_raw = read_csv(RAW_HUTONG_J)          # 降档 147 行（全样本，含得分）
    hutong_geo = read_csv(PROC_HUTONG_GEO)       # 地理编码 222 行（132 降档 + 90 复档）
    jd_geo = hutong_geo[hutong_geo["类型"] == "降档"].copy()
    jd_geo["得分"] = pd.to_numeric(jd_geo["得分"], errors="coerce")

    def hutong_agg(df, score_col):
        return (df.groupby("区").agg(街巷数=(score_col, "size"),
                                    得分均值=(score_col, "mean"),
                                    得分std=(score_col, "std"),
                                    得分min=(score_col, "min"),
                                    得分max=(score_col, "max"))
                .sort_values("街巷数", ascending=False))

    agg_raw = hutong_agg(hutong_raw, "检查得分(十无)")
    agg_geo = hutong_agg(jd_geo, "得分")
    lines.append(f"\n降档名单：原始 {len(hutong_raw)} 条（三季合计）；地理编码成功 {len(jd_geo)} 条（覆盖率 {len(jd_geo)/len(hutong_raw):.1%}）")
    lines.append("\n[各区降档计数与得分均值（原始 147 条全样本，主口径）]")
    for dist, r in agg_raw.iterrows():
        lines.append(f"  {dist:<5} n={int(r['街巷数']):>3}  得分均值={r['得分均值']:.2f} "
                     f"(std={r['得分std']:.2f}, {r['得分min']:.0f}–{r['得分max']:.0f})")
    lines.append("\n[各区降档计数（地理编码 132 条子集，对照）]")
    for dist, r in agg_geo.iterrows():
        lines.append(f"  {dist:<5} n={int(r['街巷数']):>3}  得分均值={r['得分均值']:.2f}")

    core = ["东城区", "西城区"]
    core_mask = hutong_raw["区"].isin(core)
    core_scores = hutong_raw.loc[core_mask, "检查得分(十无)"].dropna()
    other_scores = hutong_raw.loc[~core_mask, "检查得分(十无)"].dropna()
    t_stat, t_p = stats.ttest_ind(core_scores, other_scores, equal_var=False)
    mw_u, mw_p = stats.mannwhitneyu(core_scores, other_scores, alternative="two-sided")
    lines.append("\n[东城+西城（老城核心）vs 其他区 降档街巷得分差异检验]")
    lines.append(f"  老城核心: n={len(core_scores)}, 均值={core_scores.mean():.2f}, std={core_scores.std():.2f}")
    lines.append(f"  其他区:   n={len(other_scores)}, 均值={other_scores.mean():.2f}, std={other_scores.std():.2f}")
    lines.append(f"  Welch t 检验: t={t_stat:+.3f}, p={t_p:.3f}（双侧）")
    lines.append(f"  Mann-Whitney U: U={mw_u:.1f}, p={mw_p:.3f}")
    core_geo = jd_geo["区"].isin(core)
    tg, pg = stats.ttest_ind(jd_geo.loc[core_geo, "得分"].dropna(),
                             jd_geo.loc[~core_geo, "得分"].dropna(), equal_var=False)
    lines.append(f"  [地理编码 132 条子集] Welch t: t={tg:+.3f}, p={pg:.3f}")

    fudang = read_csv(RAW_HUTONG_F)
    lines.append(f"\n[复档名单（推导）{len(fudang)} 条 各区分布（参考）]")
    for dist, n in fudang["区"].value_counts().items():
        lines.append(f"  {dist:<5} n={n}")

    # ============================ 任务 C ============================
    lines.append("\n" + "#" * 78)
    lines.append("# 任务 C：ccgp 道路热点（地理编码后 formatted_address 聚合）")
    lines.append("#" * 78)

    geo = read_csv(PROC_CCGP_GEO)
    geo["金额万元"] = geo["金额"].apply(amount_wan)
    addr_agg = (geo.groupby("formatted_address")
                .agg(条目数=("formatted_address", "size"),
                     合同数=("原行号", "nunique"),
                     总金额万元_条目=("金额万元", lambda s: s.fillna(0).sum()),
                     城市=("城市", lambda s: s.mode().iloc[0] if not s.mode().empty else ""),
                     道路名=("道路名", lambda s: s.mode().iloc[0] if not s.mode().empty else ""))
                .reset_index())
    # 去重合同金额：同一 原行号 多道路条目不重复计金额
    dedup = geo.drop_duplicates(["原行号", "formatted_address"])
    addr_amt = dedup.groupby("formatted_address")["金额万元"].apply(lambda s: s.fillna(0).sum())
    addr_agg["总金额万元_去重合同"] = addr_agg["formatted_address"].map(addr_amt)

    n_unique_addr = len(addr_agg)
    rep_addr = addr_agg[addr_agg["条目数"] >= 2]
    n_rows_in_rep = int(rep_addr["条目数"].sum())
    n_uniq_loc = geo["location"].nunique()
    rep_loc = geo.groupby("location").size()
    n_rep_loc = int((rep_loc >= 2).sum())
    n_rows_in_rep_loc = int(rep_loc[rep_loc >= 2].sum())
    max_rep = int(addr_agg["条目数"].max())
    n_uniq_contract = geo["原行号"].nunique()

    # 去重合同口径：同一地址的多个条目若属同一原行号只计 1 合同
    n_rep_addr_contract = int((addr_agg["合同数"] >= 2).sum())
    max_rep_contract = int(addr_agg["合同数"].max())
    # 多路合同：同一合同公告出现在 ≥2 个地址（一份合同覆盖多条道路）
    contract_addr_n = dedup.groupby("原行号")["formatted_address"].nunique()
    n_contracts_multi_addr = int((contract_addr_n >= 2).sum())
    # 构造地址（城市+区+道路名）口径，供与 v1 口径对照
    rep_cons = geo.groupby("地址").size()
    n_rep_cons = int((rep_cons >= 2).sum())

    lines.append(f"\n地理编码成功: {len(geo)} 条 → 唯一 formatted_address {n_unique_addr} 个；"
                 f"唯一坐标 location {n_uniq_loc} 个；涉及原行号（合同公告）{n_uniq_contract} 条")
    lines.append(f"重复地址（≥2 条）: {len(rep_addr)} 个，占唯一地址 {len(rep_addr)/n_unique_addr:.1%}；"
                 f"涉及 {n_rows_in_rep} 条（占总条目 {n_rows_in_rep/len(geo):.1%}）")
    lines.append(f"重复坐标（≥2 条）: {n_rep_loc} 个，占唯一坐标 {n_rep_loc/n_uniq_loc:.1%}；"
                 f"涉及 {n_rows_in_rep_loc} 条")
    lines.append(f"单地址最大重复: {max_rep} 条")
    lines.append(f"去重合同口径: 同一地址承接 ≥2 个不同合同公告的地址 {n_rep_addr_contract} 个"
                 f"（占唯一地址 {n_rep_addr_contract/n_unique_addr:.1%}）；单地址最大合同数 {max_rep_contract}")
    lines.append(f"多路合同（同一公告覆盖 ≥2 条道路地址）: {n_contracts_multi_addr}/{n_uniq_contract} 个公告"
                 f"（{n_contracts_multi_addr/n_uniq_contract:.1%}）")
    lines.append(f"构造地址口径（城市+区+道路名）: 重复 ≥2 条的地址 {n_rep_cons} 个")
    lines.append(f"  （v1 笔记 12 口径 385 地址重复 2–40 次与上列均不一致；v1 计数口径未存续，"
                 f"以本 v2 计数为唯一事实源）")

    top20 = addr_agg.sort_values("合同数", ascending=False).head(20)
    lines.append("\n[Top 20 热点道路（按去重合同数；地址=formatted_address）]")
    lines.append(f"  {'#':<3}{'道路/地址':<38}{'合同数':>5}{'条目数':>5}{'总金额万元(去重合同)':>18}  城市")
    for i, (_, r) in enumerate(top20.iterrows(), 1):
        lines.append(f"  {i:<3}{str(r['formatted_address']):<38}{int(r['合同数']):>5}{int(r['条目数']):>5}"
                     f"{r['总金额万元_去重合同']:>18.2f}  {r['城市']}")
    top20_amt = addr_agg.sort_values("总金额万元_去重合同", ascending=False).head(20)
    lines.append("\n[Top 20 热点道路（按去重合同金额）]")
    for i, (_, r) in enumerate(top20_amt.iterrows(), 1):
        lines.append(f"  {i:<3}{str(r['formatted_address']):<38}{int(r['合同数']):>5}{int(r['条目数']):>5}"
                     f"{r['总金额万元_去重合同']:>18.2f}  {r['城市']}")

    # 落盘
    OUT_TXT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    print("\n[完成] 输出: %s / %s / %s" % (OUT_TXT, OUT_ROWS, PROC_DISTRICT))


if __name__ == "__main__":
    main()

# -*- coding: utf-8 -*-
"""
guangzhou_income.py — 广州区级收入登记核对 + 流量×收入检验（Paper 18 第三波，2026-10-26）

收入来源：广州市统计年鉴2025 表8-2「全市各区居民人均可支配收入(2020-2024年)」第189页
（全体居民口径，与京沪"居民人均可支配收入"同口径；已从官网全册 PDF 原文提取核对，
见 data/raw/cn/income/guangzhou_district_income.csv 与同目录 manifest.md）。
流量：data/raw/cn/guangzhou/ccgp_guangzhou_district_flow.csv（ccgp 广州道路维修类合同，
2024–2025 公告；市级 65 / 未识别 16 不进入区级检验）。

检验（与 analysis/15_china_v2_notes.md 中国层口径衔接）：
  A. 广州区级 Spearman（合同数×收入；金额×收入）：
     - 主口径：合同数>0 的 7 区（番禺/增城/花都/南沙/白云/荔湾/天河）
     - 敏感性1：全 11 区（越秀/海珠/黄埔/从化合同数=0，排序含并列）
     - 敏感性2：未识别 16 行中「广州开发区市政设施管理中心」6 行按广州开发区与黄埔区
       合署归入黄埔（n=8）
     - 收入用 2024（与京沪表同口径年）为主，2023 为对照
  B. 双城合并检验（上海 11 区 + 广州）：跨城收入不可比——
     - 口径1（本次任务指定）：城内收入百分位标准化后合并（十分位序等价的 pct-rank）
     - 口径2（旧京沪合并口径，仅对照）：原始收入直接池化
  C. 与上海对照：ccgp_district_income_merged.csv 上海 11 区复算 + S3 上海 n=14
     ρ=−0.467 p=0.092（analysis/15 笔记）引用对比

输出：data/processed/guangzhou_flow_income_out.txt
"""
import re
import sys
from pathlib import Path

import pandas as pd
from scipy import stats

BASE = Path(__file__).resolve().parent.parent
RAW_INCOME = BASE / "data" / "raw" / "cn" / "income" / "guangzhou_district_income.csv"
RAW_FLOW = BASE / "data" / "raw" / "cn" / "guangzhou" / "ccgp_guangzhou_district_flow.csv"
RAW_ROWS = BASE / "data" / "raw" / "cn" / "guangzhou" / "ccgp_guangzhou.csv"
SH_MERGED = BASE / "data" / "processed" / "ccgp_district_income_merged.csv"
OUT_TXT = BASE / "data" / "processed" / "guangzhou_flow_income_out.txt"

GZ_11 = ["越秀", "海珠", "荔湾", "天河", "白云", "黄埔", "番禺", "花都", "南沙", "增城", "从化"]


def read_csv(path):
    return pd.read_csv(path, encoding="utf-8-sig")


def spear(df, x, y, label):
    rho, p = stats.spearmanr(df[x], df[y])
    return f"{label}: n={len(df)}, rho={rho:+.3f}, p={p:.3f}"


def amount_wan(s):
    """金额字符串 → 万元数值（京沪 china_v2.amount_wan 同口径：带「元」/1e4，带「万元」原值，
    无单位按万元）；缺失/不可解析返回 None。"""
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


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    L = []
    L.append("=" * 78)
    L.append("广州 流量×收入检验（2026-10-26）guangzhou_income.py")
    L.append("=" * 78)

    # ---------------- 收入加载 ----------------
    inc = read_csv(RAW_INCOME)
    inc["区_短"] = inc["区"].str.replace(r"区$", "", regex=True)
    inc24 = inc[inc["年份"] == 2024].set_index("区_短")["人均可支配收入_元"]
    inc23 = inc[inc["年份"] == 2023].set_index("区_短")["人均可支配收入_元"]

    L.append("\n[11 区收入覆盖矩阵]（全体居民口径，年鉴2025 表8-2 第189页；22/22 行齐）")
    L.append(f"  {'区':<5}{'2023':>8}{'2024':>8}")
    for d in GZ_11:
        L.append(f"  {d:<5}{inc23[d]:>8}{inc24[d]:>8}")

    # ---------------- 流量加载 ----------------
    flow = read_csv(RAW_FLOW)
    flow_map = dict(zip(flow["采购人区"], flow["合同公告数"]))
    L.append("\n[流量分布（ccgp_guangzhou_district_flow.csv；市级 65 与未识别 16 不进入区级检验）]")
    for _, r in flow.iterrows():
        L.append(f"  {r['采购人区']:<6} {int(r['合同公告数']):>3} 条  金额有值 {int(r['金额有值'])} 行")
    L.append("  （未识别构成：中山大学 6、广州开发区市政设施管理中心 6、广州空港经济区管委会 4——"
             "见 manifest）")

    # 行级重算：合同数与金额（金额按京沪 amount_wan 口径归一；flow.csv 的金额万元列为
    # 采集期启发式单位换算，manifest 已注明不可直接用于下游，此处弃用）
    rows = read_csv(RAW_ROWS)
    rows["金额万元_归一"] = rows["金额"].apply(amount_wan)
    dist_agg = (rows[rows["采购人区"].isin(GZ_11 + ["未识别", "市级"])]
                .groupby("采购人区")
                .agg(合同数_复算=("标题", "size"),
                     金额万元_归一=("金额万元_归一", lambda s: s.fillna(0).sum()),
                     金额有值_复算=("金额万元_归一", lambda s: int(s.notna().sum())))
                .reset_index())
    L.append("\n[行级复算核对（金额按单位归一：元→/1e4，万元/无单位原值）]")
    for _, r in dist_agg.iterrows():
        f = flow[flow["采购人区"] == r["采购人区"]]
        n_flow = int(f["合同公告数"].iloc[0]) if len(f) else None
        ok = "OK" if n_flow == int(r["合同数_复算"]) else f"≠flow表{n_flow}"
        L.append(f"  {r['采购人区']:<6} 合同 {int(r['合同数_复算']):>3}（{ok}）  "
                 f"金额有值 {int(r['金额有值_复算'])}  金额归一 {r['金额万元_归一']:,.2f} 万元")
    amt_map = dict(zip(dist_agg["采购人区"], dist_agg["金额万元_归一"]))

    # 11 区流量表（0 = 无区级合同公告，事实）
    gz = pd.DataFrame({"区": GZ_11,
                       "合同数": [int(flow_map.get(d, 0)) for d in GZ_11],
                       "金额万元": [float(amt_map.get(d, 0) or 0) for d in GZ_11]})
    gz["收入2024"] = [inc24[d] for d in GZ_11]
    gz["收入2023"] = [inc23[d] for d in GZ_11]
    L.append("\n[11 区流量×收入表]（越秀/海珠/黄埔/从化 合同数=0 为事实；黄埔另见敏感性2）")
    for _, r in gz.iterrows():
        L.append(f"  {r['区']:<5} 合同 {int(r['合同数']):>2}  金额 {r['金额万元']:>12,.2f} 万  "
                 f"收入2024 {int(r['收入2024'])}  收入2023 {int(r['收入2023'])}")

    # ---------------- A. 广州区级 Spearman ----------------
    L.append("\n" + "#" * 78)
    L.append("# A. 广州区级 Spearman（合同数×收入；金额×收入）")
    L.append("#" * 78)
    pos = gz[gz["合同数"] > 0].copy()
    for year, col in (("2024", "收入2024"), ("2023", "收入2023")):
        L.append(f"\n[主口径 n={len(pos)} 合同数>0 的区 × 收入{year}]")
        L.append("  " + spear(pos, "合同数", col, "合同数×收入"))
        L.append("  " + spear(pos, "金额万元", col, "金额×收入（金额非空率 48.0%，缺失按0计）"))
        for _, r in pos.sort_values("合同数", ascending=False).iterrows():
            L.append(f"    {r['区']:<5} 合同 {int(r['合同数']):>2}  金额 {r['金额万元']:>12,.2f} 万  "
                     f"收入 {int(r[col])}")
    L.append("\n[敏感性1 n=11 全 11 区（4 区合同数=0，并列秩）]")
    L.append("  " + spear(gz, "合同数", "收入2024", "合同数×收入2024"))
    L.append("  " + spear(gz, "合同数", "收入2023", "合同数×收入2023"))

    # 敏感性2：未识别中「广州开发区市政设施管理中心」→ 黄埔（合署）
    unrec = rows[rows["采购人区"] == "未识别"]
    kfq = unrec[unrec["采购人"].astype(str).str.contains("广州开发区市政设施管理中心", na=False)]
    n_kfq = len(kfq)
    L.append(f"\n[敏感性2 未识别再归属] 未识别 {len(unrec)} 行中「广州开发区市政设施管理中心」"
             f"{n_kfq} 行（广州开发区与黄埔区合署）→ 归黄埔")
    if n_kfq:
        gz8 = gz.copy()
        gz8.loc[gz8["区"] == "黄埔", "合同数"] += n_kfq
        gz8 = gz8[gz8["合同数"] > 0]
        L.append(f"  " + spear(gz8, "合同数", "收入2024", f"合同数×收入2024（n={len(gz8)}，含黄埔开发区归属）"))

    # ---------------- B/C. 双城合并 + 上海对照 ----------------
    L.append("\n" + "#" * 78)
    L.append("# B. 双城合并检验（上海 11 区 + 广州）与 C. 上海对照")
    L.append("#" * 78)
    sh = read_csv(SH_MERGED)
    sh = sh[sh["城市"] == "上海"].copy()
    sh = sh.rename(columns={"区县": "区", "人均可支配收入_元": "收入2024"})
    sh["区"] = sh["区"].str.replace(r"区$", "", regex=True)
    L.append(f"\n[C 上海 11 区复算（ccgp_district_income_merged.csv，2024 收入）]")
    L.append("  " + spear(sh, "合同数", "收入2024", "上海合同数×收入"))
    L.append("  （对照 S3 全样本上海 n=14：ρ=−0.467, p=0.092；S1 上海 11 区：ρ=−0.360, p=0.277）")

    def pct_rank(s):
        return s.rank(method="average", pct=True)

    for gz_name, gz_sub in (("广州主口径 n=7（合同数>0）", pos), ("广州全 11 区（含 0）", gz)):
        m = pd.concat([
            sh.assign(城市="上海")[["城市", "区", "合同数", "收入2024"]],
            gz_sub.assign(城市="广州")[["城市", "区", "合同数", "收入2024"]],
        ], ignore_index=True)
        m["收入_城内pct"] = m.groupby("城市")["收入2024"].transform(pct_rank)
        L.append(f"\n[B 双城合并：上海 11 区 + {gz_name}]")
        L.append("  " + spear(m, "合同数", "收入2024", "口径1（原始收入直接池化，旧京沪口径）"))
        L.append("  " + spear(m, "合同数", "收入_城内pct",
                             "口径2（城内收入百分位标准化后合并，本任务指定口径）"))
        sh_pct = m[m["城市"] == "上海"]
        gz_pct = m[m["城市"] == "广州"]
        L.append(f"    城内 pct 分布——上海: {sh_pct['收入_城内pct'].min():.3f}–"
                 f"{sh_pct['收入_城内pct'].max():.3f} | 广州: {gz_pct['收入_城内pct'].min():.3f}–"
                 f"{gz_pct['收入_城内pct'].max():.3f}")

    # ---------------- 落盘 ----------------
    OUT_TXT.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))
    print("\n[完成] 输出: %s" % OUT_TXT)


if __name__ == "__main__":
    main()

# -*- coding: utf-8 -*-
"""A7 英国面板 v2：B/C 路（rdc0120 B_and_C）与 U 未分级路（rdc0130）同口径复算
   截面 ρ(FYE2025 %red × IMD 收入得分) + 跨 LA Gini 时序斜率 + 按 Region 分地区 Gini 趋势
   （与 v1 A 路同管线：scripts/analysis/uk/uk_panel_v1.py；城乡分类：本地无 RUC 字段 → 跳过并注明）
"""
import os
import pandas as pd
import numpy as np
import glob
from scipy.stats import spearmanr

BASE = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..', 'data//raw//uk'))

PROC = os.path.join(os.path.dirname(os.path.dirname(BASE)), "processed")
out = []
def log(s):
    out.append(str(s)); print(s)

def gini(x):
    x = np.asarray(x, dtype=float); x = x[~np.isnan(x)]
    if len(x) < 2:
        return np.nan
    x = np.sort(x); n = len(x)
    return (2 * np.sum(np.arange(1, n + 1) * x) / (n * np.sum(x))) - (n + 1) / n

# ---------------- IMD：LA 级收入剥夺得分（与 v1 相同） ----------------
imd_files = glob.glob(BASE + r"\imd\*.csv")
imd = pd.read_csv(imd_files[0], low_memory=False)
lad_code = "Local Authority District code (2019)"
inc_score = "Income Score (rate)"
la = imd.groupby(lad_code).agg(imd_mean=("Index of Multiple Deprivation (IMD) Score", "mean"),
                               inc_mean=(inc_score, "mean")).reset_index()
log(f"[IMD] aggregated to {len(la)} LADs")

def load_clean(path):
    r = pd.read_csv(path, low_memory=False)
    r = r.loc[:, ~r.columns.duplicated()].copy()
    fy_cols = [c for c in r.columns if c.startswith("FYE")][:19]   # FYE2008–2026
    keep = ["ONS Area Code", "Region", "Local Authority"] + fy_cols
    r = r[keep].copy()
    for c in fy_cols:
        r[c] = pd.to_numeric(r[c].astype(str).str.replace(r"[\[\]x-z]", "", regex=True), errors="coerce")
    r = r.dropna(subset=["ONS Area Code"])
    r["n_recent"] = r[fy_cols[-3:]].notna().sum(axis=1)
    r = r[r["n_recent"] >= 2].copy()
    r["Region"] = r["Region"].astype(str).str.replace(r" \[note.*\]", "", regex=True)
    return r, fy_cols

TABLES = [
    ("A roads (v1 复算参照)", BASE + r"\rdc\rdc0120__RDC0120_A_Road_and_Motorway.csv"),
    ("B/C roads", BASE + r"\rdc\rdc0120__RDC0120_B_and_C_Road.csv"),
    ("U unclassified (rdc0130)", BASE + r"\rdc\rdc0130__RDC0130.csv"),
]

summary = []
for name, path in TABLES:
    log("")
    log("=" * 100)
    log(f"[{name}]")
    log("=" * 100)
    r, fy_cols = load_clean(path)
    log(f"  LAs with recent data (n_recent>=2): {len(r)}")
    j = r.merge(la, left_on="ONS Area Code", right_on=lad_code, how="inner")
    log(f"  joined with IMD: {len(j)} LAs")
    j["inc_decile"] = pd.qcut(j["inc_mean"], 10, labels=False, duplicates="drop") + 1

    j3 = j.dropna(subset=["FYE 2025", "inc_mean"])
    rho, p = spearmanr(j3["FYE 2025"], j3["inc_mean"])
    log(f"  [cross-section] Spearman(%red FYE2025, income score) rho={rho:.3f} p={p:.2e} n={len(j3)}")
    dd = j.dropna(subset=["FYE 2025"]).groupby("inc_decile")["FYE 2025"].agg(n="size", mean="mean")
    log("  %red by income-deprivation decile (1=least deprived):")
    log("  " + dd.round(1).to_string().replace("\n", "\n  "))

    # 跨 LA Gini 时序
    rows = []
    for c in fy_cols:
        g = gini(j[c].values)
        if not np.isnan(g):
            rows.append((c, g, j[c].notna().sum()))
    ys = np.arange(len(rows), dtype=float); gs = np.array([x[1] for x in rows])
    k, b = np.polyfit(ys, gs, 1)
    log(f"  cross-LA Gini of %red FYE2008–2026: n_years={len(rows)} slope={k*1000:+.3f}e-3/yr "
        f"(first={gs[0]:.3f} last={gs[-1]:.3f})")
    for c, g, n in rows[::2]:
        log(f"    {c}: Gini={g:.4f} n={n}")

    # 按地区 Gini 趋势
    log("  -- Gini trend by Region --")
    reg_rows = []
    for reg, sub in j.groupby("Region"):
        if reg.lower() == "england":
            continue
        rr = []
        for c in fy_cols:
            vals = sub[c].values
            vals = vals[~np.isnan(vals)]
            if len(vals) >= 5:
                rr.append((c, gini(vals), len(vals)))
        if len(rr) < 5:
            reg_rows.append([reg, len(sub), len(rr), np.nan, np.nan])
            continue
        yyr = np.arange(len(rr), dtype=float); ggr = np.array([x[1] for x in rr])
        kr, br = np.polyfit(yyr, ggr, 1)
        reg_rows.append([reg, len(sub), len(rr), kr * 1000, ggr[-1] - ggr[0]])
        log(f"    {reg}: nLA={len(sub)} n_years={len(rr)} Gini slope={kr*1000:+.3f}e-3/yr "
            f"({rr[0][0]} {ggr[0]:.3f} -> {rr[-1][0]} {ggr[-1]:.3f}, n={rr[0][2]}~{rr[-1][2]})")
    reg_cmp = pd.DataFrame(reg_rows, columns=["region", "n_LA", "n_years", "gini_slope_e-3", "gini_first_last_diff"])
    log("  region summary:")
    log("  " + reg_cmp.round(3).to_string(index=False).replace("\n", "\n  "))

    # 剥夺十分位轨迹与差距
    traj = {}
    for lbl, sub in [("D1-least", j[j.inc_decile == 1]), ("D10-most", j[j.inc_decile == 10])]:
        t = sub[fy_cols].mean()
        traj[lbl] = t
        log(f"  {lbl}: 2008={t['FYE 2008']:.1f} 2014={t['FYE 2014']:.1f} 2020={t['FYE 2020']:.1f} 2025={t['FYE 2025']:.1f}")
    top = traj["D10-most"].values; bot = traj["D1-least"].values
    gap = top - bot
    gap_ys = np.arange(len(gap), dtype=float)
    mask = ~np.isnan(gap)
    kg, bg_ = np.polyfit(gap_ys[mask], gap[mask], 1)
    log(f"  gap(D10-D1) trend={kg:+.3f} pp/yr; 2008={gap[0]:+.1f} -> 2025={gap[-1]:+.1f}")

    summary.append([name, rho, p, len(j3), k * 1000, kg, gap[-1] - gap[0], len(j)])

log("")
log("=" * 100)
log("A 路 / B-C 路 / U 路 三表汇总")
log("=" * 100)
s = pd.DataFrame(summary, columns=["table", "rho_FYE2025_vs_inc", "p", "n", "gini_slope_e-3", "gap_slope_pp", "gap_2025_2008", "n_LA"])
log(s.round(4).to_string(index=False))

log("")
log("NOTE urban-rural: 本地无 Rural-Urban Classification 字段（RDC 表仅 ONS/Region/LA；IMD File 7 无 RUC），"
    "按任务许可跳过城乡分解，待有 RUC2011 LAD 分类数据时补做。")

with open(PROC + r"\uk_panel_v2_out.txt", "w", encoding="utf-8") as f:
    f.write("\n".join(out))
log("written -> data/processed/uk_panel_v2_out.txt")

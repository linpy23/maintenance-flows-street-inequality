# -*- coding: utf-8 -*-
"""英国 DfT 面板 v1：~150 当局 %red × 剥夺指数（RQ1/RQ3 的 25 倍横截面复制）"""
import os
import pandas as pd
import numpy as np
import glob
from scipy.stats import spearmanr

BASE = os.path.join(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..')), 'data', 'raw', 'uk')

PROC = os.path.join(os.path.dirname(os.path.dirname(BASE)), "processed")
out = []

def gini(x):
    x = np.asarray(x, dtype=float); x = x[~np.isnan(x)]
    if len(x) < 2: return np.nan
    x = np.sort(x); n = len(x)
    return (2 * np.sum(np.arange(1, n + 1) * x) / (n * np.sum(x))) - (n + 1) / n

r = pd.read_csv(BASE + r"\rdc\rdc0120__RDC0120_A_Road_and_Motorway.csv", low_memory=False)
fy_cols = [c for c in r.columns if c.startswith("FYE")]
out.append(f"[RDC] total cols={len(r.columns)} FYE cols={len(fy_cols)} rows={len(r)}")
r = r.loc[:, ~r.columns.duplicated()].copy()
fy_cols = [c for c in r.columns if c.startswith("FYE")][:19]
keep = ["ONS Area Code", "Local Authority"] + fy_cols
r = r[keep].copy()
for c in fy_cols:
    r[c] = pd.to_numeric(r[c].astype(str).str.replace(r"[\[\]x-z]", "", regex=True), errors="coerce")
r = r.dropna(subset=["ONS Area Code"])
r["n_recent"] = r[fy_cols[-3:]].notna().sum(axis=1)
r = r[r["n_recent"] >= 2].copy()
out.append(f"[RDC] LAs with recent data: {len(r)}")

imd_files = glob.glob(BASE + r"\imd\*.csv")
out.append(f"[IMD] files={[f.split(chr(92))[-1] for f in imd_files]}")
imd = pd.read_csv(imd_files[0], low_memory=False)
out.append(f"[IMD] cols sample={list(imd.columns)[:8]}")
lad_code = "Local Authority District code (2019)"
imd_score = "Index of Multiple Deprivation (IMD) Score"
inc_score = "Income Score (rate)"
la = imd.groupby(lad_code).agg(imd_mean=(imd_score, "mean"), inc_mean=(inc_score, "mean")).reset_index()
out.append(f"[IMD] aggregated to {len(la)} LADs")

j = r.merge(la, left_on="ONS Area Code", right_on=lad_code, how="inner")
out.append(f"[join] LAs matched: {len(j)}")
j["inc_decile"] = pd.qcut(j["inc_mean"], 10, labels=False, duplicates="drop") + 1

j3 = j.dropna(subset=["FYE 2025", "inc_mean"])
rho, p = spearmanr(j3["FYE 2025"], j3["inc_mean"])
out.append(f"[RQ1-UK] Spearman(%red FYE2025, income deprivation score) rho={rho:.3f} p={p:.2e} n={len(j3)}")
j2 = j.dropna(subset=["FYE 2025"])
dd = j2.groupby("inc_decile")["FYE 2025"].agg(n="size", mean="mean")
out.append("[RQ1-UK] %red by income-deprivation decile (1=least deprived):")
out.append(dd.round(1).to_string())

out.append("--- cross-LA Gini of %red (A roads, FYE2008-2026) ---")
rows = []
for c in fy_cols:
    g = gini(j[c].values)
    if not np.isnan(g):
        rows.append((c, g, j[c].notna().sum()))
for c, g, n in rows[::2]:
    out.append(f"{c}: Gini={g:.4f} n={n}")
ys = np.arange(len(rows), dtype=float); gs = np.array([x[1] for x in rows])
k, b = np.polyfit(ys, gs, 1)
out.append(f">> cross-LA Gini trend = {k*1000:+.3f}e-3/yr")

out.append("--- %red trajectory by deprivation decile (top vs bottom) ---")
for label, sub in [("least-deprived D1", j[j.inc_decile == 1]), ("most-deprived D10", j[j.inc_decile == 10])]:
    traj = sub[fy_cols].mean()
    out.append(f"{label}: 2008={traj['FYE 2008']:.1f} 2014={traj['FYE 2014']:.1f} 2020={traj['FYE 2020']:.1f} 2025={traj['FYE 2025']:.1f}")
top = j[j.inc_decile == 10][fy_cols].mean().values
bot = j[j.inc_decile == 1][fy_cols].mean().values
gap = top - bot
gap_ys = np.arange(len(gap), dtype=float)
mask = ~np.isnan(gap)
kg, bg = np.polyfit(gap_ys[mask], gap[mask], 1)
out.append(f">> gap (D10-D1) trend = {kg:+.3f} pp/yr; gap 2008={gap[0]:.1f} -> 2025={gap[-1]:.1f}")

with open(PROC + r"\uk_panel_v1_out.txt", "w", encoding="utf-8") as f:
    f.write("\n".join(out))
print("\n".join(out))

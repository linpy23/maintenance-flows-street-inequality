# -*- coding: utf-8 -*-
"""Seattle 面板定稿 v2：SF 实测劣化率校准 → 回推 Gini 稳健版"""
import os
import pandas as pd
import numpy as np

BASE = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..', 'data//raw'))

PROC = os.path.join(os.path.dirname(BASE), "processed")
out = []

def gini(x):
    x = np.asarray(x, dtype=float); x = x[~np.isnan(x)]
    if len(x) < 2: return np.nan
    x = np.sort(x); n = len(x)
    return (2 * np.sum(np.arange(1, n + 1) * x) / (n * np.sum(x))) - (n + 1) / n

h = pd.read_csv(BASE + r"\sf\sf_pci_history.csv", low_memory=False, usecols=["cnn", "pci_score", "pci_change_date", "treatment_or_survey"])
h["yr"] = pd.to_datetime(h["pci_change_date"], errors="coerce").dt.year
h["is_trt"] = h.treatment_or_survey.astype(str).str.strip() == "Treatment"
h = h[h.pci_score > 0].sort_values(["cnn", "yr"])
dets = []
for cnn, grp in h.groupby("cnn"):
    prev_yr, prev_pci = None, None
    for _, row in grp.iterrows():
        if row.is_trt:
            prev_yr, prev_pci = None, None  # 维修打断：重置基线
            continue
        if prev_yr is not None:
            dy = row.yr - prev_yr
            dp = row.pci_score - prev_pci
            if 0 < dy <= 8 and not np.isnan(dp):
                dets.append(dp / dy)
        prev_yr, prev_pci = row.yr, row.pci_score
dets = np.array(dets)
out.append(f"[SF calibration] untreated-segment deterioration obs={len(dets)}")
out.append(f"  median={np.median(dets):.2f} mean={dets.mean():.2f} p25={np.percentile(dets,25):.2f} p75={np.percentile(dets,75):.2f} PCI pts/yr")
d_med = np.median(dets)

s = pd.read_csv(BASE + r"\seattle\seattle_streets.csv", low_memory=False)
s["sd_year"] = pd.to_datetime(s["SURFACEDATE_1"], errors="coerce").dt.year
valid = s[(s["sd_year"].notna()) & (s["sd_year"] >= 1900) & (s["sd_year"] <= 2026)].copy()
out.append(f"[Seattle] usable segments={len(valid)}")

results = {}
for label, d in [("p25", np.percentile(dets, 25)), ("median", d_med), ("p75", np.percentile(dets, 75))]:
    gs, ts = [], []
    for t in range(2013, 2026):
        back = 100 - d * (t - valid["sd_year"])
        back = back[(back >= 0) & (back <= 100)]
        if len(back) < 500:
            continue
        ts.append(t); gs.append(gini(back.values))
    ts = np.array(ts, dtype=float); gs = np.array(gs)
    k, b = np.polyfit(ts, gs, 1)
    results[label] = (k, gs[0], gs[-1])
    out.append(f"[Seattle backcast d={d:.2f}] 2013-2025: slope={k*1000:+.3f}e-3/yr, Gini {gs[0]:.4f} -> {gs[-1]:.4f}")

out.append("[Seattle] income-stratified vintage (unchanged from v1): 2025 decile1=7.6yr vs decile10=9.5yr; 2010: 8.5 vs 2.9")
out.append(f"[SF calibration] 对比：SF 全市观测 1994-2013 衰退 0.65-0.80 pts/yr（含维修对冲），未维修路段中位 {d_med:.2f} pts/yr")

with open(PROC + r"\seattle_reconstruction_v2_out.txt", "w", encoding="utf-8") as f:
    f.write("\n".join(out))
print("\n".join(out))

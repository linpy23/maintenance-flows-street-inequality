# -*- coding: utf-8 -*-
"""RQ3 预分析：SF/NYC 状况 Gini 时序 + 基本分布（不依赖 ACS）"""
import pandas as pd
import numpy as np

BASE = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..', 'data//raw'))


def gini(x):
    x = np.asarray(x, dtype=float)
    x = x[~np.isnan(x)]
    if len(x) < 2:
        return np.nan
    x = np.sort(x)
    n = len(x)
    return (2 * np.sum(np.arange(1, n + 1) * x) / (n * np.sum(x))) - (n + 1) / n

out = []

# ---------- SF 历史面板 ----------
h = pd.read_csv(f"{BASE}\\sf\\sf_pci_history.csv", low_memory=False)
out.append(f"[SF history] rows={len(h)} cols={list(h.columns)[:20]}")
h["yr"] = pd.to_datetime(h["pci_change_date"], errors="coerce").dt.year
out.append(f"[SF history] pci_change_date years: min={h.yr.min()} max={h.yr.max()}")

for window, label in [((2014, 2026), "SF Gini 2014-2026 (annual)"), ((1994, 2013), "SF Gini 1994-2013 (annual)")]:
    out.append(f"--- {label} ---")
    rows = []
    for y in range(window[0], window[1] + 1):
        sub = h[h.yr == y]["pci_score"].dropna()
        sub = sub[sub > 0]
        if len(sub) < 50:
            continue
        rows.append((y, len(sub), round(sub.mean(), 2), round(gini(sub.values), 4)))
    for y, n, mean, g in rows:
        out.append(f"{y}\tn={n}\tmean={mean}\tGini={g}")
    if len(rows) >= 5:
        ys = np.array([r[0] for r in rows], dtype=float)
        gs = np.array([r[3] for r in rows])
        slope, intercept = np.polyfit(ys, gs, 1)
        out.append(f">> Gini trend slope per year = {slope:.5f} (intercept {intercept:.4f})")

c = pd.read_csv(f"{BASE}\\sf\\sf_pci_current.csv", low_memory=False)
out.append(f"[SF current] rows={len(c)} functional_class: {dict(c['functional_class'].value_counts(dropna=False)) if 'functional_class' in c.columns else 'NO COL'}")

# ---------- NYC 评级 ----------
r = pd.read_csv(f"{BASE}\\nyc\\nyc_ratings.csv", low_memory=False, usecols=lambda col: col in ["systemrating", "inspection", "the_geom", "road_type", "boroughname"])
out.append(f"[NYC ratings] rows={len(r)} cols={list(r.columns)}")
r["yr"] = pd.to_datetime(r["inspection"], errors="coerce").dt.year
r2 = r[(r.systemrating > 0) & (r.yr >= 2018)]
out.append("--- NYC Gini 2018-2026 (annual, rating>0) ---")
for y in range(2018, 2027):
    sub = r2[r2.yr == y]["systemrating"].dropna()
    if len(sub) < 50:
        continue
    out.append(f"{y}\tn={len(sub)}\tmean={round(sub.mean(), 3)}\tGini={round(gini(sub.values), 4)}")
ys = np.array(sorted(r2.yr.dropna().unique()))
gs = np.array([gini(r2[r2.yr == y]["systemrating"].values) for y in ys])
slope, intercept = np.polyfit(ys, gs, 1)
out.append(f">> NYC Gini trend slope per year = {slope:.5f}")

p = pd.read_csv(f"{BASE}\\nyc\\nyc_resurfacing.csv", low_memory=False, usecols=["date", "worktype"])
p["yr"] = pd.to_datetime(p["date"], errors="coerce").dt.year
out.append("[NYC resurfacing] annual counts: " + str(p.groupby("yr").size().to_dict()))
out.append("[NYC resurfacing] worktype: " + str(p.worktype.value_counts().to_dict()))

with open(r"data/processed/prelim_rq3_out.txt", "w", encoding="utf-8") as f:

    f.write("\n".join(out))
print("\n".join(out))

# -*- coding: utf-8 -*-
"""Wave 1.1 可行性验证：Seattle SURFACEDATE 面板重建 v1（供学生 A 参考的模板）"""
import os
import pandas as pd
import numpy as np

BASE = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..', 'data//raw'))

PROC = os.path.join(os.path.dirname(BASE), "processed")
out = []

s = pd.read_csv(BASE + r"\seattle\seattle_streets.csv", low_memory=False)
out.append(f"[Seattle] rows={len(s)}")
for c in ["PVMTCONDINDX1", "SURFACEDATE_1", "SURFACEDATE_2"]:
    if c in s.columns:
        v = pd.to_numeric(s[c], errors="coerce")
        out.append(f"  {c}: non-null={v.notna().sum()} zero={ (v==0).sum() if v.notna().any() else 0} range=[{v.min()}, {v.max()}]")

s["sd_year"] = pd.to_datetime(s["SURFACEDATE_1"], errors="coerce").dt.year
pci = pd.to_numeric(s["PVMTCONDINDX1"], errors="coerce")
valid = s[(s["sd_year"].notna()) & (s["sd_year"] >= 1900) & (s["sd_year"] <= 2026)].copy()
out.append(f"[Seattle] segments with usable SURFACEDATE_1: {len(valid)} ({len(valid)/len(s)*100:.1f}%)")
out.append(f"[Seattle] SURFACEDATE_1 by decade: {dict((valid['sd_year'].astype(int)//10*10).value_counts().sort_index())}")

def gini(x):
    x = np.asarray(x, dtype=float); x = x[~np.isnan(x)]
    if len(x) < 2: return np.nan
    x = np.sort(x); n = len(x)
    return (2 * np.sum(np.arange(1, n + 1) * x) / (n * np.sum(x))) - (n + 1) / n

rows = []
for t in range(1990, 2026):
    ages = t - valid["sd_year"]
    ages = ages[ages >= 0]
    if len(ages) < 500:
        continue
    rows.append((t, len(ages), round(ages.mean(), 1), round(gini(ages.values), 4)))
out.append("--- Seattle age-since-resurfacing (year t, resurfaced segments only) ---")
out.append("year | n | mean_age | Gini(age)")
for r in rows[::3]:
    out.append(str(r))
if len(rows) >= 5:
    ys = np.array([r[0] for r in rows], dtype=float)
    gs = np.array([r[3] for r in rows])
    k, b = np.polyfit(ys, gs, 1)
    out.append(f">> age-Gini trend slope per year = {k:.5f}")

for d in [1.0, 1.5, 2.0]:
    gs = []
    for t in range(1990, 2026):
        back = 100 - d * (t - valid["sd_year"])
        back = back[(back >= 0)]
        back = back[back <= 100]
        if len(back) < 500:
            gs.append(np.nan)
        else:
            gs.append(gini(back.values))
    gs = np.array(gs); ts = np.arange(1990, 2026)
    sub = ~np.isnan(gs)
    k, b = np.polyfit(ts[sub], gs[sub], 1)
    out.append(f"[backcast d={d}] 1990-2025 Gini(PCI) trend slope = {k:.5f}; first/last = {gs[sub][0]:.4f} / {gs[sub][-1]:.4f}")

try:
    import geopandas as gpd
    acs = pd.read_csv(BASE + r"\acs\acs_income_bg.csv", low_memory=False, dtype={"GEO_ID": str})
    acs["inc"] = pd.to_numeric(acs["B19013_001E"], errors="coerce")
    acs.loc[acs["inc"] < 0, "inc"] = np.nan
    acs["stco"] = acs["state"].astype(str).str.zfill(2) + acs["county"].astype(str).str.zfill(3)
    g = gpd.read_file(BASE + r"\acs\tiger\tl_2022_53_bg.shp")[["GEOID", "geometry"]].to_crs(4326)
    b = g.merge(acs[["GEO_ID", "inc", "stco"]], left_on="GEOID", right_on="GEO_ID", how="inner")
    b = b[b.stco == "53033"].copy()
    b["decile"] = pd.qcut(b["inc"], 10, labels=False, duplicates="drop") + 1
    gcol = [c for c in s.columns if "geom" in c.lower() or c.lower() in ("wkt", "line")][0]
    vv = valid.copy()
    vv["geometry"] = gpd.GeoSeries.from_wkt(vv[gcol].astype(str).replace("nan", None)).centroid
    vv = gpd.GeoDataFrame(vv, geometry="geometry", crs=4326)
    j = gpd.sjoin(vv, b[["GEOID", "decile", "geometry"]], predicate="within")
    out.append(f"[Seattle] resurfaced segments joined to income decile: {len(j)}")
    out.append("--- vintage gap: mean age by income decile, selected years ---")
    for t in [2000, 2010, 2020, 2025]:
        ages = t - j["sd_year"]
        ages = ages[ages >= 0]
        tmp = pd.DataFrame({"decile": j.loc[ages.index, "decile"], "age": ages.values})
        m = tmp.groupby("decile")["age"].mean().round(1)
        out.append(f"  {t}: decile1={m.get(1, np.nan)} ... decile10={m.get(10, np.nan)} (gap={m.get(10, np.nan)-m.get(1, np.nan):.1f})")
except Exception as e:
    out.append(f"[income-stratified] FAILED: {e}")

with open(PROC + r"\seattle_reconstruction_v1_out.txt", "w", encoding="utf-8") as f:
    f.write("\n".join(out))
print("\n".join(out))

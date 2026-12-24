# -*- coding: utf-8 -*-
"""收入分层动态（SF/NYC 面板）+ RQ4 311 收入分层"""
import os
import pandas as pd
import numpy as np
import geopandas as gpd
from scipy.stats import spearmanr

BASE = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..', 'data//raw'))

PROC = os.path.join(os.path.dirname(BASE), "processed")
out = []

acs = pd.read_csv(BASE + r"\acs\acs_income_bg.csv", low_memory=False, dtype={"GEO_ID": str})
acs["inc"] = pd.to_numeric(acs["B19013_001E"], errors="coerce")
acs.loc[acs["inc"] < 0, "inc"] = np.nan
acs["county"] = acs["county"].astype(str).str.zfill(3)
acs["stco"] = acs["state"].astype(str).str.zfill(2) + acs["county"]

def city_bgs(states, counties):
    frames = []
    for st in states:
        g = gpd.read_file(BASE + rf"\acs\tiger\tl_2022_{st}_bg.shp")
        frames.append(g[["GEOID", "geometry"]])
    b = pd.concat(frames, ignore_index=True).to_crs(4326)
    stcos = [f"{st}{c}" for st in states for c in counties]
    b = b.merge(acs[["GEO_ID", "inc", "stco"]], left_on="GEOID", right_on="GEO_ID", how="inner")
    b = b[b.stco.isin(stcos)].copy()
    b["decile"] = pd.qcut(b["inc"], 10, labels=False, duplicates="drop") + 1
    return b

def join_decile(points_gdf, b):
    j = gpd.sjoin(points_gdf, b[["GEOID", "decile", "geometry"]], predicate="within")
    return j

# ================= Part A: SF 动态 =================
out.append("========== SF dynamics by income decile ==========")
b_sf = city_bgs(["06"], ["075"])
h = pd.read_csv(BASE + r"\sf\sf_pci_history.csv", low_memory=False)
h["yr"] = pd.to_datetime(h["pci_change_date"], errors="coerce").dt.year
h = h[(h.pci_score > 0) & (h.yr >= 1994) & (h.yr <= 2025)]
gcol = "point" if "point" in h.columns else "line"
h_pts = h.dropna(subset=[gcol]).copy()
h_pts["geometry"] = gpd.GeoSeries.from_wkt(h_pts[gcol].astype(str)).centroid
h_pts = gpd.GeoDataFrame(h_pts[["yr", "pci_score", "geometry"]], geometry="geometry", crs=4326)
j = join_decile(h_pts, b_sf)
out.append(f"[SF] history rows joined={len(j)}/{len(h_pts)}")
j["era"] = np.where(j.yr <= 2013, "1994-2013", "2014-2025")
matrix = j.groupby(["era", "yr", "decile"])["pci_score"].mean().reset_index()
matrix.to_csv(PROC + r"\sf_decile_year_pci.csv", index=False)
sel_years = [1994, 2000, 2005, 2010, 2013, 2016, 2019, 2022, 2025]
piv = matrix.pivot_table(index="yr", columns="decile", values="pci_score")
piv = piv.loc[[y for y in sel_years if y in piv.index]]
out.append("[SF] mean PCI by income decile (rows=years, cols=decile 1..10):")
out.append(piv.round(1).to_string())
for era in ["1994-2013", "2014-2025"]:
    out.append(f"[SF] {era}: decile trend slopes (PCI pts/yr, decile=lowest->highest):")
    sl = []
    for d in range(1, 11):
        sub = matrix[(matrix.era == era) & (matrix.decile == d)].dropna()
        if len(sub) >= 3:
            k, b_ = np.polyfit(sub.yr, sub.pci_score, 1)
            sl.append(round(k, 2))
        else:
            sl.append(np.nan)
    out.append("  " + str(sl))

# ================= Part B: NYC 动态 =================
out.append("========== NYC dynamics by income decile ==========")
b_nyc = city_bgs(["36"], ["005", "047", "061", "081", "085"])
r = pd.read_csv(BASE + r"\nyc\nyc_ratings.csv", low_memory=False, usecols=["systemrating", "inspection", "the_geom"])
r["yr"] = pd.to_datetime(r["inspection"], errors="coerce").dt.year
r = r[(r.systemrating > 0) & (r.yr >= 2018) & (r.yr <= 2026)]
r_pts = r.dropna(subset=["the_geom"]).copy()
r_pts["geometry"] = gpd.GeoSeries.from_wkt(r_pts["the_geom"].astype(str)).centroid
r_pts = gpd.GeoDataFrame(r_pts[["yr", "systemrating", "geometry"]], geometry="geometry", crs=4326)
j2 = join_decile(r_pts, b_nyc)
out.append(f"[NYC] ratings rows joined={len(j2)}/{len(r_pts)}")
m2 = j2.groupby(["yr", "decile"])["systemrating"].mean().reset_index()
m2.to_csv(PROC + r"\nyc_decile_year_rating.csv", index=False)
piv2 = m2.pivot_table(index="yr", columns="decile", values="systemrating")
out.append("[NYC] mean rating by income decile (rows=years, cols=decile 1..10):")
out.append(piv2.round(2).to_string())
out.append("[NYC] decile trend slopes (rating pts/yr, 2018-2025):")
sl2 = []
for d in range(1, 11):
    sub = m2[(m2.decile == d) & (m2.yr <= 2025)]
    if len(sub) >= 3:
        k, b_ = np.polyfit(sub.yr, sub.systemrating, 1)
        sl2.append(round(k, 3))
    else:
        sl2.append(np.nan)
out.append("  " + str(sl2))

# ================= Part C: RQ4 311 by income decile =================
for city, cfg in [("SF", dict(file=r"sf\sf_311_sample.csv", req="requested_datetime", clo="closed_date",
                              lat="lat", lon="long", b=b_sf)),
                  ("NYC", dict(file=r"nyc\nyc_311_sample.csv", req="created_date", clo="closed_date",
                               lat="latitude", lon="longitude", b=b_nyc)),
                  ("PGH", dict(file=r"pgh\pgh_311_sample.csv", req="create_date_et", clo="closed_date_et",
                               lat="latitude", lon="longitude", b=city_bgs(["42"], ["003"])))]:
    try:
        out.append(f"========== RQ4 {city} ==========")
        d = pd.read_csv(BASE + "\\" + cfg["file"], low_memory=False,
                        usecols=[cfg["req"], cfg["clo"], cfg["lat"], cfg["lon"]])
        d = d.dropna(subset=[cfg["lat"], cfg["lon"]])
        d = d[(d[cfg["lat"]] != 0) | (d[cfg["lon"]] != 0)]
        d["rt"] = (pd.to_datetime(d[cfg["clo"]]) - pd.to_datetime(d[cfg["req"]])).dt.total_seconds() / 86400
        d = d[(d.rt >= 0) & (d.rt <= 365)]
        d["geometry"] = gpd.points_from_xy(d[cfg["lon"]], d[cfg["lat"]])
        d = gpd.GeoDataFrame(d, geometry="geometry", crs=4326)
        j3 = join_decile(d, cfg["b"])
        out.append(f"[{city}] 311 joined={len(j3)}")
        g = j3.groupby("decile")["rt"].agg(n="size", median="median", mean="mean", p90=lambda s: s.quantile(0.9))
        rho, p = spearmanr(j3["decile"], j3["rt"])
        out.append(f"[{city}] rho(decile, rt)={rho:.3f} p={p:.2e}")
        out.append(g.round(1).to_string())
        j3.to_csv(PROC + rf"\{city.lower()}_311_decile.csv", index=False)
    except Exception as e:
        out.append(f"[RQ4 {city}] FAILED: {e}")

with open(r"data/processed/rq_dyn_out.txt", "w", encoding="utf-8") as f:

    f.write("\n".join(out))
print("\n".join(out))

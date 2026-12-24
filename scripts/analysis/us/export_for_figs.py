# -*- coding: utf-8 -*-
"""导出图表数据：RQ1 六城十分位表 + RQ2 SF 维修率 + 转移分析"""
import pandas as pd
import numpy as np
import geopandas as gpd
from scipy.stats import spearmanr

BASE = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..', 'data//raw'))

PROC = os.path.join(os.path.dirname(BASE), "processed")
import os
os.makedirs(PROC, exist_ok=True)
out = []

acs = pd.read_csv(BASE + r"\acs\acs_income_bg.csv", low_memory=False, dtype={"GEO_ID": str})
acs["inc"] = pd.to_numeric(acs["B19013_001E"], errors="coerce")
acs.loc[acs["inc"] < 0, "inc"] = np.nan
acs["stco"] = acs["state"].astype(str).str.zfill(2) + acs["county"].astype(str).str.zfill(3)
bg_frames = []
for st in ["06", "08", "36", "42", "48", "53"]:
    g = gpd.read_file(BASE + rf"\acs\tiger\tl_2022_{st}_bg.shp")
    bg_frames.append(g[["GEOID", "geometry"]])
bgs = pd.concat(bg_frames, ignore_index=True).to_crs(4326)
bgs = bgs.merge(acs[["GEO_ID", "inc", "stco"]], left_on="GEOID", right_on="GEO_ID", how="inner")

CITIES = {
    "SF": dict(file=r"sf\sf_pci_current.csv", val="pci_score", stco=["06075"], vmin=1, gcol="line", key="pci"),
    "NYC": dict(file=r"nyc\nyc_ratings.csv", val="systemrating", stco=["36005","36047","36061","36081","36085"],
                vmin=0.1, dedupe=True, latest="inspection", gcol="the_geom", key="rating"),
    "Pittsburgh": dict(file=r"pgh\pgh_pavementpublic.csv", val="estimatedoci", stco=["42003"], vmin=1, gcol="geometry_wkt", key="oci"),
    "Seattle": dict(file=r"seattle\seattle_streets.csv", val="PVMTCONDINDX1", stco=["53033"], vmin=1, gcol="geometry_wkt", key="pci"),
    "Denver": dict(file=r"denver\denver_treatments.csv", val="EstimatedOCR", stco=["08031"], vmin=None, ordinal=True, gcol="WKT", key="ocr"),
    "Austin": dict(file=r"austin\austin_condition.csv", val="RIDE_COMFORT_INDEX", stco=["48453","48491","48209"], vmin=None, gcol="geometry_wkt", key="rci"),
}

all_dec = {}
for city, cfg in CITIES.items():
    df = pd.read_csv(BASE + "\\" + cfg["file"], low_memory=False)
    gcol = cfg["gcol"] if cfg["gcol"] in df.columns else [c for c in df.columns if "geom" in c.lower() or c.lower() in ("wkt","line")][0]
    gdf = gpd.GeoDataFrame(df, geometry=gpd.GeoSeries.from_wkt(df[gcol].astype(str).replace("nan", None)), crs=4326)
    gdf = gdf[gdf.geometry.notna() & ~gdf.geometry.is_empty]
    if cfg.get("ordinal"):
        order = {"Excellent": 6, "Good": 5, "Fair": 4, "Poor": 3, "Very Poor": 2, "Failed": 1}
        gdf["val"] = gdf[cfg["val"]].astype(str).str.strip().map(order)
    else:
        gdf["val"] = pd.to_numeric(gdf[cfg["val"]], errors="coerce")
    if cfg.get("vmin") is not None:
        gdf = gdf[gdf["val"] >= cfg["vmin"]]
    gdf = gdf[gdf["val"].notna()].copy()
    if cfg.get("dedupe"):
        gdf = gdf.sort_values(cfg["latest"]).drop_duplicates(subset=[gcol], keep="last")
    gdf["pct"] = gdf["val"].rank(method="average", pct=True) * 100
    cen = gdf.copy(); cen["geometry"] = cen.geometry.centroid
    bc = bgs[bgs.stco.isin(cfg["stco"])]
    j = gpd.sjoin(cen, bc[["GEOID", "inc", "geometry"]], predicate="within")
    j = j[j["inc"].notna()]
    bg = j.groupby("GEOID").agg(n_seg=("pct", "size"), mean_pct=("pct", "mean"), mean_raw=("val", "mean"), inc=("inc", "first")).reset_index()
    bg["decile"] = pd.qcut(bg["inc"], 10, labels=False, duplicates="drop") + 1
    dec = bg.groupby("decile").agg(n_bg=("inc", "size"), n_seg=("n_seg", "sum"), mean_pct=("mean_pct", "mean"), mean_raw=("mean_raw", "mean"), mean_inc=("inc", "mean")).reset_index()
    rho, p = spearmanr(bg["inc"], bg["mean_pct"])
    dec["city"] = city; dec["rho"] = rho; dec["p"] = p
    all_dec[city] = dec
    dec.to_csv(PROC + rf"\rq1_decile_{city}.csv", index=False)
    out.append(f"{city}: rho={rho:.3f} p={p:.2e} deciles saved")

pd.concat(all_dec.values()).to_csv(PROC + r"\rq1_all_cities.csv", index=False)

h = pd.read_csv(BASE + r"\sf\sf_pci_history.csv", low_memory=False)
h["yr"] = pd.to_datetime(h["pci_change_date"], errors="coerce").dt.year
tr = h[h["treatment_or_survey"].astype(str).str.strip() == "Treatment"]
recent = tr[(tr.yr >= 2020) & (tr.yr <= 2026)]["cnn"].dropna().unique()
h2 = h[(h.pci_score > 0) & (h.yr >= 2015)]
latest = h2.sort_values("pci_change_date").groupby("cnn").tail(1)[["cnn", "pci_score"]]
latest["treated"] = latest["cnn"].isin(recent)
latest["decile"] = pd.qcut(latest["pci_score"], 10, labels=False, duplicates="drop") + 1
rq2 = latest.groupby("decile").agg(n=("treated", "size"), treated=("treated", "sum"), pct=("treated", "mean"), mean_pci=("pci_score", "mean")).reset_index()
rq2.to_csv(PROC + r"\rq2_sf_treated_rate.csv", index=False)
out.append("RQ2 SF treated-rate table saved")

h3 = h[(h.pci_score > 0) & (h.yr >= 2014)].copy()
h3 = h3.sort_values(["cnn", "pci_change_date"])
low_rows = h3[(h3.pci_score <= 50) & (h3.yr <= 2022)]
improved = total = 0
for cnn, grp in low_rows.groupby("cnn"):
    for _, row in grp.iterrows():
        total += 1
        later = h3[(h3.cnn == cnn) & (h3.yr > row.yr) & (h3.yr <= row.yr + 3)]
        if len(later) and (later.pci_score.max() - row.pci_score) >= 15:
            improved += 1
out.append(f"[SF transition] low-condition (PCI<=50, 2014-2022) observations={total}, improved>=15pts within 3yrs={improved} ({improved/total*100:.1f}%)")

with open(r"data/processed/export_figs_out.txt", "w", encoding="utf-8") as f:

    f.write("\n".join(out))
print("\n".join(out))

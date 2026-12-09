# -*- coding: utf-8 -*-
"""RQ1 主分析：6 城逐路段状况 × block group 收入十分位"""
import pandas as pd
import numpy as np
import geopandas as gpd
import shapely
from scipy.stats import spearmanr

BASE = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..', 'data//raw'))

out = []

acs = pd.read_csv(BASE + r"\acs\acs_income_bg.csv", low_memory=False, dtype={"GEO_ID": str})
acs["inc"] = pd.to_numeric(acs["B19013_001E"], errors="coerce")
acs.loc[acs["inc"] < 0, "inc"] = np.nan
acs["county"] = acs["county"].astype(str).str.zfill(3)
acs["stco"] = acs["state"].astype(str).str.zfill(2) + acs["county"]
out.append(f"[ACS] BGs={len(acs)} with income={acs.inc.notna().sum()}")

state_codes = ["06", "08", "36", "42", "48", "53"]
bg_frames = []
for st in state_codes:
    g = gpd.read_file(BASE + rf"\acs\tiger\tl_2022_{st}_bg.shp")
    bg_frames.append(g[["GEOID", "geometry"]])
bgs = pd.concat(bg_frames, ignore_index=True).to_crs(4326)
bgs = bgs.merge(acs[["GEO_ID", "inc", "stco"]], left_on="GEOID", right_on="GEO_ID", how="inner")
out.append(f"[TIGER] BG geometries joined={len(bgs)}")

CITIES = {
    "SF":      dict(file=r"sf\sf_pci_current.csv", val="pci_score", cls="functional_class",
                    stco=["06075"], vmin=1, gcol="line", key="pci"),
    "NYC":     dict(file=r"nyc\nyc_ratings.csv", val="systemrating", cls="road_type",
                    stco=["36005", "36047", "36061", "36081", "36085"], vmin=0.1,
                    dedupe_geom=True, latest="inspection", gcol="the_geom", key="rating"),
    "Pittsburgh": dict(file=r"pgh\pgh_pavementpublic.csv", val="estimatedoci", cls="domi_class",
                    stco=["42003"], vmin=1, gcol="geometry_wkt", key="oci"),
    "Seattle": dict(file=r"seattle\seattle_streets.csv", val="PVMTCONDINDX1", cls="ARTCLASS",
                    stco=["53033"], vmin=1, gcol="geometry_wkt", key="pci"),
    "Denver":  dict(file=r"denver\denver_treatments.csv", val="EstimatedOCR", cls="VOLCLASS",
                    stco=["08031"], vmin=None, ordinal=True, gcol="geometry_wkt", key="ocr"),
    "Austin":  dict(file=r"austin\austin_condition.csv", val="RIDE_COMFORT_INDEX", cls="GRADE",
                    stco=["48453", "48491", "48209"], vmin=None, gcol="geometry_wkt", key="rci"),
}

def load_geom(cfg):
    df = pd.read_csv(BASE + "\\" + cfg["file"], low_memory=False)
    gcol = cfg.get("gcol")
    if gcol not in df.columns:
        cand = [c for c in df.columns if c.lower() in ("the_geom", "geometry_wkt", "wkt", "line") or "geom" in c.lower()]
        gcol = cand[0]
    gdf = gpd.GeoDataFrame(df, geometry=gpd.GeoSeries.from_wkt(df[gcol].astype(str).replace("nan", None)), crs=4326)
    gdf = gdf[gdf.geometry.notna() & ~gdf.geometry.is_empty]
    if cfg.get("dedupe_geom"):
        gdf = gdf.sort_values(cfg["latest"]).drop_duplicates(subset=[gcol], keep="last")
    return gdf

results = []
for city, cfg in CITIES.items():
    try:
        gdf = load_geom(cfg)
        if cfg.get("ordinal"):
            order = {"Excellent": 6, "Good": 5, "Fair": 4, "Poor": 3, "Very Poor": 2, "Failed": 1}
            gdf["val"] = gdf[cfg["val"]].astype(str).str.strip().map(order)
        else:
            gdf["val"] = pd.to_numeric(gdf[cfg["val"]], errors="coerce")
        if cfg.get("vmin") is not None:
            gdf = gdf[gdf["val"] >= cfg["vmin"]]
        gdf = gdf[gdf["val"].notna()].copy()
        gdf["pct"] = gdf["val"].rank(method="average", pct=True) * 100
        cen = gdf.copy(); cen["geometry"] = cen.geometry.centroid
        bgs_city = bgs[bgs.stco.isin(cfg["stco"])]
        j = gpd.sjoin(cen, bgs_city, predicate="within")
        j = j.merge(bgs_city[["GEOID", "inc"]], on="GEOID", suffixes=("", "_b"))
        j = j[j["inc"].notna()]
        n_seg = len(j)
        bg = j.groupby("GEOID").agg(n_seg=("pct", "size"), mean_pct=("pct", "mean"), inc=("inc", "first")).reset_index()
        bg["decile"] = pd.qcut(bg["inc"], 10, labels=False, duplicates="drop") + 1
        dec = bg.groupby("decile").agg(n_bg=("inc", "size"), n_seg=("n_seg", "sum"),
                                       mean_pct=("mean_pct", "mean"), mean_inc=("inc", "mean"))
        # 原始值口径（解释用）：BG 内路段原始状况均值
        j2 = j.groupby("GEOID").agg(mean_raw=("val", "mean")).reset_index()
        bg2 = bg.merge(j2, on="GEOID")
        dec2 = bg2.groupby("decile").agg(mean_raw=("mean_raw", "mean"))
        dec = dec.merge(dec2, left_index=True, right_index=True)
        rho, p = spearmanr(bg["inc"], bg["mean_pct"])
        results.append((city, len(gdf), n_seg, bg["inc"].min(), bg["inc"].max(), rho, p))
        out.append(f"\n== {city} == segments={len(gdf)} joined={n_seg} BGs={len(bg)} "
                   f"income range=[{bg['inc'].min():.0f},{bg['inc'].max():.0f}] Spearman rho={rho:.3f} (p={p:.2e})")
        out.append(dec.round(1).to_string())
    except Exception as e:
        out.append(f"\n== {city} == FAILED: {e}")
        import traceback; out.append(traceback.format_exc()[-500:])

with open(r"data/processed/rq1_out.txt", "w", encoding="utf-8") as f:

    f.write("\n".join(out))
print("\n".join(out))

# -*- coding: utf-8 -*-
"""Wave 1.3 试点：SF 事故 ↔ 路面状况连接（cnn_sgmt_fkey 直连，免空间连接）"""
import os
import pandas as pd
import numpy as np
import geopandas as gpd
from pyproj import Geod

BASE = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..', 'data//raw'))

PROC = os.path.join(os.path.dirname(BASE), "processed")
out = []
geod = Geod(ellps="WGS84")

cr = pd.read_csv(BASE + r"\sf\accidents\sf_traffic_crashes_injury.csv", low_memory=False)
out.append(f"[SF crashes] rows={len(cr)} cols_with_injury={[c for c in cr.columns if 'injur' in c.lower() or 'killed' in c.lower()]}")
cr["yr"] = pd.to_datetime(cr["collision_date"], errors="coerce").dt.year
cr = cr[(cr.yr >= 2015) & (cr.yr <= 2025) & (cr.cnn_sgmt_fkey.notna())]
out.append(f"[SF crashes] 2015-2025 with segment key: {len(cr)}")

seg = pd.read_csv(BASE + r"\sf\sf_pci_current.csv", low_memory=False)
seg = seg[seg.pci_score > 0].copy()
geoms = gpd.GeoSeries.from_wkt(seg["line"].astype(str).replace("nan", None))
seg["length_m"] = [geod.geometry_length(g) if g is not None and not g.is_empty else np.nan for g in geoms]
seg["length_mi"] = seg["length_m"] / 1609.344
out.append(f"[SF segments] n={len(seg)} with geometry={seg.length_mi.notna().sum()}")

j = cr.merge(seg[["cnn", "pci_score", "functional_class", "length_mi"]], left_on="cnn_sgmt_fkey", right_on="cnn", how="inner")
out.append(f"[SF join] crashes matched to segment: {len(j)} ({len(j)/len(cr)*100:.1f}%)")
j["pci_decile"] = pd.qcut(j["pci_score"], 10, labels=False, duplicates="drop") + 1
sgrp = j.groupby("cnn_sgmt_fkey").agg(n_crash=("unique_id", "size"), pci=("pci_score", "first"), length_mi=("length_mi", "first"), fc=("functional_class", "first")).reset_index()
sgrp["rate_per_mi"] = sgrp.n_crash / sgrp.length_mi
sgrp["pci_decile"] = pd.qcut(sgrp["pci"], 10, labels=False, duplicates="drop") + 1
out.append("--- crash rate by PCI decile (2015-2025, per mile per 11yr) ---")
d = sgrp.groupby("pci_decile").agg(n_seg=("cnn_sgmt_fkey", "size"), total_mi=("length_mi", "sum"), total_crash=("n_crash", "sum"), mean_pci=("pci", "mean"))
d["rate"] = d.total_crash / d.total_mi
out.append(d.round(2).to_string())

try:
    acs = pd.read_csv(BASE + r"\acs\acs_income_bg.csv", low_memory=False, dtype={"GEO_ID": str})
    acs["inc"] = pd.to_numeric(acs["B19013_001E"], errors="coerce")
    acs.loc[acs["inc"] < 0, "inc"] = np.nan
    acs["stco"] = acs["state"].astype(str).str.zfill(2) + acs["county"].astype(str).str.zfill(3)
    g = gpd.read_file(BASE + r"\acs\tiger\tl_2022_06_bg.shp")[["GEOID", "geometry"]].to_crs(4326)
    b = g.merge(acs[["GEO_ID", "inc", "stco"]], left_on="GEOID", right_on="GEO_ID", how="inner")
    b = b[b.stco == "06075"].copy()
    b["decile"] = pd.qcut(b["inc"], 10, labels=False, duplicates="drop") + 1
    seg_g = seg.copy()
    seg_g["geometry"] = gpd.GeoSeries.from_wkt(seg_g["line"].astype(str).replace("nan", None)).centroid
    seg_g = gpd.GeoDataFrame(seg_g[["cnn", "geometry"]], geometry="geometry", crs=4326)
    seg_bg = gpd.sjoin(seg_g, b[["GEOID", "decile", "geometry"]], predicate="within")[["cnn", "decile"]]
    sgrp2 = sgrp.merge(seg_bg, left_on="cnn_sgmt_fkey", right_on="cnn", how="inner")
    out.append("--- crash rate by income decile (per mile per 11yr) ---")
    d2 = sgrp2.groupby("decile").agg(total_mi=("length_mi", "sum"), total_crash=("n_crash", "sum"), n_seg=("cnn_sgmt_fkey", "size"))
    d2["rate"] = d2.total_crash / d2.total_mi
    out.append(d2.round(2).to_string())
except Exception as e:
    out.append(f"[income] FAILED: {e}")

with open(PROC + r"\sf_crash_connection_v1_out.txt", "w", encoding="utf-8") as f:
    f.write("\n".join(out))
print("\n".join(out))

# -*- coding: utf-8 -*-
"""M2.1 决定性检验：SF 红线 C-D 边界的流量断点（维修率 + 事故率 + 平衡）"""
import os
import pandas as pd
import numpy as np
import geopandas as gpd
import shapely
import glob
from scipy.stats import ttest_ind

BASE = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..', 'data//raw'))

PROC = os.path.join(os.path.dirname(BASE), "processed")
out = []

geo_files = glob.glob(BASE + r"\holc\**\*.geojson", recursive=True)
sf_files = [f for f in geo_files if "SanFrancisco" in f or "San_Francisco" in f or "SF" in f.split("\\")[-2]]
gdf = gpd.read_file(sf_files[0])
grade_col = "grade" if "grade" in gdf.columns else [c for c in gdf.columns if "grade" in c.lower()][0]
gdf = gdf[gdf[grade_col].isin(["C", "D"])].to_crs(4326)
C = gdf[gdf[grade_col] == "C"].geometry.union_all()
D = gdf[gdf[grade_col] == "D"].geometry.union_all()
lines = C.intersection(D)
if lines.geom_type == "GeometryCollection":
    lines = shapely.union_all([g for g in lines.geoms if g.geom_type in ("LineString", "MultiLineString")])
buf = 0.0009  # 100m 纬度近似
band = lines.buffer(buf)
C_side = C.intersection(band).difference(D)
D_side = D.intersection(band).difference(C)
out.append(f"[SF] C-D boundary length={lines.length*111.32:.1f} km (approx)")

seg = pd.read_csv(BASE + r"\sf\sf_pci_current.csv", low_memory=False)
seg = seg[seg.pci_score > 0].copy()
seg["geometry"] = gpd.GeoSeries.from_wkt(seg["line"].astype(str).replace("nan", None)).centroid
seg = gpd.GeoDataFrame(seg, geometry="geometry", crs=4326)
seg_c = seg[seg.geometry.within(C_side)].copy(); seg_c["side"] = "C"
seg_d = seg[seg.geometry.within(D_side)].copy(); seg_d["side"] = "D"
bs = pd.concat([seg_c, seg_d])

h = pd.read_csv(BASE + r"\sf\sf_pci_history.csv", low_memory=False, usecols=["cnn", "pci_change_date", "treatment_or_survey"])
h["yr"] = pd.to_datetime(h["pci_change_date"], errors="coerce").dt.year
tr = h[h.treatment_or_survey.astype(str).str.strip() == "Treatment"]
treated = set(tr[(tr.yr >= 2020) & (tr.yr <= 2026)]["cnn"])
bs["treated"] = bs["cnn"].isin(treated)

cr = pd.read_csv(BASE + r"\sf\accidents\sf_traffic_crashes_injury.csv", low_memory=False, usecols=["unique_id", "collision_date", "cnn_sgmt_fkey"])
cr["yr"] = pd.to_datetime(cr["collision_date"], errors="coerce").dt.year
cr = cr[(cr.yr >= 2015) & (cr.yr <= 2025) & (cr.cnn_sgmt_fkey.notna())]
cc = cr.groupby("cnn_sgmt_fkey").size().reset_index(name="n_crash")
bs = bs.merge(cc, left_on="cnn", right_on="cnn_sgmt_fkey", how="left")
bs["n_crash"] = bs["n_crash"].fillna(0)

from pyproj import Geod
geod = Geod(ellps="WGS84")
seg_l = pd.read_csv(BASE + r"\sf\sf_pci_current.csv", low_memory=False, usecols=["cnn", "line"])
seg_l["len_mi"] = [geod.geometry_length(shapely.from_wkt(w)) / 1609.344 if isinstance(w, str) else np.nan for w in seg_l["line"]]
bs = bs.merge(seg_l[["cnn", "len_mi"]], on="cnn", how="left")

for side, sub in [("C", bs[bs.side == "C"]), ("D", bs[bs.side == "D"])]:
    tr_rate = sub.treated.mean() * 100
    crash_rate = sub.n_crash.sum() / sub.len_mi.sum() / 11
    fc = sub.functional_class.value_counts(normalize=True).round(3).to_dict()
    out.append(f"[SF {side}-side] n={len(sub)} treated_rate={tr_rate:.1f}% crash_rate={crash_rate:.2f}/mi/yr mean_PCI={sub.pci_score.mean():.1f} FC={fc}")

c, d = bs[bs.side == "C"], bs[bs.side == "D"]
t_c, p_c = ttest_ind(c.treated, d.treated)
t_p, p_p = ttest_ind(c.pci_score, d.pci_score)
out.append(f"[SF t-test] treated rate C vs D: p={p_c:.3f}; PCI C vs D: p={p_p:.3f}")

with open(PROC + r"\holc_rdd_sf_flows_out.txt", "w", encoding="utf-8") as f:
    f.write("\n".join(out))
print("\n".join(out))

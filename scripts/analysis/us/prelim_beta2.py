# -*- coding: utf-8 -*-
"""β 估算 v2：修复几何长度计算 + 精确分子过滤"""
import pandas as pd
import numpy as np
import shapely

BASE = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..', 'data//raw'))

UNIT_COST_PER_LANE_MILE = 250_000
LANES = 2
out = []

def wkt_load(g):
    try:
        return shapely.from_wkt(g)
    except Exception:
        return None

def net_len_miles(wkt_series, label):
    s = wkt_series.dropna()
    geoms = [wkt_load(g) for g in s]
    geoms = [g for g in geoms if g is not None and not g.is_empty]
    lengths_m = []
    try:
        from pyproj import Geod
        geod = Geod(ellps="WGS84")
        for g in geoms:
            lengths_m.append(geod.geometry_length(g))
    except ImportError:
        for g in geoms:
            g2 = shapely.transform(g, lambda x: np.stack([x[:,0]*np.cos(np.radians(40.7))*111320, x[:,1]*110540], axis=1))
            lengths_m.append(g2.length)
    total_m = sum(lengths_m)
    out.append(f"[{label}] parsed={len(geoms)}/{len(s)} total centerline miles={total_m/1609.344:,.1f}")
    return total_m / 1609.344

# ---------- SF ----------
out.append("========== SF ==========")
sp = pd.read_csv(f"{BASE}\\sf\\sf_spending.csv", low_memory=False)
spend = sp[sp["revenue_or_spending"].astype(str).str.contains("Spending", case=False, na=False)].copy()
out.append(f"[SF] spending rows={len(spend)}")
spend["is_road"] = spend["program"].astype(str).str.upper().str.contains("PAV|RESURFAC|STREET", na=False)
out.append("[SF] program values for road rows (top 15):")
for k, v in spend[spend.is_road]["program"].value_counts().head(15).items():
    out.append(f"  {k}: {v}")
pav = spend[spend["program"].astype(str).str.upper().str.contains("PAV|RESURFAC", na=False)]
pav = pav[~pav["program"].astype(str).str.upper().str.contains("CLEAN", na=False)]
out.append(f"[SF] pavement numerator rows={len(pav)}")
ann = pav.groupby("fiscal_year")["amount"].sum() / 1e6
out.append("[SF] pavement spending by FY ($M):")
for fy, v in ann.items():
    out.append(f"  FY{fy}: ${v:,.1f}M")
cur = pd.read_csv(f"{BASE}\\sf\\sf_pci_current.csv", low_memory=False)
sf_miles = net_len_miles(cur["line"], "SF current line")
rv = sf_miles * LANES * UNIT_COST_PER_LANE_MILE
out.append(f"[SF] replacement value = ${rv/1e9:.2f}B (${UNIT_COST_PER_LANE_MILE/1e6:.2f}M/lane-mi x {LANES})")
out.append("[SF] beta (center / -30% / +30%):")
for fy, v in ann.items():
    try:
        if 2019 <= int(fy) <= 2025:
            b = v * 1e6 / rv * 100
            out.append(f"  FY{fy}: {b:.3f}% [{b*0.7:.3f}%, {b*1.3:.3f}%]")
    except Exception:
        pass

# ---------- NYC ----------
out.append("========== NYC ==========")
cb = pd.read_csv(f"{BASE}\\nyc\\nyc_capital_budget.csv", low_memory=False)
cb2 = cb[cb["funding"].astype(str) == "C"].copy()
t = cb2["budline_title"].astype(str).str.upper()
keep = t.str.contains("HIGHWAY|STREET|RESURFAC|REPAV|PAVING", na=False) & ~t.str.contains("LIGHTING|TREE|SIGNAL|MARKING|LAND ACQUISITION|DESIGN COST|SIDEWALK", na=False)
road = cb2[keep]
out.append(f"[NYC] pavement-related C-fund rows={len(road)} / {len(cb2)}")
ann2 = road.groupby("yr1_fy")["year1_amt"].sum() / 1e6
out.append("[NYC] pavement capital commitments by FY ($M):")
for fy, v in ann2.items():
    out.append(f"  {fy}: ${v:,.1f}M")
rat = pd.read_csv(f"{BASE}\\nyc\\nyc_ratings.csv", low_memory=False, usecols=["the_geom"])
uniq = rat["the_geom"].dropna().drop_duplicates()
nyc_miles = net_len_miles(uniq, "NYC unique rating geometry")
rv2 = nyc_miles * LANES * UNIT_COST_PER_LANE_MILE
out.append(f"[NYC] replacement value = ${rv2/1e9:.2f}B")
out.append("[NYC] beta (center / -30% / +30%):")
for fy, v in ann2.items():
    try:
        if 2018 <= int(fy) <= 2026:
            b = v * 1e6 / rv2 * 100
            out.append(f"  {fy}: {b:.3f}% [{b*0.7:.3f}%, {b*1.3:.3f}%]")
    except Exception:
        pass

with open(r"data/processed/prelim_beta2_out.txt", "w", encoding="utf-8") as f:

    f.write("\n".join(out))
print("\n".join(out))

# -*- coding: utf-8 -*-
"""β 预估算：SF / NYC 维护投资强度 = 年路面投资 ÷ 重置价值"""
import pandas as pd
import numpy as np
from shapely import wkt

BASE = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..', 'data//raw'))

M_TO_MILE = 0.000621371
UNIT_COST_PER_LANE_MILE = 250_000  # 铣刨+重铺单价（美元/车道英里），公开文献中值，±30% 敏感性
LANES = 2  # 中心线英里 → 车道英里近似

out = []

def net_len_miles(wkt_series, label):
    s = wkt_series.dropna()
    lengths = []
    bad = 0
    for g in s:
        try:
            geom = wkt.loads(g)
            lengths.append(geom.length)
        except Exception:
            bad += 1
    total_m = sum(lengths)
    out.append(f"[{label}] n={len(lengths)} bad={bad} total centerline miles={total_m*M_TO_MILE:,.1f}")
    return total_m * M_TO_MILE

# ---------- SF ----------
out.append("========== SF ==========")
sp = pd.read_csv(f"{BASE}\\sf\\sf_spending.csv", low_memory=False)
out.append(f"[SF spending] cols={list(sp.columns)}")
sp2 = sp[sp["revenue_or_spending"].astype(str).str.lower().str.contains("spend", na=False)] if "revenue_or_spending" in sp.columns else sp
out.append("[SF spending] by fiscal_year (spending, $M):")
ann = sp2.groupby("fiscal_year")["amount"].sum() / 1e6
for fy, v in ann.items():
    out.append(f"  FY{fy}: ${v:,.1f}M")
cur = pd.read_csv(f"{BASE}\\sf\\sf_pci_current.csv", low_memory=False)
sf_miles = net_len_miles(cur["line"], "SF current line")
rv = sf_miles * LANES * UNIT_COST_PER_LANE_MILE
out.append(f"[SF] replacement value (${UNIT_COST_PER_LANE_MILE/1e6:.2f}M/lane-mi x {LANES} lanes) = ${rv/1e9:.2f}B")
out.append("[SF] beta by FY (center / -30% / +30%):")
for fy, v in ann.items():
    try:
        fy_i = int(fy)
        if 2019 <= fy_i <= 2025:
            b = v * 1e6 / rv * 100
            out.append(f"  FY{fy}: beta={b:.3f}% [{b*0.7:.3f}%, {b*1.3:.3f}%]")
    except Exception:
        pass

# ---------- NYC ----------
out.append("========== NYC ==========")
cb = pd.read_csv(f"{BASE}\\nyc\\nyc_capital_budget.csv", low_memory=False)
out.append(f"[NYC cap budget] cols={list(cb.columns)}")
rat = pd.read_csv(f"{BASE}\\nyc\\nyc_ratings.csv", low_memory=False, usecols=["the_geom"])
uniq = rat["the_geom"].dropna().drop_duplicates()
out.append(f"[NYC ratings] total rows={len(rat)} unique geometry rows={len(uniq)}")
nyc_miles = net_len_miles(uniq, "NYC unique rating geometry")
rv2 = nyc_miles * LANES * UNIT_COST_PER_LANE_MILE
out.append(f"[NYC] replacement value = ${rv2/1e9:.2f}B")

fy_col = "yr1_fy" if "yr1_fy" in cb.columns else ([c for c in cb.columns if "fy" in c.lower()] or [None])[0]
amt_col = "year1_amt" if "year1_amt" in cb.columns else ([c for c in cb.columns if "amt" in c.lower()] or [None])[0]
fund_col = "funding" if "funding" in cb.columns else None
desc_cols = [c for c in cb.columns if c.lower() in ("projectdescription", "project_description", "description", "project_name", "agency", "project")]
out.append(f"[NYC] fy_col={fy_col} amt_col={amt_col} fund_col={fund_col} desc_cols={desc_cols}")
if fy_col and amt_col:
    cb2 = cb.copy()
    if fund_col:
        cb2 = cb2[cb2[fund_col].astype(str) == "C"]  # C = capital funding
    mask = pd.Series(False, index=cb2.index)
    for dc in desc_cols:
        mask |= cb2[dc].astype(str).str.contains("HIGHWAY|STREET|ROAD|PAVING|RESURFAC", case=False, na=False)
    road = cb2[mask] if mask.any() else cb2
    out.append(f"[NYC] road-related rows={len(road)} / total C-fund rows={len(cb2)}")
    out.append("[NYC] capital commitments by fiscal year ($M):")
    ann2 = road.groupby(fy_col)[amt_col].sum() / 1e6
    for fy, v in ann2.items():
        out.append(f"  {fy}: ${v:,.1f}M")
    out.append("[NYC] beta by FY (center / -30% / +30%):")
    for fy, v in ann2.items():
        try:
            fy_i = int(fy)
            if 2018 <= fy_i <= 2026:
                b = v * 1e6 / rv2 * 100
                out.append(f"  {fy}: beta={b:.3f}% [{b*0.7:.3f}%, {b*1.3:.3f}%]")
        except Exception:
            pass

with open(r"data/processed/prelim_beta_out.txt", "w", encoding="utf-8") as f:

    f.write("\n".join(out))
print("\n".join(out))

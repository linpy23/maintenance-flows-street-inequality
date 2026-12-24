# -*- coding: utf-8 -*-
"""Wave 1.2: SF 债券事件研究 v1 —— Gini 断点 + 债券支出时序 + 路段级 DID"""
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

# ---------- 1) Gini 序列 + 结构断点检验 ----------
h = pd.read_csv(BASE + r"\sf\sf_pci_history.csv", low_memory=False, usecols=["pci_score", "pci_change_date"])
h["yr"] = pd.to_datetime(h["pci_change_date"], errors="coerce").dt.year
rows = []
for y in range(1994, 2026):
    s = h[(h.yr == y) & (h.pci_score > 0)]["pci_score"]
    if len(s) >= 1000:  # 剔除低记录年（含 2016 等）
        rows.append((y, len(s), gini(s.values)))
rows = [(y, n, g) for y, n, g in rows if not np.isnan(g)]
out.append(f"[SF] Gini series (n>=1000/yr, 1994-2025): {len(rows)} years")
ys = np.array([r[0] for r in rows], dtype=float)
gs = np.array([r[2] for r in rows])

# 断点搜索：分段线性拟合，找 SSE 最小的断点（1996-2023 网格，每段至少 4 年）
best = None
for bk in range(1998, 2022):
    m1 = ys <= bk; m2 = ys > bk
    if m1.sum() < 4 or m2.sum() < 4:
        continue
    k1, b1 = np.polyfit(ys[m1], gs[m1], 1)
    k2, b2 = np.polyfit(ys[m2], gs[m2], 1)
    sse = np.sum((gs[m1] - (k1 * ys[m1] + b1)) ** 2) + np.sum((gs[m2] - (k2 * ys[m2] + b2)) ** 2)
    if best is None or sse < best[0]:
        best = (sse, bk, k1, k2)
out.append(f"[SF] best structural break = {best[1]} (k1={best[2]*1000:+.2f}e-3/yr, k2={best[3]*1000:+.2f}e-3/yr, SSE={best[0]:.6f})")

# ---------- 2) 债券支出时序（从 spending CSV 按基金） ----------
sp = pd.read_csv(BASE + r"\sf\sf_spending.csv", low_memory=False)
spend = sp[sp.revenue_or_spending.astype(str).str.contains("Spending", case=False, na=False)]
bond_funds = ["CPSIF 2011 RD REPV", "CPSIF 2014 TRPTN", "CPSIF COP Street Repaving", "CPSIF COP Street Resurfacing", "CPSIF COP ST IMP", "CPSIF Street Impvt"]
b = spend[spend.fund.astype(str).str.upper().str.contains("|".join(bond_funds), na=False)]
out.append("[SF] bond/street-fund spending by FY ($M):")
ann = b.groupby("fiscal_year")["amount"].sum() / 1e6
for fy, v in ann.items():
    if 2005 <= int(fy) <= 2026:
        out.append(f"  FY{fy}: ${v:,.1f}M")

fy = np.array(sorted([int(f) for f in ann.index if 2005 <= int(f) <= 2026]))
bv = np.array([ann.get(str(f), 0) for f in fy])
gini_by_year = {y: g for y, n, g in rows}
gy = np.array([gini_by_year.get(y, np.nan) for y in fy])
mask = ~np.isnan(gy)
out.append("[SF] correlation of Gini(t) with bond spending(t-k):")
for lag in [0, 1, 2]:
    n = len(fy) - lag
    if n >= 3:
        m = mask[:n]
        cc = np.corrcoef(gy[:n][m], bv[lag:][m])[0, 1]
        out.append(f"  lag={lag}: r={cc:.3f}")

# ---------- 3) 路段级 DID：债券期（2014-2018）维修路段 vs 未维修 ----------
h2 = pd.read_csv(BASE + r"\sf\sf_pci_history.csv", low_memory=False, usecols=["cnn", "pci_score", "pci_change_date", "treatment_or_survey"])
h2["yr"] = pd.to_datetime(h2["pci_change_date"], errors="coerce").dt.year
tr = h2[h2.treatment_or_survey.astype(str).str.strip() == "Treatment"]
bond_tr = set(tr[(tr.yr >= 2014) & (tr.yr <= 2018)]["cnn"].dropna().unique())
never_tr = set(tr["cnn"].dropna().unique())
h3 = h2[(h2.pci_score > 0)]
def seg_mean(cnn_set, y0, y1):
    sub = h3[(h3.cnn.isin(cnn_set)) & (h3.yr >= y0) & (h3.yr <= y1)]
    return sub.groupby("cnn")["pci_score"].mean()
pre_t = seg_mean(bond_tr, 2010, 2013); post_t = seg_mean(bond_tr, 2019, 2025)
cand_c = set(h3[h3.yr.between(2010, 2013)].cnn.unique()) - never_tr
pre_c = seg_mean(cand_c, 2010, 2013); post_c = seg_mean(cand_c, 2019, 2025)
did = (post_t.mean() - pre_t.mean()) - (post_c.mean() - pre_c.mean())
out.append(f"[SF DID] treated (bond 2014-18) n={len(bond_tr)}: pre={pre_t.mean():.1f} -> post={post_t.mean():.1f} (Δ={post_t.mean()-pre_t.mean():+.1f})")
out.append(f"[SF DID] control (never treated) n={len(cand_c)}: pre={pre_c.mean():.1f} -> post={post_c.mean():.1f} (Δ={post_c.mean()-pre_c.mean():+.1f})")
out.append(f"[SF DID] DID estimate = {did:+.1f} PCI points")

with open(PROC + r"\sf_bond_event_v1_out.txt", "w", encoding="utf-8") as f:
    f.write("\n".join(out))
print("\n".join(out))

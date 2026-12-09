# -*- coding: utf-8 -*-
"""RQ2 SF：维修（Treatment）分配偏置 —— 维修事件 vs 状况与道路等级"""
import pandas as pd
import numpy as np

BASE = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..', 'data//raw'))

out = []

h = pd.read_csv(BASE + r"\sf\sf_pci_history.csv", low_memory=False)
h["yr"] = pd.to_datetime(h["pci_change_date"], errors="coerce").dt.year

tr = h[h["treatment_or_survey"].astype(str).str.strip() == "Treatment"].copy()
out.append(f"[SF] Treatment rows total={len(tr)} (history rows={len(h)})")
out.append("[SF] Treatments per year (2010-2026):")
tc = tr.groupby("yr").size()
for y in range(2010, 2027):
    out.append(f"  {y}: {int(tc.get(y, 0))}")

recent_tr = tr[(tr.yr >= 2020) & (tr.yr <= 2026)]["cnn"].dropna().unique()
h2 = h[h["pci_score"] > 0].copy()
h2 = h2[h2["yr"] >= 2015]
latest = h2.sort_values("pci_change_date").groupby("cnn").tail(1)[["cnn", "pci_score", "functional_class"]]
latest["treated"] = latest["cnn"].isin(recent_tr)
latest = latest.dropna(subset=["functional_class"])
out.append(f"[SF] segments with latest PCI (2015+): n={len(latest)}, treated={latest.treated.sum()} ({latest.treated.mean()*100:.1f}%)")
out.append("[SF] mean latest PCI by treated status:")
out.append(latest.groupby("treated")["pci_score"].agg(["mean", "count"]).round(1).to_string())
out.append("[SF] treated rate by functional class:")
out.append(latest.groupby("functional_class").agg(n=("treated", "size"), treated=("treated", "sum"), pct=("treated", "mean")).round(3).to_string())

latest["pci_decile"] = pd.qcut(latest["pci_score"], 10, labels=False, duplicates="drop") + 1
out.append("[SF] treated rate by latest-PCI decile (1=worst, 10=best):")
d = latest.groupby("pci_decile").agg(n=("treated", "size"), treated=("treated", "sum"), pct=("treated", "mean"), mean_pci=("pci_score", "mean"))
out.append(d.round(3).to_string())

try:
    import statsmodels.formula.api as smf
    latest2 = latest.copy()
    latest2["fc"] = latest2["functional_class"].astype(str)
    latest2["pci_c"] = latest2["pci_score"] / 100.0
    m = smf.logit("treated ~ pci_c + C(fc, Treatment('Residential'))", data=latest2).fit(disp=0)
    out.append("[SF] logistic treated ~ pci + functional_class (ref=Residential):")
    out.append(m.summary2().tables[1].round(3).to_string())
    out.append(f"  n_obs={int(m.nobs)} pseudoR2={m.prsquared:.3f}")
except Exception as e:
    out.append(f"[SF] logistic failed: {e}")

with open(r"data/processed/rq2_sf_out.txt", "w", encoding="utf-8") as f:

    f.write("\n".join(out))
print("\n".join(out))

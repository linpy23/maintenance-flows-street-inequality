# -*- coding: utf-8 -*-
"""figSI3_beijing_demotion — Extended Data Fig. 7: Beijing 2025 quarterly ten-none
demotion lists.

Contract (five points):
1. Core conclusion: demotion targets marginal lanes just under the
   threshold — 147 lanes (Q1 46 / Q2 54 / Q3 47), mean score 87.0,
   91% in the 85-89 band; the lists concentrate in the historic core.
2. Evidence chain: a) inspection-score histogram with the 85-89 band
   highlighted; b) demoted lanes by district (Dongcheng + Xicheng core
   in the accent color).
3. Archetype: compact two-panel ED.
4. Backend: Python/matplotlib exclusively.
5. Export: PDF only (fonttype 42), Arial 6.5/7.5/9, 183 mm double
   column, white bg; two panels side by side.

Redesign: China accent family for the highlight; district names
romanized per the SI convention (Dongcheng District, ...).
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from fig_common import RAW, PALETTE, FS_BASE, W_MAIN, save_all, panel_label
from romanize_zh import DISTRICTS
import matplotlib.pyplot as plt

C_HL = PALETTE["violet"]
C_OTHER = PALETTE["n_light"]
C_MID = PALETTE["n_mid"]
C_DARK = PALETTE["n_dark"]

df = pd.read_csv(RAW / "cn" / "beijing_hutong" / "beijing_2025_q1_q2_q3_jiangdang.csv",
                 encoding="utf-8-sig")
scores = pd.to_numeric(df["检查得分(十无)"], errors="coerce").dropna().astype(float)
assert len(scores) == 147, len(scores)

band = (scores >= 85) & (scores <= 89)
print(f"[verify] n={len(scores)}, 85-89 band: {band.sum()}/{len(scores)} "
      f"= {band.mean()*100:.1f}%, mean={scores.mean():.2f}")

fig = plt.figure(figsize=(W_MAIN, 2.7))
# Side-by-side panels (ED form), not stacked
gs = fig.add_gridspec(1, 2, wspace=0.36,
                      left=0.085, right=0.985, top=0.88, bottom=0.17)
ax = fig.add_subplot(gs[0, 0])
axd = fig.add_subplot(gs[0, 1])

# ---- a) score histogram, 85-89 highlighted ----
bins = np.arange(77.5, 90.5)
counts, edges = np.histogram(scores, bins=bins)
centers = (edges[:-1] + edges[1:]) / 2
cols = [C_HL if c >= 85 else C_OTHER for c in centers]
ax.bar(centers, counts, width=0.85, color=cols, edgecolor="white", lw=0.4)
ax.axvline(scores.mean(), color=C_DARK, ls=(0, (3, 2)), lw=0.9)
ax.text(scores.mean() + 0.15, max(counts) + 3, f"mean {scores.mean():.1f}",
        fontsize=FS_BASE, ha="left", va="bottom")
ax.set_xlabel("Inspection score (ten-none, 2025 Q1–Q3)")
ax.set_ylabel("Lanes (n = 147)")
ax.set_xticks(np.arange(78, 90, 2))
ax.set_ylim(0, 150)
ax.set_yticks([0, 50, 100, 150])
ax.text(0.03, 0.965, "91% in the 85–89 band (134/147)",
        transform=ax.transAxes, fontsize=FS_BASE, ha="left", va="top",
        color=C_DARK)

# ---- b) counts by district (romanized) ----
counts_d = df["区"].value_counts()
core = [d for d in counts_d.index if d in ("东城区", "西城区")]
cols_d = [C_HL if d in core else C_MID for d in counts_d.index]
axd.barh(range(len(counts_d)), counts_d.values, color=cols_d, height=0.62)
axd.set_yticks(range(len(counts_d)))
axd.set_yticklabels([DISTRICTS[d] for d in counts_d.index], fontsize=FS_BASE)
axd.invert_yaxis()
axd.set_xlabel("Lanes demoted (2025 Q1–Q3)")
axd.set_xlim(0, 27)
# Single line instead of two
axd.text(0.02, -0.22,
         "historic core (Dongcheng + Xicheng, n = 43) highlighted",
         transform=axd.transAxes, fontsize=FS_BASE, ha="left", va="top",
         color=C_DARK)

panel_label(ax, "a")
panel_label(axd, "b")

save_all(fig, "ED_Fig_7")
print("done")

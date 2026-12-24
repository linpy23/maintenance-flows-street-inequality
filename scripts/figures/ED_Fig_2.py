# -*- coding: utf-8 -*-
"""figED1_redline, the redlining boundary leaves a band-level flow skew
but no stock gap.

Contract (five points):
1. Core conclusion: across SF's HOLC C-D boundary (100-m band, C n = 339 /
 D n = 329, functional class balanced), the pavement stock shows no
 discontinuity (PCI 76.4 vs 75.1, p = 0.32), the repair-rate skew is
 band-level (+5.0 pp, p = 0.13; IK 426.5-m tau = -0.021, p = 0.54), and
 crash-rate discontinuities are n.s. in all six cities. Supporting
 evidence, not the causal main line.
2. Evidence chain: three side-by-side indicators (stock / flow / crash
 exposure) with one unified error-expression format (delta + p in the
 same position of every panel).
3. Archetype: quantitative grid.
4. Backend: Python/matplotlib exclusively.
5. Export: PDF only (fonttype 42), Arial 6.5/7.5/9, 183 mm, white bg.

Redesign: unified annotation blocks across the three panels; crash panel
becomes paired dumbbells with the same C/D color scheme.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from fig_common import PROC, PALETTE, FS_BASE, W_MAIN, save_all, panel_label
import matplotlib.pyplot as plt

C_BLUE = PALETTE["blue_dark"]
C_DARK = PALETTE["n_dark"]
C_MID = PALETTE["n_mid"]
C_LIGHT = PALETTE["n_light"]

est = pd.read_csv(PROC / "holc_rdd_v2_estimates.csv")
crash = est[(est.kind == "main") & (est.buffer_m == 100)].copy()
crash = crash[((crash.city != "austin") & (crash["pair"] == "C-D")) |
 ((crash.city == "austin") & (crash["pair"] == "D-B"))].copy()
crash = crash.sort_values("city").reset_index(drop=True)
CITY_TITLES = {"san_francisco": "SF", "new_york_city": "NYC", "pittsburgh": "Pittsburgh",
 "seattle": "Seattle", "denver": "Denver", "austin": "Austin"}
for _, row in crash.iterrows():
 print(f"{row.city:14s} C={row.rate1:7.2f} D={row.rate2:7.2f} "
 f"t_p={row.t_p:.3f} (min t_p expect 0.143)")

fig = plt.figure(figsize=(W_MAIN, 2.55))
gs = fig.add_gridspec(1, 3, left=0.09, right=0.985, top=0.82, bottom=0.20,
 wspace=0.38)
axes = [fig.add_subplot(gs[0, i]) for i in range(3)]

C_SIDE = ["C side\n(privileged)", "D side\n(redlined)"]


# ---- panel a: PCI stock ----
ax = axes[0]
vals = [76.4, 75.1]
# Columns narrowed to the family bar width (4.6 mm); pair pulled to the
# centre (x = 0/0.5, xlim -0.35..0.85)
bars = ax.bar([0, 0.5], vals, width=0.14, color=[C_BLUE, C_LIGHT],
 edgecolor=C_MID, linewidth=0.5)
for bar, v in zip(bars, vals):
 ax.text(bar.get_x() + bar.get_width() / 2, v + 1.8, f"{v:.1f}",
 ha="center", va="bottom", fontsize=FS_BASE)
ax.set_xticks([0, 0.5])
ax.set_xticklabels(C_SIDE, fontsize=FS_BASE)
ax.set_xlim(-0.35, 0.85)
ax.set_ylim(0, 100)
ax.set_yticks([0, 25, 50, 75, 100])
ax.set_ylabel("PCI (0–100)")
ax.text(0.5, 1.04, "Pavement condition (stock)", transform=ax.transAxes,
 fontsize=8, fontweight="bold", ha="center", va="bottom")
panel_label(ax, "a", x=-0.26, y=1.13)

# ---- panel b: maintenance flow (band-level) ----
axb = axes[1]
valsb = [30.5, 25.5]
# Columns narrowed to the family bar width (4.6 mm); pair pulled to the
# centre (x = 0/0.5, xlim -0.35..0.85)
bars = axb.bar([0, 0.5], valsb, width=0.14, color=[C_BLUE, C_LIGHT],
 edgecolor=C_MID, linewidth=0.5)
for bar, v in zip(bars, valsb):
 axb.text(bar.get_x() + bar.get_width() / 2, v + 0.9, f"{v:.1f}%",
 ha="center", va="bottom", fontsize=FS_BASE)
axb.set_xticks([0, 0.5])
axb.set_xticklabels(C_SIDE, fontsize=FS_BASE)
axb.set_xlim(-0.35, 0.85)
axb.set_ylim(0, 38)
axb.set_ylabel("Repaired 2020–26 (%)")
axb.text(0.5, 1.04, "Maintenance flow (100-m band)", transform=axb.transAxes,
 fontsize=8, fontweight="bold", ha="center", va="bottom")
panel_label(axb, "b", x=-0.26, y=1.13)

# ---- panel c: crash exposure, six cities (paired dumbbells) ----
axc = axes[2]
n = len(crash)
xpos = np.arange(n)
for i, (_, row) in enumerate(crash.iterrows()):
 axc.plot([xpos[i], xpos[i]], [row.rate1, row.rate2], color=C_MID,
 lw=1.2, zorder=1, solid_capstyle="round")
# Markers two font-size steps larger (s 9 -> 27, diameter 3.4 -> 5.9 pt)
axc.scatter(xpos, crash.rate1.values, s=27, color=C_BLUE, edgecolor="none",
 zorder=3)
axc.scatter(xpos, crash.rate2.values, s=27, color="white", edgecolor=C_DARK,
 linewidth=0.9, zorder=2)
axc.set_yscale("log")
axc.set_ylim(0.5, 150)
axc.set_xticks(xpos)
axc.set_xticklabels([CITY_TITLES[c] for c in crash.city.values], fontsize=6.5,
 rotation=90)
axc.set_ylabel("Crashes per mi per yr")
axc.text(0.5, 1.04, "Crash exposure (100-m band)", transform=axc.transAxes,
 fontsize=8, fontweight="bold", ha="center", va="bottom")
axc.text(0.5, -0.37, "C and D sides (Austin: D and B sides)",
 transform=axc.transAxes, fontsize=6.5, ha="center", va="top",
 color=C_MID)
panel_label(axc, "c", x=-0.26, y=1.13)

save_all(fig, "ED_Fig_2")

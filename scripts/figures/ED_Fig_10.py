# -*- coding: utf-8 -*-
"""fig5_311, no pro-affluent bias in repair response timing.

Contract (five points):
1. Core conclusion: median request-to-closure days by income decile are flat
 in SF (3.1 vs 2.6 days) and Pittsburgh (4.7 vs 5.1) and pro-poor in NYC
 (0.8 vs 1.4); city medians 2.9 / 1.2 / 5.0.
2. Evidence chain: three city panels, one cool-family shade each, shared
 axis range and a uniform D1-vs-D10 annotation block.
3. Archetype: quantitative grid.
4. Backend: Python/matplotlib exclusively.
5. Export: PDF only (fonttype 42), Arial 6.5/7.5/9, 183 mm, white bg.

Redesign: one unified style across the three panels; direct city titles;
cool-family shades carry the three cities (family consistency).
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from fig_common import PROC, PALETTE, FS_BASE, W_MAIN, save_all, panel_label
import matplotlib.pyplot as plt

C_BLUE = PALETTE["blue_dark"]
C_BLUE2 = PALETTE["blue_mid"]
C_SOFT = PALETTE["blue_soft"]
C_TEAL = PALETTE["sig_green"]
C_DARK = PALETTE["n_dark"]
C_MID = PALETTE["n_mid"]

CITIES = [
    ("SF", PROC / "sf_311_decile.csv",
     "San Francisco\n(2022–23, n = 15,688)", C_BLUE),
    ("NYC", PROC / "nyc_311_decile.csv",
        "New York City\n(2022, n = 185,262)", C_BLUE2),
    ("PGH", PROC / "pgh_311_decile.csv",
        "Pittsburgh\n(2021–23, n = 63,792)", C_SOFT),
]

fig = plt.figure(figsize=(W_MAIN, 2.6))
gs = fig.add_gridspec(1, 3, left=0.09, right=0.985, top=0.86, bottom=0.19,
                      wspace=0.36)
axes = [fig.add_subplot(gs[0, i]) for i in range(3)]

for i, ((city, path, title, color), ax) in enumerate(zip(CITIES, axes)):
    d = pd.read_csv(path, low_memory=False)
    city_med = d["rt"].median() # all rows (city-wide median)
    jd = d[d["decile"].notna()].copy()
    jd["decile"] = jd["decile"].astype(int)
    med = jd.groupby("decile")["rt"].median()
    print(f"[{city}] n={len(d)} city median={city_med:.2f} "
          f"D1={med.get(1, np.nan):.2f} D10={med.get(10, np.nan):.2f}")
    # markers two font-size steps larger (ms 3 -> 5.5)
    ax.plot(med.index, med.values, "-o", ms=5.5, lw=1.2, color=color,
            mfc="white", mec=color, mew=0.8, zorder=3)
    panel_label(ax, ["a", "b", "c"][i])
    ax.axhline(city_med, color=C_MID, lw=0.8, ls=(0, (3, 2)), zorder=1)
    # NYC city-median block 3 mm up (panel height 44.3 mm, 17.42 pt/unit ->
    # 3 mm = 0.49 units); SF/PGH 1 mm up
    # (1 mm = 0.163 units)
    dy = 0.35 + (0.49 if city == "NYC" else 0.163)
    ax.text(9.55, city_med + dy, f"city median {city_med:.1f}", fontsize=6.5,
            ha="right", va="bottom", color=C_MID)
    ax.set_xlim(1, 10)
    ax.set_xticks([1, 5, 10])
    ax.set_ylim(0, 7.2)
    ax.text(0.03, 0.975, title, transform=ax.transAxes, fontsize=FS_BASE,
            fontweight="bold", ha="left", va="top", color=color)
    if i == 0:
        ax.set_ylabel("Median request-to-closure (days)")
    ax.set_xlabel("Income decile (1 = poorest)")
    ax.text(0.5, 1.02,
            f"D1 vs D10: {med.get(1, np.nan):.1f} vs {med.get(10, np.nan):.1f} days",
            transform=ax.transAxes, fontsize=FS_BASE, ha="center", va="bottom",
            color=C_DARK)
    if city == "NYC":
        ax.text(0.98, 0.08, "poorest fastest (pro-poor)",
                transform=ax.transAxes, fontsize=6.5, ha="right", va="bottom",
                color=C_TEAL, style="italic")

fig.text(0.5, 0.015,
         "Repair-request taxonomies differ across cities (3/10/66 categories; "
         "Supplementary Information S9); decile contrasts, not levels, are comparable.",
         fontsize=FS_BASE, color=C_MID, ha="center", va="bottom")

save_all(fig, "ED_Fig_10")

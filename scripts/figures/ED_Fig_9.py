# -*- coding: utf-8 -*-
"""figM6_crash — crash exposure is pro-poor in five of six US cities.

Contract (five points):
1. Core conclusion: in 5/6 US cities the poorest decile's crash rate
   exceeds the richest (ratios 1.25x-6.7x; Pittsburgh reverses, 0.79x);
   the five pro-poor cities' excess crash cost sums to ~$174.2M/yr, of
   which only $0.02-0.30M/yr (<0.2%) is pavement-attributable.
2. Evidence chain: a) paired D1-vs-D10 dumbbells per city with rate
   ratios and Spearman statistics; b) monetization bars with the
   pavement-attribution callout.
3. Archetype: quantitative grid.
4. Backend: Python/matplotlib exclusively.
5. Export: PDF only (fonttype 42), Arial 6.5/7.5/9, 183 mm, white bg.

Redesign: panel a becomes a paired lollipop (dumbbell) chart instead of
double bars; value labels placed beside the dots.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from fig_common import PROC, PALETTE, FS_BASE, W_MAIN, save_all, panel_label
import matplotlib.pyplot as plt

C_BLUE = PALETTE["blue_dark"]
C_RED = PALETTE["sig_red"]
C_TEAL = PALETTE["sig_green"]
C_GOLD = "#C9A227"  # money bars: off the #484878 data family
C_DARK = PALETTE["n_dark"]
C_MID = PALETTE["n_mid"]
C_LIGHT = PALETTE["n_light"]

d = pd.read_csv(PROC / "crash_decile_by_city.csv")
s = pd.read_csv(PROC / "crash_decile_summary.csv").set_index("city")
mon = pd.read_csv(PROC / "crash_monetization_v1.csv")

TITLES = {"Austin": "Austin", "Seattle": "Seattle", "Denver": "Denver",
          "SF": "San Francisco", "NYC": "New York City", "PGH": "Pittsburgh"}

mon5 = mon[mon.city != "PGH"].copy()
mon5 = mon5.sort_values("cost_", ascending=False)
total = mon5.cost_.sum()
print(f"five-city total = {total:.1f}  (expect 174.2)")
CITIES = list(mon5.city.values) + ["PGH"]  # both panels share one city order
d1v, d10v, rho_v, p_v = [], [], [], []
for city in CITIES:
    sub = d[d.city == city].sort_values("decile")
    d1v.append(sub.rate_per_mi_per_year.iloc[0])
    d10v.append(sub.rate_per_mi_per_year.iloc[-1])
    rho_v.append(s.loc[city, "spearman_rho"])
    p_v.append(s.loc[city, "spearman_p"])
d1v = np.array(d1v); d10v = np.array(d10v); rho_v = np.array(rho_v)
print("D1 values:", dict(zip(CITIES, np.round(d1v, 2))))
print("D10 values:", dict(zip(CITIES, np.round(d10v, 2))))

fig = plt.figure(figsize=(W_MAIN, 2.9))
gs_ = fig.add_gridspec(1, 2, width_ratios=[1.15, 1.0], wspace=0.36,
                       left=0.075, right=0.985, top=0.90, bottom=0.30)

# ---- panel a: paired lollipops (D1 vs D10), six cities ----
ax = fig.add_subplot(gs_[0, 0])
xpos = np.arange(6)
for x, v1, v10 in zip(xpos, d1v, d10v):
    ax.plot([x, x], [v1, v10], color=C_MID, lw=1.2, zorder=1,
            solid_capstyle="round")
ax.scatter(xpos, d1v, s=9, color=C_BLUE, edgecolor="none", zorder=3,
           label="Poorest decile (D1)")
ax.scatter(xpos, d10v, s=9, color="white", edgecolor=C_DARK, linewidth=0.9,
           zorder=2, label="Richest decile (D10)")
for x, city, r in zip(xpos, CITIES, d1v / d10v):
    pv = s.loc[city, "spearman_p"]
    p_txt = "p < 0.0001" if pv < 0.0001 else f"p = {pv:.4f}"
    ax.text(x, -3.4, f"{r:.2f}×", ha="center", va="top", fontsize=6.5,
            color=C_DARK, fontweight="bold")
    ax.text(x, -6.6, f"ρ = {format(s.loc[city, 'spearman_rho'], '+.2f').replace('-', '\u2212')}\n{p_txt}",
            ha="center", va="top", fontsize=6.5, color=C_MID)
ax.set_xlim(-0.6, 5.6)
ax.set_ylim(0, 30.5)
ax.set_xticks(xpos)
ax.set_xticklabels([TITLES[c] for c in CITIES], fontsize=6)
ax.set_ylabel("Crashes per mile per year")
ax.legend(loc="upper right", fontsize=6.5, bbox_to_anchor=(1.0, 1.0))
ax.text(0.015, 0.985, "rate ratio (D1/D10) shown under each city",
        transform=ax.transAxes, fontsize=6.5, ha="left", va="top",
        color=C_DARK, style="italic")
panel_label(ax, "a", x=-0.11, y=1.05)

# ---- panel b: monetization ----
axb = fig.add_subplot(gs_[0, 1])
xpos2 = np.arange(len(mon5))
axb.bar(xpos2, mon5.cost_.values, width=0.55, color=C_GOLD, edgecolor="none")
for x, v in zip(xpos2, mon5.cost_.values):
    axb.text(x, v + 1.2, f"{v:.1f}", ha="center", va="bottom", fontsize=FS_BASE)
axb.set_xticks(xpos2)
axb.set_xticklabels([TITLES[c] for c in mon5.city.values], fontsize=6)
axb.set_xlim(-0.55, len(mon5) - 0.45)
axb.set_ylim(0, 66)
axb.set_ylabel("Excess crash cost of poorest decile\n(US$M per year, upper bound)")
# Sum block at upper right; Pittsburgh block 2 mm
# below it (line height 9.0 pt = 0.072 of the 125.3 pt panel; sum bottom
# 0.985 - 0.072 = 0.913; 2 mm = 0.045 -> Pittsburgh top 0.868)
axb.text(0.98, 0.985,
         f"sum ≈ US${total:.1f}M per year (upper bound)",
         transform=axb.transAxes, fontsize=FS_BASE, ha="right", va="top",
         color=C_DARK)
axb.text(0.98, 0.8706, "Pittsburgh: −2.9 (negative; excluded)",
         transform=axb.transAxes, fontsize=6.5, ha="right", va="top",
         color=C_MID)
panel_label(axb, "b", x=-0.11, y=1.05)

save_all(fig, "ED_Fig_9")

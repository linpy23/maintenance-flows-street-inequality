# -*- coding: utf-8 -*-
"""figM5_bond_event — SF 2011 bond event study.

Contract (five points):
1. Core conclusion: SF's 2011 repaving bond coincides with the data-driven
   2012 breakpoint where the condition Gini flips from +1.87e-3/yr
   divergence (1994-2012) to -4.17e-3/yr narrowing (2013-2025);
   bond-era treated segments gain +19.1 PCI points (upper bound).
2. Evidence chain: a) Gini series with piecewise fits, bond line and
   shaded transition zone; b) segment-level DID bars; c) income-stratified
   DID (+16.5 to +25.9, no gradient) and breakpoint validations.
3. Archetype: quantitative grid with text validation block.
4. Backend: Python/matplotlib exclusively.
5. Export: PDF only (fonttype 42), Arial 6.5/7.5/9, 183 mm, white bg.

Redesign: bond/breakpoint lines unified as dashed verticals with a shaded
transition zone; directional slope annotations in signal colors.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from fig_common import (BASE, PROC, RAW, PALETTE, FS_BASE, W_MAIN,
                        save_all, panel_label)
import matplotlib.pyplot as plt

C_BLUE = PALETTE["blue_dark"]
C_BLUE2 = PALETTE["blue_mid"]
C_TINY = PALETTE["blue_tiny"]
C_RED = PALETTE["sig_red"]
C_GREEN = PALETTE["sig_green"]
C_DARK = PALETTE["n_dark"]
C_MID = PALETTE["n_mid"]
C_LIGHT = PALETTE["n_light"]

# ---------- 1. Gini series ----------
cache = PROC / "sf_gini_series_definitive.csv"
if cache.exists():
    rows = [(int(r.yr), int(r.n), float(r.gini)) for r in pd.read_csv(cache).itertuples()]
else:
    h = pd.read_csv(RAW / "sf" / "sf_pci_history.csv", low_memory=False,
                    usecols=["pci_score", "pci_change_date"])
    h["yr"] = pd.to_datetime(h["pci_change_date"], errors="coerce").dt.year

    def gini(x):
        x = np.asarray(x, dtype=float)
        x = x[~np.isnan(x)]
        if len(x) < 2:
            return np.nan
        x = np.sort(x)
        n = len(x)
        return (2 * np.sum(np.arange(1, n + 1) * x) / (n * np.sum(x))) - (n + 1) / n

    rows = []
    for y in range(1994, 2026):
        s = h[(h.yr == y) & (h.pci_score > 0)]["pci_score"]
        if len(s) >= 1000:
            rows.append((y, len(s), gini(s.values)))
    rows = [r for r in rows if not np.isnan(r[2])]
    pd.DataFrame(rows, columns=["yr", "n", "gini"]).to_csv(cache, index=False)

ys = np.array([r[0] for r in rows], dtype=float)
gs = np.array([r[2] for r in rows])

BREAK = 2012
k1, b1 = np.polyfit(ys[ys <= BREAK], gs[ys <= BREAK], 1)
k2, b2 = np.polyfit(ys[ys > BREAK], gs[ys > BREAK], 1)
print(f"k1={k1:.3e} k2={k2:.3e}  (expect +1.87e-3 / -4.17e-3)")

DID_BY_DEC = np.array([18.8, 18.0, 20.7, 17.4, 17.5, 19.0, 20.9, 25.9, 16.5, 22.2])
print(f"DID by decile range: +{DID_BY_DEC.min():.1f} to +{DID_BY_DEC.max():.1f}"
      "  (expect +16.5 to +25.9)")

# ---------- figure ----------
fig = plt.figure(figsize=(W_MAIN, 2.75))
gs_ = fig.add_gridspec(1, 3, width_ratios=[1.62, 0.92, 1.06], wspace=0.34,
                       left=0.07, right=0.985, top=0.90, bottom=0.16)

# ---- panel a: Gini two-segment series ----
ax = fig.add_subplot(gs_[0, 0])
ax.axvspan(2010.5, 2013.5, color=C_TINY, alpha=0.8, zorder=0)
ax.plot(ys, gs, marker="o", ms=3, lw=1.2, color=C_DARK, mfc="white",
        mec=C_DARK, mew=0.8, clip_on=False, zorder=3)
x1 = np.array([ys[ys <= BREAK].min(), BREAK])
x2 = np.array([BREAK + 1, ys.max()])
ax.plot(x1, k1 * x1 + b1, color=C_RED, lw=1.2, ls="-", zorder=2)
ax.plot(x2, k2 * x2 + b2, color=C_GREEN, lw=1.2, ls="-", zorder=2)

ax.axvline(2011, color=C_RED, lw=1.1, ls=(0, (3, 2)), zorder=1)
# Bond text 1.5 mm left (0.84 units at 1.79 mm/unit)
ax.text(2010.11, 0.209, "2011 bond\npassage ($248M)", color=C_RED,
        fontsize=FS_BASE, ha="right", va="top")
ax.axvline(2012, color=C_MID, lw=0.9, ls=(0, (5, 3)), zorder=1)
# Breakpoint text 6 mm up (total 0.0839 units)
ax.text(2012.25, 0.2189, "breakpoint 2012", color=C_MID, fontsize=FS_BASE,
        ha="left", va="top")

ax.text(2001.0, k1 * 2001 + b1 + 0.013,
        "k$_{1}$ = +1.87×10$^{-3}$ yr$^{-1}$\n(diverging)",
        fontsize=FS_BASE, ha="center", va="bottom", color=C_RED)
# k2 block 1 mm more right
ax.text(2019.62, k2 * 2018.5 + b2 - 0.0294,
        "k$_{2}$ = −4.17×10$^{-3}$ yr$^{-1}$\n(narrowing)",
        fontsize=FS_BASE, ha="center", va="top", color=C_GREEN)

ax.set_xlim(1992.5, 2026.8)
ax.set_ylim(0.085, 0.225)
ax.set_xticks(range(1995, 2026, 5))
ax.set_xlabel("Year")
ax.set_ylabel("Gini of pavement condition (PCI)")
panel_label(ax, "a", x=-0.11, y=1.05)

# ---- panel b: segment-level DID ----
axb = fig.add_subplot(gs_[0, 1])
cats = ["Treated", "Control"]
pre = [60.2, 60.1]
post = [81.5, 62.4]
# Groups centred on the axes centre (1.35), gap +3 mm (1.44 units =
# 10.26 mm at 7.12 mm/unit).
xpos = np.array([0.48, 2.22])
w = 0.30
b1_ = axb.bar(xpos - w / 2, pre, w, color=C_LIGHT, edgecolor=C_MID,
              linewidth=0.6, label="Pre (2010–13)")
b2_ = axb.bar(xpos + w / 2, post, w, color=C_BLUE, edgecolor=C_DARK,
              linewidth=0.6, label="Post (2019–25)")
for bars, vals in [(b1_, pre), (b2_, post)]:
    for bar, v in zip(bars, vals):
        xc = bar.get_x() + bar.get_width() / 2
        if v < 61:
            # pre labels above their bars, right-aligned clear of the tall
            # post bars
            xoff = -(w / 2 + 0.05) + 0.1405
            axb.text(xc + xoff, v + 1.5, f"{v:.1f}", ha="right",
                     va="bottom", fontsize=FS_BASE)
        else:  # post labels: centered above their bars
            xoff = 0.562 if v == 62.4 else 0.0  # 62.4 label +4 mm right
            axb.text(xc + xoff, v + 1.5, f"{v:.1f}", ha="center",
                     va="bottom", fontsize=FS_BASE)
# Arrow follows the Control post bar (2.37); DID
# block 2 mm lower (bottom 81.50 = the arrow top); legend upper right,
# anchor 1.095 so its text bottom (92.5) clears the DID block — the legend
# then floats at the panel-title height on the right, page height unchanged.
axb.annotate("", xy=(2.37, 81.5), xytext=(2.37, 62.4),
             arrowprops=dict(arrowstyle="<->", color=C_RED, lw=0.9))
axb.text(2.37, 81.50, "DID = +19.1\n(upper bound)", color=C_RED,
         fontsize=FS_BASE, ha="center", va="bottom")
axb.set_xlim(-1.1, 3.8)
# Centred under their groups (the old ha/offset
# push-out was for the pre-widening tight layout; now 3.8 mm apart)
axb.set_xticks(xpos)
axb.set_xticklabels(cats, fontsize=FS_BASE)
axb.set_ylim(0, 102)
axb.set_yticks([0, 25, 50, 75, 100])
axb.set_ylabel("Segment PCI (mean)")
axb.legend(loc="upper right", bbox_to_anchor=(1.0, 1.095), fontsize=6.5)
panel_label(axb, "b", x=-0.18, y=1.05)

# ---- panel c: income-stratified DID ----
axc = fig.add_subplot(gs_[0, 2])
dec = np.arange(1, 11)
axc.bar(dec, DID_BY_DEC, width=0.6, color=C_BLUE2, edgecolor="none", zorder=3)
axc.axhline(19.1, color=C_DARK, lw=0.8, ls=(0, (3, 2)), zorder=2)
axc.text(9.6, 27.5, "all-sample DID +19.1", fontsize=6.5, ha="right",
         va="bottom", color=C_DARK)
axc.set_xlim(0.4, 10.6)
axc.set_ylim(0, 32)
axc.set_xticks([1, 5, 10])
axc.set_xlabel("Income decile (1 = poorest)")
axc.set_ylabel("Income-stratified DID\n(PCI points)")
panel_label(axc, "c", x=-0.16, y=1.08)

save_all(fig, "Fig_5")

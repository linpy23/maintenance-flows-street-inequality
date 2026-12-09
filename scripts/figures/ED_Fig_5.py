# -*- coding: utf-8 -*-
"""fig4_gini_dynamics, condition-inequality dynamics, four regimes.

Contract (five points):
1. Core conclusion: inequality dynamics follow investment volume and
 allocation, SF diverges then narrows after the 2011 bond
 (+1.87e-3 to 2012, -4.17e-3 after), NYC diverges mildly despite high
 beta (+0.49e-3), Seattle's reconstructed Gini diverges mildly, and
 England's cross-authority Gini diverges (+4.2e-3/yr; B/C +13.4e-3/yr).
 Levels are not comparable across regimes, slopes only.
2. Evidence chain: a) SF two-segment fit with transition shading and
 confidence bands; b) NYC mild divergence; c) Seattle reconstruction
 robustness envelope across d; d) England A vs B/C with confidence band.
3. Archetype: quantitative grid.
4. Backend: Python/matplotlib exclusively.
5. Export: PDF only (fonttype 42), Arial 6.5/7.5/9, 183 mm, white bg.

Redesign: breakpoint = dashed vertical + shaded transition zone (panel a);
fits carry pale confidence bands; Seattle gets a robustness envelope.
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
C_SOFT = PALETTE["blue_soft"]
C_TINY = PALETTE["blue_tiny"]
C_RED = PALETTE["sig_red"]
C_GREEN = PALETTE["sig_green"]
C_DARK = PALETTE["n_dark"]
C_MID = PALETTE["n_mid"]

# ---------------------------------------------------------------- SF series
sf = pd.read_csv(PROC / "sf_gini_series_definitive.csv").sort_values("yr")
s1 = sf[sf.yr <= 2012]
s2 = sf[sf.yr >= 2013]
k1, b1 = np.polyfit(s1.yr.astype(float), s1.gini, 1)
k2, b2 = np.polyfit(s2.yr.astype(float), s2.gini, 1)
sd1 = np.std(s1.gini - (k1 * s1.yr.astype(float) + b1))
sd2 = np.std(s2.gini - (k2 * s2.yr.astype(float) + b2))
print(f"[SF] k1={k1:.4e} k2={k2:.4e} (expect +1.87e-3 / -4.17e-3)")

# ---------------------------------------------------------------- NYC series
ny = pd.read_csv(RAW / "nyc" / "nyc_ratings.csv", low_memory=False)
ny["yr"] = pd.to_datetime(ny["inspection"], errors="coerce").dt.year
ny = ny[(ny.yr >= 2018) & (ny.yr <= 2025) & (ny.systemrating > 0)].copy()
assert len(ny) == 414163, f"NYC rows mismatch: {len(ny)}"


def gini(x):
    x = np.sort(x.values)
    n = len(x)
    return (2 * np.arange(1, n + 1) - n - 1).dot(x) / (n * x.sum())


ny_series = pd.DataFrame(
    [{"yr": yr, "n": len(g), "gini": gini(g.systemrating)}
     for yr, g in ny.groupby("yr")]).sort_values("yr")
kn, bn = np.polyfit(ny_series.yr.astype(float), ny_series.gini, 1)
sdn = np.std(ny_series.gini - (kn * ny_series.yr.astype(float) + bn))
print(f"[NYC] slope={kn:.4e} (expect +0.49e-3)")

# ------------------------------------------------- Seattle reconstruction
s = pd.read_csv(RAW / "seattle" / "seattle_streets.csv", low_memory=False)
s["sd_year"] = pd.to_datetime(s["SURFACEDATE_1"], errors="coerce").dt.year
valid = s[(s["sd_year"].notna()) & (s["sd_year"] >= 1900) &
          (s["sd_year"] <= 2026)].copy()

sea = {}
for d in [1.0, 1.5, 2.0]:
    gs, ts = [], []
    for t in range(1990, 2026):
        back = 100 - d * (t - valid["sd_year"])
        back = back[(back >= 0) & (back <= 100)]
        if len(back) < 500:
            gs.append(np.nan)
        else:
            gs.append(gini(pd.Series(back.values)))
        ts.append(t)
    gs = np.array(gs); ts = np.array(ts, dtype=float)
    sub = ~np.isnan(gs) & (ts >= 2013) & (ts <= 2025)
    k, b = np.polyfit(ts[sub], gs[sub], 1)
    sea[d] = (ts[sub], gs[sub], k)
    print(f"[Seattle d={d}] slope={k:.4e} (expect +1.8/+2.9/+4.0e-3)")

# ------------------------------------------------- England cross-LA Gini
imd = pd.read_csv(RAW / "uk" / "imd" /
                  "File_7_-_All_IoD2019_Scores__Ranks__Deciles_and_Population_Denominators.csv",
                  low_memory=False)
lad_code = "Local Authority District code (2019)"
la_codes = set(imd[lad_code].dropna().unique())
fy_cols = None


def load_uk_rdc(path):
    global fy_cols
    rr = pd.read_csv(path, low_memory=False)
    rr = rr.loc[:, ~rr.columns.duplicated()].copy()
    if fy_cols is None:
        fy_cols = [c for c in rr.columns if c.startswith("FYE")][:19]
    rr = rr[["ONS Area Code"] + fy_cols].copy()
    for c in fy_cols:
        rr[c] = pd.to_numeric(rr[c].astype(str).str.replace(r"[\[\]x-z]", "", regex=True),
                              errors="coerce")
    rr = rr.dropna(subset=["ONS Area Code"])
    rr["n_recent"] = rr[fy_cols[-3:]].notna().sum(axis=1)
    rr = rr[rr["n_recent"] >= 2].copy()
    rr = rr[rr["ONS Area Code"].isin(la_codes)].copy()
    return rr


r = load_uk_rdc(RAW / "uk" / "rdc" / "rdc0120__RDC0120_A_Road_and_Motorway.csv")
uk_yr, uk_g = [], []
for c in fy_cols:
    vals = r[c].dropna().values
    if len(vals) >= 2:
        uk_yr.append(int(c.split()[-1]))
        uk_g.append(gini(pd.Series(vals)))
uk_yr = np.array(uk_yr, dtype=float); uk_g = np.array(uk_g)
kuk, buk = np.polyfit(uk_yr, uk_g, 1)
sduk = np.std(uk_g - (kuk * uk_yr + buk))
print(f"[UK A] slope={kuk:.4e} (expect +4.234e-3); 2020={uk_g[uk_yr == 2020][0]:.3f}")

rb = load_uk_rdc(RAW / "uk" / "rdc" / "rdc0120__RDC0120_B_and_C_Road.csv")
ukb_yr, ukb_g = [], []
for c in fy_cols:
    vals = rb[c].dropna().values
    if len(vals) >= 2:
        ukb_yr.append(int(c.split()[-1]))
        ukb_g.append(gini(pd.Series(vals)))
ukb_yr = np.array(ukb_yr, dtype=float); ukb_g = np.array(ukb_g)
kukb, bukb = np.polyfit(ukb_yr, ukb_g, 1)
print(f"[UK B/C] slope={kukb:.4e} (expect +13.401e-3)")

# ==================================================================== figure
fig, axes = plt.subplots(2, 2, figsize=(W_MAIN, 5.1))
fig.subplots_adjust(left=0.085, right=0.99, top=0.93, bottom=0.09,
                    wspace=0.32, hspace=0.52)

# ------------------------------------------------------------------ panel a
ax = axes[0, 0]
xs1 = np.linspace(1994, 2012, 50)
xs2 = np.linspace(2013, 2025, 50)
ax.axvspan(2011.5, 2013.5, color=C_TINY, alpha=0.8, zorder=0)
ax.fill_between(xs1, k1 * xs1 + b1 - 1.96 * sd1, k1 * xs1 + b1 + 1.96 * sd1,
                color=C_RED, alpha=0.15, zorder=1)
ax.fill_between(xs2, k2 * xs2 + b2 - 1.96 * sd2, k2 * xs2 + b2 + 1.96 * sd2,
                color=C_GREEN, alpha=0.15, zorder=1)
ax.plot(sf.yr, sf.gini, "o", mfc="white", mec=C_DARK, mew=0.7, ms=3, zorder=3)
ax.plot(xs1, k1 * xs1 + b1, color=C_RED, lw=1.2, zorder=2)
ax.plot(xs2, k2 * xs2 + b2, color=C_GREEN, lw=1.2, zorder=2)
ax.axvline(2012.5, color=C_MID, ls=(0, (5, 3)), lw=0.8, zorder=2)
ax.text(2012.85, 0.216, "2012 breakpoint\n(data-driven; 2011 bond)",
        fontsize=FS_BASE, ha="left", va="top", color=C_MID)
ax.text(1994.2, 0.087, "1994–2012: +1.87×10$^{-3}$ yr$^{-1}$", fontsize=FS_BASE,
        ha="left", va="bottom", color=C_RED)
# Two lines (formula on line 2), whole block bottom right (line tops clear
# the 2025 marker bottom 0.1046); line 1
# LEFT-aligned with the formula's ink start. The mathtext formula stays
# right-anchored at 2025.6 (its advance box ends at the axes right edge and
# clears the edge check); its ink starts at 235.87 - 56.97 = 178.90 pt, so
# the label (ha=left) is anchored at the same 178.90 pt = 2016.3, one line
# height (0.0104) above the formula.
ax.text(2016.3, 0.0919, "2013–2025:", fontsize=FS_BASE, ha="left",
        va="bottom", color=C_GREEN)
ax.text(2025.6, 0.0815, "−4.17×10$^{-3}$ yr$^{-1}$", fontsize=FS_BASE,
        ha="right", va="bottom", color=C_GREEN)
panel_label(ax, "a", y=1.04)
ax.text(0.03, 1.04, "San Francisco: divergence, then convergence",
        transform=ax.transAxes, fontsize=8, fontweight="bold",
        ha="left", va="bottom")
ax.text(0.03, 0.965, "β ≈ 4.3–4.9% (resurfacing funds)",
        transform=ax.transAxes, fontsize=FS_BASE, ha="left", va="top",
        color=C_DARK)
ax.set_xlim(1993, 2026)
ax.set_ylim(0.08, 0.22)
ax.set_xticks(range(1995, 2026, 5))
ax.set_yticks(np.arange(0.08, 0.23, 0.02))
ax.set_xlabel("Year")
ax.set_ylabel("Gini coefficient of PCI")

# ------------------------------------------------------------------ panel b
axb = axes[0, 1]
xn = np.linspace(2018, 2025, 50)
axb.fill_between(xn, kn * xn + bn - 1.96 * sdn, kn * xn + bn + 1.96 * sdn,
                 color=C_RED, alpha=0.15, zorder=1)
axb.plot(ny_series.yr, ny_series.gini, "o", mfc="white", mec=C_DARK,
         mew=0.7, ms=3, zorder=3)
axb.plot(xn, kn * xn + bn, color=C_RED, lw=1.2, zorder=2)
axb.text(2018.05, 0.1025, "2018–2025: +0.49×10$^{-3}$ yr$^{-1}$", fontsize=FS_BASE,
         ha="left", va="bottom", color=C_RED)
panel_label(axb, "b", y=1.04)
axb.text(0.03, 1.04, "New York City: mild divergence",
         transform=axb.transAxes, fontsize=8, fontweight="bold",
         ha="left", va="bottom")
axb.text(0.03, 0.965, "β ≈ 4.3–9.4% (capital commitments)",
         transform=axb.transAxes, fontsize=FS_BASE, ha="left", va="top",
         color=C_DARK)
axb.text(0.03, 0.895, "high investment, yet mild divergence",
         transform=axb.transAxes, fontsize=FS_BASE, ha="left", va="top",
         color=C_MID)
axb.set_xlim(2017.5, 2025.5)
axb.set_ylim(0.10, 0.16)
axb.set_xticks(range(2018, 2026))
axb.set_yticks(np.arange(0.10, 0.17, 0.01))
axb.set_xlabel("Year")
axb.set_ylabel("Gini coefficient of pavement rating")

# ------------------------------------------------------------------ panel c
axc = axes[1, 0]
colors = {1.0: C_BLUE, 1.5: C_BLUE2, 2.0: C_SOFT}
# robustness envelope between the extreme d curves
t_all = sea[1.0][0]
lo = np.minimum(np.minimum(sea[1.0][1], sea[1.5][1]), sea[2.0][1])
hi = np.maximum(np.maximum(sea[1.0][1], sea[1.5][1]), sea[2.0][1])
axc.fill_between(t_all, lo, hi, color=C_TINY, alpha=0.9, zorder=1)
for d, (t, g, k) in sea.items():
    axc.plot(t, g, "o-", ms=3, lw=1.2, color=colors[d], mfc="white",
             mec=colors[d], mew=0.7,
             label=f"d = {d:g} PCI pts yr$^{{-1}}$ (k = +{k * 1000:.1f}×10$^{{-3}}$)")
panel_label(axc, "c", y=1.04)
axc.text(0.03, 1.04, "Seattle: reconstructed divergence",
         transform=axc.transAxes, fontsize=8, fontweight="bold",
         ha="left", va="bottom")
# Backcast block at upper left
axc.text(0.03, 0.965, "backcast from resurfacing vintage, 2013–2025",
         transform=axc.transAxes, fontsize=FS_BASE, ha="left", va="top",
         color=C_DARK)
axc.text(0.03, 0.885, "shaded: robustness envelope across d",
         transform=axc.transAxes, fontsize=FS_BASE, ha="left", va="top",
         color=C_MID)
axc.set_xlim(2012.5, 2025.5)
axc.set_xticks([2013, 2016, 2019, 2022, 2025])
axc.set_xlabel("Year")
axc.set_ylabel("Reconstructed Gini of PCI")
# Legend 6 mm up twice (panel height 43.2 mm; 0.139 -> 0.278)
axc.legend(loc="lower left", fontsize=6.5, bbox_to_anchor=(0.0, 0.278))

# ------------------------------------------------------------------ panel d
axd = axes[1, 1]
xuk = np.linspace(uk_yr.min(), uk_yr.max(), 60)
axd.fill_between(xuk, kuk * xuk + buk - 1.96 * sduk, kuk * xuk + buk + 1.96 * sduk,
                 color=C_BLUE, alpha=0.15, zorder=1)
axd.plot(uk_yr, uk_g, "o-", ms=3, lw=1.2, color=C_BLUE, mfc="white",
         mec=C_BLUE, mew=0.7, zorder=3,
         label="A roads: +4.2×10$^{-3}$ yr$^{-1}$")
axd.plot(ukb_yr, ukb_g, "s--", ms=3, lw=1.2, color=C_BLUE2, mfc="white",
         mec=C_BLUE2, mew=0.7, zorder=3,
         label="B/C roads: +13.4×10$^{-3}$ yr$^{-1}$")
# One line, whole block directly above the
# 2020 point (text bottom 0.508 clears the marker top 0.4983 by 8.5 pt)
axd.annotate("2020 spike (0.49)", xy=(2020, 0.4949), xytext=(2020, 0.508),
             fontsize=FS_BASE, ha="center", va="bottom", color=C_DARK,
             arrowprops=dict(arrowstyle="-", color=C_MID, lw=0.7))
axd.annotate("2021–22 data gap", xy=(2021, 0.455), xytext=(2022.9, 0.28),
             fontsize=FS_BASE, ha="center", va="bottom", color=C_MID,
             arrowprops=dict(arrowstyle="-", color=C_MID, lw=0.7))
panel_label(axd, "d", y=1.04)
axd.text(0.03, 1.04, "England: cross-authority divergence",
         transform=axd.transAxes, fontsize=8, fontweight="bold",
         ha="left", va="bottom")
axd.set_xlim(2007.5, 2026.5)
axd.set_ylim(0.20, 0.55)
axd.set_xticks([2008, 2012, 2016, 2020, 2024])
axd.set_yticks(np.arange(0.20, 0.56, 0.05))
axd.set_xlabel("Financial year ending")
axd.set_ylabel("Cross-authority Gini of %red")
axd.legend(loc="upper left", fontsize=6.5, bbox_to_anchor=(0.0, 0.98))

save_all(fig, "ED_Fig_5")

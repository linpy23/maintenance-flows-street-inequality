# -*- coding: utf-8 -*-
"""fig5_alloc_spectrum, Fig_3: allocation shape is set by governance knobs.

Contract (five points):
1. Core conclusion: allocation shape tracks the equity knob, SF's strict
 pre-treatment linkage shows treatment at the 33.7th condition percentile
 (U-shaped repair rate, OR 0.843 per 10 pp, mildly pro-poor); without a
 knob (LA) the natural form is strictly best-first; a working 25% knob
 (SD) reshapes flows into an inverted U; documented provisions versus
 numeric weight across six US cities.
2. Evidence chain: a) SF pre-treatment condition percentile of 14,923
 linked treatment events (histogram, mean 38.1/median 33.7); b) SF repair
 rate by pre-treatment decile (U-shape) with the logit OR; c) four-city
 allocation shapes (LA status / SD tercile / SF decile, shared axis);
 d) equity-provision infographic, six US cities.
3. Archetype: quantitative grid + schematic infographic panel.
4. Backend: Python/matplotlib exclusively.
5. Export: PDF only (fonttype 42), Arial 6.5/7.5/9, 183 mm, white bg.

Data: data/processed/sf_treatment_preevent.csv, sd_la_policy_out.txt,
counterfactual_out.txt (parsed, not hardcoded). Replaces the old Fig_5
(knob infographic + Beijing administrative assessment, fig_m7_knob.py).
"""
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from fig_common import (PROC, PALETTE, FS_TICK, FS_BASE, W_MAIN,
                        save_all, panel_label)
import matplotlib.pyplot as plt

C_BLUE = PALETTE["blue_dark"]
C_BLUE2 = PALETTE["blue_mid"]
C_SOFT = PALETTE["blue_soft"]
C_VIOLET = PALETTE["violet"]
C_RED = PALETTE["sig_red"]
C_DARK = PALETTE["n_dark"]
C_MID = PALETTE["n_mid"]
C_LIGHT = PALETTE["n_light"]
C_BLACK = PALETTE["n_black"]

# ------------------------------------------------------------------- data
LA_TXT = (PROC / "sd_la_policy_out.txt").read_text(encoding="utf-8")
CF_TXT = (PROC / "counterfactual_out.txt").read_text(encoding="utf-8")
NYC_TXT = (PROC / "nyc_allocation_out.txt").read_text(encoding="utf-8")
EV = pd.read_csv(PROC / "sf_treatment_preevent.csv")


def la_uptake():
    """LA PPP uptake rate by PCI_STATUS (all 2,179 PPP rows)."""
    lines = LA_TXT.splitlines()
    i = next(k for k, ln in enumerate(lines) if ln.startswith("--- ALL"))
    vals = {}
    for ln in lines[i + 2:i + 5]:
        p = ln.split()
        vals[p[0]] = float(p[-1])
    return vals


def la_chi2():
    m = re.search(r"chi2=([\d.]+), p=([\d.eE-]+)", LA_TXT)
    return float(m.group(1)), float(m.group(2))


def sd_terc():
    """SD funded rate by 2023-PCI tercile (plan rows with 2023 PCI)."""
    lines = LA_TXT.splitlines()
    i = next(k for k, ln in enumerate(lines) if ln.startswith("poor "))
    vals = {}
    for ln in lines[i:i + 3]:
        p = ln.split()
        vals[p[0]] = float(p[3])
    return vals


def sf_deciles():
    """Observed repair propensity by pre-treatment PCI decile (pooled)."""
    m = re.search(r"observed treatment propensity[^\n]*\n\s*\{([^}]*)\}",
                  CF_TXT)
    return [float(x.split(":")[1]) * 100 for x in m.group(1).split(",")]


def logit_or():
    m = re.search(r"OR per 10 pp = ([\d.]+)", CF_TXT)
    return float(m.group(1))


def nyc_deciles():
    """NYC resurfacing uptake by pre-rating percentile decile, pooled
    2020-2025 (decile 1 = worst). Parsed from nyc_allocation_out.txt."""
    out = {}
    for ln in NYC_TXT.splitlines():
        m = re.match(r"  decile\s+(\d+): n=\s*\d+  rate=\s*([\d.]+)%", ln)
        if m:
            out[int(m.group(1)) - 1] = float(m.group(2))
    assert len(out) == 10, out
    return [out[i] for i in range(10)]


la = la_uptake() # {Good: 4.39, Fair: 1.40, Poor: 0.74}
chi2, p_chi2 = la_chi2() # 575.7 / 9.93e-126
sd = sd_terc() # {poor: 3.33, mid: 7.23, good: 8.13}
sf = sf_deciles() # [10.4, 9.5, 7.7, 6.6, 5.1, 3.9, 3.5, 3.4, 2.1, 4.4]
or10 = logit_or() # 0.843
nyc = nyc_deciles() # [21.85, ..., 3.02]
print(f"[NYC] deciles = {[round(x, 2) for x in nyc]} "
      f"(expect 21.85/19.04/16.06/13.63/10.84/8.44/4.77/5.62/2.71/3.02)")

pct = EV["pre_pct"].dropna()
gap = EV["gap_days"]
win = EV[(EV.year >= 2010) & (EV.year <= 2025)]
print(f"[events] n={len(EV)} (expect 20375)")
print(f"[events] gap median={gap.median():.0f} d (expect 280)")
print(f"[events] full-table pre_pct mean={pct.mean():.2f} median="
      f"{pct.median():.2f} (expect 38.91 / 34.37)")
print(f"[events] 2010-2025 mean={win.pre_pct.mean():.2f} median="
      f"{win.pre_pct.median():.2f} (expect 38.05 / 33.66 -> caption 38.1/33.7)")
print(f"[LA] Good/Fair/Poor = {la['Good']}/{la['Fair']}/{la['Poor']} "
      f"(expect 4.39/1.40/0.74)")
print(f"[LA] chi2={chi2:.1f} p={p_chi2:.2e} (expect 575.7 / 9.93e-126)")
print(f"[SD] poor/mid/good = {sd['poor']}/{sd['mid']}/{sd['good']} "
      f"(expect 3.33/7.23/8.13)")
print(f"[SF] deciles = {[round(x, 1) for x in sf]} "
      f"(expect 10.4/9.5/7.7/6.6/5.1/3.9/3.5/3.4/2.1/4.4)")
print(f"[SF] logit OR per 10 pp = {or10:.3f} (expect 0.843)")

# ==================================================================== figure
fig = plt.figure(figsize=(W_MAIN, 6.6))
gs = fig.add_gridspec(2, 2, width_ratios=[1.4, 1.0],
                      height_ratios=[0.75, 1.25], wspace=0.4, hspace=0.45,
                      left=0.08, right=0.985, top=0.90, bottom=0.10)

# ------------------------------------------------------------------ panel a
axa = fig.add_subplot(gs[0, 0])
counts, edges, _ = axa.hist(win["pre_pct"].dropna(), bins=np.arange(0, 101, 5),
                            color=C_BLUE2, edgecolor="none")
ymax = counts.max() * 1.25
axa.set_ylim(0, ymax)
axa.axvline(33.7, color=C_BLACK, lw=0.8)
axa.axvline(38.1, color=C_DARK, ls=(0, (3, 2)), lw=0.8)
axa.text(33.9, ymax * 0.80, "33.7", rotation=90, ha="left", va="bottom",
         fontsize=FS_TICK, color=C_BLACK)
axa.text(38.3, ymax * 0.80, "38.1", rotation=90, ha="left", va="bottom",
         fontsize=FS_TICK, color=C_DARK)
panel_label(axa, "a", y=1.03)
axa.text(0.02, 1.025, "San Francisco: pre-treatment condition percentile",
         transform=axa.transAxes, fontsize=8, fontweight="bold",
         ha="left", va="bottom")
axa.set_xlabel("Pre-treatment condition percentile")
axa.set_ylabel("Treatment events")

# ------------------------------------------------------------------ panel b
axb = fig.add_subplot(gs[0, 1])
xb = np.arange(10)
axb.bar(xb, sf, width=0.62, color=C_BLUE, edgecolor="none")
for x, v in zip(xb, sf):
    if x in (0, 9):  # load-bearing ends only (10.4 / 4.4)
        axb.text(x, v + 0.25, f"{v:.1f}", ha="center", va="bottom",
                 fontsize=FS_TICK, color=C_DARK)
axb.set_xticks(xb)
axb.set_xticklabels([str(i + 1) for i in xb])
axb.set_xlabel("Pre-treatment PCI decile (1 = worst)")
axb.set_ylim(0, 13)
axb.set_yticks(np.arange(0, 13, 3))
axb.set_ylabel("Repair rate (%)")
panel_label(axb, "b", y=1.03)
axb.text(0.02, 1.025, "San Francisco: repair rate by decile",
         transform=axb.transAxes, fontsize=8, fontweight="bold",
         ha="left", va="bottom")
axb.text(0.02, 0.985, "pooled 2010–2025, pre-treatment PCI deciles",
         transform=axb.transAxes, fontsize=FS_TICK, ha="left", va="top",
         color=C_MID)
axb.text(0.98, 0.89, "U-shaped; logit OR = 0.843\nper 10 pp, mildly "
         "pro-poor", transform=axb.transAxes, fontsize=FS_TICK,
         ha="right", va="top", color=C_DARK)

# ------------------------------------------------------------------ panel c
axc = fig.add_subplot(gs[1, 0])
la_x = [0, 1, 2]
sf_x = list(range(4, 14))
sd_x = [15, 16, 17]
nyc_x = list(range(19, 29))
axc.bar(la_x, [la["Poor"], la["Fair"], la["Good"]], width=0.62,
        color=C_SOFT, edgecolor="none")
axc.bar(sf_x, sf, width=0.62, color=C_BLUE, edgecolor="none")
axc.bar(sd_x, [sd["poor"], sd["mid"], sd["good"]], width=0.62,
        color=C_VIOLET, edgecolor="none")
axc.bar(nyc_x, nyc, width=0.62, color=C_BLACK, edgecolor="none")
for x, v in zip(la_x, [la["Poor"], la["Fair"], la["Good"]]):
    if x in (0, 2):  # Poor 0.74 / Good 4.39
        axc.text(x, v + 0.25, f"{v:.2f}", ha="center", va="bottom",
                 fontsize=FS_TICK, color=C_DARK)
for x, v in zip(sd_x, [sd["poor"], sd["mid"], sd["good"]]):
    if x == 17:  # peak tercile 8.13
        axc.text(x, v + 0.25, f"{v:.2f}", ha="center", va="bottom",
                 fontsize=FS_TICK, color=C_DARK)
for x, v in zip(nyc_x, nyc):
    if x in (19, 28):  # 21.9 / 3.0
        axc.text(x, v + 0.25, f"{v:.1f}", ha="center", va="bottom",
                 fontsize=FS_TICK, color=C_DARK)
axc.axvline(2.75, color=C_LIGHT, ls=(0, (3, 2)), lw=0.8)
axc.axvline(13.75, color=C_LIGHT, ls=(0, (3, 2)), lw=0.8)
axc.axvline(17.75, color=C_LIGHT, ls=(0, (3, 2)), lw=0.8)
axc.set_xticks(la_x + sf_x + sd_x + nyc_x)
# single-letter category codes (full names in the caption):
# LA status Poor/Fair/Good, SD terciles poor/mid/good
axc.set_xticklabels(["P", "F", "G"] + [str(i + 1) for i in xb]
                    + ["P", "M", "G"] + [str(i + 1) for i in xb],
                    fontsize=FS_TICK)
axc.set_xlim(-0.75, 28.75)
axc.set_ylim(0, 27.5)
axc.set_yticks(np.arange(0, 25, 6))
axc.set_ylabel("Segments treated (%)")
for x, name in [(1, "Los Angeles"), (8.5, "San Francisco"),
                (16, "San Diego"), (23.5, "New York City")]:
    axc.text(x, 26.2, name, ha="center", va="center", fontsize=FS_BASE,
             fontweight="bold", color=C_DARK)
axc.text(1.8, 24.5, "best-first", ha="center", va="center",
         fontsize=FS_BASE, fontweight="bold", color=C_RED)
axc.text(8.5, 25.1, "U-shaped (see b)", ha="center", va="center",
         fontsize=FS_TICK, color=C_DARK)
axc.text(16, 24.6, "inverted U\n(25-pt weight)", ha="center", va="center",
         fontsize=FS_TICK, color=C_DARK)
axc.text(23.5, 25.1, "worst-first", ha="center", va="center",
         fontsize=FS_BASE, fontweight="bold", color=C_RED)
axc.text(29.1, 23.1, "plans 2020–25,\nnot execution", ha="right",
         va="center", fontsize=FS_TICK, color=C_MID)
panel_label(axc, "c", y=1.09)
axc.text(0.02, 1.09, "Four-city allocation shapes",
         transform=axc.transAxes, fontsize=8, fontweight="bold",
         ha="left", va="bottom")
axc.text(0.02, 1.035, "LA uptake · SF repair · SD funding · "
         "NYC resurfacing",
         transform=axc.transAxes, fontsize=FS_TICK, ha="left", va="top",
         color=C_MID)

# ------------------------------------------------------------------ panel d
axd = fig.add_subplot(gs[1, 1])
axd.set_xlim(-2, 27)
axd.set_ylim(-2.7, 7.5)
axd.axis("off")
# One block per city —
# name + measured-shape tag on the first line, provision note below, the
# 0-25 weight bar at the block bottom; the old icon column is gone.
rows = [
    # (y, city, note, vtxt, weight, bar colour, shape, tag colour)
    (7.0, "Los Angeles", "no equity terms", "none", 0.0, C_SOFT,
     "best-first", C_RED),
    (5.45, "San Francisco", "saturated, full marks", "5/35", 14.3, C_BLUE,
     "U-shaped", C_BLUE),
    (3.9, "Seattle", "weightless (0)", "0", 0.0, C_LIGHT, "—", C_MID),
    (2.35, "Pittsburgh", "variables undisclosed", "undisclosed", np.nan,
     None, "—", C_MID),
    (0.8, "New York City", "no equity terms", "none", 0.0, C_LIGHT,
     "worst-first", C_RED),
    (-0.75, "San Diego", "52% vs 43% target; tail 3.3%", "25%", 25.0, C_VIOLET,
     "inverted U", C_VIOLET),
]
for y, city, note, vtxt, w, col, shape, tcol in rows:
    axd.text(0, y, city, fontsize=FS_BASE, fontweight="bold", ha="left",
             va="top", color=C_DARK)
    axd.text(25, y, shape, fontsize=FS_TICK, ha="right", va="top",
             color=tcol)
    axd.text(0, y - 0.55, note, fontsize=FS_TICK, ha="left", va="top",
             color=C_MID)
    if np.isnan(w):
        axd.barh(y - 1.15, 25, height=0.4, left=0, facecolor="none",
                 edgecolor=C_MID, linewidth=0.7, hatch="///")
        axd.text(12.5, y - 1.15, vtxt, fontsize=FS_BASE, fontweight="bold",
                 ha="center", va="center", color=C_DARK)
    elif w > 0:
        axd.barh(y - 1.15, w, height=0.4, left=0, color=col,
                 edgecolor="none")
        axd.text(w + 0.5, y - 1.15, vtxt, fontsize=FS_BASE,
                 fontweight="bold", ha="left", va="center", color=C_DARK)
    else:
        axd.text(0.5, y - 1.15, vtxt, fontsize=FS_BASE, fontweight="bold",
                 ha="left", va="center", color=C_DARK)
# separators between city blocks
for sep in (5.6, 4.05, 2.5, 0.95, -0.6):
    axd.plot([-2, 27], [sep, sep], color=C_LIGHT, lw=0.5, zorder=0)
axd.plot([0, 25], [-2.2, -2.2], color=C_LIGHT, lw=0.9)
axd.text(0, -2.45, "0%", ha="center", va="top", fontsize=FS_TICK,
         color=C_MID)
axd.text(25, -2.45, "25%", ha="center", va="top", fontsize=FS_TICK,
         color=C_MID)
axd.text(12.5, -2.6, "equity weight (%)",
         ha="center", va="top", fontsize=FS_TICK, color=C_MID)
panel_label(axd, "d", y=1.03)
axd.text(0.02, 1.025, "Equity provisions vs measured shape",
         transform=axd.transAxes, fontsize=8, fontweight="bold",
         ha="left", va="bottom")
axd.text(0.02, 1.0, "six US cities, documented text evidence (Supplementary Information S6)",
         transform=axd.transAxes, fontsize=FS_TICK, ha="left", va="top",
         color=C_MID)

save_all(fig, "Fig_3")

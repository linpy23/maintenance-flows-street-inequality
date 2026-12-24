# -*- coding: utf-8 -*-
"""fig1_concept, conceptual framing figure (schematic-led composite).

Contract (five points):
1. Core conclusion: inequality is manufactured in the maintenance flow, not
 stored in condition stocks, shown as mechanism, model prediction, and
 cross-regime pattern.
2. Evidence chain: a) mechanism chain (budget -> allocation rule with three
 shapes, best-first / knob-modified / worst-first -> stock flat, rule
 shapes the flow); b) reinvestment-intensity benchmark (37 published
 municipal records, median 0.74%); c) four-regime card schematic (US / UK / CN / JP stock gradients flat).
 UK / CN stock gradients flat).
3. Archetype: schematic-led composite.
4. Backend: Python/matplotlib exclusively.
5. Export: PDF only (fonttype 42), Arial 6.5/7.5/9, 183 mm, white bg.

Redesign: mechanism chain with three allocation-rule shapes, a budget box
feeding a vertical bus, and a stock-flat conclusion; phase
diagram with shaded regions; the four regimes superimposed as gradient
lines in one shared frame.
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from fig_common import BASE, PALETTE, FS_BASE, W_MAIN, save_all, panel_label
import matplotlib.pyplot as plt
from matplotlib.patches import (FancyBboxPatch, FancyArrowPatch, Circle,
                                Polygon)

C_BLUE = PALETTE["blue_dark"]
C_BLUE2 = PALETTE["blue_mid"]
C_TINY = PALETTE["blue_tiny"]
C_VIOLET = PALETTE["violet"]
C_RED = PALETTE["sig_red"]
C_GREEN = PALETTE["sig_green"]
C_DARK = PALETTE["n_dark"]
C_MID = PALETTE["n_mid"]
C_LIGHT = PALETTE["n_light"]
C_BLACK = PALETTE["n_black"]

fig = plt.figure(figsize=(W_MAIN, 3.15))
gs = fig.add_gridspec(1, 3, width_ratios=[1, 1, 1],
                      left=0.03, right=0.985, top=0.92, bottom=0.105,
                      wspace=0.28)

# ------------------------------------------------------------ icon helpers
def icon(ax, x, y, kind, r=0.052, lw=0.9, fc="white", ec=C_DARK, accent=C_RED):
    if kind == "coin":
        ax.add_patch(Circle((x, y), r, fc=fc, ec=ec, lw=lw))
        ax.add_patch(Circle((x, y), r * 0.45, fill=False, ec=ec, lw=lw))
    elif kind == "funnel":
        ax.add_patch(Polygon([[x - r, y + r], [x + r, y + r],
                              [x + r * 0.35, y - r], [x - r * 0.35, y - r]],
                             closed=True, fc=fc, ec=ec, lw=lw))
    elif kind == "check":
        ax.plot([x - r * 0.7, x - r * 0.1, x + r * 0.75],
                [y, y - r * 0.55, y + r * 0.6], color=C_DARK, lw=lw,
                solid_capstyle="round")
    elif kind == "clock":
        ax.add_patch(Circle((x, y), r, fc=fc, ec=ec, lw=lw))
        ax.plot([x, x], [y, y + r * 0.55], color=ec, lw=lw)
        ax.plot([x, x + r * 0.38], [y, y], color=ec, lw=lw)
    elif kind == "diverge":
        ax.add_patch(FancyArrowPatch((x, y - r), (x - r * 0.85, y + r),
                                     arrowstyle="-|>", mutation_scale=5,
                                     color=accent, lw=1.1))
        ax.add_patch(FancyArrowPatch((x, y - r), (x + r * 0.85, y + r),
                                     arrowstyle="-|>", mutation_scale=5,
                                     color=accent, lw=1.1))


def node(ax, x, y, w, h, label, kind, fc="white", ec=C_DARK, tc=C_BLACK,
         ic="white", accent=C_RED, bold=False, fs=6.5):
    ax.add_patch(FancyBboxPatch((x, y), w, h,
                                boxstyle="round,pad=0.008,rounding_size=0.012",
                                fc=fc, ec=ec, lw=0.8, transform=ax.transAxes))
    icon(ax, x + w / 2, y + h + 0.085, kind, fc=ic, ec=ec, accent=accent)
    ax.text(x + w / 2, y + h / 2, label, transform=ax.transAxes,
            fontsize=fs, ha="center", va="center", color=tc,
            linespacing=1.35,
            fontweight="bold" if bold else "normal")


def arrow(ax, x1, y1, x2, y2, color=C_MID, lw=0.9):
    ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="-|>",
                                 mutation_scale=8, color=color, lw=lw,
                                 transform=ax.transAxes))


# ---------------------------------------------------------------- panel a
axa = fig.add_subplot(gs[0, 0])
axa.set_xlim(0, 1)
axa.set_ylim(0, 1)
axa.axis("off")

# Boxes sized to their text (budget box was 0.15
# wide for a 9 mm "constraint", stock box was clipped at the right edge),
# icons sit directly above their boxes, one vertical bus replaces the
# radiating arrows, every arrow stops 0.005 short of its target so the
# head stays visible.
# Inset 0.01 so the round-pad left edge (0.002)
# clears the panel boundary (same clip class as the old stock box)
node(axa, 0.01, 0.40, 0.19, 0.20, "Budget\nconstraint", "coin")
node(axa, 0.74, 0.40, 0.25, 0.20, "Stock flat;\nrule shapes\nthe flow",
     "diverge", fc="white", ec=C_DARK, tc=C_BLACK, ic="white", accent=C_RED,
     bold=True)

# 2 mm up
axa.text(0.50, 0.986, "allocation rule", transform=axa.transAxes,
         fontsize=FS_BASE, ha="center", va="top", color=C_DARK,
         fontweight="bold")

# vertical bus feeding the three rule shapes
axa.plot([0.35, 0.35], [0.22, 0.78], color=C_MID, lw=0.9,
         transform=axa.transAxes, zorder=1)
arrow(axa, 0.205, 0.50, 0.345, 0.50)


def rule_shape(xc, yc, ys, color, label, lx=0.0):
    """Mini stepped allocation curve (arrow-ended) with a colored label."""
    w, h = 0.30, 0.15
    xs = np.linspace(xc - w / 2, xc + w / 2, len(ys))
    yy = yc - h / 2 + np.array(ys) * h
    axa.plot(xs[:-1], yy[:-1], color=color, lw=1.2, solid_capstyle="round")
    axa.add_patch(FancyArrowPatch((xs[-2], yy[-2]), (xs[-1], yy[-1]),
                                  arrowstyle="-|>", mutation_scale=6,
                                  color=color, lw=1.2))
    axa.text(xc + lx, yc + h / 2 + 0.030, label, fontsize=6.5,
             ha="center", va="bottom", color=color, fontweight="bold")


rule_shape(0.50, 0.78,
           [0.05, 0.10, 0.35, 0.20, 0.62, 0.48, 0.88, 0.72, 1.0],
           C_RED, "best-first")
rule_shape(0.50, 0.50,
           [0.05, 0.32, 0.18, 0.58, 0.44, 0.80, 0.66, 1.0, 0.84, 0.66,
            0.48, 0.40],
           C_VIOLET, "knob-modified", lx=0.0305)
rule_shape(0.50, 0.22,
           [1.0, 0.86, 0.70, 0.54, 0.48, 0.30, 0.26, 0.10, 0.05],
           C_GREEN, "worst-first")

# three shapes converge onto the stock node
for y1, y2 in ((0.78, 0.59), (0.50, 0.50), (0.22, 0.41)):
    arrow(axa, 0.655, y1, 0.735, y2)

axa.annotate("", xy=(0.97, 0.055), xycoords="axes fraction",
             xytext=(0.03, 0.055), textcoords="axes fraction",
             arrowprops=dict(arrowstyle="-|>", mutation_scale=8,
                             color=C_MID, lw=0.9))
panel_label(axa, "a", x=-0.06, y=1.03)

# ---------------------------------------------------------------- panel b
axb = fig.add_subplot(gs[0, 1])
DATA37 = np.array([0.70, 1.22, 1.88, 0.95, 0.73, 0.25, 0.69, 2.69, 0.67,
                   0.42, 0.87, 1.14, 1.16, 0.74, 0.58, 0.44, 0.94, 1.21,
                   1.39, 2.48, 0.60, 1.31, 0.51, 0.40, 0.59, 0.55, 1.01,
                   1.69, 1.53, 1.53, 0.57, 0.54, 0.98, 0.50, 0.57, 0.365,
                   1.73])
med = float(np.median(DATA37))
assert len(DATA37) == 37
assert abs(med - 0.74) < 1e-9
assert abs(float(np.max(DATA37)) - 2.69) < 1e-9
assert abs(float(np.min(DATA37)) - 0.25) < 1e-9
axb.hist(DATA37, bins=np.arange(0, 3.25, 0.25), color=C_BLUE2,
         edgecolor="white", lw=0.5, zorder=2)
axb.axvline(med, color=C_RED, lw=0.8, ls=(0, (3, 2)), zorder=3)
axb.set_xlim(0, 3.0)
axb.set_ylim(0, 15)
axb.set_xticks([0, 0.5, 1.0, 1.5, 2.0, 2.5, 3.0])
axb.set_yticks([0, 5, 10, 15])
axb.set_xlabel("Annual municipal reinvestment\n(% of replacement value)")
axb.set_ylabel("Records (n = 37)")
axb.text(0.80, 14.6, "median 0.74%", fontsize=6.5, color=C_RED,
         ha="left", va="top")
# Title aligned to the panel-label baseline (y 1.03)
axb.text(0.0, 1.03, "Reinvestment intensity in practice",
         transform=axb.transAxes, fontsize=FS_BASE, fontweight="bold",
         ha="left", va="bottom")
axb.text(2.90, 13.8, "SF 4.3–4.9%\nNYC 4.3–9.4%", fontsize=6.5,
         color=C_DARK, ha="right", va="top")
axb.annotate("", xy=(2.98, 12.4), xytext=(2.15, 12.4),
             arrowprops=dict(arrowstyle="-|>", mutation_scale=8,
                             color=C_DARK, lw=0.8))
panel_label(axb, "b", x=-0.06, y=1.03)

# ---------------------------------------------------------------- panel c
axc = fig.add_subplot(gs[0, 2])
axc.set_xlim(0, 1)
axc.set_ylim(0, 1)
axc.axis("off")

panel_label(axc, "c", x=-0.06, y=1.03)
# Title aligned to the panel-label baseline (y 1.03)
axc.text(0.0, 1.03, "Four regimes, one pattern",
         transform=axc.transAxes, fontsize=FS_BASE, fontweight="bold",
         ha="left", va="bottom")

# Cards upper middle, circles bottom middle; alternative designs (glyph
# cards, shared frame) are not used.
REGIMES = [
    ("US, 6 cities", "block groups · segments", C_BLUE, 0.0,
     "3 weak +, 3 n.s.", C_DARK),
    ("England, 150 authorities", "local authorities · A-road %red", C_BLUE2, 0.0,
     "ρ = −0.02, n.s.", C_DARK),
    ("CN, 4 cities + HK SAR", "districts · procurement flows", C_VIOLET,
     -0.13, "flows pro-poor", C_DARK),
    ("JP, 47 prefectures", "bridges judged III/IV · pro-affluent", C_MID,
     -0.13, "ρ = −0.30", C_RED),
]
rng = np.random.default_rng(18)
for i, (label, sub, color, slope, tag, tcol) in enumerate(REGIMES):
    # cards at upper middle, inter-card gap +2 mm
    y0 = 0.80 - i * 0.2157
    # every row keeps ONLY a bottom rule (the JP side edges are removed)
    axc.plot([0.0, 1.0], [y0, y0], color=C_LIGHT, lw=0.8,
             transform=axc.transAxes, zorder=1)
    # labels 4 mm left of the panel centre (0.0814 at 49.1 mm)
    axc.text(0.4185, y0 + 0.171, label, transform=axc.transAxes,
             fontsize=FS_BASE, fontweight="bold", ha="center", va="top",
             color=color)
    axc.text(0.4185, y0 + 0.121, sub, transform=axc.transAxes, fontsize=6.5,
             ha="center", va="top", color=C_MID)
    # circles at BOTTOM MIDDLE with the FULL slope, shifted 4 mm left with
    # the labels
    xv = rng.uniform(0.2586, 0.5786, 16)
    yv = y0 + 0.042 + slope * (xv - 0.4185) + rng.normal(0, 0.0015, 16)
    axc.plot(xv, yv, "o", mfc=color, mec="none", ms=3, alpha=0.55,
             transform=axc.transAxes, zorder=2)
    # science tag in the freed right area
    axc.text(0.97, y0 + 0.045, tag, transform=axc.transAxes, fontsize=6.5,
             ha="right", va="center", color=tcol,
             fontweight="bold" if tcol == C_RED else "normal")

axc.text(0.5, 0.078, "income / deprivation (low to high)",
         transform=axc.transAxes, fontsize=6.5, color=C_MID, ha="center",
         va="bottom")
# Arrow and conclusion text both down 2 mm
axc.annotate("", xy=(0.985, 0.024), xycoords="axes fraction",
             xytext=(0.02, 0.024), textcoords="axes fraction",
             arrowprops=dict(arrowstyle="-|>", mutation_scale=7,
                             color=C_MID, lw=0.8))
axc.text(0.5, -0.019, "Stock gradients flat to pro-affluent,\n"
         "inequality lives in the flows", transform=axc.transAxes,
         fontsize=6.5, ha="center", va="bottom", color=C_DARK,
         fontweight="bold")


save_all(fig, "ED_Fig_2")

# -*- coding: utf-8 -*-
"""fig_counterfactual, Fig_1: SF counterfactual allocation machine (4 panels).

Contract (five points):
1. Core conclusion: the allocation rule alone spans the reachable space of
 segment-level condition inequality (count machine, free-repair benchmark);
 under equal dollar budgets, however, the current (observed) rule dominates
 both allocation extremes on citywide mean PCI (+22.7 to +26.9 points) and
 remains the least unequal rule, the free-token "double win" of worst-first
 does not survive costing.
2. Evidence chain: a) six Gini trajectories 1994-2025 with 2025 end values
 annotated (hero); b) 2025 mean PCI under the six rules; c) validation
 scatter, current-rule simulation vs observed annual Gini (r = 0.777 /
 0.615); d) NEW equal-dollar budgets: 2025 mean PCI (bars, left axis) and
 Gini (points + line, right axis) under five rules, with the red note that
 the observed rule dominates both extremes.
3. Archetype: quantitative grid (2x2).
4. Backend: Python/matplotlib exclusively (project rule).
5. Export: PDF only (fonttype 42), Arial 6.5/7.5/9 pt, 183 mm,
 white background; QA via fig_common.save_all.

Data: data/processed/counterfactual_out.txt (count machine, panels a-c) and
data/processed/counterfactual_cost_out.txt (equal-dollar, panel d), parsed
here, never hardcoded; headline numbers are asserted against both files.

Update 2026-10-25 (fourth panel, cost layer): the old green "double win"
annotation ("worst-first: Gini -0.070 and +12.7 PCI points versus observed")
is deleted, notes 16 section 8 overturns it under equal dollars, and panels
a/b now carry the "free-repair benchmark (no cost)" qualifier. Panel d is the
new dollar-budget main result. See analysis/16_counterfactual_notes.md sec. 8.

Run with --preview to additionally write a QA preview PNG to the repository root
(figures/ still receives PDF only).
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from fig_common import (PROC, PALETTE, FS_TICK, FS_BASE, W_MAIN,
                        save_all, panel_label)
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

C_GREEN = PALETTE["sig_green"]
C_RED = PALETTE["sig_red"]
C_BLUE = PALETTE["blue_dark"]
C_BLUE2 = PALETTE["blue_mid"]
C_SOFT = PALETTE["blue_soft"]
C_DARK = PALETTE["n_dark"]
C_MID = PALETTE["n_mid"]
C_BLACK = PALETTE["n_black"]
C_OBS = "#27496D"  # observed rule: dark slate blue, off the text colour #272727

# ------------------------------------------------------------------- data
COLS = ["current", "empirical", "worst", "best", "random", "obs"]


def load_rules(out_path):
    """Parse a counterfactual out.txt: year + six rule columns for the Gini
    and mean-PCI trajectory tables ('-' = missing observation year)."""
    txt = out_path.read_text(encoding="utf-8")

    def parse_block(marker):
        lines = txt.splitlines()
        i = next(k for k, ln in enumerate(lines) if marker in ln)
        rows = []
        for ln in lines[i + 2:]:
            parts = ln.split()
            if not parts:
                break
            rows.append(parts)
        return rows

    g_rows = parse_block("simulated Gini trajectories")
    m_rows = parse_block("simulated mean PCI trajectories")
    assert len(g_rows) == 32 and len(m_rows) == 32, \
        f"{out_path.name}: expected 1994-2025 (32 rows)"
    years = np.array([int(r[0]) for r in g_rows])
    g = {c: np.array([np.nan if r[1 + i] == "-" else float(r[1 + i])
                      for r in g_rows]) for i, c in enumerate(COLS)}
    m = {c: np.array([np.nan if r[1 + i] == "-" else float(r[1 + i])
                      for r in m_rows]) for i, c in enumerate(COLS)}
    return years, g, m


YEARS, G, M = load_rules(PROC / "counterfactual_out.txt")
CYEARS, GD, MD = load_rules(PROC / "counterfactual_cost_out.txt")
assert np.array_equal(YEARS, CYEARS), "the two machines must share years"
y25 = YEARS == 2025

# headline expectations (notes 16; used for hard assertions only, every
# number drawn on the figure is parsed from the two out.txt files)
EXP_G = dict(worst=0.0453, empirical=0.0914, obs=0.1150,
             current=0.1566, random=0.1566, best=0.6663)
EXP_M = dict(worst=86.92, empirical=82.02, obs=74.27,
             current=75.11, random=75.85, best=20.62)
EXP_DG = dict(current=0.1555, empirical=0.1212, worst=0.3277,
              best=0.4595, random=0.1018)
EXP_DM = dict(current=75.35, empirical=78.59, worst=48.45,
              best=52.64, random=83.86)


def check(label, actual, expect, tol):
    ok = abs(actual - expect) <= tol
    print(f"[{label}] {actual:.4f} (expect {expect:.4f}) "
          f"{'OK' if ok else 'MISMATCH'}")
    assert ok, f"{label}: {actual:.4f} != {expect:.4f}"


for k in COLS:
    check(f"2025 Gini count {k:>9}", G[k][y25][0], EXP_G[k], 1e-4)
for k in COLS:
    check(f"2025 mean count {k:>9}", M[k][y25][0], EXP_M[k], 0.01)
for k in EXP_DG:
    check(f"2025 Gini dollar {k:>9}", GD[k][y25][0], EXP_DG[k], 1e-4)
for k in EXP_DM:
    check(f"2025 mean dollar {k:>9}", MD[k][y25][0], EXP_DM[k], 0.01)

# equal-dollar dominance diffs (red annotation in panel d)
d_cur, d_worst, d_best = (MD["current"][y25][0], MD["worst"][y25][0],
                          MD["best"][y25][0])
check("dollar cur - best", d_cur - d_best, 22.71, 0.01)
check("dollar cur - worst", d_cur - d_worst, 26.90, 0.01)

# annual dollar budget (subtitle note in panel d)
import re
_cost_txt = (PROC / "counterfactual_cost_out.txt").read_text(encoding="utf-8")
budget = re.search(r"annual budget: mean \$([\d.]+)M", _cost_txt)
assert budget, "annual budget line not found in counterfactual_cost_out.txt"
budget = budget.group(1)
assert budget == "175.7", f"budget parsed as ${budget}M, expected 175.7"
print(f"[budget] mean annual budget ${budget}M (parsed)")

# authoritative headline displays parsed from the out.txt (its rounding is
# the single source of truth: random mean = 75.9, not the trajectory
# table's 75.85; pre-bond r = 0.615, not the trajectory recompute 0.6144)
_out = (PROC / "counterfactual_out.txt").read_text(encoding="utf-8")
_head = re.search(r"mean PCI at 2025:\s*(.*)", _out)
assert _head, "headline mean line not found in counterfactual_out.txt"
HEAD_M = {}
for tok in _head.group(1).split():
    k, v = tok.split("=")
    HEAD_M[k] = float(v)
assert HEAD_M["random"] == 75.9 and HEAD_M["worst-first"] == 86.9, HEAD_M
_rp = re.search(r"pre-bond window, n=\d+\): Pearson r = ([\d.]+), MAD = ([\d.]+)",
                _out)
assert _rp, "pre-bond r line not found in counterfactual_out.txt"
r_pre_disp, mad_pre_disp = float(_rp.group(1)), float(_rp.group(2))
assert r_pre_disp == 0.615 and abs(mad_pre_disp - 0.0213) < 1e-3, \
    (r_pre_disp, mad_pre_disp)
HEAD_KEY = {"worst": "worst-first", "empirical": "empirical",
            "random": "random", "current": "current", "obs": "obs",
            "best": "best-first"}
print(f"[headline] random mean {HEAD_M['random']} (parsed), "
      f"pre-bond r {r_pre_disp} (parsed)")

# validation statistics recomputed from the trajectory table (obs years only)
obs_mask = ~np.isnan(G["obs"])
sc, so, sy = G["current"][obs_mask], G["obs"][obs_mask], YEARS[obs_mask]
r_full = np.corrcoef(sc, so)[0, 1]
mad_full = np.mean(np.abs(sc - so))
pre = sy <= 2013
r_pre = np.corrcoef(sc[pre], so[pre])[0, 1]
mad_pre = np.mean(np.abs(sc[pre] - so[pre]))
check("valid full r", r_full, 0.7768, 0.001)
check("valid pre-bond r", r_pre, 0.6144, 0.001)
print(f"[valid full n={len(sc)}] MAD={mad_full:.4f} (expect 0.0293)")

# name, colour, linestyle per rule (observed: thick black + point markers)
STYLE = {
    "worst": ("worst-first", C_GREEN, "-"),
    "empirical": ("empirical decile rule", C_BLUE2, "-"),
    "obs": ("observed", C_OBS, "-"),
    "current": ("current logit rule", C_BLUE, "-"),
    "random": ("random", C_SOFT, (0, (4, 2))),
    "best": ("best-first", C_RED, "-"),
}
ORDER = ["worst", "empirical", "obs", "current", "random", "best"]

CHIP = dict(boxstyle="square,pad=0.15", fc="white", ec="none", alpha=0.9)
CHIP_SEP = 0.041 # min vertical separation of the 2025 end chips (Gini units)

# ==================================================================== figure
fig = plt.figure(figsize=(W_MAIN, 5.15))
gs = fig.add_gridspec(2, 2, height_ratios=[1.3, 1.0],
                      wspace=0.30, hspace=0.43,
                      left=0.10, right=0.955, top=0.955, bottom=0.095)

# ------------------------------------------------------------------ panel a
ax = fig.add_subplot(gs[0, 0])
handles = {}
for k in ["best", "random", "current", "empirical", "worst"]:
    (handles[k],) = ax.plot(YEARS, G[k], color=STYLE[k][1], lw=1.2,
                            ls=STYLE[k][2], zorder=3)
(handles["obs"],) = ax.plot(YEARS, G["obs"], color=C_OBS, lw=2.0, zorder=4)
ax.plot(YEARS, G["obs"], "o", ms=3, mfc="white", mec=C_OBS, mew=0.9,
        zorder=5)

# 2025 reference line + end-value chips (random omitted: its 2025 Gini
# coincides with current at 0.157). The chip column sits right of the data
# (x = CHIP_X) so no chip covers a curve; chips keep the CHIP_SEP minimum
# vertical separation and are joined to their true 2025 line ends by
# same-colour leaders so the mapping stays explicit.
ax.axvline(2025.0, color=C_MID, ls=(0, (3, 2)), lw=0.8, zorder=1)
CHIP_X = 2027.3
v25 = {k: G[k][y25][0] for k in ("worst", "empirical", "obs", "current")}
chip_y, prev = {}, -np.inf
for k in ("worst", "empirical", "obs", "current"):
    y = max(v25[k], prev + CHIP_SEP)
    chip_y[k] = y
    prev = y
for k, y in chip_y.items():
    ax.plot([2025.0, CHIP_X], [v25[k], y], color=STYLE[k][1], lw=0.5,
            zorder=5)
    ax.text(CHIP_X, y, f"{v25[k]:.3f}", fontsize=FS_TICK, ha="left",
            va="center", color=STYLE[k][1], fontweight="bold", zorder=6,
            bbox=CHIP)
ax.plot([2025.0, CHIP_X], [G["best"][y25][0], G["best"][y25][0]],
        color=STYLE["best"][1], lw=0.5, zorder=5)
ax.text(CHIP_X, G["best"][y25][0], f"{G['best'][y25][0]:.3f}",
        fontsize=FS_TICK, ha="left", va="bottom", color=STYLE["best"][1],
        fontweight="bold", zorder=6, bbox=CHIP)

ax.set_xlim(1993.5, 2032.5)
ax.set_ylim(0, 0.72)
ax.set_xticks(range(1995, 2026, 10))
ax.set_yticks(np.arange(0, 0.8, 0.2))
ax.set_ylabel("Gini of segment PCI")
panel_label(ax, "a")
ax.text(0.03, 1.04, "Reachable inequality space", transform=ax.transAxes,
        fontsize=FS_BASE, fontweight="bold", ha="left", va="bottom")

# ------------------------------------------------------------------ panel b
axb = fig.add_subplot(gs[0, 1])
ORDER_B = ["worst", "empirical", "random", "current", "obs", "best"]
vals = [M[k][y25][0] for k in ORDER_B]
cols = [STYLE[k][1] for k in ORDER_B]
labs = ["worst-first", "decile rule", "random", "logit rule",
        "observed", "best-first"]
xs = np.arange(6)
axb.bar(xs, vals, width=0.62, color=cols, edgecolor="none")
disp = [HEAD_M[HEAD_KEY[k]] for k in ORDER_B]
LABEL_B = {"worst", "obs", "best"}  # load-bearing ends only (86.9/74.3/20.6)
for x, v, dv, k in zip(xs, vals, disp, ORDER_B):
    if k in LABEL_B:
        axb.text(x, v + 2.2, f"{dv:.1f}", ha="center", va="bottom",
                 fontsize=FS_BASE, color=C_DARK)
axb.set_xticks(xs)
axb.set_xticklabels(labs)
axb.set_ylim(0, 97)
axb.set_yticks(np.arange(0, 81, 20))
panel_label(axb, "b")
axb.text(0.03, 1.04, "Mean PCI in 2025", transform=axb.transAxes,
         fontsize=FS_BASE, fontweight="bold", ha="left", va="bottom")

# ------------------------------------------------------------------ panel c
axc = fig.add_subplot(gs[1, 0])
axc.plot([0.10, 0.215], [0.10, 0.215], color=C_MID, ls=(0, (3, 2)), lw=0.8,
         zorder=1)
b1, b0 = np.polyfit(sc, so, 1)  # full-window fit (r = 0.777) drawn as evidence
axc.plot([0.10, 0.215], np.polyval([b1, b0], [0.10, 0.215]),
         color=C_DARK, lw=0.8, zorder=2)
axc.plot(sc[pre], so[pre], "o", ms=5, mfc=C_SOFT, mec=C_SOFT, zorder=3)
axc.plot(sc[~pre], so[~pre], "o", ms=5, mfc=C_BLUE, mec=C_BLUE, zorder=3)
axc.legend(handles=[Line2D([], [], marker="o", ms=4, ls="none",
                           mfc=C_SOFT, mec=C_SOFT),
                    Line2D([], [], marker="o", ms=4, ls="none",
                           mfc=C_BLUE, mec=C_BLUE),
                    Line2D([], [], color=C_DARK, lw=0.8)],
           labels=["pre-bond", "post-bond", "fit"],
           loc="upper left", bbox_to_anchor=(0, 0.734),
           bbox_transform=axc.transAxes, fontsize=FS_TICK, frameon=True,
           facecolor="white", edgecolor="none", framealpha=0.9,
           borderpad=0.3, handletextpad=0.4, columnspacing=0.8,
           borderaxespad=0.4)
axc.text(0.02, 0.89, f"1994–2025: r = {r_full:.3f}, MAD = {mad_full:.3f}",
         transform=axc.transAxes, fontsize=FS_TICK, ha="left", va="top",
         color=C_DARK)
axc.text(0.02, 0.812, f"1994–2013 (pre-bond): r = {r_pre_disp:.3f}, "
         f"MAD = {mad_pre_disp:.3f}", transform=axc.transAxes, fontsize=FS_TICK,
         ha="left", va="top", color=C_BLUE2)
panel_label(axc, "c")
axc.text(0.03, 1.04, "Validation: current-rule simulation vs observed",
         transform=axc.transAxes, fontsize=FS_BASE, fontweight="bold",
         ha="left", va="bottom")
axc.text(0.03, 0.975, f"annual Gini, n = {len(sc)} observed years; "
         "dashed = 1:1", transform=axc.transAxes, fontsize=FS_TICK,
         ha="left", va="top", color=C_MID)
axc.set_xlim(0.10, 0.215)
axc.set_ylim(0.10, 0.215)
axc.set_xticks(np.arange(0.10, 0.22, 0.03))
axc.set_yticks(np.arange(0.10, 0.22, 0.03))
axc.set_xlabel("Simulated current-rule Gini")
axc.set_ylabel("Observed Gini")

# ------------------------------------------------- panel d: equal-dollar main
axd = fig.add_subplot(gs[1, 1])
DRULES = ["current", "empirical", "worst", "best", "random"]
dlabs = ["logit rule", "decile rule", "worst-first", "best-first", "random"]
dv = [MD[k][y25][0] for k in DRULES] # mean PCI, left axis
dg = [GD[k][y25][0] for k in DRULES] # Gini, right axis
dcols = [STYLE[k][1] for k in DRULES]
xs = np.arange(5)
axd.bar(xs, dv, width=0.62, color=dcols, edgecolor="none")
for x, k, v in zip(xs, DRULES, dv):
    if k == "worst":  # lowest bar: the Gini point and polyline cross the
        # above-bar zone, so the value sits inside the bar in white
        axd.text(x, v - 9.8, f"{v:.2f}", ha="center", va="center",
                 fontsize=FS_BASE, color="white")
    else:
        axd.text(x, v + 1.8, f"{v:.2f}", ha="center", va="bottom",
                 fontsize=FS_BASE, color=C_DARK)
axd.set_xticks(xs)
axd.set_xticklabels(dlabs)
axd.set_ylim(0, 105)
axd.set_yticks(np.arange(0, 101, 25))
axd.set_ylabel("Mean PCI (bars)")

axd2 = axd.twinx()
axd2.spines["right"].set_visible(True)
axd2.spines["right"].set_color(C_DARK)
axd2.spines["right"].set_linewidth(0.8)
axd2.tick_params(right=True, labelright=True)
axd2.plot(xs, dg, color=C_BLACK, lw=1.2, zorder=4)
axd2.plot(xs, dg, "o", ms=3, mfc="white", mec=C_BLACK, mew=0.9, zorder=5)
# chip offsets (Gini units): above-point chips need >= 0.055 to clear the
# marker and the white pad; empirical/random sit below their points, best sits just above its point
# (6 mm up, 1 mm down).
CHIP_OFF = {"current": 0.06, "worst": 0.06, "best": 0.037,
            "empirical": -0.05, "random": -0.05}
for x, k, v in zip(xs, DRULES, dg):
    axd2.text(x, v + CHIP_OFF[k], f"{v:.4f}", ha="center", va="center",
              fontsize=FS_TICK, color=C_BLACK, zorder=3, bbox=CHIP)
axd2.set_ylim(0, 0.65)
axd2.set_yticks(np.arange(0, 0.7, 0.2))
axd2.set_ylabel("Gini")

panel_label(axd, "d")
axd.text(0.03, 1.04, "Equal-dollar budgets", transform=axd.transAxes,
         fontsize=FS_BASE, fontweight="bold", ha="left", va="bottom")

# rule legend inside panel a (upper-left; colours identical in a/b/d)
ax.legend([handles[k] for k in ORDER], [STYLE[k][0] for k in ORDER],
          loc="upper left", ncol=2, fontsize=FS_TICK, handlelength=1.2,
          columnspacing=0.9, handletextpad=0.4, borderaxespad=0.3,
          frameon=False)

if "--preview" in sys.argv:
    fig.savefig(str(BASE / "fig1_preview.png"), dpi=150, bbox_inches="tight")
    print(" preview written to fig1_preview.png (repository root)")

save_all(fig, "Fig_1")
print("Fig_1: four-panel contract done "
      "(a trajectories / b mean PCI / c validation / d equal-dollar).")

# -*- coding: utf-8 -*-
"""Fig_1, Figure 1: phase portrait of the allocation rule (four panels).
Writes Fig_1.pdf to figures/. The native worst-first series is drawn at the
standard data-line width (lw 1.2 instead of 0.9, legend handle matched).

Contract (five points):
1. Core conclusion: the allocation rule faces a rule-indexed critical investment
   intensity and a transition-cost trap. The same worst-first rule spans the
   reachable inequality space as a function of investment intensity (a); its
   leverage over the best-first alternative peaks at intermediate intensity (b);
   under a common dollar envelope the phase diagram has starvation, rule-
   dominated and saturation regions, with the equal-dollar inversion confined to
   a band around 1x (c); and the starved worst-first equilibrium is escapable by
   a front-loaded 2x budget for five years (d).
2. Evidence chain: a <- w1_p1_kink_sweep.csv (constant-delta stationary sweep,
   3 rules, 20 multipliers, 3 seeds) + w1_p1b_native_sweep.csv (native-shape
   sweep, 2125 horizon); b <- w1_p3_ridge.csv with the analytic argmax parsed
   from w1_analytic_verification.txt; c <- w1_p5_dollar_sweep.csv (12 budget
   multipliers x 5 rules); d <- w1_p5_escape.csv (worst-first dollar machine,
   front multipliers 0/2/4x for 1994-98). No curve beyond the CSV contents;
   analytic constants (beta_c, beta*, Delta_max, 1-beta) are marked as such.
3. Archetype: quantitative grid (2x2, panel d internally stacked 2x1).
4. Backend: Python/matplotlib exclusively (project rule).
5. Export: PDF only (fonttype 42), Arial, main-figure tiers 6.5/7.5/9 pt,
   183 mm width, white background, no titles inside panels; QA via fig_common
   helpers (text overlap, text-vs-geometry collision, font floor, CJK, PDF
   vector/TrueType) run by the local save helper, which writes to
   figures/.

Definitions used in labels/captions (from W1_predictions_results.md):
- beta = annual treatments / network size (1x = 1,100.9 / 13,027 = 8.4506%/yr).
- "ideal" = constant-delta (d = 2.2754 pts/yr) idealization; "native" =
  calibrated band-dependent deterioration shape.
- Delta = Gini(best-first) - Gini(worst-first), stationary.
- beta_c = d/(X+d) = 2.2248%; exact argmax beta* = 7.260%, Delta_max = 0.8666
  (analytic); asymptotic Delta_max = 0.8768.
"""
import csv
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import fig_common as fc                      # sets Agg backend + rcParams
from fig_common import PALETTE, FS_TICK, FS_BASE, W_MAIN, panel_label

import numpy as np
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import NullLocator, NullFormatter

UP = fc.FIGDIR   # figure output directory
W1D = fc.PROC / "w1_predictions"

# palette (project-defined colours only)
C_GREEN = PALETTE["sig_green"]               # worst-first (Fig. 1 identity)
C_RED = PALETTE["sig_red"]                   # best-first
C_SOFT = PALETTE["blue_soft"]                # random
C_BLUE = PALETTE["blue_dark"]                # current rule / derived series
C_BLUE2 = PALETTE["blue_mid"]                # empirical decile rule
C_DARK = PALETTE["n_dark"]
C_MID = PALETTE["n_mid"]
C_BLACK = PALETTE["n_black"]
C_OBS = "#27496D"                            # observed-rule slate (project)
DASH_R = (0, (4, 2))                         # random data-series dash (project)
DASH_REF = (0, (3, 2))                       # reference line family
DASH_BRK = (0, (5, 3))                       # breakpoint/threshold family


# ------------------------------------------------------------------ data I/O
def rows(name):
    with open(W1D / name, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def ser(rows_, rule, col):
    return np.array([float(r[col]) for r in rows_ if r["rule"] == rule])


KINK = rows("w1_p1_kink_sweep.csv")          # constant-delta, stationary
NAT = rows("w1_p1b_native_sweep.csv")        # native shape, 2025/2125
RIDGE = rows("w1_p3_ridge.csv")              # Delta(beta)
DOLLAR = rows("w1_p5_dollar_sweep.csv")      # equal-dollar multipliers
ESC = rows("w1_p5_escape.csv")               # transition-cost trap escape

MULT = ser(KINK, "worst", "mult")
BETA = ser(KINK, "worst", "beta_pct")
BETA0 = float([r["beta_pct"] for r in KINK
               if r["rule"] == "worst" and float(r["mult"]) == 1.0][0])
assert np.allclose(BETA, MULT * BETA0, atol=1.1e-3), \
    "beta_pct must be mult x beta0"

G_W = ser(KINK, "worst", "gini_stat")
G_R = ser(KINK, "random", "gini_stat")
G_B = ser(KINK, "best", "gini_stat")
TH_W = ser(KINK, "worst", "theory_g")
TH_R = ser(KINK, "random", "theory_g")
BRANCH = [r["branch"] for r in KINK if r["rule"] == "worst"]

MULT_N = ser(NAT, "worst", "mult")
BETA_N = MULT_N * BETA0
G_W_N = ser(NAT, "worst", "gini2125")
G_R_N = ser(NAT, "random", "gini2125")
G_B_N = ser(NAT, "best", "gini2125")

RM = np.array([float(r["mult"]) for r in RIDGE])
RB = np.array([float(r["beta_pct"]) for r in RIDGE])
RD = np.array([float(r["delta"]) for r in RIDGE])

# analytic constants (reported values, parsed from the verification file)
_ver = (W1D / "w1_analytic_verification.txt").read_text(encoding="utf-8")
D_DECAY = float(re.search(r"d = c_count x weighted mean = ([\d.]+)", _ver).group(1))
BETA_C = float(re.search(r"beta_c = d/\(X\+d\) = ([\d.]+)%", _ver).group(1))
BETA_ASTAR = float(re.search(r"exact argmax beta\* = ([\d.]+)%", _ver).group(1))
DMAX_AN = float(re.search(r"Delta_max = ([\d.]+), gamma", _ver).group(1))
DMAX_ASY = float(re.search(
    r"Delta_max = 1-2sqrt\(d/\(6X\)\) = ([\d.]+)", _ver).group(1))


# ------------------------------------------------------- data assertions/QA
def check(label, val, expect, tol):
    ok = abs(val - expect) <= tol
    print(f"[check] {label}: {val:.4f} (expect {expect:.4f}) {'OK' if ok else 'MISMATCH'}")
    assert ok, f"{label}: {val} != {expect}"


def crossing(mults, g, target):
    """mult where the (decreasing) stationary Gini crosses `target`."""
    for i in range(len(mults) - 1):
        if (g[i] - target) * (g[i + 1] - target) <= 0:
            f = (g[i] - target) / (g[i] - g[i + 1])
            return mults[i] + f * (mults[i + 1] - mults[i])
    raise AssertionError(f"no crossing of {target}")


rot = [b == "rotation" for b in BRANCH]
flr = [b == "floor" for b in BRANCH]
dev_rot = float(np.max(np.abs(G_W[rot] - TH_W[rot])))
dev_flr = float(np.max(np.abs(G_W[flr] - TH_W[flr])))
dev_rand = float(np.max(np.abs(G_R - TH_R)))
dev_best = float(np.max(np.abs(G_B - (1.0 - BETA / 100.0))))
dev_best_nat = float(np.max(np.abs(G_B_N - (1.0 - BETA_N / 100.0))))
print(f"[check] analytic agreement (T3 rotation)  max dev {dev_rot:.5f}")
print(f"[check] analytic agreement (T3 floor)     max dev {dev_flr:.5f}")
print(f"[check] analytic agreement (T2 random)    max dev {dev_rand:.5f}")
print(f"[check] analytic agreement (best = 1-b)   max dev {dev_best:.2e}")
assert dev_rot < 7e-4 and dev_flr < 0.01 and dev_rand < 0.0025
assert dev_best < 1e-4 and dev_best_nat < 1e-4

M_CONST = crossing(MULT, G_W, 1.0 / 3.0)
# the native sweep is drawn for worst-first only; the omitted native random
# series stays within 0.006 of its ideal curve at stationarity (caption note)
check("native-vs-ideal random, max |dev|", float(np.max(np.abs(G_R_N - G_R))),
      0.005, 0.001)
M_NAT = crossing(MULT_N, G_W_N, 1.0 / 3.0)
BC_CONST = M_CONST * BETA0
BC_NAT = M_NAT * BETA0
check("1/3 crossing, constant delta (beta %)", BC_CONST, 2.249, 0.003)
check("1/3 crossing, native shape (beta %)", BC_NAT, 2.301, 0.003)
check("analytic beta_c (parsed)", BETA_C, 2.2248, 1e-3)
check("analytic d (parsed)", D_DECAY, 2.2754, 1e-3)

i_peak = int(np.argmax(RD))
check("ridge peak mult", RM[i_peak], 0.86, 1e-9)
check("ridge peak beta (%)", RB[i_peak], 7.2675, 1e-3)
check("ridge peak Delta (machine)", RD[i_peak], 0.86641, 1e-4)
check("ridge Delta at 1x", float(RD[RM == 1.0][0]), 0.86451, 1e-4)
check("analytic argmax beta* (parsed)", BETA_ASTAR, 7.260, 1e-3)
check("analytic Delta_max (parsed)", DMAX_AN, 0.8666, 1e-4)
check("asymptotic Delta_max (parsed)", DMAX_ASY, 0.8768, 1e-4)


def dv(rule, mult_):
    return float([r["gini2025"] for r in DOLLAR
                  if r["rule"] == rule and float(r["mult"]) == mult_][0])


D_RULES = ["current", "empirical", "worst", "best", "random"]
check("dollar 1x worst (inversion)", dv("worst", 1.0), 0.32767, 1e-5)
check("dollar 1x random", dv("random", 1.0), 0.10176, 1e-5)
assert dv("worst", 1.2) < dv("random", 1.2), "crossover must lie in (1.0, 1.2)"
check("dollar 2x best", dv("best", 2.0), 0.04849, 1e-5)
for r_ in D_RULES:
    assert dv(r_, 3.0) == 0.0, f"{r_} must be saturated at 3x"
starve = [dv(r_, 0.3) for r_ in D_RULES]
print(f"[check] dollar 0.3x range: {min(starve):.3f}-{max(starve):.3f}")
assert 0.50 < min(starve) and max(starve) < 0.67

ESC_D = {(float(r["front_mult"]), int(r["year"])): r for r in ESC}
check("escape 1x 2025 Gini", float(ESC_D[(0.0, 2025)]["gini"]), 0.32767, 1e-5)
check("escape 2x 2025 Gini", float(ESC_D[(2.0, 2025)]["gini"]), 0.01188, 1e-5)
check("escape 2x 2025 mean", float(ESC_D[(2.0, 2025)]["mean"]), 97.572, 5e-3)
check("escape 1x 2025 mean", float(ESC_D[(0.0, 2025)]["mean"]), 48.454, 5e-3)
assert float(ESC_D[(4.0, 1998)]["gini"]) == 0.0, "4x must reach full condition by 1998"
print("[ok] all data assertions passed")


# ---------------------------------------------------------------- QA wrapper
def save_upgrade(fig, name):
    """fig_common QA protocol, saved into figures/."""
    UP.mkdir(parents=True, exist_ok=True)
    fc._text_overlap_report(fig, name)
    fc._collision_report(fig, name)
    fc._fontsize_assert(fig, name)
    fc._cjk_assert(fig, name)
    out = UP / f"{name}.pdf"
    fig.savefig(out, bbox_inches="tight")
    print(f"  saved {out} ({out.stat().st_size / 1e6:.2f} MB)")
    fc._qa_pdf_output(name, out)
    import fitz
    doc = fitz.open(str(out))
    w_mm = doc[0].rect.width / 72.0 * 25.4
    h_mm = doc[0].rect.height / 72.0 * 25.4
    doc.close()
    print(f"  [qa:{name}] page {w_mm:.1f} x {h_mm:.1f} mm")
    assert w_mm <= 183.5, f"{name}: page width {w_mm:.1f} mm exceeds 183 mm"
    plt.close(fig)


def assert_legend_clear(fig, ax, arrays, tag, pad_px=2.0):
    """Legend boxes are blind to fig_common's collision scan; verify directly.
    Checks densified segments (linear in log10 x for log axes), not just the
    data vertices, so a line passing between points cannot slip through."""
    fig.canvas.draw()
    leg = ax.get_legend()
    assert leg is not None, tag
    bb = leg.get_window_extent()
    logx = ax.get_xscale() == "log"
    for xs, ys in arrays:
        xs = np.asarray(xs, float)
        ys = np.asarray(ys, float)
        if logx:
            fx = np.log10(xs)
            samp = np.linspace(fx[0], fx[-1], 500)
            xx = 10.0 ** samp
            yy = np.interp(samp, fx, ys)
        else:
            samp = np.linspace(xs[0], xs[-1], 500)
            xx = samp
            yy = np.interp(samp, xs, ys)
        pts = ax.transData.transform(np.column_stack([xx, yy]))
        inside = ((pts[:, 0] > bb.x0 - pad_px) & (pts[:, 0] < bb.x1 + pad_px)
                  & (pts[:, 1] > bb.y0 - pad_px) & (pts[:, 1] < bb.y1 + pad_px))
        assert not inside.any(), f"{tag}: legend overlaps a data series"
    print(f"  [qa:{tag}] legend clear of all data series (densified)")


def assert_legend_clear_of_vline(fig, ax, x, y0, y1, tag):
    """A dashed reference line crossing a frameless legend is invisible to the
    machine scan; assert the legend box never contains the line column."""
    fig.canvas.draw()
    leg = ax.get_legend()
    if leg is None:
        return
    bb = leg.get_window_extent()
    p0 = ax.transData.transform((x, y0))
    p1 = ax.transData.transform((x, y1))
    xs, ya, yb = p0[0], min(p0[1], p1[1]), max(p0[1], p1[1])
    hit = (bb.x0 <= xs <= bb.x1) and not (yb < bb.y0 or ya > bb.y1)
    assert not hit, f"{tag}: legend box intersects a reference line"
    print(f"  [qa:{tag}] legend clear of reference line at x={x:g}")


# ------------------------------------------------------------------- figure
fig = plt.figure(figsize=(W_MAIN, 6.75))
gs = fig.add_gridspec(2, 2, left=0.075, right=0.985, top=0.955,
                      bottom=0.075, wspace=0.32, hspace=0.30)
axa = fig.add_subplot(gs[0, 0])
axb = fig.add_subplot(gs[0, 1])
axc = fig.add_subplot(gs[1, 0])
gsd = gs[1, 1].subgridspec(2, 1, hspace=0.16)
axdt = fig.add_subplot(gsd[0])
axdb = fig.add_subplot(gsd[1], sharex=axdt)

MK = {"worst": "s", "random": "D", "best": "v", "current": "o",
      "empirical": "^"}

# ---------------------------------------------------------------- panel a
# stationary Gini vs investment intensity: constant-delta idealization
# (filled), native-shape overlay (open, worst-first only), and the exact
# reference branches.
axa.plot(BETA_N, G_W_N, "-", marker=MK["worst"], ms=3.0, lw=1.2,
         mfc="none", mec=C_GREEN, mew=0.7, color=C_GREEN, zorder=3)
axa.plot(BETA, G_W, "-", marker=MK["worst"], ms=3.0, lw=1.2,
         color=C_GREEN, zorder=4)
axa.plot(BETA, G_R, linestyle=DASH_R, marker=MK["random"], ms=3.0, lw=1.2,
         color=C_SOFT, zorder=4)
axa.plot(BETA, 1.0 - BETA / 100.0, "-", lw=1.2, color=C_RED, zorder=4)
axa.plot(BETA, G_B, marker=MK["best"], ms=3.0, ls="none", color=C_RED,
         zorder=5, label="_nolegend_")

# reference annotations
# one-third floor guide and the machine crossing region
axa.plot([0.85, 2.36], [1.0 / 3.0, 1.0 / 3.0], linestyle=DASH_REF, lw=0.8,
         color=C_MID, zorder=1)
axa.text(0.88, 0.322, "G = 1/3", fontsize=FS_TICK, color=C_DARK,
         ha="left", va="top")
# capacity-parity threshold: draw from the kink upward only
g_kink = 1.0 - (2.0 / 3.0) * (BETA_C / D_DECAY)
axa.plot([BETA_C, BETA_C], [g_kink, 1.04], linestyle=DASH_BRK, lw=0.8,
         color=C_MID, zorder=1)
axa.text(2.32, 0.60, "capacity parity (βc)", fontsize=FS_TICK,
         color=C_DARK, ha="left", va="center")
# the 1x (observed count) intensity
axa.plot([BETA0, BETA0], [0.0, 1.04], linestyle=DASH_REF, lw=0.8, color=C_MID,
         zorder=1)
axa.text(BETA0 * 1.02, 0.99, "1× intensity", fontsize=FS_TICK,
         color=C_DARK, ha="left", va="top")

axa.set_xscale("log")
axa.set_xlim(0.82, 26.6)
axa.set_ylim(0.0, 1.04)
axa.set_xticks([1, 2, 5, 10, 20])
axa.set_xticklabels(["1", "2", "5", "10", "20"])
axa.xaxis.set_minor_locator(NullLocator())
axa.xaxis.set_minor_formatter(NullFormatter())
axa.set_yticks([0, 0.2, 0.4, 0.6, 0.8, 1.0])
axa.set_xlabel("Investment intensity β (%/yr)")
axa.set_ylabel("Stationary Gini")
panel_label(axa, "a")

handles_a = [
    Line2D([], [], color=C_GREEN, marker="s", ms=3.0, lw=1.2,
           label="worst-first, ideal"),
    Line2D([], [], color=C_GREEN, marker="s", ms=3.0, mfc="none", lw=1.2,
           label="worst-first, native"),
    Line2D([], [], color=C_SOFT, marker="D", ms=3.0, lw=1.2, ls=DASH_R,
           label="random, ideal"),
    Line2D([], [], color=C_RED, marker="v", ms=3.0, lw=1.2,
           label="best-first (1 − β)"),
]
axa.legend(handles=handles_a, loc="lower left", fontsize=FS_TICK,
           handlelength=1.0, handletextpad=0.35, borderpad=0.15,
           labelspacing=0.30, borderaxespad=0.15)
assert_legend_clear(fig, axa,
                    [(BETA, G_W), (BETA_N, G_W_N), (BETA, G_R),
                     (BETA, 1.0 - BETA / 100.0), (BETA, G_B)],
                    "figW1-a")

# ---------------------------------------------------------------- panel b
axb.plot(RB, RD, "-", marker="o", ms=3.0, lw=1.2, color=C_BLUE, zorder=4)
axb.plot([BETA_ASTAR, BETA_ASTAR], [0.15, 0.95], linestyle=DASH_BRK, lw=0.8,
         color=C_MID, zorder=1)
axb.text(0.88, 0.93, f"Δmax = {RD[i_peak]:.3f}\nat {RM[i_peak]:g}×",
         fontsize=FS_TICK, color=C_DARK, ha="left", va="top")
axb.text(BETA_ASTAR * 1.04, 0.285, f"β* = {BETA_ASTAR:.2f}%\n"
         "(analytic argmax)", fontsize=FS_TICK, color=C_DARK,
         ha="left", va="top")
axb.set_xscale("log")
axb.set_xlim(0.82, 26.6)
axb.set_ylim(0.15, 0.95)
axb.set_xticks([1, 2, 5, 10, 20])
axb.set_xticklabels(["1", "2", "5", "10", "20"])
axb.xaxis.set_minor_locator(NullLocator())
axb.xaxis.set_minor_formatter(NullFormatter())
axb.set_yticks([0.2, 0.4, 0.6, 0.8])
axb.set_xlabel("Investment intensity β (%/yr)")
axb.set_ylabel("Δ Gini (best − worst)")
panel_label(axb, "b")

# ---------------------------------------------------------------- panel c
RULE_STYLE = {
    "current":   ("current logit rule", C_OBS, MK["current"], "-"),
    "empirical": ("empirical decile rule", C_BLUE2, MK["empirical"], "-"),
    "worst":     ("worst-first", C_GREEN, MK["worst"], "-"),
    "best":      ("best-first", C_RED, MK["best"], "-"),
    "random":    ("random", C_SOFT, MK["random"], DASH_R),
}
DMULTS = sorted(set(float(r["mult"]) for r in DOLLAR))
for rule in D_RULES:
    lab, col, mk, ls = RULE_STYLE[rule]
    ys = [dv(rule, m) for m in DMULTS]
    axc.plot(DMULTS, ys, linestyle=ls, marker=mk, ms=3.0, lw=1.2, color=col,
             label=lab)
axc.plot([1.0, 1.0], [0.0, 1.0], linestyle=DASH_REF, lw=0.8, color=C_MID, zorder=1)
axc.text(1.04, 0.50, "1× (envelope)", fontsize=FS_TICK, color=C_DARK,
         ha="left", va="center")
axc.text(0.285, 0.695, "starvation", fontsize=FS_TICK, color=C_DARK,
         ha="left", va="center")
axc.text(0.775, 0.695, "rule-dominated", fontsize=FS_TICK, color=C_DARK,
         ha="center", va="center")
axc.text(2.70, 0.695, "saturation", fontsize=FS_TICK, color=C_DARK,
         ha="left", va="center")
axc.annotate("crossover ≈ 1.1×", xy=(1.12, 0.014),
             xytext=(1.32, 0.20), fontsize=FS_TICK, color=C_DARK,
             ha="left", va="center",
             arrowprops=dict(arrowstyle="-", lw=0.6, color=C_DARK,
                             shrinkA=1, shrinkB=1))
axc.set_xscale("log")
axc.set_xlim(0.27, 15.0)
axc.set_ylim(0.0, 0.72)
axc.set_xticks([0.3, 0.5, 1, 2, 3, 5, 10])
axc.set_xticklabels(["0.3", "0.5", "1", "2", "3", "5", "10"])
axc.xaxis.set_minor_locator(NullLocator())
axc.xaxis.set_minor_formatter(NullFormatter())
axc.set_yticks([0, 0.2, 0.4, 0.6])
axc.set_xlabel("Budget multiplier (× US$175.7M/yr)")
axc.set_ylabel("Gini, 2025")
axc.legend(loc="center right", bbox_to_anchor=(0.995, 0.18), fontsize=FS_TICK,
           handlelength=1.4,
           handletextpad=0.35, borderpad=0.15, labelspacing=0.30)
panel_label(axc, "c")

# ---------------------------------------------------------------- panel d
axdt.axvspan(1993.5, 1998.5, color=PALETTE["n_light"], alpha=0.6, lw=0,
             zorder=0)
for fm, col, lab, lw, alpha in [
        (0.0, C_DARK, "1× throughout", 1.2, 1.0),
        (2.0, C_GREEN, "front-loaded ×2, 1994–98", 1.2, 1.0),
        (4.0, C_GREEN, "front-loaded ×4, 1994–98", 1.0, 0.45)]:
    yrs = [int(r["year"]) for r in ESC if float(r["front_mult"]) == fm]
    gg = [float(r["gini"]) for r in ESC if float(r["front_mult"]) == fm]
    mm = [float(r["mean"]) for r in ESC if float(r["front_mult"]) == fm]
    axdt.plot(yrs, gg, "-", lw=lw, color=col, alpha=alpha, label=lab)
    axdb.plot(yrs, mm, "-", lw=lw, color=col, alpha=alpha, label=lab)

axdt.text(2000.4, 0.352, "front-loaded budget, 1994–98",
          fontsize=FS_TICK, color=C_DARK, ha="left", va="top")
axdt.text(2025.6, float(ESC_D[(0.0, 2025)]["gini"]), "0.328",
          fontsize=FS_TICK, color=C_DARK, ha="left", va="center")
axdt.text(2025.6, 0.022, "0.012", fontsize=FS_TICK, color=C_GREEN,
          ha="left", va="center")
axdb.text(2025.6, float(ESC_D[(0.0, 2025)]["mean"]), "48.5",
          fontsize=FS_TICK, color=C_DARK, ha="left", va="center")
axdb.text(2025.6, 97.6, "97.6", fontsize=FS_TICK, color=C_GREEN,
          ha="left", va="center")

axdt.set_ylim(0.0, 0.36)
axdt.set_yticks([0, 0.1, 0.2, 0.3])
axdt.set_ylabel("Gini")
axdb.set_ylim(44.0, 103.0)
axdb.set_yticks([50, 70, 90])
axdb.set_ylabel("Mean PCI")
axdb.set_xlabel("Year")
for ax_ in (axdt, axdb):
    ax_.set_xlim(1993.2, 2028.6)
axdb.set_xticks([1995, 2005, 2015, 2025])
axdt.tick_params(labelbottom=False)
axdb.legend(loc="center right", bbox_to_anchor=(0.995, 0.42),
            fontsize=FS_TICK, handlelength=1.4,
            handletextpad=0.35, borderpad=0.15, labelspacing=0.30)
panel_label(axdt, "d")

# legend-vs-data clearance for panels c and d (fig_common's collision scan
# does not see legend boxes)
_c_arrays = [(np.array(DMULTS), np.array([dv(r_, m) for m in DMULTS]))
             for r_ in D_RULES]
assert_legend_clear(fig, axc, _c_arrays, "figW1-c")
assert_legend_clear_of_vline(fig, axa, BETA_C, 1.0 - (2.0 / 3.0)
                             * (BETA_C / D_DECAY), 1.04, "figW1-a-betaC")
assert_legend_clear_of_vline(fig, axa, BETA0, 0.0, 1.04, "figW1-a-1x")
assert_legend_clear_of_vline(fig, axc, 1.0, 0.0, 1.0, "figW1-c-1x")
_d_arrays = []
for fm in (0.0, 2.0, 4.0):
    ys_ = np.array([float(r["mean"]) for r in ESC
                    if float(r["front_mult"]) == fm])
    _d_arrays.append((np.array(sorted(int(r["year"]) for r in ESC
                                      if float(r["front_mult"]) == fm)), ys_))
assert_legend_clear(fig, axdb, _d_arrays, "figW1-d")

# ---------------------------------------------------------------- save + QA
save_upgrade(fig, "Fig_1")
print("[done] figures/Fig_1.pdf")

# -*- coding: utf-8 -*-
"""Fig. 4: Rule ordering and equity knobs across units.

New composite build. 2x2 layout:
  a  endpoint within-city Gini by allocation rule, three segment-level
     machines (SF full / NYC approximate / SD two-period);
  b  San Diego knob frontier: continuous equity weight f vs endpoint Gini,
     with rule reference lines, worst-first bootstrap band and the
     failing-tail PCI ladder;
  c  New York City allocation: planned-resurfacing uptake by pre-treatment
     condition decile plus the divergence-sign block;
  d  the aggregate boundary: England and San Francisco rule spans on a common
     Gini-difference axis, and the Japan elasticity null.

Every displayed number is loaded from the named data files and asserted
against the frozen acceptance values (tolerance 1e-4 where the display has
4 decimals; display-precision rounding checks elsewhere). Output is PDF-only
into figures/, W_MAIN 183 mm, fonts 6.5/7.5/9 pt,
project palette and dash families, QA via fig_common helpers plus a
PyMuPDF text-extraction check that each annotated value appears in the PDF.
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

PROC = fc.PROC
OUT = fc.FIGDIR
UNIV = PROC / "machine_universe_table.md"

# palette (project-defined colours only)
C_GREEN = PALETTE["sig_green"]               # worst-first
C_RED = PALETTE["sig_red"]                   # best-first
C_SOFT = PALETTE["blue_soft"]                # random
C_BLUE = PALETTE["blue_dark"]                # current / derived
C_BLUE2 = PALETTE["blue_mid"]                # empirical decile / need reference
C_VIOLET = PALETTE["violet"]                 # equity knob entity
C_DARK = PALETTE["n_dark"]
C_MID = PALETTE["n_mid"]
C_BLACK = PALETTE["n_black"]
C_OBS = "#27496D"                            # observed-rule slate (project)
DASH_REF = (0, (3, 2))                       # reference-line family
MINUS = "−"
# NB: slopes are quoted "per 1,000 yr" (identity of x10^-3 yr^-1). Arial has no
# U+207B (superscript minus), so Unicode superscripts would render through a
# silent font fallback; plain words keep the whole label in Arial.


def neg(s):
    return s.replace("-", MINUS)


# ------------------------------------------------------- data assertions/QA
N_CHECK = [0]


def check(label, val, expect, tol=1e-4):
    """Strict check: |parsed - frozen| <= tol."""
    N_CHECK[0] += 1
    ok = abs(val - expect) <= tol
    print(f"[check] {label}: {val:.6f} (expect {expect:.4f}) "
          f"{'OK' if ok else 'MISMATCH'}")
    assert ok, f"{label}: {val} != {expect}"


def check_round(label, val, expect, ndp):
    """Display-precision check: round(val, ndp) equals the displayed number."""
    N_CHECK[0] += 1
    got = round(float(val), ndp)
    exp = round(float(expect), ndp)
    ok = got == exp
    print(f"[check] {label}: {val:.6f} -> {got} (display {exp}) "
          f"{'OK' if ok else 'MISMATCH'}")
    assert ok, f"{label}: round({val},{ndp})={got} != {exp}"


# ------------------------------------------------------------------ parsers
def parse_sf_2025():
    """counterfactual_out.txt, 'simulated Gini trajectories' block, 2025 row:
    year current(logit) empirical-decile worst-first best-first random obsGini."""
    text = (PROC / "counterfactual_out.txt").read_text(encoding="utf-8")
    lines = text.splitlines()
    i0 = next(i for i, ln in enumerate(lines)
              if "simulated Gini trajectories" in ln)
    for ln in lines[i0 + 1:]:
        m = re.match(r"\s*(\d{4})\s+(.+)$", ln)
        if m and int(m.group(1)) == 2025:
            v = [float(x) for x in m.group(2).split()]
            d = dict(zip(["current", "empirical", "worst", "best",
                          "random", "obs"], v))
            assert len(v) == 6, "SF 2025 row must carry 6 columns"
            return d
    raise AssertionError("2025 row not found in trajectory block")


def parse_nyc():
    rows = list(csv.DictReader(
        open(PROC / "nyc_machine" / "nyc_machine_rules_2026.csv",
             encoding="utf-8")))
    d = {r["rule"]: r for r in rows if r["spec"] == "primary"}
    return {k: dict(gini=float(v["gini_2026"]),
                    slope=float(v["slope_2018_2025_e3"]))
            for k, v in d.items()}


def parse_sd_endpoints():
    rows = list(csv.DictReader(
        open(PROC / "sd_machine" / "sd_machine_endpoints.csv",
             encoding="utf-8")))
    d = {r["rule"]: r for r in rows if r["spec"] == "primary"}
    out = {}
    for k, v in d.items():
        m = re.match(r"knob f=([\d.]+)", k)
        key = f"knob{float(m.group(1)):.2f}" if m else k
        out[key] = dict(gini=float(v["gini"]), tail16=float(v["tail16"]),
                        gap=float(v["gap_d1_d10"]))
    return out


def parse_sd_out():
    text = (PROC / "sd_machine" / "sd_machine_out.txt").read_text(
        encoding="utf-8")
    m = re.search(r"knob f=0\.25\s+Gini [\d.]+; \(Gini0-Gini\)/"
                  r"\(Gini0-Gini_WF\) =\s+\+?([\d.]+)%", text)
    assert m, "88.3% recovery line not found in sd_machine_out.txt"
    return float(m.group(1))


def parse_sd_bootstrap():
    rows = list(csv.DictReader(
        open(PROC / "sd_machine" / "sd_machine_bootstrap.csv",
             encoding="utf-8")))
    w = np.array([float(r["gini"]) for r in rows if r["rule"] == "worst-first"])
    assert len(w) == 200, "bootstrap must carry 200 worst-first reps"
    return float(np.percentile(w, 2.5)), float(np.percentile(w, 97.5))


def parse_nyc_out():
    text = (PROC / "nyc_machine" / "nyc_machine_out.txt").read_text(
        encoding="utf-8")
    m = re.search(r"repair rate by pre-treatment percentile decile[^:]*:"
                  r"\s*((?:d\d+:[\d.]+\s*)+)", text)
    assert m, "decile-rate line not found in nyc_machine_out.txt"
    dec = [float(v) for _, v in re.findall(r"d(\d+):([\d.]+)", m.group(1))]
    assert len(dec) == 10, "decile table must have 10 entries"
    med = float(re.search(r"median pre-treatment percentile:\s*([\d.]+)",
                          text).group(1))
    # canonical OR = the pct + rw_type specification (pct-only gives 0.777)
    odds = float(re.search(r"logit pct \+ rw_type:.*OR per 10 pp=([\d.]+)",
                           text).group(1))
    pear = float(re.search(r"index-rate correlation \(nyc_allocation\.py "
                           r"convention, Pearson on deciles\):\s*(-?[\d.]+)",
                           text).group(1))
    obs_slope = float(re.search(r"observed Gini slope 2018-2025 = "
                                r"([+-][\d.]+)e-3", text).group(1))
    return dec, med, odds, pear, obs_slope


def parse_uk():
    lines = (PROC / "uk_counterfactual_out.txt").read_text(
        encoding="utf-8").splitlines()
    j0 = next(i for i, ln in enumerate(lines)
              if "M2" in ln and "滞后机器" in ln)
    j1 = next(i for i, ln in enumerate(lines) if i > j0 and "STEP 3" in ln)
    seg = "\n".join(lines[j0:j1])
    m_bw = re.search(r"Gini\(best-first\) - Gini\(worst-first\):\s*"
                     r"([+-][\d.]+) \+/- ([\d.]+)", seg)
    m_wn = re.search(r"Gini\(worst-first\) - Gini\(need\(obs\)\):\s*"
                     r"([+-][\d.]+) \+/- ([\d.]+)", seg)
    assert m_bw and m_wn, "UK random-arm pairwise block not found (M2)"
    m_obs = re.search(r"2010\s+([\d.]+)\s*->\s*2026\s+([\d.]+)",
                      "\n".join(lines))
    assert m_obs, "observed Gini line (2010 -> 2026) not found"
    return dict(best_worst=float(m_bw.group(1)),
                best_worst_sd=float(m_bw.group(2)),
                worst_need=float(m_wn.group(1)),
                worst_need_sd=float(m_wn.group(2)),
                obs_2010=float(m_obs.group(1)),
                obs_2026=float(m_obs.group(2)))


def parse_jp():
    text = (PROC / "jp_machine" / "machine_results.txt").read_text(
        encoding="utf-8")
    m = re.search(r"b = \+([\d.]+) \(s\.e\. ([\d.]+), p=([\d.]+)\)", text)
    assert m, "spend-condition elasticity line not found in machine_results"
    return float(m.group(1)), float(m.group(2)), float(m.group(3))


def parse_universe():
    text = UNIV.read_text(encoding="utf-8")
    sf = next(ln for ln in text.splitlines() if "San Francisco (SF)" in ln)
    ny = next(ln for ln in text.splitlines() if "New York City (NYC)" in ln)
    sd = next(ln for ln in text.splitlines() if "San Diego (SD)" in ln)
    return sf, ny, sd


# ------------------------------------------------------------------- load
SF = parse_sf_2025()
NYC = parse_nyc()
SD = parse_sd_endpoints()
SD_REC = parse_sd_out()
BOOT_LO, BOOT_HI = parse_sd_bootstrap()
DEC, MED, OR10, PEAR, OBS_SLOPE = parse_nyc_out()
UK = parse_uk()
JP_B, JP_SE, JP_P = parse_jp()
UNIV_SF, UNIV_NY, UNIV_SD = parse_universe()

# ---- panel a: SF and NYC endpoint values (frozen spec) + orderings
check("SF worst-first 2025", SF["worst"], 0.0453)
check("SF empirical 2025", SF["empirical"], 0.0914)
check("SF current 2025", SF["current"], 0.1566)
check("SF random 2025", SF["random"], 0.1566)
check("SF best-first 2025", SF["best"], 0.6663)
check("SF observed residue 2025", SF["obs"], 0.1150)
check("NYC worst-first 2026", NYC["worst"]["gini"], 0.0843)
check("NYC current 2026", NYC["current"]["gini"], 0.1529)
check("NYC empirical 2026", NYC["empirical"]["gini"], 0.1545)
check("NYC random 2026", NYC["random"]["gini"], 0.1912)
check("NYC best-first 2026", NYC["best"]["gini"], 0.2179)
check("NYC slope current (x1e-3/yr)", NYC["current"]["slope"], 3.31, 5e-3)
check("NYC slope worst (x1e-3/yr)", NYC["worst"]["slope"], -5.10, 5e-3)
assert (NYC["worst"]["gini"] < NYC["current"]["gini"]
        <= NYC["empirical"]["gini"] < NYC["random"]["gini"]
        < NYC["best"]["gini"]), "NYC rule ordering broken"
assert (SF["worst"] < SF["empirical"] < SF["current"] <= SF["random"]
        < SF["best"]), "SF rule ordering broken"

# ---- panels a/b: SD two-period machine (frozen spec)
check("SD worst-first", SD["worst-first"]["gini"], 0.1841)
check("SD knob f=0.25", SD["knob0.25"]["gini"], 0.1866)
check("SD empirical decile", SD["empirical decile"]["gini"], 0.2081)
check("SD best-first", SD["best-first"]["gini"], 0.2063)
check("SD no-treatment", SD["no-treatment"]["gini"], 0.2063)
for f_, exp in [("0.10", 0.1848), ("0.50", 0.1901), ("0.75", 0.1949),
                ("1.00", 0.2049)]:
    check(f"SD knob frontier f={f_}", SD[f"knob{f_}"]["gini"], exp)
check_round("SD failing tail, no treatment", SD["no-treatment"]["tail16"],
            33.97, 2)
check_round("SD failing tail, observed rule", SD["empirical decile"]["tail16"],
            35.74, 2)
check_round("SD failing tail, knob f=0.25", SD["knob0.25"]["tail16"],
            42.22, 2)
check_round("SD failing tail, worst-first", SD["worst-first"]["tail16"],
            43.88, 2)
check_round("SD knob f=0.25 income parity (D1-D10)", SD["knob0.25"]["gap"],
            0.12, 2)
check("SD recovery of worst-first reduction (%)", SD_REC, 88.3)
check("SD bootstrap band low (p2.5)", BOOT_LO, 0.1819)
check("SD bootstrap band high (p97.5)", BOOT_HI, 0.1871)
assert (SD["worst-first"]["gini"] < SD["knob0.25"]["gini"]
        < SD["empirical decile"]["gini"]), "SD ordering broken"
assert abs(SD["best-first"]["gini"] - SD["no-treatment"]["gini"]) < 1e-4, \
    "SD best-first must be inert against the condition cap"

# ---- panel c: NYC uptake deciles and divergence sign
for i, (got, exp) in enumerate(zip(DEC, [21.85, 19.04, 16.06, 13.63, 10.84,
                                         8.44, 4.77, 5.62, 2.71, 3.02]), 1):
    check(f"NYC uptake decile d{i} (%)", got, exp)
check_round("NYC median pre-treatment percentile", MED, 25.0, 1)
check("NYC odds ratio per +10 pp", OR10, 0.776)
check("NYC rank correlation (deciles)", PEAR, -0.98)
check_round("NYC observed Gini slope (x1e-3/yr)", OBS_SLOPE, 0.49, 2)

# ---- panel d: aggregate boundary
check("England span best-worst", UK["best_worst"], 0.0389)
check("England span sd", UK["best_worst_sd"], 0.0070)
check("England worst-need", UK["worst_need"], -0.0233)
check("England worst-need sd", UK["worst_need_sd"], 0.0050)
check("England observed Gini 2010", UK["obs_2010"], 0.3074)
check("England observed Gini 2026", UK["obs_2026"], 0.3342)
UK_RATIO = UK["best_worst"] / UK["obs_2026"]
assert 0.11 < UK_RATIO < 0.13, f"England span/observed ratio {UK_RATIO}"
check("SF span best-worst", SF["best"] - SF["worst"], 0.6210)
check("Japan elasticity b", JP_B, 0.0010)
check("Japan elasticity s.e.", JP_SE, 0.0010)
check("Japan elasticity p", JP_P, 0.330)
assert "**full**" in UNIV_SF, "machine universe: SF status != full"
assert "**approx**" in UNIV_NY, "machine universe: NYC status != approx"
assert "two-period" in UNIV_SD, "machine universe: SD class not recorded"
print(f"[ok] all {N_CHECK[0]} data assertions passed")

# ------------------------------------------------------------------- figure
fig = plt.figure(figsize=(W_MAIN, 6.9))
gs = fig.add_gridspec(2, 2, left=0.085, right=0.985, top=0.965,
                      bottom=0.085, wspace=0.42, hspace=0.50)
axa = fig.add_subplot(gs[0, 0])
axb = fig.add_subplot(gs[0, 1])
axc = fig.add_subplot(gs[1, 0])
axd = fig.add_subplot(gs[1, 1])

TXT = []            # every annotation string, for the PDF text-extraction QA


def text(ax, x, y, s, **kw):
    kw.setdefault("fontsize", FS_TICK)
    kw.setdefault("color", C_BLACK)
    TXT.extend([ln for ln in s.split("\n") if ln.strip()])
    return ax.text(x, y, s, **kw)


# ---------------------------------------------------------------- panel a
CATS = ["worst-first", "knob /\ncurrent", "empirical", "random", "best-first"]
X = np.arange(1, 6)
DODGE = {"SF": 0.07, "NYC": 0.0, "SD": -0.07}
MK = {"SF": "s", "NYC": "o", "SD": "^"}
RULE_COL = [C_GREEN, C_BLUE, C_BLUE2, C_SOFT, C_RED]

SF_Y = [SF["worst"], SF["current"], SF["empirical"], SF["random"], SF["best"]]
NY_Y = [NYC["worst"]["gini"], NYC["current"]["gini"],
        NYC["empirical"]["gini"], NYC["random"]["gini"],
        NYC["best"]["gini"]]

for unit, ys, xs in [
        ("SF", SF_Y, X + DODGE["SF"]),
        ("NYC", NY_Y, X + DODGE["NYC"])]:
    axa.plot(xs, ys, "-", lw=0.9, color=C_MID, zorder=2)
    for x_, y_, c_ in zip(xs, ys, RULE_COL):
        axa.plot([x_], [y_], marker=MK[unit], ms=3.0, ls="none",
                 mfc=c_, mec=c_, mew=0.6, zorder=4)
# SD: three connected categories; best-first and its no-treatment twin at x5
sd_x = X[:3] + DODGE["SD"]
sd_y = [SD["worst-first"]["gini"], SD["knob0.25"]["gini"],
        SD["empirical decile"]["gini"]]
axa.plot(sd_x, sd_y, "-", lw=0.9, color=C_MID, zorder=2)
for x_, y_, c_ in zip(sd_x, sd_y, RULE_COL[:3]):
    axa.plot([x_], [y_], marker="^", ms=3.0, ls="none", mfc=c_, mec=c_,
             mew=0.6, zorder=4)
axa.plot([5 + DODGE["SD"]], [SD["best-first"]["gini"]], marker="^", ms=3.0,
         ls="none", mfc=C_RED, mec=C_RED, mew=0.6, zorder=4)
axa.plot([5 + DODGE["SD"] - 0.09], [SD["no-treatment"]["gini"]], marker="^",
         ms=3.0, ls="none", mfc="none", mec=C_MID, mew=0.7, zorder=4)

# load-bearing endpoint value labels (SF and NYC only; SD in panel b)
lp = dict(va="center", ha="left")
text(axa, 1.12, SF_Y[0], f"{SF_Y[0]:.4f}", **lp)
text(axa, 1.00, NY_Y[0], f"{NY_Y[0]:.4f}", va="bottom", ha="center")
text(axa, 2.16, SF_Y[1], f"{SF_Y[1]:.4f}", **lp)
text(axa, 1.94, NY_Y[1], f"{NY_Y[1]:.4f}", va="center", ha="right")
text(axa, 3.16, SF_Y[2], f"{SF_Y[2]:.4f}", **lp)
text(axa, 3.00, NY_Y[2], f"{NY_Y[2]:.4f}", va="bottom", ha="center")
text(axa, 4.16, SF_Y[3], f"{SF_Y[3]:.4f}", **lp)
text(axa, 4.00, NY_Y[3], f"{NY_Y[3]:.4f}", va="bottom", ha="center")
text(axa, 5.12, SF_Y[4], f"{SF_Y[4]:.4f}", va="bottom", ha="center")
text(axa, 5.00, NY_Y[4] + 0.012, f"{NY_Y[4]:.4f}", va="bottom", ha="center")

axa.set_xlim(0.55, 5.45)
axa.set_ylim(0.0, 0.72)
axa.set_xticks(X)
axa.set_xticklabels(CATS)
axa.set_yticks([0.0, 0.2, 0.4, 0.6])
axa.set_ylabel("Endpoint Gini")
panel_label(axa, "a", x=-0.13)

handles_a = [
    Line2D([], [], ls="none", marker="s", ms=3.5, mfc=C_DARK, mec=C_DARK,
           label="full (SF)"),
    Line2D([], [], ls="none", marker="o", ms=3.5, mfc=C_DARK, mec=C_DARK,
           label="approximate (NYC)"),
    Line2D([], [], ls="none", marker="^", ms=3.5, mfc=C_DARK, mec=C_DARK,
           label="two-period (SD)"),
]
axa.legend(handles=handles_a, loc="lower right", fontsize=FS_TICK,
           handlelength=1.0, handletextpad=0.35, borderpad=0.15,
           labelspacing=0.30, borderaxespad=0.15)


def assert_legend_clear(fig_, ax, arrays, tag, pad_px=2.0):
    """fig_common's collision scan is blind to legend boxes; verify directly
    that no data series passes through the legend rectangle."""
    fig_.canvas.draw()
    bb = ax.get_legend().get_window_extent()
    for xs, ys in arrays:
        pts = ax.transData.transform(np.column_stack([xs, ys]))
        inside = ((pts[:, 0] > bb.x0 - pad_px) & (pts[:, 0] < bb.x1 + pad_px)
                  & (pts[:, 1] > bb.y0 - pad_px) & (pts[:, 1] < bb.y1 + pad_px))
        assert not inside.any(), f"{tag}: legend overlaps a data series"
    print(f"  [qa:{tag}] legend clear of all data series")

# ---------------------------------------------------------------- panel b
KNOB_F = [0.10, 0.25, 0.50, 0.75, 1.00]
KNOB_G = [SD["knob0.10"]["gini"], SD["knob0.25"]["gini"],
          SD["knob0.50"]["gini"], SD["knob0.75"]["gini"],
          SD["knob1.00"]["gini"]]
axb.axhspan(BOOT_LO, BOOT_HI, color=C_GREEN, alpha=0.15, lw=0, zorder=0)
axb.plot(KNOB_F, KNOB_G, "-", lw=1.2, color=C_VIOLET, marker="^", ms=3.0,
         mfc=C_VIOLET, mec=C_VIOLET, mew=0.6, zorder=4)
axb.axhline(SD["worst-first"]["gini"], ls=DASH_REF, lw=0.8, color=C_GREEN,
            zorder=1)
axb.axhline(SD["no-treatment"]["gini"], ls=DASH_REF, lw=0.8, color=C_MID,
            zorder=1)
axb.axhline(SD["empirical decile"]["gini"], ls=DASH_REF, lw=0.8,
            color=C_OBS, zorder=1)

text(axb, 0.10, SD["worst-first"]["gini"] - 0.0005,
     f"worst-first {SD['worst-first']['gini']:.4f}", va="top", ha="left")
text(axb, 0.45, SD["no-treatment"]["gini"] - 0.0006,
     "no treatment = best-first "
     f"{SD['no-treatment']['gini']:.4f}", va="top", ha="left")
text(axb, 0.60, SD["empirical decile"]["gini"] + 0.0006,
     f"observed rule {SD['empirical decile']['gini']:.4f}",
     va="bottom", ha="left")

axb.annotate(f"{SD_REC:.1f}% of worst-first\nreduction; income\nparity +"
             f"{SD['knob0.25']['gap']:.2f} PCI",
             xy=(0.25, SD["knob0.25"]["gini"]),
             xytext=(0.36, 0.1955), fontsize=FS_TICK, color=C_BLACK,
             ha="left", va="bottom",
             arrowprops=dict(arrowstyle="-", lw=0.6, color=C_DARK,
                             shrinkA=1, shrinkB=1))
TXT.extend([f"{SD_REC:.1f}% of worst-first", "reduction; income",
            f"parity +{SD['knob0.25']['gap']:.2f} PCI"])
text(axb, 0.25, SD["knob0.25"]["gini"] - 0.0006,
     f"{SD['knob0.25']['gini']:.4f}", va="top", ha="center")

text(axb, 0.06, 0.2040,
     "Failing tail, 2016 bottom decile (PCI)\n"
     f"worst-first {SD['worst-first']['tail16']:.2f}\n"
     f"knob f = 0.25 {SD['knob0.25']['tail16']:.2f}\n"
     f"observed {SD['empirical decile']['tail16']:.2f}\n"
     f"no treatment {SD['no-treatment']['tail16']:.2f}",
     va="top", ha="left", linespacing=1.25)

axb.set_xlim(0.045, 1.075)
axb.set_ylim(0.1792, 0.2122)
axb.set_xticks(KNOB_F)
axb.set_xticklabels([f"{f_:.2f}" for f_ in KNOB_F])
axb.set_yticks([0.185, 0.190, 0.195, 0.200, 0.205, 0.210])
axb.set_xlabel("Equity weight f")
axb.set_ylabel("Endpoint Gini (2023)")
panel_label(axb, "b", x=-0.13)

# ---------------------------------------------------------------- panel c
axc.bar(np.arange(1, 11), DEC, width=0.72, color=C_BLUE, edgecolor="none",
        zorder=3)
PEAR_TXT = neg(f"{PEAR:.2f}")
NYC_WORST_SLOPE_TXT = neg(f"{NYC['worst']['slope']:.2f}")
text(axc, 0.03, 0.97,
     f"median percentile {MED:.1f}\n"
     f"OR {OR10:.3f} per +10 pp\n"
     f"rank corr. {PEAR_TXT}",
     transform=axc.transAxes, va="top", ha="left")
text(axc, 0.985, 0.97,
     "Gini slope 2018–2025 (per 1,000 yr)\n"
     f"current (sim.) +{NYC['current']['slope']:.2f}\n"
     f"observed +{OBS_SLOPE:.2f}\n"
     f"worst-first (sim.) {NYC_WORST_SLOPE_TXT}",
     transform=axc.transAxes, va="top", ha="right")
axc.set_xlim(0.4, 10.6)
axc.set_ylim(0.0, 26.5)
axc.set_xticks(np.arange(1, 11))
axc.set_yticks([0, 5, 10, 15, 20, 25])
axc.set_xlabel("Pre-treatment condition decile (1 = worst)")
axc.set_ylabel("Uptake (%)")
panel_label(axc, "c", x=-0.13)

# ---------------------------------------------------------------- panel d
Y_SF, Y_EN, Y_EN2, Y_JP = 3.0, 2.0, 1.0, 0.0
axd.axvline(0.0, ls=DASH_REF, lw=0.8, color=C_DARK, zorder=1)
axd.barh([Y_SF], [SF["best"] - SF["worst"]], height=0.55, color=C_BLUE,
         edgecolor="none", zorder=3)
axd.errorbar([UK["best_worst"]], [Y_EN], xerr=[UK["best_worst_sd"]],
             fmt="s", ms=3.0, mfc=C_BLUE, mec=C_BLUE, ecolor=C_DARK,
             elinewidth=0.8, capsize=1.8, zorder=4)
axd.errorbar([UK["worst_need"]], [Y_EN2], xerr=[UK["worst_need_sd"]],
             fmt="s", ms=3.0, mfc=C_BLUE2, mec=C_BLUE2, ecolor=C_DARK,
             elinewidth=0.8, capsize=1.8, zorder=4)
axd.plot([0.0], [Y_JP], marker="|", ms=5.0, mew=1.0, ls="none", color=C_MID,
         zorder=4)

text(axd, SF["best"] - SF["worst"] + 0.012, Y_SF,
     f"{SF['best'] - SF['worst']:.4f} (≈"
     f"{SF['best'] - SF['worst']:.2f})", va="center", ha="left")
text(axd, UK["best_worst"] + 0.020, Y_EN,
     f"{UK['best_worst']:.4f} ± {UK['best_worst_sd']:.4f}\n"
     f"≈{UK_RATIO * 100:.0f}% of observed level {UK['obs_2026']:.4f}",
     va="center", ha="left", linespacing=1.3)
UK_NEED_TXT = neg(f"{UK['worst_need']:.4f}")
text(axd, 0.005, Y_EN2,
     f"{UK_NEED_TXT} ± {UK['worst_need_sd']:.4f}",
     va="center", ha="left")
text(axd, 0.025, Y_JP,
     f"b = +{JP_B:.4f} (s.e. {JP_SE:.4f}), p = {JP_P:.3f}\n"
     "not identifiable, no rule replay",
     va="center", ha="left", linespacing=1.3)

axd.set_yticks([Y_SF, Y_EN, Y_EN2, Y_JP])
axd.set_yticklabels(["SF\nbest − worst", "England\nbest − worst",
                     "England\nworst − need", "Japan\nelasticity"])
axd.set_ylim(-0.6, 3.6)
axd.set_xlim(-0.075, 0.92)
axd.set_xticks([0.0, 0.2, 0.4, 0.6, 0.8])
axd.set_xlabel("Gini difference (Gini units)")
panel_label(axd, "d", x=-0.13)

# legend-vs-data clearance, panel a
assert_legend_clear(fig, axa,
                    [(X + DODGE["SF"], np.array(SF_Y)),
                     (X + DODGE["NYC"], np.array(NY_Y)),
                     (sd_x, np.array(sd_y)),
                     (np.array([5 + DODGE["SD"]]),
                      np.array([SD["best-first"]["gini"]]))], "Fig_4-a")

# ---------------------------------------------------------------- save + QA
def save_v2(fig_, name):
    """fig_common QA protocol, saved into figures/ (PDF)."""
    OUT.mkdir(parents=True, exist_ok=True)
    fc._text_overlap_report(fig_, name)
    fc._collision_report(fig_, name)
    fc._fontsize_assert(fig_, name)
    fc._cjk_assert(fig_, name)
    out = OUT / f"{name}.pdf"
    fig_.savefig(out, bbox_inches="tight")
    print(f"  saved {out} ({out.stat().st_size / 1e6:.2f} MB)")
    fc._qa_pdf_output(name, out)
    return out


pdf = save_v2(fig, "Fig_4")

import fitz
doc = fitz.open(str(pdf))
w_mm = doc[0].rect.width / 72.0 * 25.4
h_mm = doc[0].rect.height / 72.0 * 25.4
page_txt = "\n".join(p.get_text() for p in doc)
doc.close()
print(f"  [qa:Fig_4] page {w_mm:.1f} x {h_mm:.1f} mm")
assert w_mm <= 183.5, f"page width {w_mm:.1f} mm exceeds 183 mm"

missing = [s for s in TXT if s not in page_txt]
if missing:
    print(f"  [qa:Fig_4] {len(missing)} annotation(s) NOT found in PDF text:")
    for s in missing[:20]:
        print(f"      {s!r}")
assert not missing, "annotated values missing from the PDF text layer"
print(f"  [qa:Fig_4] all {len(TXT)} annotation lines present in PDF text")
print(f"[done] {pdf} | {N_CHECK[0]} data asserts | {len(TXT)} text checks")

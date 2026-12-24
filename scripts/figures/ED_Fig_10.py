# -*- coding: utf-8 -*-
"""fig_ed10_austerity — Extended Data Fig. 10: austerity exposure.

ED Fig. 10 (new build, v2 figure freeze) — austerity exposure: realised-dose
equivalence, dose orthogonality and pre-trend verdicts.

Contract (five points):
1. Core conclusion: the England 2010-15 income-maintenance cuts do not qualify
   as a quasi-experiment for rule testing. (a) The realised-dose response of
   A-road condition change to the cut intensity sits inside the pre-registered
   equivalence band of +/-0.5 pp per SD; (b) the statutory (formula-grant) dose
   and the realised (gross maintenance-spend) dose are nearly orthogonal, while
   the statutory dose itself tracks deprivation; (c) the statutory-dose event
   study fails its joint lead test while the realised-dose arm is clean.
2. Evidence chain: a <- data/processed/uk_austerity/uk_austerity_results.csv
   (block S1_primary, outcome dY_A_1015, dose D_gross_z, controls
   'C2: +logtot+logrev'), 90% CI + TOST + MDE80 from uk_austerity_out.txt
   [MDE/EQUIV], RI p from uk_austerity_ri.csv (row primary_gross), Conley rows
   from data/processed/uk_austerity_v2/uk_austerity_v2_conley.csv (spec
   'D_gross C2 (v1)', 50/100/200 km); b <- uk_austerity_v2_authority.csv
   (C2 estimation sample n = 132; D_grant vs D_gross), correlations from
   uk_austerity_v2_out.txt [D_GRANT]; c <- uk_austerity_v2_eventstudy_grant.csv
   and uk_austerity_v2_eventstudy_gross.csv (event_time, coef, se), joint-lead
   verdicts from [V2-EVENT]. Every annotated number is asserted against these
   files; the figure draws no curve beyond the file contents.
3. Archetype: quantitative grid (1 x 3).
4. Backend: Python/matplotlib exclusively (project rule).
5. Export: PDF only (fonttype 42), Arial, main-figure tiers 6.5/7.5/9 pt,
   183 mm width, white background, no titles inside panels, no in-figure
   footnotes; QA via the fig_common helpers (text overlap, text-vs-geometry
   collision, font floor, CJK, PDF vector/TrueType) run by a local save helper
   that writes to figures/.

Panel a metric: pp change in %red (FYE2010->FYE2015) per SD of the realised
cut (D_gross_z). Panel b metric: statutory dose D_grant (formula-grant cut,
GBP per capita, positive = deeper cut) against realised dose D_gross (gross
maintenance-spend change, GBPk per lane-mile). Panel c metric: event-time
coefficients on %red (pp) relative to FYE2010 (reference year, no plotted
point), FYE2007-FYE2019 window, LA and year fixed effects.
"""
import csv
import re
import sys
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import fig_common as fc                      # sets Agg backend + rcParams
from fig_common import PALETTE, FS_TICK, FS_BASE, W_MAIN, panel_label

import numpy as np
import matplotlib.pyplot as plt

OUT = fc.FIGDIR   # figure output directory
UKA = fc.PROC / "uk_austerity"
UK2 = fc.PROC / "uk_austerity_v2"

# palette (project-defined colours only)
C_BLUE = PALETTE["blue_dark"]                # realised arm / data (retained)
C_GREY = PALETTE["n_mid"]                    # statutory arm (identification fails)
C_DARK = PALETTE["n_dark"]
C_MID = PALETTE["n_mid"]
C_BLACK = PALETTE["n_black"]
C_BAND = PALETTE["blue_soft"]                # equivalence band fill
DASH_REF = (0, (3, 2))                       # reference line family
DASH_BRK = (0, (5, 3))                       # breakpoint/threshold family
MINUS = "−"

CHECKS = 0


def check(label, val, expect, tol):
    """Assert one parsed value against the frozen expectation."""
    global CHECKS
    ok = abs(float(val) - float(expect)) <= tol
    print(f"[check] {label}: {float(val):.5f} (expect {float(expect):.5f}) "
          f"{'OK' if ok else 'MISMATCH'}")
    assert ok, f"{label}: {val} != {expect}"
    CHECKS += 1


def fmt(x, nd=3):
    """Number with U+2212 minus (project convention), fixed decimals."""
    s = f"{float(x):.{nd}f}"
    return MINUS + s[1:] if s.startswith("-") else s


def sgn(x, nd=2):
    """Signed number with U+2212 minus."""
    x = float(x)
    return (MINUS + f"{abs(x):.{nd}f}") if x < 0 else ("+" + f"{x:.{nd}f}")


def sgn_dec(s, nd=2):
    """Signed number from the source string, Decimal ROUND_HALF_UP (so the
    stored +0.715 renders +0.72, avoiding binary-float tie ambiguity)."""
    q = Decimal(s.lstrip("+")).quantize(Decimal(1).scaleb(-nd),
                                        rounding=ROUND_HALF_UP)
    body = f"{abs(q):.{nd}f}"
    return ("+" if q >= 0 else MINUS) + body


# ---------------------------------------------------------------- input I/O
def read_csv(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


OUT_TXT = (UKA / "uk_austerity_out.txt").read_text(encoding="utf-8")
V2_TXT = (UK2 / "uk_austerity_v2_out.txt").read_text(encoding="utf-8")

# ---------------------------------------------------------------- panel a
RES = read_csv(UKA / "uk_austerity_results.csv")
row_a = [r for r in RES
         if r["block"] == "S1_primary" and r["outcome"] == "dY_A_1015"
         and r["dose"] == "D_gross_z" and r["controls"].startswith("C2")][0]
TAU = float(row_a["coef"])
SE = float(row_a["se"])
N_A = int(row_a["n"])
CI_LO = float(row_a["ci_lo"])
CI_HI = float(row_a["ci_hi"])
assert row_a["controls"] == "C2: +logtot+logrev", row_a["controls"]
check("a: coef (tau)", TAU, -0.044218, 1e-5)
check("a: HC3 s.e.", SE, 0.192131, 1e-5)
check("a: n", N_A, 128, 0)
check("a: 95% CI lo", CI_LO, -0.420794, 1e-5)
check("a: 95% CI hi", CI_HI, 0.332358, 1e-5)
check("a: 95% CI halfwidth = 1.96 s.e.",
      (CI_HI - CI_LO) / 2.0, 1.96 * SE, 2e-3)

# 95% / 90% CI, TOST verdict and MDE80 from the printed block
m95 = re.search(r"95%CI \[([-+\d.]+),([-+\d.]+)\]", OUT_TXT)
m90 = re.search(r"90%CI \[([-+\d.]+),([-+\d.]+)\]", OUT_TXT)
mtost = re.search(r"TOST ±0\.5: (\w+)", OUT_TXT)
mmde = re.search(r"MDE80\(主, pp/SD\)=([\d.]+)", OUT_TXT)
assert m95 and m90 and mtost and mmde, "MDE/EQUIV block not parsed"
check("a: out.txt 95% CI lo", float(m95.group(1)), CI_LO, 1e-3)
check("a: out.txt 95% CI hi", float(m95.group(2)), CI_HI, 1e-3)
CI90_LO = float(m90.group(1))
CI90_HI = float(m90.group(2))
TOST = mtost.group(1).lower()
MDE80 = float(mmde.group(1))
check("a: 90% CI lo", CI90_LO, -0.360, 1e-9)
check("a: 90% CI hi", CI90_HI, 0.272, 1e-9)
check("a: 90% CI halfwidth = 1.645 s.e.",
      (CI90_HI - CI90_LO) / 2.0, 1.645 * SE, 2e-3)
assert TOST == "equivalent", TOST
CHECKS += 1
print("[check] a: TOST verdict: equivalent OK")
check("a: MDE80", MDE80, 0.538, 1e-9)

RI = read_csv(UKA / "uk_austerity_ri.csv")
row_ri = [r for r in RI if r["test"] == "primary_gross"][0]
RI_P = float(row_ri["ri_p"])
check("a: RI p", RI_P, 0.792621, 1e-6)

CON = read_csv(UK2 / "uk_austerity_v2_conley.csv")
crow = [r for r in CON if r["spec"] == "D_gross C2 (v1)"]
assert sorted(int(r["band_km"]) for r in crow) == [50, 100, 200], \
    "Conley bandwidths must be 50/100/200 km"
CONLEY = {}
for r in crow:
    b = int(r["band_km"])
    CONLEY[b] = (float(r["se_conley"]), float(r["ci_lo"]), float(r["ci_hi"]))
    check(f"a: Conley {b} km coef == primary", float(r["coef"]), TAU, 1e-9)
    check(f"a: Conley {b} km halfwidth = 1.96 s.e.",
          (CONLEY[b][2] - CONLEY[b][1]) / 2.0, 1.96 * CONLEY[b][0], 2e-3)
check("a: Conley se 50 km", CONLEY[50][0], 0.147124, 1e-5)
check("a: Conley se 100 km", CONLEY[100][0], 0.133749, 1e-5)
check("a: Conley se 200 km", CONLEY[200][0], 0.094390, 1e-5)

# ---------------------------------------------------------------- panel b
AUTH = read_csv(UK2 / "uk_austerity_v2_authority.csv")


def _f(r, k):
    try:
        return float(r[k])
    except (KeyError, ValueError):
        return None


C2 = [r for r in AUTH
      if _f(r, "D_grant_z") is not None and _f(r, "D_gross_z") is not None
      and _f(r, "dY_A_1015") is not None]
N_B = len(C2)
check("b: C2 estimation sample n", N_B, 132, 0)
XB = np.array([_f(r, "D_grant") for r in C2])
YB = np.array([_f(r, "D_gross") for r in C2])
assert not np.isnan(XB).any() and not np.isnan(YB).any(), \
    "C2 rows must all carry D_grant and D_gross"

mcor = re.search(
    r"corr\(D_grant, D_gross outturn\): Pearson ([+\-\d.]+), "
    r"Spearman ([+\-\d.]+) \(n=(\d+)\)", V2_TXT)
mimd = re.search(r"corr\(D_grant, IMD2010\)=([+\-\d.]+)", V2_TXT)
assert mcor and mimd, "D_GRANT correlation lines not parsed"
R_PAR, R_SPE, N_TXT = (float(mcor.group(1)), float(mcor.group(2)),
                       int(mcor.group(3)))
RHO_IMD = float(mimd.group(1))


def pearson(x, y):
    x = np.asarray(x, float)
    y = np.asarray(y, float)
    return float(np.corrcoef(x, y)[0, 1])


def rank(v):
    v = np.asarray(v, float)
    r = np.empty(len(v))
    order = np.argsort(v, kind="mergesort")
    r[order] = np.arange(1, len(v) + 1)
    i = 0
    while i < len(v):                        # average tied ranks
        j = i
        while j + 1 < len(v) and v[order[j + 1]] == v[order[i]]:
            j += 1
        r[order[i:j + 1]] = (i + j) / 2.0 + 1
        i = j + 1
    return r


check("b: n in out.txt", N_TXT, N_B, 0)
check("b: Pearson (out.txt)", R_PAR, 0.123, 1e-9)
check("b: Spearman (out.txt)", R_SPE, 0.087, 1e-9)
check("b: Pearson (recomputed from CSV)", pearson(XB, YB), R_PAR, 5e-3)
check("b: Spearman (recomputed from CSV)",
      pearson(rank(XB), rank(YB)), R_SPE, 5e-3)
# deprivation correlation: raw corr(D_grant, IMD2010) = +0.715 (C2 sample
# with a 2010 deprivation score, n = 118)
impairs = [(x, _f(r, "imd2010_score")) for r, x in zip(C2, XB)
           if _f(r, "imd2010_score") is not None]
check("b: corr(D_grant, IMD2010) on CSV", pearson([p[0] for p in impairs],
                                                  [p[1] for p in impairs]),
      RHO_IMD, 1e-2)

# ---------------------------------------------------------------- panel c
EV_G = read_csv(UK2 / "uk_austerity_v2_eventstudy_grant.csv")
EV_R = read_csv(UK2 / "uk_austerity_v2_eventstudy_gross.csv")
ET_EXP = [-3, -2, -1, 1, 2, 3, 4, 5, 6, 7, 8, 9]
for tag, ev in (("grant", EV_G), ("outturn", EV_R)):
    ets = sorted(int(r["event_time"]) for r in ev)
    assert ets == ET_EXP, f"{tag} event times {ets}"
    print(f"[check] c: {tag} event times k = -3..-1, +1..+9 (reference 0 "
          f"absent) OK")
    CHECKS += 1
ET_G = np.array([int(r["event_time"]) for r in EV_G])
BE_G = np.array([float(r["coef"]) for r in EV_G])
SE_G = np.array([float(r["se"]) for r in EV_G])
ET_R = np.array([int(r["event_time"]) for r in EV_R])
BE_R = np.array([float(r["coef"]) for r in EV_R])
SE_R = np.array([float(r["se"]) for r in EV_R])
check("c: grant lead -3 coef", BE_G[ET_G == -3][0], 1.072, 1e-3)
check("c: grant lead -3 s.e.", SE_G[ET_G == -3][0], 0.242, 1e-3)
check("c: gross lead -3 coef", BE_R[ET_R == -3][0], 0.276, 1e-3)
check("c: gross lead -3 s.e.", SE_R[ET_R == -3][0], 0.572, 1e-3)

mwg = re.search(r"\[grant\] 前导联合 Wald=([\d.]+) \(df=(\d+), "
                r"p=([\d.]+)\)", V2_TXT)
mwg_ri = re.search(r"\[grant\] RI max\|t_lead\|.*?RI p=([\d.]+)", V2_TXT)
mwg_wb = re.search(r"\[grant\] wild bootstrap Wald p=([\d.]+)", V2_TXT)
mwr = re.search(r"\[outturn\] 前导联合 Wald=([\d.]+) \(df=(\d+), "
                r"p=([\d.]+)\)", V2_TXT)
mwr_ri = re.search(r"\[outturn\] RI max\|t_lead\|.*?RI p=([\d.]+)", V2_TXT)
mwr_wb = re.search(r"\[outturn\] wild bootstrap Wald p=([\d.]+)", V2_TXT)
assert all((mwg, mwg_ri, mwg_wb, mwr, mwr_ri, mwr_wb)), "V2-EVENT not parsed"
WALD_G, DF_G, P_G = (float(mwg.group(1)), int(mwg.group(2)),
                     float(mwg.group(3)))
RI_G, WB_G = float(mwg_ri.group(1)), float(mwg_wb.group(1))
WALD_R, DF_R, P_R = (float(mwr.group(1)), int(mwr.group(2)),
                     float(mwr.group(3)))
RI_R, WB_R = float(mwr_ri.group(1)), float(mwr_wb.group(1))
check("c: statutory joint lead Wald", WALD_G, 29.12, 1e-9)
check("c: statutory df", DF_G, 3, 0)
assert P_G == 0.0, P_G
CHECKS += 1
print("[check] c: statutory joint lead p = 0.000 -> renders p < 0.001 OK")
check("c: statutory RI p", RI_G, 0.017, 1e-9)
check("c: statutory wild p", WB_G, 0.003, 1e-9)
check("c: realised joint lead Wald", WALD_R, 1.01, 1e-9)
check("c: realised df", DF_R, 3, 0)
check("c: realised joint lead p", P_R, 0.798, 1e-9)
check("c: realised RI p", RI_R, 0.797, 1e-9)
check("c: realised wild p", WB_R, 0.848, 1e-9)
check("c: statutory max |lead coef|",
      float(np.max(np.abs(BE_G[ET_G < 0]))), 1.072, 1e-3)
check("c: realised max |lead coef|",
      float(np.max(np.abs(BE_R[ET_R < 0]))), 0.297, 1e-3)

# ------------------------------------------------- annotation strings (frozen)
A_LINES = [
    f"τ = {fmt(TAU, 3)} pp per SD",
    f"95% CI {sgn(CI_LO, 3)} to {sgn(CI_HI, 3)}",
    f"90% CI {sgn(CI90_LO, 3)} to {sgn(CI90_HI, 3)}",
    f"TOST {TOST} at ±0.5",
    f"RI p = {fmt(RI_P, 3)}; MDE80 = {fmt(MDE80, 3)}",
]
A_EXP = ["τ = −0.044 pp per SD",
         "95% CI −0.421 to +0.332",
         "90% CI −0.360 to +0.272",
         "TOST equivalent at ±0.5",
         "RI p = 0.793; MDE80 = 0.538"]
assert A_LINES == A_EXP, (A_LINES, A_EXP)
print("[check] a: 5 annotation lines match frozen canon OK")
CHECKS += 1

B_LINES = [
    f"r = {sgn_dec(mcor.group(1))}",
    f"Spearman {sgn_dec(mcor.group(2))}",
    f"ρ = {sgn_dec(mimd.group(1))} (deprivation)",
    f"n = {N_B}",
]
B_EXP = ["r = +0.12", "Spearman +0.09", "ρ = +0.72 (deprivation)", "n = 132"]
assert B_LINES == B_EXP, (B_LINES, B_EXP)
print("[check] b: 4 annotation lines match frozen canon OK")
CHECKS += 1

C_LINES_G = [
    f"statutory: Wald {fmt(WALD_G, 2)}, p < 0.001",
    f"RI p = {fmt(RI_G, 3)}, wild p = {fmt(WB_G, 3)}",
]
C_LINES_R = [
    f"realised: Wald {fmt(WALD_R, 2)}, p = {fmt(P_R, 3)}",
    f"RI p = {fmt(RI_R, 3)}, wild p = {fmt(WB_R, 3)}",
]
assert C_LINES_G == ["statutory: Wald 29.12, p < 0.001",
                     "RI p = 0.017, wild p = 0.003"], C_LINES_G
assert C_LINES_R == ["realised: Wald 1.01, p = 0.798",
                     "RI p = 0.797, wild p = 0.848"], C_LINES_R
print("[check] c: 4 annotation lines match frozen canon OK")
CHECKS += 1

# ------------------------------------------------------------------- figure
fig = plt.figure(figsize=(W_MAIN, 2.40))
gs = fig.add_gridspec(1, 3, left=0.10, right=0.985, top=0.90, bottom=0.155,
                      wspace=0.40)
axa = fig.add_subplot(gs[0, 0])
axb = fig.add_subplot(gs[0, 1])
axc = fig.add_subplot(gs[0, 2])

# ---------------------------------------------------------------- panel a
# realised-dose equivalence: horizontal forest, one row per spatial-SE caliber
axa.axvspan(-0.5, 0.5, color=C_BAND, alpha=0.15, lw=0, zorder=0)
for xedge in (-0.5, 0.5):
    axa.axvline(xedge, ls=DASH_REF, lw=0.8, color=C_MID, zorder=1)
axa.axvline(0.0, ls=DASH_REF, lw=0.8, color=C_DARK, zorder=2)

ROWS = [(3.0, "HC3 (95% CI)", "filled"), (2.2, "Conley 50 km", "open"),
        (1.4, "Conley 100 km", "open"), (0.6, "Conley 200 km", "open")]
# primary row: HC3 95% CI (filled)
axa.errorbar([TAU], [ROWS[0][0]], xerr=[[TAU - CI_LO], [CI_HI - TAU]],
             fmt="o", ms=3.0, color=C_BLUE, mfc=C_BLUE, mec=C_BLUE,
             elinewidth=0.8, capsize=1.6, capthick=0.8, zorder=4)
# Conley rows: open circles, whiskers from the stored ci_lo/ci_hi
for (yy, lab, kind), bkm in zip(ROWS[1:], (50, 100, 200)):
    _, lo, hi = CONLEY[bkm]
    axa.errorbar([TAU], [yy], xerr=[[TAU - lo], [hi - TAU]],
                 fmt="o", ms=3.0, color=C_BLUE, mfc="none", mew=0.8,
                 elinewidth=0.8, capsize=1.6, capthick=0.8, zorder=4)

axa.set_yticks([r[0] for r in ROWS])
axa.set_yticklabels([r[1] for r in ROWS])
axa.set_ylim(0.0, 5.3)
axa.set_xlim(-0.75, 0.75)
axa.set_xticks([-0.5, -0.25, 0.0, 0.25, 0.5])
axa.set_xlabel("Δ %red (pp) per SD of realised cut")
axa.text(0.03, 0.985, "\n".join(A_LINES), transform=axa.transAxes,
         fontsize=FS_TICK, color=C_BLACK, ha="left", va="top",
         linespacing=1.25,
         bbox=dict(boxstyle="square,pad=0.25", fc="white", ec="none"))
panel_label(axa, "a")

# ---------------------------------------------------------------- panel b
# statutory versus realised dose, C2 estimation sample
axb.plot(XB, YB, "o", ms=3.0, color=C_BLUE, mec=C_BLUE, alpha=0.85,
         zorder=3)
axb.set_xlim(-90.0, 435.0)
axb.set_ylim(-16.0, 18.5)
axb.set_xticks([-50, 0, 50, 100, 200, 300, 400])
axb.set_yticks([-10, -5, 0, 5, 10, 15])
axb.set_xlabel("Formula-grant cut (£/capita)")
axb.set_ylabel("Gross spend change (£k/lane-mile)")
axb.text(0.97, 0.975, "\n".join(B_LINES), transform=axb.transAxes,
         fontsize=FS_TICK, color=C_BLACK, ha="right", va="top",
         linespacing=1.25)
panel_label(axb, "b")

# ---------------------------------------------------------------- panel c
# pre-trend event studies: statutory arm (grey, fails) vs realised (blue)
DELTA = 0.15
axc.axvline(0.0, ls=DASH_REF, lw=0.8, color=C_MID, zorder=1)
axc.axhline(0.0, ls=DASH_REF, lw=0.8, color=C_MID, zorder=1)
axc.errorbar(ET_G - DELTA, BE_G, yerr=1.96 * SE_G, fmt="o", ms=3.0,
             color=C_GREY, mfc=C_GREY, mec=C_GREY,
             elinewidth=0.8, capsize=1.4, capthick=0.8, zorder=3)
axc.errorbar(ET_R + DELTA, BE_R, yerr=1.96 * SE_R, fmt="o", ms=3.0,
             color=C_BLUE, mfc=C_BLUE, mec=C_BLUE,
             elinewidth=0.8, capsize=1.4, capthick=0.8, zorder=4)
YLO, YHI = -1.5, 3.2
axc.set_ylim(YLO, YHI)
axc.set_xlim(-3.7, 9.7)
axc.set_xticks(range(-3, 10))
axc.set_xlabel("Years relative to FYE2010")
axc.set_ylabel("Δ %red (pp)")
assert float(np.max(np.abs(BE_G) + 1.96 * SE_G)) < YHI - 0.2, "grant CIs fit"
assert float(np.min(BE_R - 1.96 * SE_R)) > YLO + 0.2, "gross CIs fit"
axc.text(0.02, 0.985, "\n".join(C_LINES_G), transform=axc.transAxes,
         fontsize=FS_TICK, color=C_DARK, ha="left", va="top",
         linespacing=1.25,
         bbox=dict(boxstyle="square,pad=0.2", fc="white", ec="none"))
axc.text(0.02, 0.835, "\n".join(C_LINES_R), transform=axc.transAxes,
         fontsize=FS_TICK, color=C_BLUE, ha="left", va="top",
         linespacing=1.25,
         bbox=dict(boxstyle="square,pad=0.2", fc="white", ec="none"))
panel_label(axc, "c")

# ---------------------------------------------------------------- save + QA
def save_v2(fig_, name):
    """fig_common QA protocol, saved into figures/."""
    OUT.mkdir(parents=True, exist_ok=True)
    fc._text_overlap_report(fig_, name)
    fc._collision_report(fig_, name)
    fc._fontsize_assert(fig_, name)
    fc._cjk_assert(fig_, name)
    out = OUT / f"{name}.pdf"
    fig_.savefig(out, bbox_inches="tight")
    print(f"  saved {out} ({out.stat().st_size / 1e6:.2f} MB)")
    fc._qa_pdf_output(name, out)
    import fitz
    doc = fitz.open(str(out))
    w_mm = doc[0].rect.width / 72.0 * 25.4
    h_mm = doc[0].rect.height / 72.0 * 25.4
    doc.close()
    print(f"  [qa:{name}] page {w_mm:.1f} x {h_mm:.1f} mm")
    assert w_mm <= 183.5, f"{name}: page width {w_mm:.1f} mm exceeds 183 mm"
    plt.close(fig_)


save_v2(fig, "ED_Fig_10")
print(f"[done] figures/ED_Fig_10.pdf — {CHECKS} checks passed")

# -*- coding: utf-8 -*-
"""fig_japan, Japan layer: shared data loader + ED_Fig_4.

Figure contract (five points):
1. Core conclusion: Japan is the fourth regime, a pro-affluent bridge-stock
 gradient (Fig. 2d, rho = -0.295) that is converging in absolute terms
 (beta = -0.354) while the cross-prefecture Gini still diverges
 (+3.6e-3 yr-1), with repair flow income-neutral (all n.s.).
2. Evidence chain: a) beta-convergence scatter, initial x delta
 (absolute convergence, the stock-gradient shrinking mechanism);
 b) cross-prefecture Gini trajectory (relative inequality still
 diverging, cumulative-window caveat); c) repair commencement rate x
 income, three years (flow shows no income bias, unlike SF best-first).
3. Archetype: quantitative grid.
4. Backend: Python/matplotlib exclusively (project rule).
5. Export: PDF only (fonttype 42), Arial
 6.5/7.5/9 pt, 183 mm double column, white background.

The Fig. 2d panel is drawn by Fig_2.py, which imports
load_jp_stock / load_income23 / jp_expected_from_outtxt from this module
(one loader, two figures, single source of truth).
"""
import math
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import numpy as np
import pandas as pd
from scipy import stats
from fig_common import (PROC, PALETTE, FS_BASE, FS_TICK, W_MAIN, save_all,
                        panel_label)
import matplotlib.pyplot as plt

C_BLUE = PALETTE["blue_dark"]
C_BLUE2 = PALETTE["blue_mid"]
C_SOFT = PALETTE["blue_soft"]
C_RED = PALETTE["sig_red"]
C_DARK = PALETTE["n_dark"]
C_MID = PALETTE["n_mid"]

# report label -> fiscal year of the snapshot (annual snapshots)
REPORT_FY = {"r01": 2019, "r02": 2020, "r03": 2021, "r04": 2022,
             "r05": 2023, "r06": 2024, "r07": 2025}
# romanized labels for the annotated prefectures (figure text must stay CJK-free)
JP_LABEL = {"新潟県": "Niigata", "長野県": "Nagano",
            "滋賀県": "Shiga", "宮崎県": "Miyazaki"}


# ---------------------------------------------------------------- data layer
def load_jp_stock():
    """Prefecture x snapshot bridge-condition panel (local public bodies,
    judgment I-IV share). poor_share = (III + IV) / judged."""
    agg = pd.read_csv(PROC / "jp_agg_parsed.csv")
    j = agg[agg["total"].notna()].copy()
    j["poor_share"] = (j["III"] + j["IV"]) / j["total"]
    return j[(j["grp"] == "c") & (j["fac"] == "橋梁")
             & (j["prefecture"] != "合計")].copy()


def load_income23():
    """Per-capita prefectural income, FY2023 (1,000 JPY yr-1); the income
    side used for r05-r07 joins in the precheck."""
    inc = pd.read_csv(PROC / "jp_income.csv")
    return inc[inc["fy"] == 2023][["prefecture", "income_pc"]].copy()


def load_ken_repair():
    """Per-prefecture repair commencement/completion rates (ken PDFs)."""
    return pd.read_csv(PROC / "jp_ken_repair.csv")


def jp_gini(x):
    x = np.sort(np.asarray(x, dtype=float))
    x = x[~np.isnan(x)]
    if len(x) < 2 or x.sum() == 0:
        return np.nan
    return float((2 * np.arange(1, len(x) + 1) * x).sum()
                 / (len(x) * x.sum()) - (len(x) + 1) / len(x))


def jp_expected_from_outtxt():
    """Parse the authoritative numbers from the two precheck out.txt files
    (results single source of truth) for on-site assertion."""
    t1 = (PROC / "jp_precheck_out.txt").read_text(encoding="utf-8")
    t2 = (PROC / "jp_precheck2_out.txt").read_text(encoding="utf-8")
    exp = {}
    m = re.search(r"r07 \(2023\): n=47  rho\(log income\)=([-+]\d\.\d+) p=(\d\.\d+)", t1)
    assert m, "r07 stock rho line not found in jp_precheck_out.txt"
    exp["rho07"] = float(m.group(1))
    exp["p07"] = float(m.group(2))
    m = re.search(r"d\(poor\) r01->r07: n=47 beta=([-+]\d\.\d+) p=(\d\.\d+) r2=(\d\.\d+)", t1)
    assert m, "beta line not found in jp_precheck_out.txt"
    exp["beta"] = float(m.group(1))
    exp["beta_p"] = float(m.group(2))
    exp["beta_r2"] = float(m.group(3))
    m = re.search(r"Gini trend: slope=([-+]\d\.\d+)/snapshot p=(\d\.\d+) r2=(\d\.\d+)", t2)
    assert m, "gini trend line not found in jp_precheck2_out.txt"
    exp["gini_slope"] = float(m.group(1))
    exp["gini_p"] = float(m.group(2))
    exp["gini_r2"] = float(m.group(3))
    m = re.search(r"r05 2巡目_BA vs log income: rho=([-+]\d\.\d+) p=(\d\.\d+)", t1)
    assert m, "r05 repair rho line not found in jp_precheck_out.txt"
    exp["rho_repair"] = {"r05": float(m.group(1)),
                         "r05_p": float(m.group(2))}
    for r in ["r06", "r07"]:
        m = re.search(rf"{r} 2巡目: n=47 BA mean=[\d.]+%  rho\(income\)=([-+]\d\.\d+) p=(\d\.\d+)", t2)
        assert m, f"{r} repair rho line not found in jp_precheck2_out.txt"
        exp["rho_repair"][r] = float(m.group(1))
        exp["rho_repair"][r + "_p"] = float(m.group(2))
    return exp


def _r2dp(x):
    """Round to 2 dp, half away from zero (display convention used in the
    task annotation, e.g. -0.095 -> -0.10)."""
    return math.copysign(int(abs(x) * 100 + 0.5) / 100, x)


# =================================================================== figure
def main():
    stock = load_jp_stock()
    inc23 = load_income23()
    ken = load_ken_repair()
    exp = jp_expected_from_outtxt()

    # ---- panel a: beta convergence r01 -> r07 (absolute) ----
    wide = stock[stock["report"].isin(["r01", "r07"])].pivot_table(
        index="prefecture", columns="report", values="poor_share").dropna()
    wide["delta"] = wide["r07"] - wide["r01"]
    o = stats.linregress(wide["r01"], wide["delta"])
    assert abs(o.slope - exp["beta"]) < 1e-3, (o.slope, exp["beta"])
    assert o.pvalue < 1e-4
    assert abs(o.rvalue ** 2 - exp["beta_r2"]) < 1e-2
    print(f"[ED5a] beta={o.slope:+.4f} p={o.pvalue:.2e} r2={o.rvalue**2:.3f} "
          f"(expect {exp['beta']:+.4f} / <0.0001 / {exp['beta_r2']:.3f} "
          f"from jp_precheck_out.txt)")

    # ---- panel b: cross-prefecture Gini trajectory ----
    gini_rows = []
    for r in ["r01", "r02", "r03", "r04", "r05", "r06", "r07"]:
        gini_rows.append((REPORT_FY[r],
                          jp_gini(stock[stock["report"] == r]["poor_share"])))
    gd = np.array(gini_rows)
    t = np.arange(len(gd))
    sl = stats.linregress(t, gd[:, 1])
    assert abs(sl.slope - exp["gini_slope"]) < 1e-4, (sl.slope, exp["gini_slope"])
    assert sl.pvalue < 0.05
    assert abs(sl.rvalue ** 2 - exp["gini_r2"]) < 1e-2
    print(f"[ED5b] gini slope={sl.slope:+.5f}/yr p={sl.pvalue:.4f} r2={sl.rvalue**2:.3f} "
          f"(expect {exp['gini_slope']:+.5f} / {exp['gini_p']:.4f} / "
          f"{exp['gini_r2']:.3f} from jp_precheck2_out.txt)")

    # ---- panel c: repair commencement rate x income, three years ----
    kr = ken[ken["fac"] == "橋梁"].copy()
    rhos = {}
    for r, lbl in [("r05", "FY2023"), ("r06", "FY2024"), ("r07", "FY2025")]:
        m = kr[kr["report"] == r].merge(inc23, on="prefecture")
        rho, p = stats.spearmanr(m["2巡目_BA"], m["income_pc"])
        assert abs(rho - exp["rho_repair"][r]) < 2e-3, (r, rho, exp["rho_repair"][r])
        assert p > 0.05, (r, p) # all n.s., the annotation must stay honest
        rhos[r] = (m, rho, p)
        print(f"[ED5c] {lbl} rho={rho:+.3f} p={p:.3f} n={len(m)} "
              f"(expect {exp['rho_repair'][r]:+.3f} / "
              f"{exp['rho_repair'][r + '_p']:.3f} from out.txt)")

    # ============================================================ figure
    fig = plt.figure(figsize=(W_MAIN, 2.75))
    fig.subplots_adjust(left=0.075, right=0.985, top=0.86, bottom=0.28,
                        wspace=0.55)
    gs = fig.add_gridspec(1, 3)

    # ---------------------------------------------------------- panel a
    axa = fig.add_subplot(gs[0, 0])
    xa = wide["r01"].values * 100
    ya = wide["delta"].values * 100
    # markers two font-size steps larger (s 9 -> 27)
    axa.scatter(xa, ya, s=27, color=C_BLUE2, edgecolor="white",
                linewidth=0.6, zorder=3)
    xs = np.linspace(2, 23, 60)
    axa.plot(xs, o.slope * xs + o.intercept * 100, color=C_BLUE, lw=1.2,
             zorder=2)
    axa.axhline(0, color=C_MID, ls=(0, (3, 2)), lw=0.8, zorder=1)
    axa.text(22.4, -1.2, "no change", fontsize=FS_TICK, ha="right",
             va="top", color=C_MID)
    axa.set_xlim(2, 23)
    axa.set_xticks([5, 10, 15, 20])
    axa.set_ylim(-11, 3)
    axa.set_yticks([-10, -8, -6, -4, -2, 0, 2])
    axa.set_xlabel("Share judged III/IV, FY2019 (%)")
    axa.set_ylabel("$\\Delta$ share judged III/IV (pp)")
    panel_label(axa, "a", y=1.04)
    axa.text(0.03, 1.04, "β-convergence (FY2019 to FY2025)",
             transform=axa.transAxes, fontsize=8, fontweight="bold",
             ha="left", va="bottom")
    # stats block top-right: top-left is occupied by the +2.05 pp outlier
    axa.text(0.97, 0.96, f"β = {format(o.slope, '.3f').replace('-', '\u2212')}, p < 0.0001\n"
             f"r² = {o.rvalue**2:.2f}",
             transform=axa.transAxes, fontsize=FS_BASE, ha="right", va="top",
             color=C_DARK,
             bbox=dict(facecolor="white", edgecolor="none", pad=1))

    # ---------------------------------------------------------- panel b
    axb = fig.add_subplot(gs[0, 1])
    axb.plot(gd[:, 0], gd[:, 1], "-", color=C_BLUE, lw=1.2, zorder=1)
    # markers two font-size steps larger (ms 3 -> 5.5)
    axb.plot(gd[:, 0], gd[:, 1], "o", mfc="white", mec=C_BLUE, mew=0.8,
             ms=5.5, zorder=2)
    axb.set_xlim(2018.5, 2025.5)
    axb.set_xticks([2019, 2021, 2023, 2025])
    axb.set_ylim(0.21, 0.27)
    axb.set_yticks([0.22, 0.24, 0.26])
    axb.set_xlabel("Fiscal year")
    axb.set_ylabel("Gini of share judged III/IV")
    panel_label(axb, "b", y=1.04)
    axb.text(0.03, 1.04, "Cross-prefecture Gini", transform=axb.transAxes,
             fontsize=8, fontweight="bold", ha="left", va="bottom")
    axb.text(0.03, 0.96,
             f"+{sl.slope * 1000:.1f}×10$^{{-3}}$ yr$^{{-1}}$\n"
             f"p = {sl.pvalue:.3f} (r² = {sl.rvalue**2:.2f})",
             transform=axb.transAxes, fontsize=FS_BASE, ha="left", va="top",
             color=C_RED)

    # ---------------------------------------------------------- panel c
    axc = fig.add_subplot(gs[0, 2])
    for r, lbl, col, mk in [("r05", "FY2023", C_BLUE, "o"),
                            ("r06", "FY2024", C_BLUE2, "s"),
                            ("r07", "FY2025", C_SOFT, "^")]:
        m, rho, p = rhos[r]
        # markers two font-size steps larger
        axc.scatter(m["income_pc"], m["2巡目_BA"], s=27, color=col, marker=mk,
                    edgecolor="white", linewidth=0.6,
                    label=f"{lbl} ρ = {format(_r2dp(rho), '.2f').replace('-', '\u2212')}", zorder=3)
    axc.set_xscale("log")
    axc.set_xlim(2000, 7000)
    axc.set_xticks([2000, 3000, 4000, 6000])
    axc.set_xticklabels(["2,000", "3,000", "4,000", "6,000"])
    axc.set_ylim(20, 100)
    axc.set_yticks([20, 40, 60, 80, 100])
    axc.set_xlabel("Per-capita income (10$^{3}$ JPY yr$^{-1}$)")
    axc.set_ylabel("Commencement rate, 2nd round (%)")
    # legend 2 mm up (panel height 40.5 mm -> 0.049); text-symbol gap 2 mm
    # tighter (handlelength 2.0 -> 1.35,
    # handletextpad 0.8 -> 0.3) and the whole legend 2 mm right (anchor x
    # 1.0 -> 1.0495, text right edge 497.3 -> 503.0 = panel right edge)
    axc.legend(loc="upper right", fontsize=FS_TICK, handlelength=1.35,
               handletextpad=0.3, bbox_to_anchor=(1.0495, 1.049))
    panel_label(axc, "c", y=1.04)
    axc.text(0.03, 1.04, "Repair flow × income (all n.s.)",
             transform=axc.transAxes, fontsize=8, fontweight="bold",
             ha="left", va="bottom")

    save_all(fig, "ED_Fig_4")


if __name__ == "__main__":
    main()

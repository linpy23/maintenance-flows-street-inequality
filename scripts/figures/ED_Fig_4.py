# -*- coding: utf-8 -*-
"""figSI1_uk_ruc — Extended Data Fig. 4: England RUC2011 three-group %red trajectories
(A roads) and the urban-rural gap (FYE 2008-2026).

Contract (five points):
1. Core conclusion: the urban-minus-rural gap in mean %red is flat
   (+0.003 pp/yr, s.e. 0.030, n.s.) while within-group cross-LA Gini
   diverges in every RUC group — divergence has no urban-rural axis.
2. Evidence chain: a) three group trajectories (Derbyshire excluded per
   the official RDC0120 note 12 data note); b) gap trend with s.e.
3. Archetype: quantitative grid (two-panel SI).
4. Backend: Python/matplotlib exclusively.
5. Export: PDF only (fonttype 42), Arial 6.5/7.5/9, 183 mm, white bg.
   column, white bg; two panels side by side.

Redesign: unified cool-family shades for the three groups; same axis
scheme across panels.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from fig_common import (PROC, FIGDIR, PALETTE, FS_BASE, W_MAIN,
                        save_all, panel_label)
import matplotlib.pyplot as plt

C_BLUE = PALETTE["blue_dark"]
C_BLUE2 = PALETTE["blue_mid"]
C_SOFT = PALETTE["blue_soft"]
C_DARK = PALETTE["n_dark"]
C_MID = PALETTE["n_mid"]

# ---------- data: panel CSV, Derbyshire county excluded (Panel C) ----------
df = pd.read_csv(PROC / "uk_ruc_v2_panel.csv", encoding="utf-8-sig")
df = df[df["Local Authority"] != "Derbyshire [note 8, 12]"]
df["year"] = df["FYE"].str.extract(r"(\d{4})").astype(int)
df["A"] = pd.to_numeric(df["pct_red_A"], errors="coerce")

groups = ["Predominantly Urban", "Urban with Significant Rural", "Predominantly Rural"]
years = sorted(df["year"].unique())
means = {g: df[df["ruc3"] == g].groupby("year")["A"].mean().reindex(years).values
         for g in groups}
n_la = {g: int(df[df["ruc3"] == g]["ONS Area Code"].nunique()) for g in groups}

expected = {
    "Predominantly Urban": [5.7, 5.8, 6.3, 6.5, 6.4, 7.0, 7.1, 4.4, 4.2, 4.2,
                            3.9, 3.6, 5.3, 4.2, 4.3, 5.0, 4.8, 5.5, 5.4],
    "Urban with Significant Rural": [5.3, 5.1, 4.5, 4.7, 4.7, 3.8, 3.5, 2.6, 2.3,
                                     2.5, 2.6, 2.7, 2.7, 3.0, 2.8, 3.2, 3.0, 3.3, 3.5],
    "Predominantly Rural": [3.9, 4.3, 4.8, 5.2, 5.1, 4.2, 3.6, 3.5, 3.2, 2.9,
                            2.9, 2.6, 2.7, 2.9, 2.9, 2.9, 3.2, 3.2, 3.7],
}
for g in groups:
    ok = np.allclose(means[g], expected[g], atol=0.051)
    print(f"[verify] {g}: n_LA={n_la[g]} match Panel C={ok}")
    assert ok, f"{g} group means do not match uk_ruc_v2_out.txt Panel C"

gap = means["Predominantly Urban"] - means["Predominantly Rural"]

X = np.column_stack([np.ones(len(years)), np.asarray(years, dtype=float)])
beta, *_ = np.linalg.lstsq(X, gap, rcond=None)
resid = gap - X @ beta
se = np.sqrt(np.sum(resid ** 2) / (len(years) - 2) * np.linalg.inv(X.T @ X)[1, 1])
print(f"[verify] gap 2008={gap[0]:+.1f} 2026={gap[-1]:+.1f} "
      f"trend={beta[1]:+.4f} pp/yr (se={se:.4f})")

# ---------- figure ----------
fig = plt.figure(figsize=(W_MAIN, 2.9))
# Side-by-side panels (ED form), not stacked
gs = fig.add_gridspec(1, 2, wspace=0.38,
                      left=0.085, right=0.985, top=0.88, bottom=0.17)
ax = fig.add_subplot(gs[0, 0])
axg = fig.add_subplot(gs[0, 1])

colors = {"Predominantly Urban": C_BLUE,
          "Urban with Significant Rural": C_BLUE2,
          "Predominantly Rural": C_SOFT}
labels = {"Predominantly Urban": f"Urban (n = {n_la['Predominantly Urban']})",
          "Urban with Significant Rural": f"Urban with significant rural (n = {n_la['Urban with Significant Rural']})",
          "Predominantly Rural": f"Rural (n = {n_la['Predominantly Rural']})"}
# markers two font-size steps larger (ms 3 -> 5.5)
for g in groups:
    ax.plot(years, means[g], color=colors[g], lw=1.2, marker="o", ms=5.5,
            mfc="white", mec=colors[g], mew=0.7, label=labels[g])
ax.set_xlabel("Financial year ending")
ax.set_ylabel("Mean %red, A roads (%)")
ax.set_xticks(range(2008, 2027, 3))
ax.set_ylim(0, 8.5)
ax.legend(loc="lower right", handlelength=1.2, fontsize=FS_BASE)

# markers two font-size steps larger (ms 3 -> 5.5)
axg.plot(years, gap, color=C_DARK, lw=1.2, marker="o", ms=5.5, mfc="white",
         mec=C_DARK, mew=0.7)
axg.axhline(0, color=C_MID, lw=0.8, ls=(0, (3, 2)))
axg.set_xlabel("Financial year ending")
axg.set_ylabel("Urban − rural gap (pp)")
axg.set_xticks(range(2008, 2027, 3))
axg.set_ylim(-1.2, 5.2)
axg.text(0.04, 0.92,
         f"gap trend {beta[1]:+.3f} pp yr$^{{-1}}$\n(s.e. {se:.3f}, n.s.)",
         transform=axg.transAxes, fontsize=FS_BASE, va="top",
         bbox=dict(fc="white", ec="none", alpha=0.7))

panel_label(ax, "a")
panel_label(axg, "b")

save_all(fig, "ED_Fig_4")
print("done")

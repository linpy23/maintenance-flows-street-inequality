# -*- coding: utf-8 -*-
"""figSI2_sandiego_income, Extended Data Fig. 5: San Diego 2016->2023 PCI change
by income decile (panel a) and the FY2024-28 plan funded rate (panel b).

Contract (five points):
1. Core conclusion: the poorest decile deteriorated fastest
 (dPCI -8.99) while funded rates were flat across income deciles
 (4.4-7.8%; Spearman -0.127, p = 0.726), the knob reaches communities
 but does not offset income-driven deterioration (dPCI rho = +0.709,
 p = 0.0217).
2. Evidence chain: two side-by-side panels; values from
 sandiego_unify_caliber_out.txt (canonical domain = 31,460 plan
 segments with 2023 PCI; income subdomain n = 30,208; network overall
 funded 6.23%; overall paired mean dPCI -4.43, n = 29,388).
3. Archetype: two-panel ED.
4. Backend: Python/matplotlib exclusively.
5. Export: PDF only (fonttype 42), Arial 6.5/7.5/9, 183 mm, white bg.

Redesign: bars in the cool family, funded-rate line in the accent violet,
statistics annotated in the panel.
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from fig_common import PALETTE, FS_BASE, W_MAIN, save_all, panel_label
import matplotlib.pyplot as plt

C_BAR = PALETTE["blue_mid"]
C_VIOLET = PALETTE["violet"]
C_MID = PALETTE["n_mid"]
C_DARK = PALETTE["n_dark"]

deciles = np.arange(1, 11)
dpci = np.array([-8.99, -6.12, -6.53, -3.44, -6.85, -2.65, -1.64, -2.37, -0.75, -4.95])
funded = np.array([6.69, 5.79, 7.81, 6.32, 7.38, 5.56, 4.40, 5.03, 7.05, 6.80])
OVERALL_FUNDED = 6.23 # network overall (canonical 31,460 domain)

assert abs(funded.mean() - 6.29) < 0.05, funded.mean() # decile-set overall
assert abs(dpci.mean() - (-4.43)) < 0.05, dpci.mean()
print(f"[verify] mean funded {funded.mean():.2f}% (decile set: 6.29; "
 f"network: 6.23), mean dPCI {dpci.mean():.2f} (out: -4.43)")

fig = plt.figure(figsize=(W_MAIN, 2.7))
# Two side-by-side ED panels (a: dPCI bars, b: funded-rate line); the twin
# axes, the legend and their mm calibrations are obsolete
gs = fig.add_gridspec(1, 2, wspace=0.36,
                      left=0.085, right=0.985, top=0.88, bottom=0.17)
ax = fig.add_subplot(gs[0, 0])
axf = fig.add_subplot(gs[0, 1])

# ---- a) condition change by income decile ----
ax.bar(deciles, dpci, width=0.62, color=C_BAR, edgecolor="none")
ax.axhline(0, color=C_MID, lw=0.8)
ax.set_xlabel("Income decile (1 = poorest)")
ax.set_ylabel("Mean ΔPCI 2016 to 2023 (points)")
ax.set_xticks(deciles)
ax.set_ylim(-10.6, 1.4)
ax.text(0.03, 0.965, "deterioration fastest in the poorest decile",
 transform=ax.transAxes, fontsize=FS_BASE, ha="left", va="top",
 color=C_DARK)
ax.text(0.02, 0.055, "ΔPCI: ρ = +0.709 (p = 0.0217)",
 transform=ax.transAxes, fontsize=FS_BASE, ha="left", va="bottom",
 color=C_DARK)
panel_label(ax, "a")

# ---- b) funded rate by income decile ----
axf.plot(deciles, funded, color=C_VIOLET, lw=1.2, marker="o", ms=5.5,
 mfc="white", mec=C_VIOLET, mew=0.8)
axf.axhline(OVERALL_FUNDED, color=C_VIOLET, lw=0.8, ls=(0, (3, 2)), alpha=0.7)
# "overall 6.23%" 8 mm left (panel 197.8 pt, xlim
# span 9.9 units -> 19.98 pt/unit, 8 mm = 1.135 units, x 10.15 -> 9.015);
# A further 5 mm left (0.709 units, x 9.015 -> 8.306)
axf.text(8.306, OVERALL_FUNDED + 0.15, "overall 6.23%", color=C_VIOLET,
 fontsize=FS_BASE, ha="right")
axf.set_xlabel("Income decile (1 = poorest)")
axf.set_ylabel("Funded rate, FY2024–28 plan (%)")
axf.set_xticks(deciles)
axf.set_ylim(0, 12.5)
axf.text(0.98, 0.055, "funded: ρ = −0.127 (p = 0.726)",
 transform=axf.transAxes, fontsize=FS_BASE, ha="right", va="bottom",
 color=C_VIOLET)
panel_label(axf, "b")

save_all(fig, "ED_Fig_5")
print("done")

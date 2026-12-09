# -*- coding: utf-8 -*-
"""fig2_rq1_panel — income gradients in the stock, four regimes.

Contract (five points):
1. Core conclusion: condition stocks show weak-to-zero income gradients in
   three regimes (US six cities, England, China districts) but Japan adds a
   fourth shape — a significant pro-affluent bridge-stock gradient that is
   currently narrowing (ED Fig. 5).
2. Evidence chain: a) six-city decile curves with uniform axes and uniform
   rho/p corner annotations; b) England %red vs deprivation scatter
   (rho = -0.020, p = 0.83); c) China district contract flow vs income
   (rho = -0.480, p = 0.008, pro-poor; by-city primary; Guangzhou added
   2026-10-26, n = 7, rho = -0.643, p = 0.119); d) Japan 47
   prefectures: local-bridge judgment III/IV share vs per-capita
   prefectural income (FY2023), extremes labelled (Niigata/Nagano vs
   Shiga/Miyazaki).
3. Archetype: quantitative grid.
4. Backend: Python/matplotlib exclusively.
5. Export: PDF only (fonttype 42), Arial 6.5/7.5/9, 183 mm, white bg.

Japan data/expected values come from ED_Fig_4.py (single loader shared
with ED_Fig_5); expected numbers are parsed from the precheck out.txt files.
Layout: 2x2 (a top-left six mini panels, b top-right England, c bottom-left
China, d bottom-right Japan).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from fig_common import (BASE, PROC, RAW, PALETTE, C_BJ, C_SH, FS_BASE,
                        W_MAIN, save_all, panel_label)
from romanize_zh import CITY_EN
from ED_Fig_4 import (load_jp_stock, load_income23, jp_expected_from_outtxt,
                       JP_LABEL)
import matplotlib.pyplot as plt

C_BLUE = PALETTE["blue_dark"]
C_BLUE2 = PALETTE["blue_mid"]
C_VIOLET = PALETTE["violet"]
C_DARK = PALETTE["n_dark"]
C_MID = PALETTE["n_mid"]

# ======================= panel a: six US cities =======================
PANELS = [
    ("Pittsburgh", "Pittsburgh"),
    ("SF", "San Francisco"),
    ("Denver", "Denver"),
    ("Seattle", "Seattle"),
    ("Austin", "Austin"),
    ("NYC", "New York City"),
]
df = pd.read_csv(PROC / "rq1_all_cities.csv")

# ======================= panel b: England =======================
uk_path = RAW / "uk" / "rdc" / "rdc0120__RDC0120_A_Road_and_Motorway.csv"
r = pd.read_csv(uk_path, low_memory=False)
r = r.loc[:, ~r.columns.duplicated()].copy()
fy_cols = [c for c in r.columns if c.startswith("FYE")][:19]
keep = ["ONS Area Code", "Region", "Local Authority"] + fy_cols
r = r[keep].copy()
for c in fy_cols:
    r[c] = pd.to_numeric(r[c].astype(str).str.replace(r"[\[\]x-z]", "", regex=True),
                         errors="coerce")
r = r.dropna(subset=["ONS Area Code"])
r["n_recent"] = r[fy_cols[-3:]].notna().sum(axis=1)
r = r[r["n_recent"] >= 2].copy()

imd = pd.read_csv(RAW / "uk" / "imd" /
                  "File_7_-_All_IoD2019_Scores__Ranks__Deciles_and_Population_Denominators.csv",
                  low_memory=False)
lad_code = "Local Authority District code (2019)"
la = imd.groupby(lad_code).agg(inc_mean=("Income Score (rate)", "mean")).reset_index()
j = r.merge(la, left_on="ONS Area Code", right_on=lad_code, how="inner")
j3 = j.dropna(subset=["FYE 2025", "inc_mean"])
rho_uk, p_uk = spearmanr(j3["FYE 2025"], j3["inc_mean"])
print(f"[UK] n={len(j3)} rho={rho_uk:.3f} p={p_uk:.3f}  (expect 120 / -0.020 / 0.831)")

# ======================= panel c: China =======================
cc = pd.read_csv(PROC / "ccgp_row_district_v2.csv", encoding="utf-8-sig")
cc = cc[cc["区县_补全"] != "未识别"].copy()
cc["count"] = 1
cc_dist = cc.groupby(["城市", "区县_补全"], as_index=False)["count"].sum()

inc = pd.read_csv(RAW / "cn" / "income" / "beijing_shanghai_district_income.csv",
                  encoding="utf-8-sig")
inc["dist_norm"] = inc["区县"].str.replace("区$", "", regex=True)
cc_dist["dist_norm"] = cc_dist["区县_补全"].str.replace("区$", "", regex=True)
m = cc_dist.merge(inc[["城市", "dist_norm", "人均可支配收入_元"]],
                  on=["城市", "dist_norm"], how="inner")
rho_cn, p_cn = spearmanr(m["count"], m["人均可支配收入_元"])
print(f"[CN pooled] n={len(m)} rho={rho_cn:.3f} p={p_cn:.3f}  (expect 29 / -0.480 / 0.008)")
for city in ["北京", "上海"]:
    sub = m[m["城市"] == city]
    rr, pp = spearmanr(sub["count"], sub["人均可支配收入_元"])
    print(f"[CN {CITY_EN[city]}] n={len(sub)} rho={rr:.3f} p={pp:.3f}")
bjy = m[m["城市"] == "北京"]
shy = m[m["城市"] == "上海"]
rb, pb = spearmanr(bjy["count"], bjy["人均可支配收入_元"])
rs, ps = spearmanr(shy["count"], shy["人均可支配收入_元"])

# Guangzhou (2024–2025 collection; main test n = 7 districts with flow)
gzf = pd.read_csv(RAW / "cn" / "guangzhou" / "ccgp_guangzhou_district_flow.csv",
                  encoding="utf-8-sig")
gzi = pd.read_csv(RAW / "cn" / "income" / "guangzhou_district_income.csv",
                  encoding="utf-8-sig")
gzi24 = gzi[gzi["年份"] == 2024].copy()
gzi24["dist_norm"] = gzi24["区"].str.replace("区$", "", regex=True)
gzf["dist_norm"] = gzf["采购人区"].str.replace("区$", "", regex=True)
gz = gzf.merge(gzi24[["dist_norm", "人均可支配收入_元"]], on="dist_norm")
gz = gz[gz["合同公告数"] > 0].copy()
rgz, pgz = spearmanr(gz["合同公告数"], gz["人均可支配收入_元"])
print(f"[CN Guangzhou] n={len(gz)} rho={rgz:.3f} p={pgz:.3f}  "
      f"(expect 7 / -0.643 / 0.119)")

# ======================= panel d: Japan =======================
jp_exp = jp_expected_from_outtxt()          # authoritative numbers, out.txt
jp_stock = load_jp_stock()
jp_inc = load_income23()
m_jp = jp_stock[jp_stock["report"] == "r07"].merge(jp_inc, on="prefecture")
rho_jp, p_jp = spearmanr(m_jp["poor_share"], m_jp["income_pc"])
assert abs(rho_jp - jp_exp["rho07"]) < 1e-3, (rho_jp, jp_exp["rho07"])
assert p_jp < 0.05
print(f"[JP Fig_2d] n={len(m_jp)} rho={rho_jp:+.3f} p={p_jp:.3f}  "
      f"(expect {jp_exp['rho07']:+.3f} / {jp_exp['p07']:.3f} "
      f"from jp_precheck_out.txt)")
JP_ANNOT = [("長野県", 1.048, 0.00, "left"),   # max r07 (14.0%) and min r07
            ("新潟県", 0.842, 0.19, "left"),   # (2.2%), the two historical
            ("滋賀県", 1.026, -1.05, "left"),  # extremes
            ("宮崎県", 1.016, -1.14, "left")]  # (x multiplier, dy, ha)

# ================================ figure =================================
fig = plt.figure(figsize=(W_MAIN, 5.1))
gs = fig.add_gridspec(2, 2, left=0.075, right=0.985, top=0.93, bottom=0.09,
                      wspace=0.34, hspace=0.46)

# ---- panel a: six-city inner grid (uniform axes + uniform annotations) ----
inner = gs[0, 0].subgridspec(2, 3, wspace=0.30, hspace=0.44)
letters = ["i", "ii", "iii", "iv", "v", "vi"]
for i, (city, title) in enumerate(PANELS):
    ax = fig.add_subplot(inner[i // 3, i % 3])
    g = df[df.city == city]
    rho, p = g.rho.iloc[0], g.p.iloc[0]
    ax.plot(g.decile, g.mean_pct, "-", color=C_BLUE, lw=1.2, zorder=1)
    ax.plot(g.decile, g.mean_pct, "o", mfc="white", mec=C_BLUE,
            mew=0.8, ms=3, zorder=2)
    ax.set_xlim(0.85, 10.15)  # margin so decile 1/10 markers are not half-clipped
    ax.set_xticks([2, 4, 6, 8, 10])
    ax.set_ylim(40, 60)
    ax.set_yticks([40, 45, 50, 55, 60])
    if i >= 3:
        ax.set_xlabel("Income decile")
    if i % 3 == 0:
        ax.set_ylabel("Mean condition\npercentile")
    # uniform annotation scheme: title above panel, rho/p top-left
    ax.set_title(title, fontsize=FS_BASE,
                 fontweight="bold", loc="left", pad=2)
    ax.text(0.03, 0.965, f"ρ = {format(rho, '+.3f').replace('-', '\u2212')}\np = {p:.3f}",
            transform=ax.transAxes, fontsize=6.5, ha="left", va="top",
            color=C_DARK)
pa = gs[0, 0].get_position(fig)
# "a" uses the same x as the panel_label() letters of the lower panels
# (left edge - 0.16 * column width), so it lines up vertically with "c";
# anchored slightly ABOVE the cell top so the text clears the inner
# mini-panel titles (the earlier placement overlapped "Pittsburgh")
lab_x = pa.x0 - 0.16 * pa.width
fig.text(lab_x, pa.y1 + 0.030, "a", fontsize=9, fontweight="bold",
         ha="left", va="bottom")
fig.text(lab_x + 0.03, pa.y1 + 0.030, "Six US cities", fontsize=8,
         fontweight="bold", ha="left", va="bottom")

# ---- panel b: England scatter ----
axb = fig.add_subplot(gs[0, 1])
axb.scatter(j3["inc_mean"], j3["FYE 2025"], s=25, color=C_BLUE2,
            edgecolor="white", linewidth=0.4, zorder=3)
axb.set_xlim(0, 0.32)
axb.set_ylim(0, 21)
axb.set_xticks([0, 0.1, 0.2, 0.3])
axb.set_xlabel("local-authority income deprivation score")
axb.set_ylabel("%red, A roads (FYE2025)")
panel_label(axb, "b")
axb.text(0.03, 1.04, "England", transform=axb.transAxes, fontsize=8,
         fontweight="bold", ha="left", va="bottom")
axb.text(0.03, 0.885, f"n = {len(j3)}\nρ = {format(rho_uk, '.3f').replace('-', '\u2212')}, p = {p_uk:.2f}",
         transform=axb.transAxes, fontsize=FS_BASE, ha="left", va="top",
         color=C_DARK, bbox=dict(facecolor="white", edgecolor="none", pad=1))

# ---- panel c: China scatter ----
axc = fig.add_subplot(gs[1, 0])
axc.scatter(bjy["人均可支配收入_元"] / 1e4, bjy["count"], s=25,
            color=C_BJ, marker="o", edgecolor="white", linewidth=0.4,
            label=CITY_EN["北京"], zorder=3)
axc.scatter(shy["人均可支配收入_元"] / 1e4, shy["count"], s=25,
            color=C_SH, marker="s", edgecolor="white", linewidth=0.4,
            label=CITY_EN["上海"], zorder=3)
axc.scatter(gz["人均可支配收入_元"] / 1e4, gz["合同公告数"], s=25,
            color=C_VIOLET, marker="^", edgecolor="white", linewidth=0.4,
            label="Guangzhou", zorder=3)
axc.set_yscale("log")
axc.set_yticks([1, 3, 10, 30, 100, 300])
axc.set_yticklabels(["1", "3", "10", "30", "100", "300"])
axc.set_ylim(0.8, 300)
axc.set_xlim(4, 12)
axc.set_xticks([4, 6, 8, 10, 12])
axc.set_xlabel("District income (10$^{4}$ CNY yr$^{-1}$)")
axc.set_ylabel("Contracts per district")
axc.legend(loc="upper right", fontsize=6.5, bbox_to_anchor=(1.029, 1.0))
panel_label(axc, "c")
axc.text(0.03, 1.04, "China (Beijing, Shanghai & Guangzhou)",
         transform=axc.transAxes, fontsize=8, fontweight="bold", ha="left",
         va="bottom")
axc.text(0.07, 0.994,
         f"pooled n = {len(m)} (Beijing + Shanghai)\nρ = {format(rho_cn, '.3f').replace('-', '\u2212')}, p = {p_cn:.3f}\n"
         "pro-poor direction; by-city primary",
         transform=axc.transAxes, fontsize=FS_BASE, ha="left", va="top",
         color=C_DARK, bbox=dict(facecolor="white", edgecolor="none", pad=1))
axc.text(0.03, 0.05,
         f"Beijing ρ = {format(rb, '.3f').replace('-', '\u2212')} (p = {pb:.2f})\nShanghai ρ = {format(rs, '.3f').replace('-', '\u2212')} (p = {ps:.2f})\n"
         f"Guangzhou ρ = {format(rgz, '.3f').replace('-', '\u2212')} (p = {pgz:.3f}, n = {len(gz)})",
         transform=axc.transAxes, fontsize=6.5, ha="left", va="bottom",
         color=C_MID)

# ---- panel d: Japan scatter ----
axd = fig.add_subplot(gs[1, 1])
axd.scatter(m_jp["income_pc"], m_jp["poor_share"] * 100, s=25, color=C_BLUE2,
            edgecolor="white", linewidth=0.4, zorder=3)
for name, xmult, dy, ha in JP_ANNOT:
    row = m_jp[m_jp["prefecture"] == name].iloc[0]
    x, y = row["income_pc"], row["poor_share"] * 100
    axd.scatter([x], [y], s=40, facecolor="none", edgecolor=C_DARK,
                linewidth=0.8, zorder=4)
    axd.text(x * xmult, y + dy, JP_LABEL[name], fontsize=6.5, ha=ha,
             va="center", color=C_DARK)
axd.set_xscale("log")
axd.set_xlim(2000, 7000)
axd.set_xticks([2000, 3000, 4000, 6000])
axd.set_xticklabels(["2000", "3000", "4000", "6000"])
axd.set_ylim(0, 16)
axd.set_yticks([0, 5, 10, 15])
axd.set_xlabel("Per-capita income (10$^{3}$ JPY yr$^{-1}$)")
axd.set_ylabel("Local bridges judged III/IV (%)")
panel_label(axd, "d")
# title above the axes: the Nagano outlier (max poor share) sits right under
# the inside top-left corner, so the title goes outside the data area
axd.text(0.03, 1.04, "Japan: bridges, pro-affluent gradient",
         transform=axd.transAxes, fontsize=8, fontweight="bold", ha="left",
         va="bottom")
axd.text(0.97, 0.965, f"n = {len(m_jp)}\nρ = {format(rho_jp, '.3f').replace('-', '\u2212')}, p = {p_jp:.3f}",
         transform=axd.transAxes, fontsize=FS_BASE, ha="right", va="top",
         color=C_DARK)

save_all(fig, "Fig_2")

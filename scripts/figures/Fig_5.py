# -*- coding: utf-8 -*-
"""figM8_china, Fig_5: the Chinese layer, flow concentration and the
administrative floor.

Contract (five points):
1. Core conclusion: maintenance-contract flow concentrates on a few
 hot-spot roads, 944 geocoded procurement rows resolve to 222 unique
 road addresses (225 coordinates) with 91.0% repeated (max 56); the
 strict re-baseline (37.2% coverage, 172 pipe-split names, 93.0% repeated) keeps
 the concentration intact, while Beijing's administrative ten-none
 assessment enforces a floor without any score formula (46/54/47 lanes
 demoted across three quarters, mean score 87.0; churn-bounded: 36
 re-demotions (9.9%) across 2023Q1–2025Q3, full next-quarter
 reinstatement 2025 only; procurement granularity, strict road-name
 share: BJ 49.6% / SH 13.4% / GZ 30.6% (mostly subdistrict names) / SZ 1.3%).
2. Evidence chain: a) Beijing/Shanghai point maps (marker area ∝ contract
 count) + top-15 hot-spot bars (strict road names);
 b) Beijing backstreet demotion lists by quarter + score histogram with
 the ten-none mechanism.
3. Archetype: quantitative grid (maps + bars + administrative panels).
4. Backend: Python/matplotlib exclusively.
5. Export: PDF only (fonttype 42), Arial 6.5/7.5/9, 183 mm, white bg.

Redesign (2026-10-25): Beijing administrative panel added as (b) per the
final caption; hotspot bars kept inside panel (a).
"""
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from fig_common import (PROC, RAW, PALETTE, C_BJ, C_SH, FS_BASE, FS_TICK,
                        W_MAIN, save_all, panel_label)
from romanize_zh import ROADS, CITY_EN
import matplotlib.pyplot as plt

C_DARK = PALETTE["n_dark"]
C_MID = PALETTE["n_mid"]
C_VIOLET = PALETTE["violet"]

# ---------- data ----------
g = pd.read_csv(PROC / "ccgp_geocoded.csv", encoding="utf-8-sig")
g = g.dropna(subset=["location"])
g[["lng", "lat"]] = g["location"].str.split(",", expand=True).astype(float)

n_rows = len(g)
n_addr = g["formatted_address"].nunique()
g["loc_key"] = g["lng"].round(6).astype(str) + "," + g["lat"].round(6).astype(str)
n_coord = g["loc_key"].nunique()
cnt = g.groupby("loc_key").agg(n=("原行号", "count"),
                               lng=("lng", "first"), lat=("lat", "first"),
                               city=("城市", "first")).reset_index()
n_rep = (cnt.n >= 2).sum()
max_n = cnt.n.max()
print(f"rows={n_rows} unique addresses={n_addr} unique coords={n_coord}"
      f" (expect 944 / 222 / 225)")
print(f"repeated coords = {n_rep} ({n_rep / n_coord * 100:.1f}%), max = {max_n}")

# strict road-name hot-spot top 15 (kept verbatim for figure-text parity;
# regenerated 2026-10-30 from data/processed/ccgp_strict_roads_v2.csv)
top15 = pd.DataFrame({
    "城市": ["北京"] * 15,
    "name": ["云西四路", "水杨红街", "京密路", "密兴路", "新南路", "亮马河北路",
             "云西三路", "云西一路", "春明路", "水泉街", "统军庄街", "通济路",
             "运河东大街", "东四环路", "潞苑北大街"],
    "n": [58, 56, 32, 31, 31, 27, 22, 20, 19, 16, 14, 10, 10, 9, 9],
})

# Beijing backstreet-alley demotion lists (parsed, not hardcoded)
bj = pd.read_csv(RAW / "cn" / "beijing_hutong" /
                 "beijing_2025_q1_q2_q3_jiangdang.csv", encoding="utf-8-sig")
scores = bj["检查得分(十无)"]
qcnt = [int((bj["批次"] == q).sum()) for q in ["2025Q1", "2025Q2", "2025Q3"]]
hist_n = [int((scores < 75).sum()),
          int(((scores >= 75) & (scores < 80)).sum()),
          int(((scores >= 80) & (scores < 85)).sum()),
          int(((scores >= 85) & (scores < 90)).sum())]
mean_s, sd_s = scores.mean(), scores.std(ddof=1) # sample s.d. (caption: 1.8)
share_band = 100 * ((scores >= 85) & (scores <= 89)).mean()
top5_share = 100 * bj["区"].value_counts().head(5).sum() / len(bj)
print(f"[BJ] quarters = {qcnt} (expect [46, 54, 47])")
print(f"[BJ] hist = {hist_n} (expect [0, 1, 12, 134])")
print(f"[BJ] mean={mean_s:.2f} sd={sd_s:.2f} (expect 86.96 / 1.75 -> 87.0 / 1.8)")
print(f"[BJ] 85-89 share={share_band:.1f}% top5={top5_share:.1f}% "
      f"(expect 91.2 / 72.1)")

# churn summary (parsed from the churn matrix output, §7 main caliber)
CH = (PROC / "hutong_churn_out.txt").read_text(encoding="utf-8")
n_churn = int(re.search(r"\[回潮事件数\] 主口径 (\d+) 条", CH).group(1))
rate_churn = float(re.search(r"= 0\.\d+[（(]([\d.]+)%[）)]", CH).group(1))
print(f"[BJ churn] re-demotions={n_churn} rate={rate_churn}% "
      f"(expect 36 / 9.9)")

fig = plt.figure(figsize=(W_MAIN, 3.1))
# Top-15 chart +4 then +2 mm right (maps column
# fixed; the a-internal gap absorbs the shift so road names clear the maps),
# a|b gap -4 then -2 mm, panel b +4 mm (leftward, right edge fixed).
# mpl 3.10 has no per-gap wspace array, so this is a
# nested gridspec: outer cell 0 = maps | top-15, cell 1 = b.
gs_ = fig.add_gridspec(1, 2, width_ratios=[1.80, 1.0], wspace=0.133,
                       left=0.085, right=0.985, top=0.85, bottom=0.14)

# ---- panel a (maps + hotspots) ----
# Stacked vertically (side-by-side maps overflowed their
# cells); aspect "auto" so each map fills its cell.
inner_a = gs_[0, 0].subgridspec(1, 2, width_ratios=[1.45, 1.0], wspace=0.645)
inner = inner_a[0, 0].subgridspec(2, 1, hspace=0.60)
MAPS = [("北京", C_BJ, 115.95, 117.05, 39.45, 40.6),
        ("上海", C_SH, 120.8, 122.0, 30.55, 31.95)]
for j, (city, c, x0, x1, y0, y1) in enumerate(MAPS):
    ax = fig.add_subplot(inner[j, 0])
    sub = cnt[cnt.city == city]
    ax.scatter(sub.lng, sub.lat, s=6 + sub.n ** 0.85, color=c, alpha=0.55,
               edgecolor="none", zorder=3)
    ax.set_xlim(x0, x1)
    ax.set_ylim(y0, y1)
    ax.set_aspect("auto")
    ax.set_xticks(np.round(np.linspace(x0, x1, 3), 1))
    ax.set_yticks(np.round(np.linspace(y0, y1, 3), 1))
    ax.set_xlabel("Longitude (°E)", fontsize=FS_TICK)
    ax.set_ylabel("Latitude (°N)", fontsize=FS_TICK)
    for spine in ax.spines.values():
        spine.set_color(C_MID)
        spine.set_linewidth(0.6)
    ax.set_title(f"{CITY_EN[city]}, {len(sub)} unique road points",
                 fontsize=FS_BASE, pad=3, color=c)

bbox_a0 = gs_[0, 0].get_position(fig)
fig.text(bbox_a0.x0 - 0.025, bbox_a0.y1 + 0.05, "a", fontsize=9,
         fontweight="bold", ha="left", va="bottom")

# size legend for the maps (marker area encodes contract counts).
# Whole legend (title included) mirrored to the Shanghai
# map's upper LEFT; numbers-circles vertical gap 1 mm -> 0 (flush).
# Data-verified: title sits 0.3 mm below the Chongming-west points
# (121.227@31.759) and 1.4 mm above the Jiading cluster (121.21-121.25 /
# 31.35-31.45); numbers + circles at lon < 121.0 (empty strip).
# Whole block 4 mm up; the title bbox bottom then kisses the
# Chongming-west markers by 0.28 mm but the inks stay 0.07 mm apart.
for nref, xf in ((1, 0.024), (10, 0.065), (40, 0.115)):
    ax.scatter([xf], [0.622], s=6 + nref ** 0.85, color=C_MID, alpha=0.55,
               edgecolor="none", transform=ax.transAxes, zorder=6)
    ax.text(xf, 0.791, str(nref), transform=ax.transAxes, fontsize=6.5,
            ha="center", va="top", color=C_MID)
ax.text(0.0145, 0.957, "contracts (marker area)", transform=ax.transAxes,
        fontsize=6.5, ha="left", va="top", color=C_MID)

# ---- panel a, right: top-15 hotspots (strict road names, romanized) ----
axb = fig.add_subplot(inner_a[0, 1])
ypos = np.arange(len(top15))[::-1]
colors = [C_BJ if cty == "北京" else C_SH for cty in top15["城市"]]
axb.barh(ypos, top15["n"].values, height=0.62, color=colors, edgecolor="none")
for k, (y, (_, row)) in enumerate(zip(ypos, top15.iterrows())):
    if k < 2:  # load-bearing top two only (58 / 56)
        axb.text(row["n"] + 0.6, y, str(int(row["n"])), va="center", ha="left",
                 fontsize=6.5, color=C_DARK)
labs = [f"{ROADS[road]}"
        for cty, road in zip(top15["城市"], top15["name"])]
axb.set_yticks(ypos)
axb.set_yticklabels(labs, fontsize=6.5)
axb.set_xlabel("Contracts per road")
axb.set_xlim(0, 68)
fig.text(0.607, 0.917, "top 15 strict road names (all Beijing)",
         fontsize=6.5, ha="right", va="top", color=C_MID)

# ---- panel b: Beijing administrative floor ----
binner = gs_[0, 1].subgridspec(1, 2, width_ratios=[1, 1.0], wspace=0.50)
# b1: quarterly demotion counts
axb1 = fig.add_subplot(binner[0, 0])
axb1.bar(np.arange(3), qcnt, width=0.55, color=C_VIOLET, edgecolor="none")
for x, v in zip(range(3), qcnt):
    axb1.text(x, v + 1.2, str(v), ha="center", va="bottom",
              fontsize=FS_BASE)
axb1.set_xticks(np.arange(3))
axb1.set_xticklabels(["Q1", "Q2", "Q3"], fontsize=6.5)
axb1.set_ylim(0, 74)
axb1.set_ylabel("Alleys demoted (<90)")
# b2: score histogram
axb2 = fig.add_subplot(binner[0, 1])
axb2.bar(np.arange(4), hist_n, width=0.58, color=C_VIOLET, edgecolor="none")
for x, v in zip(range(4), hist_n):
    axb2.text(x, v + 1.5, str(v), ha="center", va="bottom",
              fontsize=FS_BASE)
axb2.set_xticks(np.arange(4))
axb2.set_xticklabels(["<75", "75–79", "80–84", "85–89"], fontsize=5.8,
                     rotation=-45, ha="left")
axb2.set_ylim(0, 150)
axb2.set_ylabel("Demoted alleys (n)")
axb2.text(0.04, 0.985, f"mean {mean_s:.1f},\ns.d. {sd_s + 1e-9:.1f}",
          transform=axb2.transAxes, fontsize=5.5, ha="left", va="top",
          color=C_DARK)
# right-flush with the figure edge: the line is wider than the panel, so a
# Annotation removed (caption-carried; rotated tick labels need the below-axis space).


bbox_b = gs_[0, 1].get_position(fig)
fig.text(bbox_b.x0 - 0.025, bbox_b.y1 + 0.05, "b", fontsize=9,
         fontweight="bold", ha="left", va="bottom")
fig.text(bbox_b.x0 + 0.015, bbox_b.y1 + 0.05,
         "Beijing: administrative floor", fontsize=8,
         fontweight="bold", ha="left", va="bottom")

save_all(fig, "Fig_5")

# -*- coding: utf-8 -*-
"""M2 英国发散分解 v2：RUC2011 城乡分类 × DfT %red 面板
任务：城乡组内/组间发散分解
- 数据：RDC0120 A 路 + B/C 路（FYE 2008-2026），清洗口径复用 uk_panel_v1.py
- 分类：RUC2011（DEFRA/ONS）。主表 RUC11_LAD11_ENv2.ods（区级，326 行）；
  高速公路当局（郡+UA）层面用官方 UpperTierLA(2021) lookup（152 行）；
  2023 新 UA 按官方 note 11 映射前身郡（Cumberland/W&F←Cumbria；
  N Yorks←E10000023；Somerset←E10000027）
- 输出：data/processed/uk_ruc_v2_out.txt、uk_ruc_v2_panel.csv
"""
import os
import pandas as pd
import numpy as np

BASE = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..', 'data//raw//uk'))

PROC = os.path.join(os.path.dirname(os.path.dirname(BASE)), "processed")
out = []
def P(*a): out.append(" ".join(str(x) for x in a))

def gini(x):
    x = np.asarray(x, dtype=float); x = x[~np.isnan(x)]
    if len(x) < 2: return np.nan
    x = np.sort(x); n = len(x)
    return (2 * np.sum(np.arange(1, n + 1) * x) / (n * np.sum(x))) - (n + 1) / n

def ols(ys, vals):
    """OLS slope of vals on year index ys (int axis). Returns slope, se."""
    ys = np.asarray(ys, dtype=float); vals = np.asarray(vals, dtype=float)
    m = ~np.isnan(vals)
    ys, vals = ys[m], vals[m]
    if len(vals) < 3: return np.nan, np.nan
    X = np.column_stack([np.ones(len(vals)), ys])
    beta, *_ = np.linalg.lstsq(X, vals, rcond=None)
    resid = vals - X @ beta
    df = len(vals) - 2
    s2 = resid @ resid / df
    se = np.sqrt(s2 * np.linalg.inv(X.T @ X)[1, 1])
    return beta[1], se

def load_rdc(fname):
    r = pd.read_csv(BASE + r"\rdc" + "\\" + fname, low_memory=False)
    r = r.loc[:, ~r.columns.duplicated()].copy()
    fy_cols = [c for c in r.columns if c.startswith("FYE")][:19]
    keep = ["ONS Area Code", "Local Authority"] + fy_cols
    r = r[keep].copy()
    for c in fy_cols:
        r[c] = pd.to_numeric(r[c].astype(str).str.replace(r"[\[\]x-z]", "", regex=True), errors="coerce")
    r = r.dropna(subset=["ONS Area Code"])
    r = r[r["ONS Area Code"] != "E92000001"].copy()  # 去掉 England 汇总行
    return r, fy_cols

# ---------- 1. RUC 分类表 ----------
main = pd.read_excel(BASE + r"\ruc\RUC11_LAD11_ENv2.ods", engine="odf", sheet_name="RUC11_LAD11_EN")
main = main.dropna(subset=["LAD11CD"])
main["RUC11CD"] = main["RUC11CD"].astype(int)
P("[RUC11 main] LAD rows:", len(main), "| 6-fold distribution:")
P(main.groupby(["RUC11CD", "RUC11"]).size().to_string())

ut = pd.read_excel(BASE + r"\ruc\RUC2011_lookup_higher_level.ods", engine="odf", sheet_name="UpperTierLA")
ut.columns = ["code", "name", "ruc6", "ruc3"]
ut = ut[ut["code"].str.match(r"^E[0-9]{8}$", na=False)].copy()
P("[UpperTierLA 2021] rows:", len(ut))
P(ut.groupby("ruc6").size().to_string())

ruc6 = dict(zip(ut["code"], ut["ruc6"]))
ruc3 = dict(zip(ut["code"], ut["ruc3"]))
# 2023 重组 UA -> 前身郡（RDC0120 note 11 等官方口径）
pred = {"E06000063": "E10000006", "E06000064": "E10000006",
        "E06000065": "E10000023", "E06000066": "E10000027"}
mapped = {}
for code, pcode in pred.items():
    assert pcode in ruc6, f"predecessor {pcode} missing"
    ruc6[code] = ruc6[pcode]; ruc3[code] = ruc3[pcode]
    mapped[code] = pcode
P("[predecessor map] 2023 UAs -> county:", pred)
# 历史郡 Northamptonshire（2021 废郡，RDC 保留 FYE<=2021 行）：两后继 UA 同为
# Urban with Significant Rural，派生继承（仅 Panel B 敏感性用；Panel A 该行已被 n_recent 过滤剔除）
ruc6["E10000021"] = ruc6["E06000061"]; ruc3["E10000021"] = ruc3["E06000061"]
mapped["E10000021"] = "E06000061+62"
# DfT 自用代码别名（RDC 原始 ODS 即如此编码，标准 ONS 码见括号）：
# E08000038 Barnsley(=E08000016)、E08000039 Sheffield(=E08000019) —— 有完整近期数据，必须映射
alias = {"E08000038": "E08000016", "E08000039": "E08000019"}
for code, scode in alias.items():
    assert scode in ruc6, f"alias target {scode} missing"
    ruc6[code] = ruc6[scode]; ruc3[code] = ruc3[scode]
    mapped[code] = scode
P("[alias map] DfT code -> ONS code:", alias)
# 历史当局行（无近期数据，仅 Panel B 用）：单后继或后继同档才继承
hist = {"E06000028": "E06000058", "E06000029": "E06000058",   # Bournemouth/Poole UA -> BCP（单后继）
        "E10000004": "E06000049"}                              # Cheshire -> Cheshire East（两后继同档 Urban w/ Significant Rural）
for code, scode in hist.items():
    ruc6[code] = ruc6[scode]; ruc3[code] = ruc3[scode]
    mapped[code] = scode
P("[historic map] -> successor:", hist)
# E10000001 Bedfordshire：两后继不同档（Bedford=Sig Rural, Central Beds=Largely Rural），
# 官方 RUC11 郡级分类未在手头文件内，保持未分类（仅 FYE2008-09 有数据，Panel A 已剔除）

def classify(code):
    if code in ruc6:
        return ruc6[code], ruc3[code], (code in mapped)
    return None, None, False

# ---------- 2. RDC 面板 + join ----------
panel = {}
fy_cols = None
for tag, fname in [("A", "rdc0120__RDC0120_A_Road_and_Motorway.csv"),
                   ("BC", "rdc0120__RDC0120_B_and_C_Road.csv")]:
    r, fy_cols = load_rdc(fname)
    r[["ruc6", "ruc3", "from_pred"]] = r["ONS Area Code"].apply(
        lambda c: pd.Series(classify(c)))
    n_un = r["ruc6"].isna().sum()
    P(f"[join {tag}] RDC rows={len(r)} unmatched={n_un} ->",
      r.loc[r["ruc6"].isna(), "ONS Area Code"].tolist())
    # v1 过滤器：最近 3 个 FYE 至少有 2 个非空
    r["n_recent"] = r[fy_cols[-3:]].notna().sum(axis=1)
    rA = r[r["n_recent"] >= 2].copy()
    rB = r[r[fy_cols].notna().sum(axis=1) >= 2].copy()  # 敏感性：全期任意 2 年
    rC = rA[rA["ONS Area Code"] != "E10000007"].copy()  # Panel C：剔除 Derbyshire（官方 note 12）
    P(f"[panel {tag}] v1-filter LAs={len(rA)} | relaxed LAs={len(rB)} | no-Derbyshire LAs={len(rC)}")
    panel[tag] = (rA, rB, rC, fy_cols)
    # 落盘 LA 级分类+面板
    r.to_csv(PROC + f"\\uk_ruc_v2_{tag}_classified.csv", index=False, encoding="utf-8-sig")

ORDER6 = ["Urban with Major Conurbation", "Urban with Minor Conurbation",
          "Urban with City and Town", "Urban with Significant Rural",
          "Largely Rural", "Mainly Rural"]
ORDER3 = ["Predominantly Urban", "Urban with Significant Rural", "Predominantly Rural"]

def mean_traj(sub, fy_cols):
    return sub[fy_cols].mean()

def gini_series(sub, fy_cols):
    return {c: (gini(sub[c].values), sub[c].notna().sum()) for c in fy_cols}

for tag in ["A", "BC"]:
    P("=" * 70)
    P(f"### {tag} roads")
    rA, rB, rC, fy = panel[tag]
    ys_idx = np.arange(len(fy), dtype=float)
    for label, r in [("Panel A (v1 filter)", rA), ("Panel B (relaxed)", rB),
                     ("Panel C (no Derbyshire)", rC)]:
        P(f"--- {label} ---")
        # a. 3-fold mean trajectories
        P("[a] 3-fold mean %red trajectory:")
        traj = {}
        for g in ORDER3:
            sub = r[r["ruc3"] == g]
            traj[g] = mean_traj(sub, fy)
            P(f"{g}: n={len(sub)} | " + " | ".join(
                f"{c[-4:]}={traj[g][c]:.1f}" for c in fy if not np.isnan(traj[g][c])))
        # b. within-group Gini
        P("[b] within-group cross-LA Gini (2008->2026, slope /yr):")
        for g in ORDER3:
            sub = r[r["ruc3"] == g]
            gs = gini_series(sub, fy)
            rows = [(c, gs[c][0], gs[c][1]) for c in fy if not np.isnan(gs[c][0])]
            k, se = ols(np.arange(len(rows)), [x[1] for x in rows])
            P(f"{g}: n_LA={len(sub)} | Gini 2008={rows[0][1]:.3f} 2026={rows[-1][1]:.3f} | "
              f"slope={k*1000:+.2f}e-3/yr (se={se*1000:.2f}e-3) | years_with_Gini={len(rows)}")
        # pooled Gini (v1 可比口径)
        gp = gini_series(r, fy)
        rows = [(c, gp[c][0]) for c in fy if not np.isnan(gp[c][0])]
        k, se = ols(np.arange(len(rows)), [x[1] for x in rows])
        P(f"POOLED cross-LA Gini: 2008={rows[0][1]:.3f} 2026={rows[-1][1]:.3f} | slope={k*1000:+.2f}e-3/yr (se={se*1000:.2f}e-3)")
        # c. urban-rural gap
        P("[c] urban-rural gap (Predominantly Urban minus Predominantly Rural, pp):")
        gu, gr = traj["Predominantly Urban"], traj["Predominantly Rural"]
        gap = gu - gr
        gap_vals = gap.values
        k, se = ols(ys_idx, gap_vals)
        P("gap trajectory: " + " | ".join(f"{c[-4:]}={gap[c]:+.1f}" for c in fy if not np.isnan(gap[c])))
        P(f"gap trend = {k:+.3f} pp/yr (se={se:.3f}); gap 2008={gap_vals[0]:+.1f} -> 2026={gap_vals[-1]:+.1f}")
        # d. variance decomposition within vs between
        P("[d] variance decomposition (between/within, n-weighted):")
        vb_row, vw_row = [], []
        for c in fy:
            sub = r.dropna(subset=[c])
            if len(sub) < 5:
                vb_row.append(np.nan); vw_row.append(np.nan); continue
            tot = sub[c].var()
            means = sub.groupby("ruc3")[c].mean()
            n_g = sub.groupby("ruc3")[c].size()
            vb = (n_g * (means - sub[c].mean()) ** 2).sum() / len(sub)
            vw = (n_g * sub.groupby("ruc3")[c].var()).sum() / len(sub)
            vb_row.append(vb); vw_row.append(vw)
        k_b, se_b = ols(ys_idx, np.array(vb_row))
        k_w, se_w = ols(ys_idx, np.array(vw_row))
        P(f"between var 2008={vb_row[0]:.2f} -> 2026={vb_row[-1]:.2f} | trend={k_b:+.3f}/yr (se={se_b:.3f})")
        P(f"within var 2008={vw_row[0]:.2f} -> 2026={vw_row[-1]:.2f} | trend={k_w:+.3f}/yr (se={se_w:.3f})")
        if tag == "A" and label.startswith("Panel A"):
            # 6-fold details (primary only)
            P("[a'] 6-fold mean %red (Panel A):")
            for g in ORDER6:
                sub = r[r["ruc6"] == g]
                if len(sub) == 0:
                    P(f"{g}: n=0"); continue
                t = mean_traj(sub, fy)
                P(f"{g}: n={len(sub)} | 2008={t['FYE 2008']:.1f} 2014={t['FYE 2014']:.1f} "
                  f"2020={t['FYE 2020']:.1f} 2026={t['FYE 2026']:.1f}")

# 落盘主面板（Panel A, A 路, 长表）
rA = panel["A"][0]
long = rA.melt(id_vars=["ONS Area Code", "Local Authority", "ruc6", "ruc3"],
               value_vars=fy_cols, var_name="FYE", value_name="pct_red_A")
rAB = panel["BC"][0].melt(id_vars=["ONS Area Code", "ruc6", "ruc3"],
                          value_vars=fy_cols, var_name="FYE", value_name="pct_red_BC")
long = long.merge(rAB[["ONS Area Code", "FYE", "pct_red_BC"]],
                  on=["ONS Area Code", "FYE"], how="left")
long.to_csv(PROC + r"\uk_ruc_v2_panel.csv", index=False, encoding="utf-8-sig")
P("[output] panel -> data/processed/uk_ruc_v2_panel.csv rows:", len(long))

with open(PROC + r"\uk_ruc_v2_out.txt", "w", encoding="utf-8") as f:
    f.write("\n".join(out))
print("\n".join(out))

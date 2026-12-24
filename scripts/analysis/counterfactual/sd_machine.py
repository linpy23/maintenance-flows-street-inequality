# -*- coding: utf-8 -*-
"""sd_machine.py — San Diego two-period (endpoint-only) counterfactual machine.

Segment-level machine on the two San
Diego PCI snapshots (2016, 2023) + the FY2024-28 capital paving plan + ACS 2022
block-group income. Two-period transition ONLY (one 7-year step; no trajectory
claims). Count-based budget (no annual $ series exists). Reads raw files
read-only; writes data/processed/sd_machine/.
"""
import json
import os
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import numpy as np
import pandas as pd
import geopandas as gpd
from scipy.stats import spearmanr

BASE = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))
RAW_SD = os.path.join(BASE, "data", "raw", "sandiego")
RAW_ACS = os.path.join(BASE, "data", "raw", "acs")
OUTDIR = os.path.join(BASE, "data", "processed", "sd_machine")
os.makedirs(OUTDIR, exist_ok=True)
OUT_TXT = os.path.join(OUTDIR, "sd_machine_out.txt")
ENDP_CSV = os.path.join(OUTDIR, "sd_machine_endpoints.csv")
SENS_CSV = os.path.join(OUTDIR, "sd_machine_sensitivities.csv")
BOOT_CSV = os.path.join(OUTDIR, "sd_machine_bootstrap.csv")
SEG_CSV = os.path.join(OUTDIR, "sd_segment_inputs.csv")
PARAMS_JSON = os.path.join(OUTDIR, "sd_machine_params.json")

WIN0 = pd.Timestamp("2016-01-01")
WIN1 = pd.Timestamp("2023-12-31")
SEEDS = [42, 7, 2025, 1, 2]
BOOT_SEED = 20261116
N_BOOT = 200

# Published allocation function (SI S6/Table S8; canonical domain = FY2024-28 plan
# rows with 2023 PCI, 31,460 segments): funded rate by 2023 condition decile,
# D1 (worst) .. D10 (best), percent.
PUB_RATES = np.array([3.30, 3.82, 2.80, 3.50, 6.45, 8.30, 10.25, 13.81, 7.64, 2.42]) / 100.0
# Published income-decile anchor set (canonical domain with income, n = 30,208).
PUB = dict(
    canon_n=31460, canon_funded=1960, canon_rate=6.23,
    funded_pci=73.1, unfunded_pci=65.8, d1_pci=16.6,
    dec_rates=[3.30, 3.82, 2.80, 3.50, 6.45, 8.30, 10.25, 13.81, 7.64, 2.42],
    terciles=[3.33, 7.23, 8.13],
    income_n=30208,
    income_rates=[6.69, 5.79, 7.81, 6.32, 7.38, 5.56, 4.40, 5.03, 7.05, 6.80],
    dpci_dec=[-8.99, -6.12, -6.53, -3.44, -6.85, -2.65, -1.64, -2.37, -0.75, -4.95],
    dpci_n=29388, dpci_mean=-4.43,
    rho_inc_fund_dec=-0.127, p_inc_fund_dec=0.726,
    rho_inc_fund_bg=-0.081, p_inc_fund_bg=0.014, n_bg_fund=919,
    rho_inc_dpci_dec=0.709, p_inc_dpci_dec=0.0217,
    rho_inc_dpci_bg=0.161, p_inc_dpci_bg=1.0e-6, n_bg_dpci=917,
)

lines = []


def log(s=""):
    print(s)
    lines.append(s)


def gini(x):
    x = np.sort(np.asarray(x, dtype=float))
    n = len(x)
    idx = np.arange(1, n + 1)
    s = x.sum()
    if s <= 0:
        return np.nan
    return float((2.0 * (idx * x).sum() - (n + 1) * s) / (n * s))


def gini_weighted(x, w):
    o = np.argsort(x)
    xs = np.asarray(x, dtype=float)[o]
    ws = np.asarray(w, dtype=float)[o]
    W = ws.sum()
    xbar = (ws * xs).sum() / W
    if xbar <= 0:
        return np.nan
    lx = np.cumsum(ws * xs)
    lx_prev = np.concatenate([[0.0], lx[:-1]])
    G = 1.0 - (ws * (lx + lx_prev)).sum() / (W * W * xbar)
    return float(G)


def midrank_pct(x):
    r = pd.Series(x).rank(method="average").to_numpy()
    return (r - 0.5) / len(x)


def deciles_by_value(vals):
    """Segment-count deciles: sort by value, rank//(n//10)+1 (published convention)."""
    order = np.argsort(vals, kind="stable")
    n = len(vals)
    dec = np.empty(n, dtype=int)
    dec[order] = np.minimum(np.arange(n) // (n // 10), 9) + 1
    return dec


def decay_step(pci, shape7, rng=None, rsd=None):
    b = np.clip((pci // 10).astype(int), 0, 9)
    nxt = pci + shape7[b] / 7.0
    if rng is not None and rsd is not None:
        nxt = nxt + rng.normal(0.0, rsd[b] / np.sqrt(7.0))
    return np.clip(nxt, 0.0, 100.0)


def apply_treatment(pci, idx_ov, idx_se, R_overlay, J_seal):
    if len(idx_ov):
        pci[idx_ov] = np.clip(np.maximum(pci[idx_ov], R_overlay), 0.0, 100.0)
    if len(idx_se):
        pci[idx_se] = np.clip(pci[idx_se] + J_seal, 0.0, 100.0)


# ----------------------------------------------------------------------------
log("=" * 78)
log("SAN DIEGO TWO-PERIOD COUNTERFACTUAL MACHINE (endpoint-only)")
log("script scripts/analysis/counterfactual/sd_machine.py")
log("=" * 78)

# ---------------- STEP A. load and join -------------------------------------
log("\n[A] DATA LOAD AND JOIN")
plan = pd.read_csv(os.path.join(RAW_SD, "street_paving_plan_datasd.csv"),
                   dtype={"segment_id": str})
plan.columns = [c.strip() for c in plan.columns]
plan["funded"] = (plan["status_of_funding"].astype(str).str.strip() == "Funded").astype(int)
plan["pci16"] = pd.to_numeric(plan["pci_score_2016"], errors="coerce")
plan["pci23"] = pd.to_numeric(plan["pci_score_2023"], errors="coerce")
plan["dpci"] = plan["pci23"] - plan["pci16"]
plan["fy"] = pd.to_numeric(plan["construction_start_fiscal_yr"], errors="coerce")
plan["ptype"] = plan["project_type"].astype(str).str.strip().replace("nan", "")
for d in ["date_last_overlay", "date_last_slurry"]:
    plan[d] = pd.to_datetime(plan[d], errors="coerce")

a16 = pd.read_csv(os.path.join(RAW_SD, "pavement_condition_assessment_2016_datasd.csv"),
                  dtype={"seg_id": str})
b23 = pd.read_csv(os.path.join(RAW_SD, "pavement_condition_assessment_2023_datasd.csv"),
                  dtype={"seg_id": str})
a16["snap16"] = pd.to_numeric(a16["pci"], errors="coerce")
b23["snap23"] = pd.to_numeric(b23["pci"], errors="coerce")
m = plan.merge(a16[["seg_id", "snap16"]], left_on="segment_id", right_on="seg_id", how="left")
m = m.merge(b23[["seg_id", "snap23"]], on="seg_id", how="left")
d16 = float((m.pci16 - m.snap16).abs().max())
d23 = float((m.pci23 - m.snap23).abs().max())
log(f"plan rows {len(plan)}; snapshot rows 2016 {len(a16)} / 2023 {len(b23)}")
log(f"plan PCI vs snapshot PCI max|diff|: 2016 {d16:.2e}, 2023 {d23:.2e} "
    f"(plan table embeds the snapshots {'EXACT' if max(d16, d23) < 1e-9 else 'MISMATCH'})")

geo = gpd.read_file(os.path.join(RAW_SD, "sd_paving_segs_datasd.geojson"))[
    ["iamfloc", "pav_length", "geometry"]]
geo["iamfloc"] = geo["iamfloc"].astype(str)
m = m.merge(geo, left_on="segment_id", right_on="iamfloc", how="left")
m = gpd.GeoDataFrame(m[m.geometry.notna()].copy(), geometry="geometry", crs=geo.crs)
m["pav_length"] = pd.to_numeric(m["pav_length"], errors="coerce")
log(f"segments with geometry: {len(m)}/{len(plan)}; "
    f"length missing {int(m.pav_length.isna().sum())}")

acs = pd.read_csv(os.path.join(RAW_ACS, "acs_income_bg_sandiego.csv"),
                  dtype={"GEO_ID": str, "state": str, "county": str, "tract": str,
                         "block_group": str})
acs["bg_income"] = pd.to_numeric(acs["B19013_001E"], errors="coerce")
inc = acs[["GEO_ID", "bg_income"]].rename(columns={"GEO_ID": "bg_geoid"})
bg = gpd.read_file(os.path.join(RAW_ACS, "tiger", "tl_2022_06_bg.shp"))
bg = bg[bg.GEOID.str.startswith("06073")].copy()
bgp = bg[["GEOID", "geometry"]].rename(columns={"GEOID": "bg_geoid"}).to_crs(4326)
cent = m.to_crs(2230).geometry.centroid.to_crs(4326)
pts = gpd.GeoDataFrame({"segment_id": m["segment_id"].values, "geometry": cent.values},
                       crs=4326)
sj = pts.sjoin(bgp, how="left", predicate="within")[["segment_id", "bg_geoid"]]
m = m.merge(sj, on="segment_id", how="left").merge(inc, on="bg_geoid", how="left")
log(f"TIGER BGs 06073: {len(bg)}; segments not in any BG: {int(m.bg_geoid.isna().sum())}")

# machine stock = paired snapshots + usable income + length
ok = (m.pci16.notna() & m.pci23.notna() & m.bg_income.notna()
      & (m.bg_income != -666666666) & m.pav_length.notna() & (m.pav_length > 0))
st = m[ok].copy().reset_index(drop=True)
n = len(st)
log(f"\nmachine stock: n = {n} (paired 2016+2023 PCI, usable ACS income, positive length)")
log(f"stock funded rows: {int(st.funded.sum())} ({st.funded.mean()*100:.2f}%)")

# ---------------- STEP B. anchor reproduction -------------------------------
log("\n" + "=" * 78)
log("[B] ANCHOR REPRODUCTION (before any counterfactual work)")
log("=" * 78)
anchors = []


def chk(name, got, exp, tol, fmt="{:.2f}"):
    g = float(got)
    ok_ = (abs(g - exp) <= tol) if isinstance(exp, (int, float)) else got == exp
    anchors.append((name, fmt.format(g), fmt.format(exp) if isinstance(exp, (int, float)) else exp,
                    "PASS" if ok_ else "MISMATCH"))
    return ok_


dom = m[m.pci23.notna()].copy()
log("\nB1. canonical domain (FY2024-28 plan rows with 2023 PCI)")
chk("canonical domain n", len(dom), PUB["canon_n"], 0)
chk("canonical funded rows", dom.funded.sum(), PUB["canon_funded"], 0, "{:.0f}")
chk("canonical overall funded rate %", dom.funded.mean() * 100, PUB["canon_rate"], 0.005)
f_pci = dom.loc[dom.funded == 1, "pci23"].mean()
u_pci = dom.loc[dom.funded == 0, "pci23"].mean()
chk("funded PCI mean", f_pci, PUB["funded_pci"], 0.05, "{:.1f}")
chk("unfunded PCI mean", u_pci, PUB["unfunded_pci"], 0.05, "{:.1f}")

dom["dc"] = pd.qcut(dom["pci23"], 10, labels=False, duplicates="drop") + 1
g = dom.groupby("dc")
dec_rates = (g.funded.mean() * 100).round(2)
dec_pci = g.pci23.mean().round(1)
for k in range(10):
    chk(f"condition-decile D{k+1} funded %", dec_rates.iloc[k], PUB["dec_rates"][k], 0.005)
chk("worst-decile mean PCI", dec_pci.iloc[0], PUB["d1_pci"], 0.05, "{:.1f}")
dom["terc"] = pd.qcut(dom["pci23"], 3, labels=["poor", "mid", "good"], duplicates="drop")
terc_rates = (dom.groupby("terc", observed=True).funded.mean() * 100).round(2)
for k, lab in enumerate(["poor", "mid", "good"]):
    chk(f"condition-tercile {lab} funded %", terc_rates.loc[lab], PUB["terciles"][k], 0.005)

# income side: canonical domain ∩ income
di = dom[(dom.bg_income.notna()) & (dom.bg_income != -666666666)].copy()
di = di.sort_values("bg_income").reset_index(drop=True)
ni = len(di)
di["dec"] = np.minimum(np.arange(ni) // (ni // 10), 9) + 1
gi = di.groupby("dec")
inc_rates = (gi.funded.mean() * 100).round(2)
chk("canonical-intersect-income n", ni, PUB["income_n"], 0)
for k in range(10):
    chk(f"income-decile D{k+1} funded %", inc_rates.iloc[k], PUB["income_rates"][k], 0.005)
chk("income funding range low %", inc_rates.min(), min(PUB["income_rates"]), 0.005)
chk("income funding range high %", inc_rates.max(), max(PUB["income_rates"]), 0.005)
r_if, p_if = spearmanr(inc_rates.index, inc_rates.values)
chk("decile rho funded x income", r_if, PUB["rho_inc_fund_dec"], 0.0005, "{:.3f}")
chk("decile p funded x income", p_if, PUB["p_inc_fund_dec"], 0.0005, "{:.3f}")
dpci_dec = di.groupby("dec").dpci.mean()
for k in range(10):
    chk(f"income-decile D{k+1} mean dPCI", dpci_dec.iloc[k], PUB["dpci_dec"][k], 0.005)
chk("paired dPCI n (income set)", di.dpci.notna().sum(), PUB["dpci_n"], 0, "{:.0f}")
chk("paired dPCI mean", di.dpci.mean(), PUB["dpci_mean"], 0.005)
r_dd, p_dd = spearmanr(dpci_dec.index, dpci_dec.values)
chk("decile rho dPCI x income", r_dd, PUB["rho_inc_dpci_dec"], 0.0005, "{:.3f}")
chk("decile p dPCI x income", p_dd, PUB["p_inc_dpci_dec"], 0.001, "{:.4f}")

bgagg = di.groupby("bg_geoid").agg(bg_income=("bg_income", "first"),
                                   n_seg=("segment_id", "size"),
                                   funded_rate=("funded", "mean"),
                                   dpci_mean=("dpci", "mean"))
r_bf, p_bf = spearmanr(bgagg.bg_income, bgagg.funded_rate)
b2 = bgagg[bgagg.dpci_mean.notna()]
r_bd, p_bd = spearmanr(b2.bg_income, b2.dpci_mean)
chk("BG rho funded x income", r_bf, PUB["rho_inc_fund_bg"], 0.0005, "{:.3f}")
chk("BG p funded x income", p_bf, PUB["p_inc_fund_bg"], 0.0005, "{:.3f}")
chk("BG n funded", len(bgagg), PUB["n_bg_fund"], 0, "{:.0f}")
chk("BG rho dPCI x income", r_bd, PUB["rho_inc_dpci_bg"], 0.0005, "{:.3f}")
chk("BG n dPCI", len(b2), PUB["n_bg_dpci"], 0, "{:.0f}")
p_bd_ok = abs(np.log10(p_bd) - np.log10(PUB["p_inc_dpci_bg"])) < 0.1
anchors.append(("BG p dPCI x income (log10 tol 0.1)", f"{p_bd:.2e}",
                f"{PUB['p_inc_dpci_bg']:.0e}", "PASS" if p_bd_ok else "MISMATCH"))

# policy anchors: FY26 PMP update p.9 quote (documented, not recomputable locally)
pmp26 = os.path.join(RAW_SD, "policy", "pmp_fy26_update_2026-04.pdf")
q52 = ""
try:
    import fitz
    doc = fitz.open(pmp26)
    txt = "\n".join(pg.get_text() for pg in doc)
    doc.close()
    flat = " ".join(txt.split())
    q52 = ("52% of streets were selected within communities with equity needs for FY26 "
           "construction, which exceeds the annual goal of 43%")
    anchors.append(("FY26 PMP equity delivery quote (p.9)", "verbatim found" if q52 in flat
                    else "NOT FOUND", "verbatim found",
                    "PASS (documented, not recomputable)" if q52 in flat else "MISMATCH"))
except Exception as e:  # noqa: BLE001
    anchors.append(("FY26 PMP equity delivery quote (p.9)", f"error {e}", "verbatim",
                    "MISMATCH"))
anchors.append(("failing-tail funded rate D1 (tail 3.3%)", f"{dec_rates.iloc[0]:.2f}",
                "3.30", "PASS" if abs(dec_rates.iloc[0] - 3.30) <= 0.005 else "MISMATCH"))

log("\n" + f"{'anchor':58s} {'reproduced':>14s} {'published':>14s}  status")
for r in anchors:
    log(f"{r[0]:58s} {r[1]:>14s} {r[2]:>14s}  {r[3]}")
n_pass = sum(1 for r in anchors if r[3].startswith("PASS"))
log(f"\nANCHORS: {n_pass}/{len(anchors)} PASS")

# ---------------- STEP C. machine components --------------------------------
log("\n" + "=" * 78)
log("[C] MACHINE COMPONENTS (five-element format)")
log("=" * 78)

# C1 stock
pci16 = st.pci16.to_numpy(float)
n = len(st)
bands16 = np.clip((pci16 // 10).astype(int), 0, 9)
log(f"\nC1 STOCK: 2016 PCI cross-section, n = {n}; mean {pci16.mean():.2f}, "
    f"median {np.median(pci16):.2f}, Gini {gini(pci16):.4f}, LW-Gini "
    f"{gini_weighted(pci16, st.pav_length.to_numpy()):.4f}")
log(f"   mass points: PCI16=100 {int((pci16 == 100).sum())} ({100*(pci16==100).mean():.1f}%)")

# C2 deterioration: 7-year delta by 2016 band, clean-untreated segments
st["last_ev"] = np.where(
    st.date_last_overlay.isna() & st.date_last_slurry.isna(), "none",
    np.where(st.date_last_overlay.fillna(pd.Timestamp("1900-01-01"))
             >= st.date_last_slurry.fillna(pd.Timestamp("1900-01-01")),
             "overlay", "seal"))
st["last_dt"] = st[["date_last_overlay", "date_last_slurry"]].max(axis=1)
st["inwin"] = (st.last_dt >= WIN0) & (st.last_dt <= WIN1)
st["fy_inwin_possible"] = (st.funded == 1) & (st.fy <= 2023)
clean = (~st.inwin) & (~st.fy_inwin_possible)
log(f"\nC2 DETERIORATION (two-period; no trajectory claims)")
log(f"   dated in-window events (last event per segment): overlay "
    f"{int((st.inwin & (st.last_ev == 'overlay')).sum())}, seal "
    f"{int((st.inwin & (st.last_ev == 'seal')).sum())}, any {int(st.inwin.sum())}")
log(f"   shape-estimation set (no dated in-window event, no funded FY<=2023): "
    f"{int(clean.sum())} segments")
cl = st[clean]
clb = bands16[clean.to_numpy()]
shape7 = cl.groupby(clb).dpci.mean().reindex(range(10)).to_numpy()
shape_sd = cl.groupby(clb).dpci.std().reindex(range(10)).to_numpy()
shape_n = cl.groupby(clb).size().reindex(range(10)).fillna(0).astype(int)
rsd = np.where(np.isnan(shape_sd), np.nanstd(cl.dpci.to_numpy()),
               shape_sd)  # idiosyncratic 7-yr shock sd by band
log("   band |    n   | 7-yr dPCI (mean) | residual sd")
for b in range(10):
    log(f"   {b:>4d} | {shape_n[b]:>5d} | {shape7[b]:+8.2f}         | {rsd[b]:7.2f}")
log(f"   (idiosyncratic shock sd pooled {np.nanstd(cl.dpci.to_numpy()):.2f}; applied as"
    f" annual shocks sd/sqrt(7) so 7-yr dispersion matches the data)")
pooled7 = float(cl.dpci.mean())
log(f"   pooled clean-untreated 7-yr mean dPCI = {pooled7:+.2f} "
    f"(observed all-paired mean {st.dpci.mean():+.2f}; rating drift visible)")
# slope-1 re-anchored (reversion-free) uniform shape
p16c, p23c = cl.pci16.to_numpy(), cl.pci23.to_numpy()
X = np.column_stack([np.ones(len(p16c)), p16c])
breg = np.linalg.lstsq(X, p23c, rcond=None)[0]
uniform_shape = np.full(10, p23c.mean() - p16c.mean())
log(f"   reversion diagnostic: OLS PCI23 = {breg[0]:.2f} + {breg[1]:.4f} x PCI16 "
    f"(slope << 1 = strong mean reversion between assessments)")
log(f"   uniform (reversion-free) variant shape = constant {uniform_shape[0]:+.2f} per 7 yr")

# C3 treatment effects: overlay reset / seal jump calibrated to dated cohorts
log("\nC3 TREATMENT MAPPING (overlay resets, seal adds; calibrated to dated cohorts)")
ov = st.inwin & (st.last_ev == "overlay")
se = st.inwin & (st.last_ev == "seal")
ov_year = np.clip(st.loc[ov, "last_dt"].dt.year.to_numpy() - 2016, 1, 7)
se_year = np.clip(st.loc[se, "last_dt"].dt.year.to_numpy() - 2016, 1, 7)
ov_p16 = st.loc[ov, "pci16"].to_numpy(float)
se_p16 = st.loc[se, "pci16"].to_numpy(float)
ov_target = float(st.loc[ov, "pci23"].mean())
se_target = float(st.loc[se, "pci23"].mean())
log(f"   overlay cohort n={int(ov.sum())}, mean PCI16 {ov_p16.mean():.1f}, observed mean "
    f"PCI23 {ov_target:.1f} (mean age {ov_year.mean():.1f} yr)")
log(f"   seal cohort    n={int(se.sum())}, mean PCI16 {se_p16.mean():.1f}, observed mean "
    f"PCI23 {se_target:.1f} (mean age {se_year.mean():.1f} yr)")


def cohort_endpoint(pci0, yr, effect, kind, shape):
    pci = pci0.copy()
    for t in range(1, 8):
        pci = decay_step(pci, shape)
        mm = yr == t
        if mm.any():
            if kind == "overlay":
                pci[mm] = np.clip(np.maximum(pci[mm], effect), 0.0, 100.0)
            else:
                pci[mm] = np.clip(pci[mm] + effect, 0.0, 100.0)
    return pci.mean()


def solve(param_lo, param_hi, fn):
    for _ in range(60):
        mid = 0.5 * (param_lo + param_hi)
        if fn(mid) < 0:
            param_lo = mid
        else:
            param_hi = mid
    return 0.5 * (param_lo + param_hi)


R_overlay = solve(60.0, 100.0,
                  lambda r: cohort_endpoint(ov_p16, ov_year, r, "overlay", shape7) - ov_target)
J_seal = solve(0.0, 80.0,
               lambda j: cohort_endpoint(se_p16, se_year, j, "seal", shape7) - se_target)
log(f"   calibrated overlay reset R = {R_overlay:.2f}; seal additive jump J = {J_seal:.2f}")
# sensitivities under the uniform shape
R_overlay_u = solve(60.0, 100.0,
                    lambda r: cohort_endpoint(ov_p16, ov_year, r, "overlay", uniform_shape) - ov_target)
J_seal_u = solve(0.0, 100.0,
                 lambda j: cohort_endpoint(se_p16, se_year, j, "seal", uniform_shape) - se_target)
log(f"   under the uniform shape: R = {R_overlay_u:.2f}, J = {J_seal_u:.2f}")

# C4 allocation and budget
N_t = int(st.funded.sum())
ov_share_funded = (st.loc[st.funded == 1, "ptype"] == "Overlay").mean()
N_ov = int(round(N_t * ov_share_funded))
log(f"\nC4 ALLOCATION + BUDGET (count-based; no annual $ series exists)")
log(f"   observed funded count on stock N_t = {N_t}; overlay share "
    f"{ov_share_funded*100:.1f}% -> N_overlay = {N_ov}, N_seal = {N_t - N_ov}")
log(f"   funded overlay mean PCI23 {st.loc[st.funded == 1].loc[st.ptype == 'Overlay', 'pci23'].mean():.1f}"
    f" vs funded seal {st.loc[st.funded == 1].loc[st.ptype == 'Surface Seal', 'pci23'].mean():.1f}"
    " (overlays go to much worse segments; type assignment convention: overlay to the"
    " worst-current segment share of each rule's selection)")
log(f"   published allocation function (rate by 2023 condition decile, %): "
    + "/".join(f"{r*100:.2f}" for r in PUB_RATES))
stock_dom = st.dropna(subset=["pci23"]).copy()
stock_dom["dc"] = pd.qcut(stock_dom["pci23"], 10, labels=False, duplicates="drop") + 1
stock_rates = (stock_dom.groupby("dc").funded.mean() * 100).round(2).to_numpy()
log("   stock-recomputed rates: " + "/".join(f"{r:.2f}" for r in stock_rates)
    + f" (max |diff| vs published {(abs(stock_rates - PUB_RATES*100)).max():.3f} pp)")

# C5 geometry
log(f"\nC5 GEOMETRY: pav_length (EPSG:2230 ft); median {st.pav_length.median():.0f} ft, "
    f"total {st.pav_length.sum()/5280:.1f} mi")

# income deciles (published convention, segment-count)
inc = st.bg_income.to_numpy(float)
dec_inc = deciles_by_value(inc)  # 1 = poorest
dec_inc_len = None
order_len = np.argsort(inc, kind="stable")
w = st.pav_length.to_numpy(float)
cw = np.cumsum(w[order_len]) / w.sum()
# length-weighted decile: assign by length-weighted income quantile
q = np.linspace(0, 1, 11)[1:10]
cuts = np.interp(q, cw, inc[order_len])
dec_inc_len = np.searchsorted(cuts, inc, side="left") + 1
pct_inc = midrank_pct(inc)  # higher = richer
need = 1.0 - pct_inc           # 1 = poorest
bottom16 = deciles_by_value(pci16) == 1

# ---------------- STEP D. counterfactual replay -----------------------------


def select(rule, pci, k, rng, eligible, f_knob=None, rates=None):
    cand = np.flatnonzero(eligible)
    if k <= 0:
        return np.array([], dtype=int)
    k = min(k, len(cand))
    if rule == "worst":
        order = cand[np.lexsort((rng.random(len(cand)), pci[cand]))]
        return order[:k]
    if rule == "best":
        order = cand[np.lexsort((rng.random(len(cand)), -pci[cand]))]
        return order[:k]
    if rule == "random":
        return rng.choice(cand, size=k, replace=False)
    if rule == "empirical":
        pct = midrank_pct(pci)
        dec = np.clip((pct * 10).astype(int), 0, 9)
        p = rates[dec][cand].astype(float)
        p = p / p.sum()
        return rng.choice(cand, size=k, replace=False, p=p)
    if rule == "knob":
        cond_need = 1.0 - midrank_pct(pci)
        score = f_knob * need + (1.0 - f_knob) * cond_need + rng.random(len(pci)) * 1e-9
        order = np.argsort(-score, kind="stable")
        order = order[np.isin(order, cand, assume_unique=False)]
        return order[:k]
    raise ValueError(rule)


def replay(rule, shape, R_ov, J_s, Nt, Nov, rates, seeds=SEEDS, eligible=None,
           timing="even", f_knob=None, fixed_sets=None, noise=True, collect=None):
    """Endpoint-only replay 2016->2023 (7 annual steps; only the endpoint is used).
    Segments are treated at most once (the plan treats unique segments). Common
    annual shocks across rules for a given seed (separate noise stream).
    fixed_sets: (idx_overlay, idx_seal) for the plan-as-written variant."""
    if eligible is None:
        eligible = np.ones(n, dtype=bool)
    rsd_use = rsd if noise else None
    out = []
    for sd in seeds:
        rng = np.random.default_rng(sd)
        rng_n = np.random.default_rng(sd + 1_000_000) if noise else None
        pci = pci16.copy()
        treated = np.zeros(n, dtype=bool)
        done = done_ov = 0
        if timing == "even":
            targets = [round(Nt * t / 7) for t in range(1, 8)]
            targets_ov = [round(Nov * t / 7) for t in range(1, 8)]
        elif timing == "front":
            targets = [Nt] + [Nt] * 6
            targets_ov = [Nov] + [Nov] * 6
        else:  # back
            targets = [0] * 6 + [Nt]
            targets_ov = [0] * 6 + [Nov]
        for t in range(1, 8):
            pci = decay_step(pci, shape, rng_n, rsd_use)
            if fixed_sets is not None:
                if t == 4:  # plan-as-written: mid-window single delivery
                    idx_ov, idx_se = fixed_sets
                    apply_treatment(pci, idx_ov, idx_se, R_ov, J_s)
                if t == 7:
                    out.append(pci.copy())
                continue
            k_tot = targets[t - 1] - done
            k_ov = targets_ov[t - 1] - done_ov
            avail = eligible & (~treated)
            sel = select(rule, pci, k_tot, rng, avail, f_knob=f_knob, rates=rates)
            if len(sel):
                ordsel = sel[np.argsort(pci[sel], kind="stable")]
                idx_ov = ordsel[:k_ov]
                idx_se = ordsel[k_ov:]
                apply_treatment(pci, idx_ov, idx_se, R_ov, J_s)
                treated[sel] = True
                done += len(sel)
                done_ov += len(idx_ov)
            if t == 7:
                out.append(pci.copy())
                if collect is not None:
                    collect.append(treated.copy())
    return out  # list of endpoint PCI vectors, one per seed


def endpoint_metrics(pci_vecs, dec_inc_use=None, w_use=None):
    if dec_inc_use is None:
        dec_inc_use = dec_inc
    G = np.mean([gini(p) for p in pci_vecs])
    M = np.mean([p.mean() for p in pci_vecs])
    D1 = np.mean([p[dec_inc_use == 1].mean() for p in pci_vecs])
    D10 = np.mean([p[dec_inc_use == 10].mean() for p in pci_vecs])
    TAIL = np.mean([p[bottom16].mean() for p in pci_vecs])
    TOP = np.mean([p[~bottom16 & (deciles_by_value(pci16) == 10)].mean() for p in pci_vecs])
    if w_use is not None:
        GLW = np.mean([gini_weighted(p, w_use) for p in pci_vecs])
    else:
        GLW = np.nan
    return dict(gini=G, gini_lw=GLW, mean=M, d1_inc=D1, d10_inc=D10, gap_d1_d10=D1 - D10,
                tail16=TAIL, top16=TOP)


log("\n" + "=" * 78)
log("[D] ENDPOINT RESULTS (2023; only the endpoint is interpreted)")
log("=" * 78)

specs = {}
log("\nD1. primary spec (band-conditional transition, dual effects, plan count, even timing)")
log(f"   N_t = {N_t} funded segments ({N_t/7:.0f}/yr on a {n:,}-segment stock); "
    f"overlay {N_ov} / seal {N_t - N_ov}")

rows = []
base0 = replay("worst", shape7, R_overlay, J_seal, 0, 0, PUB_RATES, seeds=SEEDS)
mtr = endpoint_metrics(base0)
rows.append(dict(spec="primary", rule="no-treatment", **mtr))
specs["no-treatment"] = base0
for rule, label in [("worst", "worst-first"), ("best", "best-first"), ("random", "random"),
                    ("empirical", "empirical decile")]:
    v = replay(rule, shape7, R_overlay, J_seal, N_t, N_ov, PUB_RATES)
    specs[label] = v
    rows.append(dict(spec="primary", rule=label, **endpoint_metrics(v)))
for fk in [0.10, 0.25, 0.50, 0.75, 1.00]:
    v = replay("knob", shape7, R_overlay, J_seal, N_t, N_ov, PUB_RATES, f_knob=fk)
    lab = f"knob f={fk:.2f}"
    specs[lab] = v
    rows.append(dict(spec="primary", rule=lab, **endpoint_metrics(v)))
# plan as written (funded set; mid-window delivery)
fidx = st.index[st.funded == 1].to_numpy()
fov = st.index[(st.funded == 1) & (st.ptype == "Overlay")].to_numpy()
fse = st.index[(st.funded == 1) & (st.ptype == "Surface Seal")].to_numpy()
v = replay("fixed", shape7, R_overlay, J_seal, N_t, N_ov, PUB_RATES,
           fixed_sets=(fov, fse))
specs["plug-in plan (funded set)"] = v
rows.append(dict(spec="primary", rule="plug-in plan (funded set)", **endpoint_metrics(v)))

prim = pd.DataFrame(rows)
log("\n" + prim.to_string(index=False, float_format=lambda x: f"{x: .4f}"))

# share of the worst-first reduction achieved (vs the no-treatment baseline)
g0 = float(prim.loc[prim.rule == "no-treatment", "gini"].iloc[0])
gw = float(prim.loc[prim.rule == "worst-first", "gini"].iloc[0])
gbb = float(prim.loc[prim.rule == "best-first", "gini"].iloc[0])
log("\nD1b. share of the worst-first inequality reduction (vs no treatment):")
for _, r_ in prim.iterrows():
    if r_.rule in ("no-treatment", "worst-first"):
        continue
    share = (g0 - r_.gini) / (g0 - gw) if g0 != gw else np.nan
    log(f"   {r_.rule:26s} Gini {r_.gini:.4f}; (Gini0-Gini)/(Gini0-Gini_WF) = {share*100:+7.1f}%")
log(f"   (Gini(no treatment) = {g0:.4f}; Gini(worst-first) = {gw:.4f}; "
    f"Gini(best-first) = {gbb:.4f})")

log("\nD2. selection profile of each rule (selected-set diagnostics)")
log("   selected share of each 2016-condition decile (D1..D10) and income decile")
d16_all = deciles_by_value(pci16)
for rule, lab, fk in [("worst", "worst-first", None), ("best", "best-first", None),
                      ("empirical", "empirical decile", None),
                      ("knob", "knob f=0.25", 0.25), ("knob", "knob f=1.00", 1.0)]:
    coll = []
    replay(rule, shape7, R_overlay, J_seal, N_t, N_ov, PUB_RATES, seeds=[SEEDS[0]],
           f_knob=fk, collect=coll)
    ch = coll[0]
    rates_by_d = [ch[d16_all == k + 1].mean() for k in range(10)]
    inc_rates_d = [ch[dec_inc == k + 1].mean() for k in range(10)]
    log(f"   {lab:16s} n selected {int(ch.sum())}; by 2016 condition decile: "
        + " ".join(f"{r:.3f}" for r in rates_by_d)
        + " | by income decile: " + " ".join(f"{r:.3f}" for r in inc_rates_d))

# ---------------- STEP E. sensitivities -------------------------------------
log("\n" + "=" * 78)
log("[E] SENSITIVITIES")
log("=" * 78)
sens_rows = []


def add_sens(spec, results, note=""):
    for lab, v in results.items():
        sens_rows.append(dict(spec=spec, rule=lab, note=note,
                              **endpoint_metrics(v)))


rule_set = [("worst", "worst-first", None), ("best", "best-first", None),
            ("random", "random", None), ("empirical", "empirical decile", None),
            ("knob", "knob f=0.25", 0.25)]


def run_spec(shape, R_ov, J_s, Nt, Nov, rates, eligible=None, timing="even",
             dec_use=None, w_use=None, note=""):
    res = {}
    v0 = replay("worst", shape, R_ov, J_s, 0, 0, rates, seeds=SEEDS)
    res["no-treatment"] = v0
    sens_rows.append(dict(spec=note, rule="no-treatment",
                          **endpoint_metrics(v0, dec_inc_use=dec_use, w_use=w_use)))
    for rule, lab, fk in rule_set:
        v = replay(rule, shape, R_ov, J_s, Nt, Nov, rates, eligible=eligible,
                   timing=timing, f_knob=fk)
        res[lab] = v
        sens_rows.append(dict(spec=note, rule=lab,
                              **endpoint_metrics(v, dec_inc_use=dec_use, w_use=w_use)))
    return res


log("\nE1. single-effect mapping (seal-only and overlay-only portfolios)")
for lab, mode in [("all seal (J only)", "seal"), ("all overlay (reset only)", "overlay")]:
    res = {}
    for rule, rlab, fk in rule_set:
        if mode == "seal":
            v = replay(rule, shape7, R_overlay, J_seal, N_t, 0, PUB_RATES, f_knob=fk)
        else:
            v = replay(rule, shape7, R_overlay, J_seal, N_t, N_t, PUB_RATES, f_knob=fk)
        res[rlab] = v
    log(f"   [{lab}]")
    for rlab, v in res.items():
        mt = endpoint_metrics(v)
        log(f"      {rlab:16s} Gini {mt['gini']:.4f}  mean {mt['mean']:6.2f}  "
            f"D1inc {mt['d1_inc']:6.2f}  D10inc {mt['d10_inc']:6.2f}  tail16 {mt['tail16']:6.2f}")
        sens_rows.append(dict(spec=lab, rule=rlab, **mt))

log("\nE2. eligibility thresholds (treatment universe restricted by 2016 PCI)")
for thr in [85, 70]:
    elig = pci16 < thr
    log(f"   [eligible = PCI16 < {thr}; {int(elig.sum()):,} of {n:,} segments]")
    res = run_spec(shape7, R_overlay, J_seal, N_t, N_ov, PUB_RATES, eligible=elig,
                   note=f"eligibility PCI16<{thr}")
    for rlab, v in res.items():
        mt = endpoint_metrics(v)
        log(f"      {rlab:16s} Gini {mt['gini']:.4f}  mean {mt['mean']:6.2f}  "
            f"tail16 {mt['tail16']:6.2f}  D1inc {mt['d1_inc']:6.2f}")

log("\nE3. uniform (reversion-free) transition shape; jumps recalibrated")
res = run_spec(uniform_shape, R_overlay_u, J_seal_u, N_t, N_ov, PUB_RATES,
               note="uniform shape (reversion-free)")
for rlab, v in res.items():
    mt = endpoint_metrics(v)
    log(f"      {rlab:16s} Gini {mt['gini']:.4f}  mean {mt['mean']:6.2f}  "
        f"tail16 {mt['tail16']:6.2f}  D1inc {mt['d1_inc']:6.2f}  D10inc {mt['d10_inc']:6.2f}")

log("\nE4. budget: dated in-window delivery count (last event per segment)")
N_dated = int(st.inwin.sum())
N_ov_dated = int((st.inwin & (st.last_ev == "overlay")).sum())
log(f"   N_dated = {N_dated} ({N_ov_dated} overlay / {N_dated - N_ov_dated} seal)")
res = run_spec(shape7, R_overlay, J_seal, N_dated, N_ov_dated, PUB_RATES,
               note="budget = dated in-window count")
for rlab, v in res.items():
    mt = endpoint_metrics(v)
    log(f"      {rlab:16s} Gini {mt['gini']:.4f}  mean {mt['mean']:6.2f}  "
        f"tail16 {mt['tail16']:6.2f}  D1inc {mt['d1_inc']:6.2f}")

log("\nE5. timing of delivery (front = all in year 1; back = all in year 7)")
for tm in ["front", "back"]:
    log(f"   [{tm}-loaded]")
    res = run_spec(shape7, R_overlay, J_seal, N_t, N_ov, PUB_RATES, timing=tm,
                   note=f"timing {tm}")
    for rlab, v in res.items():
        mt = endpoint_metrics(v)
        log(f"      {rlab:16s} Gini {mt['gini']:.4f}  mean {mt['mean']:6.2f}  "
            f"tail16 {mt['tail16']:6.2f}")

log("\nE6. alternative empirical mapping: rates by 2016-PCI decile (not 2023)")
d16_all = deciles_by_value(pci16)
st_rate16 = np.array([st.funded[d16_all == k + 1].mean() for k in range(10)])
log("   2016-decile rates: " + "/".join(f"{r*100:.2f}" for r in st_rate16))
v = replay("empirical", shape7, R_overlay, J_seal, N_t, N_ov, st_rate16)
mt = endpoint_metrics(v)
log(f"      empirical-by-2016  Gini {mt['gini']:.4f}  mean {mt['mean']:6.2f}  "
    f"tail16 {mt['tail16']:6.2f}  D1inc {mt['d1_inc']:6.2f}")
sens_rows.append(dict(spec="empirical rates by 2016 decile", rule="empirical decile", **mt))

log("\nE7. income deciles defined by length-weighted quantiles; length-weighted Gini")
res = run_spec(shape7, R_overlay, J_seal, N_t, N_ov, PUB_RATES,
               dec_use=dec_inc_len, w_use=st.pav_length.to_numpy(),
               note="length-weighted deciles + LW Gini")
for rlab, v in res.items():
    mt = endpoint_metrics(v, dec_inc_use=dec_inc_len, w_use=st.pav_length.to_numpy())
    log(f"      {rlab:16s} Gini {mt['gini']:.4f}  LW-Gini {mt['gini_lw']:.4f}  "
        f"D1inc {mt['d1_inc']:6.2f}  D10inc {mt['d10_inc']:6.2f}")

log("\nE8. overlay reset level fixed at 95 (calibration-free convention)")
v = {}
for rule, rlab, fk in rule_set:
    vv = replay(rule, shape7, 95.0, J_seal, N_t, N_ov, PUB_RATES, f_knob=fk)
    mt = endpoint_metrics(vv)
    v[rlab] = mt
    log(f"      {rlab:16s} Gini {mt['gini']:.4f}  mean {mt['mean']:6.2f}")
    sens_rows.append(dict(spec="overlay reset = 95", rule=rlab, **mt))

log("\nE9. deterministic (no idiosyncratic shocks; isolates the allocation contrast)")
v0d = replay("worst", shape7, R_overlay, J_seal, 0, 0, PUB_RATES, seeds=[42],
             noise=False)
mt0 = endpoint_metrics(v0d)
log(f"      {'no-treatment':16s} Gini {mt0['gini']:.4f}  mean {mt0['mean']:6.2f}  "
    f"tail16 {mt0['tail16']:6.2f}  D1inc {mt0['d1_inc']:6.2f}  D10inc {mt0['d10_inc']:6.2f}")
sens_rows.append(dict(spec="deterministic (no shocks)", rule="no-treatment", **mt0))
res = {}
for rule, rlab, fk in rule_set:
    vv = replay(rule, shape7, R_overlay, J_seal, N_t, N_ov, PUB_RATES, f_knob=fk,
                noise=False)
    mt = endpoint_metrics(vv)
    res[rlab] = mt
    log(f"      {rlab:16s} Gini {mt['gini']:.4f}  mean {mt['mean']:6.2f}  "
        f"tail16 {mt['tail16']:6.2f}  D1inc {mt['d1_inc']:6.2f}  D10inc {mt['d10_inc']:6.2f}")
    sens_rows.append(dict(spec="deterministic (no shocks)", rule=rlab, **mt))

sens = pd.DataFrame(sens_rows)
sens.to_csv(SENS_CSV, index=False)

# ---------------- STEP F. validation checks ---------------------------------
log("\n" + "=" * 78)
log("[F] MACHINE VALIDATION (endpoint-only; no trajectory claims)")
log("=" * 78)
pci_sim = np.full(n, np.nan)
# dated-treatment replay: exact observed dated events at their years
pci = pci16.copy()
ov_mask = ov.to_numpy()
se_mask = se.to_numpy()
ov_year_all = np.zeros(n, dtype=int)
se_year_all = np.zeros(n, dtype=int)
ov_year_all[ov_mask] = ov_year
se_year_all[se_mask] = se_year
rng_v = np.random.default_rng(SEEDS[0] + 1_000_000)
for t in range(1, 8):
    pci = decay_step(pci, shape7, rng_v, rsd)
    mo = ov_mask & (ov_year_all == t)
    ms = se_mask & (se_year_all == t)
    apply_treatment(pci, np.flatnonzero(mo), np.flatnonzero(ms), R_overlay, J_seal)
pci_sim = pci
obs23 = st.pci23.to_numpy(float)
corr = float(np.corrcoef(pci_sim, obs23)[0, 1])
mad = float(np.mean(np.abs(pci_sim - obs23)))
log(f"F1 dated-treatment replay (observed event history): sim vs observed 2023 PCI")
log(f"   mean sim {pci_sim.mean():.2f} vs obs {obs23.mean():.2f}; Gini sim "
    f"{gini(pci_sim):.4f} vs obs {gini(obs23):.4f}; r {corr:.3f}; MAD {mad:.2f}")
log("   (cohort-calibrated jump parameters make this a consistency check, not an")
log("    independent validation; see report gaps)")
val = dict(sim_mean=float(pci_sim.mean()), obs_mean=float(obs23.mean()),
           sim_gini=gini(pci_sim), obs_gini=gini(obs23), r=corr, mad=mad)

# ---------------- STEP G. bootstrap -----------------------------------------
log("\n" + "=" * 78)
log(f"[G] BOOTSTRAP ({N_BOOT} segment resamples; percentile intervals, not tests)")
log("=" * 78)
rngb = np.random.default_rng(BOOT_SEED)
boot = []
p16 = pci16
p23 = st.pci23.to_numpy(float)
inwin_b = st.inwin.to_numpy()
clean_b = clean.to_numpy()
band_b = bands16
last_ev_b = st.last_ev.to_numpy()
ov_year_b = np.clip(st.last_dt.dt.year.to_numpy() - 2016, 1, 7)
funded_b = st.funded.to_numpy()
ptype_ov = (st.ptype == "Overlay").to_numpy()


def boot_run(idx):
    p16b, p23b = p16[idx], p23[idx]
    cb = clean_b[idx]
    bb = band_b[idx]
    shape_b = np.full(10, np.nan)
    df = pd.DataFrame({"b": bb[cb], "d": (p23b - p16b)[cb]})
    shape_b = df.groupby("b").d.mean().reindex(range(10)).to_numpy()
    pooled_b = float((p23b - p16b)[cb].mean())
    shape_b = np.where(np.isnan(shape_b), pooled_b, shape_b)
    # income deciles + need
    incb = inc[idx]
    dec_b = deciles_by_value(incb)
    need_b = 1.0 - midrank_pct(incb)
    iw = inwin_b[idx]
    le = last_ev_b[idx]
    yb = ov_year_b[idx]
    mo = iw & (le == "overlay")
    ms = iw & (le == "seal")
    ov_b, se_b = mo, ms
    # calibrate jumps
    ov_p = p16b[ov_b]
    se_p = p16b[se_b]
    if ov_b.sum() < 30 or se_b.sum() < 30:
        return None
    ov_y = yb[ov_b]
    se_y = yb[se_b]
    ov_t = float(p23b[ov_b].mean())
    se_t = float(p23b[se_b].mean())
    Ro = solve(50.0, 100.0, lambda r: cohort_endpoint(ov_p, ov_y, r, "overlay", shape_b) - ov_t)
    Js = solve(0.0, 100.0, lambda j: cohort_endpoint(se_p, se_y, j, "seal", shape_b) - se_t)
    # empirical rates on bootstrap stock (drop frozen global dependence)
    p23ok = ~np.isnan(p23b)
    dc = np.full(len(idx), np.nan)
    dc[p23ok] = deciles_by_value(p23b[p23ok])
    rates_b = np.array([funded_b[idx][(dc == k + 1)].mean() for k in range(10)])
    Ntb = int(funded_b[idx].sum())
    Novb = int(round(Ntb * ptype_ov[idx][funded_b[idx] == 1].mean())) if Ntb else 0
    out = {}
    # local replay using global arrays overridden
    global pci16, n, dec_inc, need, bottom16
    keep = (pci16, n, dec_inc, need, bottom16)
    pci16_save = pci16
    pci16 = p16b
    n_save = n
    n = len(idx)
    dec_inc_save = dec_inc
    dec_inc = dec_b
    need_save = need
    need = need_b
    bottom_save = bottom16
    bottom16 = deciles_by_value(p16b) == 1
    try:
        for rule, rlab, fk in [("worst", "worst-first", None),
                               ("best", "best-first", None),
                               ("empirical", "empirical decile", None),
                               ("knob", "knob f=0.25", 0.25)]:
            v = replay(rule, shape_b, Ro, Js, Ntb, Novb, rates_b, seeds=[42], f_knob=fk)
            mt = endpoint_metrics(v)
            mt["rule"] = rlab
            mt["rep"] = None
            out[rlab] = mt
    finally:
        pci16, n, dec_inc, need, bottom16 = keep
    out["_params"] = dict(Ro=Ro, Js=Js, Nt=Ntb)
    return out


for rep in range(N_BOOT):
    idx = rngb.integers(0, n, n)
    r = boot_run(idx)
    if r is None:
        continue
    for rlab, mt in r.items():
        if rlab == "_params":
            continue
        mt["rep"] = rep
        mt["R_overlay"] = r["_params"]["Ro"]
        mt["J_seal"] = r["_params"]["Js"]
        boot.append(mt)
    if (rep + 1) % 50 == 0:
        log(f"   ... {rep + 1}/{N_BOOT} reps")

boot_df = pd.DataFrame(boot)
boot_df.to_csv(BOOT_CSV, index=False)
log("\nbootstrap percentile intervals (2.5 / 50 / 97.5):")
for rlab in ["worst-first", "best-first", "empirical decile", "knob f=0.25"]:
    sub = boot_df[boot_df.rule == rlab]
    for col in ["gini", "mean", "tail16", "gap_d1_d10"]:
        lo, med, hi = np.percentile(sub[col], [2.5, 50, 97.5])
        log(f"   {rlab:16s} {col:12s} {lo:9.4f} {med:9.4f} {hi:9.4f}")
# gaps
for a, b_ in [("empirical decile", "worst-first"), ("best-first", "worst-first")]:
    w = boot_df[boot_df.rule == "worst-first"].set_index("rep")
    e = boot_df[boot_df.rule == a].set_index("rep")
    j = w.join(e, lsuffix="_w", rsuffix="_e", how="inner")
    gap = j["gini_e"] - j["gini_w"]
    lo, med, hi = np.percentile(gap, [2.5, 50, 97.5])
    log(f"   Gini({a}) - Gini(worst-first): {lo:+.4f} {med:+.4f} {hi:+.4f}")
log(f"   R_overlay reps: {np.percentile(boot_df.R_overlay.dropna(), [2.5, 50, 97.5]).round(2)}; "
    f"J_seal reps: {np.percentile(boot_df.J_seal.dropna(), [2.5, 50, 97.5]).round(2)}")

# ---------------- STEP H. outputs -------------------------------------------
prim.to_csv(ENDP_CSV, index=False)
seg_out = st[["segment_id", "street_name", "pci16", "pci23", "dpci", "funded", "ptype",
              "fy", "last_ev", "last_dt", "inwin", "pav_length", "bg_geoid", "bg_income"]].copy()
seg_out["decile_income"] = dec_inc
seg_out["band16"] = bands16 + 1
seg_out.to_csv(SEG_CSV, index=False)
params = dict(
    stock_n=n, stock_funded=N_t, N_overlay=N_ov,
    shape7_band={str(b): float(shape7[b]) for b in range(10)},
    shape7_pooled=pooled7, uniform_shape=float(uniform_shape[0]),
    R_overlay=R_overlay, J_seal=J_seal,
    R_overlay_uniform=R_overlay_u, J_seal_uniform=J_seal_u,
    pub_rates=PUB_RATES.tolist(), stock_rates=stock_rates.tolist(),
    seeds=SEEDS, boot_seed=BOOT_SEED, n_boot=int(boot_df.rep.nunique()),
    validation=val,
    reversion_slope=float(breg[1]), reversion_intercept=float(breg[0]),
    canon_domain=len(dom), canon_income_n=ni,
)
with open(PARAMS_JSON, "w", encoding="utf-8") as fh:
    json.dump(params, fh, indent=2, ensure_ascii=False)

log(f"\nWROTE {OUT_TXT}")
log(f"WROTE {ENDP_CSV}")
log(f"WROTE {SENS_CSV}")
log(f"WROTE {BOOT_CSV}")
log(f"WROTE {SEG_CSV}")
log(f"WROTE {PARAMS_JSON}")

with open(OUT_TXT, "w", encoding="utf-8") as fh:
    fh.write("\n".join(lines) + "\n")

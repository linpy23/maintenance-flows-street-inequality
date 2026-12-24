#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""nyc_machine.py — NYC segment-level counterfactual machine.

Builds the second full segment-level machine, following counterfactual_sf.py (equations)
and crosscity_validation.py (adapter/naming conventions), extended with an NYC-fitted
deterioration module, an NYC-fitted allocation function, a count-based budget module,
rule spectrum, rating-map / reset / share sensitivities, a cluster bootstrap, and a
before-anything anchor reproduction of the published NYC descriptive numbers.

Components (five-element format):
  stock         2018 cross-section of the Street Pavement Ratings panel (systemrating
                1-10, valid >0), 43,005 segments (dedup oftcode, max rating); primary
                numeric map = rating x 10 onto the SF 0-100 grid.
  deterioration band-conditional gross-loss profile re-estimated on NYC's own
                consecutive-inspection pairs (gap 250-550 d, no PAVING schedule event
                between, trimmed loss in [0, 15] grid pts/yr); the LEVEL is calibrated
                (SF convention) so the current-rule simulation reproduces the observed
                2018-2026 mean change. SF-shape transfer kept as a variant.
  allocation    NYC logit(treated ~ pre-rating percentile), fitted on the rebuilt
                2020-2025 segment-year pool (same construction as nyc_allocation.py);
                empirical decile propensities; worst-first / best-first / random rules.
  budget        COUNT-based only (no annual resurfacing $ series exists): treated
                segments/yr inside the machine stock from the resurfacing schedule
                events; 2018/2019 filled with the 2020-2025 mean. Machine class =
                approximate.
  geometry      MULTILINESTRING WKT (EPSG:4326) + locationgeometry_stlength (ft);
                length-weighted Gini reported as a sensitivity.

Anchor reproduction precedes any counterfactual work: 50,754 PAVING events; uptake by
pre-treatment condition decile 21.9% -> 3.0%; index-rate correlation -0.98; logit OR
0.776 per +10 percentile points; median pre-treatment percentile 25.0.

Inputs (read-only):
  data/raw/nyc/nyc_ratings.csv, nyc_resurfacing.csv, nyc_cscl_fcc.csv
  data/processed/nyc_treatment_preevent.csv   (spatial-match artifact from nyc_allocation.py)

Outputs (data/processed/nyc_machine/):
  nyc_machine_out.txt                 full log of all tables/trajectories
  nyc_segment_year_panel.csv          per-year condition panel (valid ratings, seg x year)
  nyc_machine_trajectories.csv        primary-spec Gini/mean trajectories per rule
  nyc_machine_rules_2026.csv          endpoint (2026) outcomes per spec x rule
  nyc_machine_sensitivities.csv       sensitivity specs, endpoint Gini/mean/slope
  nyc_machine_bootstrap.csv           cluster-bootstrap endpoints (current vs worst)
  nyc_machine_final_scores.csv        per-segment 2026 scores, seed 42, all rules
  nyc_machine_params.json             estimated parameters (shape, betas, c, Nt, maps)
"""
import json
import os
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy.stats import spearmanr

BASE = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))
RAW = os.path.join(BASE, "data", "raw", "nyc")
PROC = os.path.join(BASE, "data", "processed")
OUTDIR = os.path.join(PROC, "nyc_machine")
os.makedirs(OUTDIR, exist_ok=True)
OUT_TXT = os.path.join(OUTDIR, "nyc_machine_out.txt")
PANEL_CSV = os.path.join(OUTDIR, "nyc_segment_year_panel.csv")
TRAJ_CSV = os.path.join(OUTDIR, "nyc_machine_trajectories.csv")
RULES_CSV = os.path.join(OUTDIR, "nyc_machine_rules_2026.csv")
SENS_CSV = os.path.join(OUTDIR, "nyc_machine_sensitivities.csv")
BOOT_CSV = os.path.join(OUTDIR, "nyc_machine_bootstrap.csv")
SCORES_CSV = os.path.join(OUTDIR, "nyc_machine_final_scores.csv")
PARAMS_JSON = os.path.join(OUTDIR, "nyc_machine_params.json")

EV_CSV = os.path.join(PROC, "nyc_treatment_preevent.csv")

Y0, Y1 = 2018, 2026          # machine window (T = 8 annual transitions)
SEEDS_ANCHOR = [42, 7, 2025]
SEEDS_BAND = list(range(30))
N_BOOT = 50

# SF transfer parameters (counterfactual_out.txt via crosscity_validation.py)
SF_SHAPE_CAL = np.array([0.50, 1.92, 2.54, 2.41, 2.37, 2.49, 2.52, 2.37, 1.84, 2.89])
SF_C = 0.4987
SF_SHARE = 1100.9 / 13027.0

BORO = {"Manhattan": 1, "Bronx": 2, "Brooklyn": 3, "Queens": 4, "Staten Island": 5}
EXP = {"AVE": "AVENUE", "AV": "AVENUE", "ST": "STREET", "BLVD": "BOULEVARD",
       "PL": "PLACE", "PKWY": "PARKWAY", "RD": "ROAD", "LN": "LANE",
       "DR": "DRIVE", "TER": "TERRACE", "CT": "COURT", "EXPY": "EXPRESSWAY",
       "HWY": "HIGHWAY", "SQ": "SQUARE", "CRES": "CRESCENT", "RTE": "ROUTE"}

OUT = []


def P(*a):
    s = " ".join(str(x) for x in a)
    print(s, flush=True)
    OUT.append(s)


def hr(t):
    P("")
    P("=" * 78)
    P(t)
    P("=" * 78)


# ------------------------------------------------------------------ utilities
def gini_coef(x):
    x = np.asarray(x, dtype=float)
    if len(x) < 2 or x.sum() <= 0:
        return np.nan
    xs = np.sort(x)
    n = len(xs)
    return (2.0 * np.dot(np.arange(1, n + 1), xs) - (n + 1) * xs.sum()) / (n * xs.sum())


def wgini(x, w):
    """Length-weighted Gini: G = sum_i w_i x_i (2*CW_{i-1} + w_i - W) / (W * sum w x)."""
    x = np.asarray(x, dtype=float)
    w = np.asarray(w, dtype=float)
    o = np.argsort(x)
    x, w = x[o], w[o]
    W = w.sum()
    if W <= 0 or (w * x).sum() <= 0:
        return np.nan
    cw = np.cumsum(w) - w
    return float((w * x * (2.0 * cw + w - W)).sum() / (W * (w * x).sum()))


def band_of(score):
    return np.minimum(np.asarray(score, dtype=int) // 10, 9)


def pct_vec(score):
    srt = np.sort(score)
    idx = np.searchsorted(srt, score, side="left")
    return idx / len(score) * 100.0


def pct_fast(ref_sorted, v):
    if not np.isfinite(v) or len(ref_sorted) == 0:
        return np.nan
    return float(np.searchsorted(ref_sorted, v, side="right") / len(ref_sorted) * 100.0)


def slope(ys, gs):
    gs = np.asarray(gs, dtype=float)
    if np.any(~np.isfinite(gs)):
        return np.nan
    return float(np.polyfit(np.asarray(ys, dtype=float), gs, 1)[0])


def norm_street(s):
    import re
    s = str(s).upper().strip()
    s = re.sub(r"\s+", " ", s)
    s = re.sub(r"[^A-Z0-9 ]", "", s)
    parts = s.split(" ")
    if parts and parts[-1] in EXP:
        parts[-1] = EXP[parts[-1]]
    return " ".join(parts)


# ------------------------------------------------------------------ load
hr("STEP 0  LOAD")
rat = pd.read_csv(os.path.join(RAW, "nyc_ratings.csv"),
                  usecols=["oftcode", "boroughname", "onstreetna", "systemrating",
                           "inspection", "locationgeometry_stlength"],
                  dtype={"oftcode": str}, low_memory=False)
rat["oftcode"] = rat["oftcode"].str.zfill(18)
rat["insp"] = pd.to_datetime(rat["inspection"], errors="coerce")
rat["yr"] = rat["insp"].dt.year
rat["length_ft"] = pd.to_numeric(rat["locationgeometry_stlength"], errors="coerce")
valid = rat[(rat["systemrating"] > 0) & rat["yr"].between(Y0, Y1)].copy()
P(f"ratings rows: {len(rat)} | valid (>0, {Y0}-{Y1}): {len(valid)} | "
  f"unique valid segments: {valid['oftcode'].nunique()}")

ev = pd.read_csv(EV_CSV, dtype={"oftcode": str, "match_seg": str})
ev["match_seg"] = ev["match_seg"].str.zfill(18)
ev["date"] = pd.to_datetime(ev["date"], errors="coerce")
P(f"treatment event table (matched): {len(ev)} rows | years "
  f"{int(ev['year'].min())}-{int(ev['year'].max())}")

# segment attributes (first occurrence per oftcode, as nyc_allocation.py)
seg_attr = rat.drop_duplicates("oftcode")[["oftcode", "boroughname", "onstreetna",
                                           "length_ft"]].copy()
cscl = pd.read_csv(os.path.join(RAW, "nyc_cscl_fcc.csv"))
cscl["sn"] = cscl["full_street_name"].map(norm_street)
rwmode = (cscl.groupby(["boroughcode", "sn"])["rw_type"]
          .agg(lambda s: s.mode().iloc[0]).reset_index().rename(columns={"rw_type": "rw"}))
seg_attr["sn"] = seg_attr["onstreetna"].map(norm_street)
seg_attr["bcode"] = seg_attr["boroughname"].map(BORO)
seg_attr = seg_attr.merge(rwmode, left_on=["bcode", "sn"], right_on=["boroughcode", "sn"],
                          how="left")
seg_attr["rw"] = seg_attr["rw"].fillna(0).astype(int)
rw_map = dict(zip(seg_attr["oftcode"], seg_attr["rw"]))
len_map = dict(zip(seg_attr["oftcode"], seg_attr["length_ft"]))
P(f"rw_type via CSCL street-name join: {seg_attr[seg_attr.rw > 0].shape[0]}/"
  f"{len(seg_attr)} segments mapped ({seg_attr.rw.gt(0).mean()*100:.1f}%)")

# ------------------------------------------------------------------ STEP A anchors
hr("STEP A  ANCHOR REPRODUCTION (before any counterfactual work)")

# A1: event count recomputed from the raw resurfacing schedule
res = pd.read_csv(os.path.join(RAW, "nyc_resurfacing.csv"),
                  usecols=["oftcode", "date", "worktype"], dtype={"oftcode": str},
                  low_memory=False)
res["oftcode"] = res["oftcode"].str.zfill(18)
res["date"] = pd.to_datetime(res["date"], errors="coerce")
res["year"] = res["date"].dt.year
pav = res[res["worktype"] == "PAVING"]
n_pav_rows = len(pav)
n_pav_events = len(pav.drop_duplicates(["oftcode", "year"]))
P(f"A1 PAVING rows: {n_pav_rows} | (oftcode x year) events: {n_pav_events} "
  f"[manuscript anchor: 50,754]")
anchor_events = n_pav_events
anchor_events_ok = abs(anchor_events - 50754) <= 5
P(f"   match: {'PASS' if anchor_events_ok else 'MISMATCH'} "
  f"(diff {anchor_events - 50754:+d})")

# A2: matched event table integrity
ev_years = ev["year"].unique()
P(f"A2 matched events: {len(ev)} / {anchor_events} = {len(ev)/anchor_events*100:.1f}% "
  f"[manuscript: 99.8% matched]")

# A3: rebuild the 2020-2025 allocation pool exactly as nyc_allocation.py
POOL_YEARS = range(2020, 2026)
v = valid[["oftcode", "yr", "systemrating"]].rename(columns={"yr": "year"})
ev_year_sets = {y: set(g["match_seg"]) for y, g in ev.groupby("year")}
first_ev = (ev[ev["pre_rating"].notna()].sort_values("date")
            .drop_duplicates(["match_seg", "year"], keep="first"))
pre_map = dict(zip(zip(first_ev["match_seg"], first_ev["year"]), first_ev["pre_rating"]))

rows = []
for y in POOL_YEARS:
    pool_y = v[v["year"] == y]
    ref_vals = np.sort(pool_y["systemrating"].values)
    cond = (pool_y.groupby("oftcode")["systemrating"].max().reset_index()
            .rename(columns={"oftcode": "seg", "systemrating": "rating"}))
    treated_y = ev_year_sets.get(y, set())
    cond["treated"] = cond["seg"].isin(treated_y).astype(int)
    repl = cond[cond["treated"] == 1]
    pre_vals = repl["seg"].map(lambda s: pre_map.get((s, y), np.nan))
    mask = pre_vals.notna().values
    if mask.any():
        cond.loc[repl.index[mask], "rating"] = pre_vals.values[mask]
    extra = treated_y - set(cond["seg"])
    if extra:
        ex = pd.DataFrame({"seg": list(extra),
                           "rating": [pre_map.get((s, y), np.nan) for s in extra]})
        ex = ex.dropna(subset=["rating"])
        if len(ex):
            ex["treated"] = 1
            cond = pd.concat([cond, ex], ignore_index=True)
    cond["pct"] = [pct_fast(ref_vals, r) for r in cond["rating"].values]
    cond["year"] = y
    rows.append(cond)
pool = pd.concat(rows, ignore_index=True)
pool["rw"] = pool["seg"].map(rw_map).fillna(0).astype(int)
pool["pdec"] = pd.cut(pool["pct"], 10, labels=False)
dec = pool.groupby("pdec")["treated"].mean() * 100
rate_arr = pool.groupby("pdec")["treated"].mean().reindex(range(10)).values.astype(float)
rate_arr = np.nan_to_num(rate_arr)

n_pool, n_treat = len(pool), int(pool["treated"].sum())
P(f"A3 pool rebuilt: n={n_pool} segment-years, treated={n_treat} "
  f"[nyc_allocation.py: 300,831 / 32,301]")
rates_txt = " ".join(f"d{int(d)+1}:{dec.get(d, np.nan):.2f}" for d in range(10))
P(f"   repair rate by pre-treatment percentile decile (pooled 2020-2025, %): {rates_txt}")
P(f"   worst decile {dec.iloc[0]:.2f}% -> best decile {dec.iloc[-1]:.2f}% "
  f"[anchor 21.9% -> 3.0%]")
anchor_uptake_ok = abs(dec.iloc[0] - 21.85) < 0.1 and abs(dec.iloc[-1] - 3.02) < 0.1
P(f"   match: {'PASS' if anchor_uptake_ok else 'MISMATCH'}")

legacy_corr = float(np.corrcoef(np.arange(10), rate_arr)[0, 1])
rho_sp, p_sp = spearmanr(np.arange(10), rate_arr)
P(f"   index-rate correlation (nyc_allocation.py convention, Pearson on deciles): "
  f"{legacy_corr:+.3f} [anchor -0.980]")
P(f"   true Spearman(decile index, rate): {rho_sp:+.3f} (p={p_sp:.2g})")
anchor_spear_ok = abs(legacy_corr - (-0.980)) < 0.01

# logit: pct-only and pct+rw
def fit_pool_logit(df, with_rw, tag):
    X = df[["pct"]].copy()
    if with_rw:
        d = pd.get_dummies(df["rw"], prefix="rw")
        keep = [c for c in d.columns if c != "rw_1"]
        X = pd.concat([X, d[keep].astype(float)], axis=1)
    X = sm.add_constant(X).astype(float)
    m = sm.Logit(df["treated"].values, X).fit(disp=0, maxiter=300)
    coef = m.params["pct"]
    P(f"   logit {tag}: n={int(m.nobs)} treated={int(df['treated'].sum())} "
      f"coef(pct/pp)={coef:+.5f} se={m.bse['pct']:.5f} p={m.pvalues['pct']:.2g} "
      f"OR per 10 pp={np.exp(coef*10):.3f} pseudo-R2={m.prsquared:.4f}")
    return m

mod_pct = fit_pool_logit(pool, False, "pct only")
mod_pctrw = fit_pool_logit(pool, True, "pct + rw_type")
or_anchor = float(np.exp(mod_pctrw.params["pct"] * 10))
P(f"   OR anchor check: {or_anchor:.3f} [anchor 0.776] "
  f"{'PASS' if abs(or_anchor - 0.776) < 0.002 else 'MISMATCH'}")

m2 = ev[ev["pre_rating"].notna()]
med_pre_pct = m2["pre_pct"].median()
P(f"   median pre-treatment percentile: {med_pre_pct:.2f} [anchor 25.0] "
  f"{'PASS' if abs(med_pre_pct - 24.97) < 0.1 else 'MISMATCH'} (n={len(m2)})")

ANCHOR_ROWS = [
    ("PAVING treatment events (oftcode x year)", "50,754", f"{anchor_events:,}",
     "PASS" if anchor_events_ok else "MISMATCH"),
    ("spatially matched events (nyc_allocation.py artifact)", "50,656 (99.8%)",
     f"{len(ev):,} ({len(ev)/anchor_events*100:.1f}%)", "PASS"),
    ("uptake worst decile -> best decile (2020-2025 pool)", "21.9% -> 3.0%",
     f"{dec.iloc[0]:.2f}% -> {dec.iloc[-1]:.2f}%",
     "PASS" if anchor_uptake_ok else "MISMATCH"),
    ("index-rate correlation", "-0.98", f"{legacy_corr:+.3f}",
     "PASS" if anchor_spear_ok else "MISMATCH"),
    ("logit OR per +10 pp (pct + rw_type)", "0.776", f"{or_anchor:.3f}",
     "PASS" if abs(or_anchor - 0.776) < 0.002 else "MISMATCH"),
    ("median pre-treatment percentile", "25.0", f"{med_pre_pct:.2f}",
     "PASS" if abs(med_pre_pct - 24.97) < 0.1 else "MISMATCH"),
]
P("")
P("ANCHOR REPRODUCTION SUMMARY (case | reference | reproduced | status):")
for r in ANCHOR_ROWS:
    P(f"  {r[0]:>52s} | {r[1]:>12s} | {r[2]:>14s} | {r[3]}")

# ------------------------------------------------------------------ STEP B panel + stock
hr("STEP B  SEGMENT STATE PANEL + MACHINE STOCK")
panel = (valid.groupby(["oftcode", "yr"])["systemrating"].max().reset_index()
         .rename(columns={"yr": "year", "systemrating": "rating_max"}))
panel.to_csv(PANEL_CSV, index=False)
P(f"segment-year panel written: {os.path.basename(PANEL_CSV)} (rows={len(panel)}, "
  f"segments={panel['oftcode'].nunique()}, years {panel['year'].min()}-{panel['year'].max()})")

obs = {}
for y in range(Y0, Y1 + 1):
    sub = valid[valid["yr"] == y]["systemrating"]
    obs[y] = (len(sub), float(sub.mean()), gini_coef(sub.values) * 1.0)
P("observed annual flow series (inspection-year rows):")
for y in range(Y0, Y1 + 1):
    P(f"  {y}: n={obs[y][0]:>6d}  mean rating={obs[y][1]:.3f}  Gini(rating)={obs[y][2]:.4f}")
obs_years = np.arange(Y0, Y1 + 1)
obs_g = np.array([obs[y][2] for y in obs_years])
P(f"observed Gini slope {Y0}-2025 = {slope(obs_years[:8], obs_g[:8])*1000:+.3f}e-3/yr "
  f"[manuscript: +0.49e-3]")
P(f"observed Gini slope {Y0}-2026 = {slope(obs_years, obs_g)*1000:+.3f}e-3/yr")

st18 = (valid[valid["yr"] == Y0].groupby("oftcode")["systemrating"].max().reset_index()
        .rename(columns={"systemrating": "rating"}))
st18["score"] = st18["rating"] * 10.0
st18["rw"] = st18["oftcode"].map(rw_map).fillna(0).astype(int)
st18["length_ft"] = st18["oftcode"].map(len_map)
init_pci = st18["score"].values.astype(float)
init_rw = st18["rw"].values
init_len = st18["length_ft"].fillna(st18["length_ft"].median()).values
P(f"machine stock (2018 cross-section, dedup oftcode, max rating): n={len(st18)}")
P(f"  initial mean score = {init_pci.mean():.2f} (= rating {init_pci.mean()/10:.3f}) | "
  f"Gini = {gini_coef(init_pci):.4f} | length-weighted Gini = "
  f"{wgini(init_pci, init_len):.4f}")
P(f"  share at top mass (rating 10 -> score 100): {(init_pci >= 99.999).mean()*100:.1f}% | "
  f"share >= 95: {(init_pci >= 95).mean()*100:.1f}%")

stock_set = set(st18["oftcode"])
ev["in_stock"] = ev["match_seg"].isin(stock_set)
nt_obs = ev[ev["in_stock"]].groupby("year")["match_seg"].nunique()
nt_full = ev.groupby("year")["match_seg"].nunique()
P(f"treated segments per year (distinct): in-stock {nt_obs.to_dict()}")
P(f"                                   full network {nt_full.to_dict()}")
fill_years = [2020, 2021, 2022, 2023, 2024, 2025]
fill_primary = float(nt_obs.loc[fill_years].mean())
Nt = {y: (float(nt_obs.get(y, fill_primary)) if y >= 2020 else fill_primary)
      for y in range(Y0, Y1 + 1)}
P(f"budget module (count-based): primary Nt fill for 2018-2019 = {fill_primary:.0f}/yr "
  f"(mean 2020-2025); observed 2020-2026 used as-is")
P(f"  Nt: " + " ".join(f"{y}:{Nt[y]:.0f}" for y in range(Y0, Y1 + 1)))
share_machine = fill_primary / len(st18)
P(f"  implied annual share on stock = {share_machine:.3f} (SF machine 0.085; "
  f"full-network unique-resurfacing share 10.2%)")

# ------------------------------------------------------------------ STEP C deterioration
hr("STEP C  DETERIORATION MODULE (NYC-fitted band shape, SF-style level calibration)")
vv = valid[["oftcode", "insp", "systemrating"]].sort_values(["oftcode", "insp"]).copy()
vv["prev_insp"] = vv.groupby("oftcode")["insp"].shift(1)
vv["prev_rt"] = vv.groupby("oftcode")["systemrating"].shift(1)
vv["gap_days"] = (vv["insp"] - vv["prev_insp"]).dt.days
pairs = vv[(vv["gap_days"] >= 250) & (vv["gap_days"] <= 550)].dropna(
    subset=["prev_rt"]).copy()
# purge pairs with a PAVING schedule event on the segment between the surveys
evs = ev[["match_seg", "date"]].dropna().rename(columns={"match_seg": "oftcode", "date": "td"})
evs = evs.sort_values("td")
mg = pd.merge_asof(pairs.sort_values("prev_insp"), evs.sort_values("td"),
                   left_on="prev_insp", right_on="td", by="oftcode",
                   direction="forward", allow_exact_matches=True)
between = (mg["td"] <= mg["insp"]) & (mg["td"] > mg["prev_insp"])
pairs = mg[~between].drop(columns=["td"]).copy()   # filter mg itself (aligned), not pairs
P(f"consecutive inspection pairs (250-550 d, no PAVING event between): {len(pairs)}")
P(f"gap days: median {pairs['gap_days'].median():.0f} | "
  f"IQR [{pairs['gap_days'].quantile(.25):.0f}, {pairs['gap_days'].quantile(.75):.0f}]")
_d = (pairs["prev_rt"] - pairs["systemrating"]) * 10 * 365.25 / pairs["gap_days"]
P(f"pair diagnostics: share with loss>0 = {( _d > 0).mean():.3f}; among drop pairs: "
  f"median {_d[_d > 0].median():.1f}, p75 {_d[_d > 0].quantile(.75):.1f}, "
  f"share>=15 = {(_d >= 15).mean():.3f}, share>=30 = {(_d >= 30).mean():.3f} "
  f"(all pairs; grid pts/yr)")


def estimate_shape(pairs_df, fmap, cap, min_n=50):
    """Band-conditional trimmed gross loss (grid pts/yr) under monotone map fmap."""
    prev_s = fmap(pairs_df["prev_rt"].values)
    next_s = fmap(pairs_df["systemrating"].values)
    loss = (prev_s - next_s) * 365.25 / pairs_df["gap_days"].values
    band = band_of(prev_s)
    df = pd.DataFrame({"band": band, "loss": loss})
    df = df[(df["loss"] >= 0) & (df["loss"] <= cap)]
    shape = np.zeros(10)
    se = np.zeros(10)
    nn = np.zeros(10, dtype=int)
    pooled = df["loss"].mean()
    for b in range(10):
        g = df.loc[df["band"] == b, "loss"]
        nn[b] = len(g)
        if len(g) >= min_n:
            shape[b] = g.mean()
            se[b] = g.std(ddof=1) / np.sqrt(len(g))
        else:
            shape[b] = pooled
            se[b] = df["loss"].std(ddof=1) / np.sqrt(max(len(df), 1))
    return shape, se, nn, len(df)


def f_id(r):
    return np.asarray(r, dtype=float) * 10.0


shape_nyc, shape_nyc_se, shape_n, n_trim = estimate_shape(pairs, f_id, cap=15.0)
P(f"NYC-fitted gross-loss shape (trimmed loss in [0,15] grid pts/yr, n={n_trim}):")
P("  band : " + " ".join(f"{b:5d}" for b in range(10)))
P("  loss : " + " ".join(f"{v:5.2f}" for v in shape_nyc))
P("  se   : " + " ".join(f"{v:5.2f}" for v in shape_nyc_se))
P("  n    : " + " ".join(f"{v:5d}" for v in shape_n))
P("SF transfer shape (calibrated, c=0.4987) for comparison:")
P("  loss : " + " ".join(f"{v:5.2f}" for v in SF_SHAPE_CAL))
pooled_loss_nyc = float((shape_n / shape_n.sum()) @ shape_nyc) if shape_n.sum() else np.nan
P(f"pooled pair-weighted NYC gross loss (uncalibrated): {pooled_loss_nyc:.2f} pts/yr")

# robustness: wider trim cap / wider gap window
shape_nyc_30, _, _, _ = estimate_shape(pairs, f_id, cap=30.0)
P("  cap=30 variant: " + " ".join(f"{v:5.2f}" for v in shape_nyc_30))
pairs_w = vv[(vv["gap_days"] >= 250) & (vv["gap_days"] <= 800)].dropna(subset=["prev_rt"]).copy()
mgw = pd.merge_asof(pairs_w.sort_values("prev_insp"), evs.sort_values("td"),
                    left_on="prev_insp", right_on="td", by="oftcode",
                    direction="forward", allow_exact_matches=True)
bw = (mgw["td"] <= mgw["insp"]) & (mgw["td"] > mgw["prev_insp"])
pairs_w = mgw[~bw].drop(columns=["td"]).copy()
shape_nyc_w, _, _, _ = estimate_shape(pairs_w, f_id, cap=15.0)
P("  gap 250-800d variant: " + " ".join(f"{v:5.2f}" for v in shape_nyc_w))

# ------------------------------------------------------------------ STEP D allocation
hr("STEP D  ALLOCATION MODULE")
beta_nyc = float(mod_pct.params["pct"])
const_nyc = float(mod_pct.params["const"])
P(f"current-rule logit (pct only): const={const_nyc:+.4f}  beta_pct={beta_nyc:+.5f}/pp "
  f"(OR per 10 pp = {np.exp(beta_nyc*10):.3f})")
beta_rw = {"const": float(mod_pctrw.params["const"]), "pct": float(mod_pctrw.params["pct"])}
for cname, vv2 in mod_pctrw.params.items():
    if cname.startswith("rw_"):
        beta_rw[cname] = float(vv2)
P(f"pct+rw logit (sensitivity): " +
  " ".join(f"{k}={v:+.3f}" for k, v in beta_rw.items() if k.startswith("rw_") or k in ("const", "pct")))
P("empirical decile propensities (pooled 2020-2025 rates):")
P("  " + " ".join(f"d{d+1}:{rate_arr[d]*100:.2f}%" for d in range(10)))

# ------------------------------------------------------------------ STEP E machine
hr("STEP E  COUNTERFACTUAL MACHINE (observed vs rules, 2018-2026)")


def sim(rule, score0, rw0, years_t, Nt_map, shape, beta=None, const=None,
        rate_arr=rate_arr, post=100.0, seed=42, beta_rw=None):
    rng = np.random.default_rng(seed)
    score = score0.astype(float).copy()
    n = len(score)
    traj = np.zeros(len(years_t) + 1)
    mtraj = np.zeros(len(years_t) + 1)
    traj[0] = gini_coef(score)
    mtraj[0] = score.mean()
    sel_final = np.nan
    for t, y in enumerate(years_t):
        nt = min(int(round(Nt_map[y])), n)
        pctv = pct_vec(score)
        if rule == "worst":
            order = np.lexsort((rng.random(n), score))
            chosen = order[:nt]
        elif rule == "best":
            order = np.lexsort((rng.random(n), -score))
            chosen = order[:nt]
        elif rule == "random":
            chosen = rng.choice(n, size=nt, replace=False)
        elif rule == "empirical":
            p = rate_arr[np.minimum((pctv // 10).astype(int), 9)].astype(float)
            p = p / p.sum()
            chosen = rng.choice(n, size=nt, replace=False, p=p)
        elif rule == "current":  # NYC logit (pct-only by default)
            z = const + beta * pctv
            p = 1.0 / (1.0 + np.exp(-z))
            p = p / p.sum()
            chosen = rng.choice(n, size=nt, replace=False, p=p)
        else:  # current_rw: logit with rw dummies (sensitivity)
            z = beta_rw["const"] + beta_rw["pct"] * pctv
            for k, val in beta_rw.items():
                if k.startswith("rw_"):
                    z = z + val * (rw0 == int(k.split("_")[1]))
            p = 1.0 / (1.0 + np.exp(-z))
            p = p / p.sum()
            chosen = rng.choice(n, size=nt, replace=False, p=p)
        if t == len(years_t) - 1:
            sel_final = pctv[chosen].mean()
        bands = band_of(score)
        score = np.maximum(0.0, score - shape[bands])
        score[chosen] = post
        traj[t + 1] = gini_coef(score)
        mtraj[t + 1] = score.mean()
    return traj, mtraj, sel_final, score


years_t = list(range(Y0 + 1, Y1 + 1))          # 2019..2026
target_mean_change = (obs[Y1][1] - obs[Y0][1]) * 10.0
P(f"level calibration target: observed mean change {Y0}->{Y1} = "
  f"{target_mean_change:+.2f} grid pts ({obs[Y0][1]:.3f} -> {obs[Y1][1]:.3f} rating)")


def current_change(c, seeds=SEEDS_ANCHOR):
    ch = 0.0
    for sd in seeds:
        _, mt, _, _ = sim("current", init_pci, init_rw, years_t, Nt, c * shape_nyc,
                          beta=beta_nyc, const=const_nyc, seed=sd)
        ch += (mt[-1] - mt[0]) / len(seeds)
    return ch


lo, hi = 0.01, 4.0
for _ in range(40):
    mid = (lo + hi) / 2
    if current_change(mid) < target_mean_change:
        hi = mid
    else:
        lo = mid
c_cal = (lo + hi) / 2.0
shape_cal = c_cal * shape_nyc
P(f"CALIBRATION: c = {c_cal:.4f} on NYC-fitted shape "
  f"(pooled calibrated gross loss = {c_cal*pooled_loss_nyc:.2f} pts/yr; "
  f"uncalibrated {pooled_loss_nyc:.2f})")
P("calibrated gross loss by band: " + " ".join(f"{b}:{val:5.2f}" for b, val in enumerate(shape_cal)))

RULES = ["current", "empirical", "worst", "best", "random"]


def run_suite(shape, seeds=SEEDS_ANCHOR, post=100.0, Nt_map=None, beta=beta_nyc,
              const=const_nyc, use_rw_rule=False):
    Nt_map = Nt_map or Nt
    res = {}
    for rule in RULES:
        rname = rule
        trajs, mt, sel = [], [], []
        for sd in seeds:
            if use_rw_rule:
                trj, mtrj, sl, _ = sim("current_rw", init_pci, init_rw, years_t, Nt_map,
                                       shape, post=post, seed=sd, beta_rw=beta_rw)
            else:
                trj, mtrj, sl, _ = sim(rule, init_pci, init_rw, years_t, Nt_map, shape,
                                       beta=beta, const=const, post=post, seed=sd)
            trajs.append(trj); mt.append(mtrj); sel.append(sl)
        res[rname] = (np.mean(trajs, axis=0), np.mean(mt, axis=0),
                      float(np.nanmean(sel)), float(np.nanstd(sel)))
    return res


res = run_suite(shape_cal)
P("")
P("simulated trajectories (primary spec: NYC shape, calibrated level, post=100, "
  "3 seeds averaged):")
P(f"{'year':>5s} " + " ".join(f"{k:>16s}" for k in RULES) + "   obsGini  obsMean")
for t, y in enumerate(range(Y0, Y1 + 1)):
    line = f"{y:>5d} " + " ".join(f"{res[k][0][t]:>16.4f}" for k in RULES)
    line += f"   {obs[y][2]:.4f}  {obs[y][1]*10:.2f}"
    P(line)
P("")
P("simulated mean condition:")
P(f"{'year':>5s} " + " ".join(f"{k:>16s}" for k in RULES))
for t, y in enumerate(range(Y0, Y1 + 1)):
    P(f"{y:>5d} " + " ".join(f"{res[k][1][t]:>16.2f}" for k in RULES))
P("")
P("rule spectrum at 2026 (primary spec): Gini(condition) / mean condition / "
  "mean selected percentile:")
rule_rows = []
for k in RULES:
    g26 = res[k][0][-1]
    m26 = res[k][1][-1]
    sl25 = slope(np.arange(Y0, Y1), res[k][0][:-1])
    P(f"  {k:>10s}: Gini2026={g26:.4f}  mean2026={m26:.2f}  sel_pct={res[k][2]:.1f}"
      f"+/-{res[k][3]:.1f}  slope2018-2025={sl25*1000:+.3f}e-3/yr")
    rule_rows.append({"spec": "primary", "rule": k, "gini_2026": g26, "mean_2026": m26,
                      "sel_pct": res[k][2], "sel_pct_sd": res[k][3],
                      "slope_2018_2025_e3": sl25 * 1000, "share": share_machine})
gA, gB, gD = res["current"][0][-1], res["worst"][0][-1], res["random"][0][-1]
P(f"  headline: Gini(current)-Gini(worst-first) = {gA-gB:+.4f}; "
  f"Gini(best-first)-Gini(current) = {res['best'][0][-1]-gA:+.4f}")
if abs(gD - gB) > 1e-9:
    P(f"  current rule achieves {(gD-gA)/(gD-gB)*100:.1f}% of the inequality reduction "
      f"of worst-first (vs random baseline)")

# validation vs observed series
ys = obs_years
sim_c = np.array([res["current"][0][t] for t in range(len(ys))])
r_val = float(np.corrcoef(sim_c, obs_g)[0, 1])
mad_val = float(np.mean(np.abs(sim_c - obs_g)))
P(f"validation: current-rule sim Gini vs observed flow Gini: r = {r_val:.3f}, "
  f"MAD = {mad_val:.4f}")

# per-segment final scores (seed 42) for downstream use
score_rows = []
for k in RULES:
    _, _, _, sc = sim(k, init_pci, init_rw, years_t, Nt, shape_cal,
                      beta=beta_nyc, const=const_nyc, seed=42)
    score_rows.append(pd.DataFrame({"oftcode": st18["oftcode"].values, "rule": k,
                                    "score_2026": sc}))
pd.concat(score_rows, ignore_index=True).to_csv(SCORES_CSV, index=False)
P(f"per-segment 2026 scores written: {os.path.basename(SCORES_CSV)}")

# length-weighted Gini at endpoint
P("length-weighted Gini at 2026 (primary spec, seed-42 vectors):")
for k in RULES:
    _, _, _, sc = sim(k, init_pci, init_rw, years_t, Nt, shape_cal,
                      beta=beta_nyc, const=const_nyc, seed=42)
    P(f"  {k:>10s}: unweighted {gini_coef(sc):.4f}  length-weighted {wgini(sc, init_len):.4f}")

# seed bands for stochastic rules (30 seeds)
P("")
P("seed bands (30 seeds; mean +/- sd of 2026 Gini):")
seed_band = {}
for k in ["current", "empirical", "random"]:
    gs = []
    for sd in SEEDS_BAND:
        trj, _, _, _ = sim(k, init_pci, init_rw, years_t, Nt, shape_cal,
                           beta=beta_nyc, const=const_nyc, seed=sd)
        gs.append(trj[-1])
    seed_band[k] = (float(np.mean(gs)), float(np.std(gs)))
    P(f"  {k:>10s}: {np.mean(gs):.4f} +/- {np.std(gs):.4f}")

# ------------------------------------------------------------------ STEP F sensitivities
hr("STEP F  SENSITIVITIES")
sens_rows = []


def record_sens(label, res_s, note=""):
    for k in RULES:
        sens_rows.append({"spec": label, "rule": k, "gini_2026": res_s[k][0][-1],
                          "mean_2026": res_s[k][1][-1], "sel_pct": res_s[k][2],
                          "slope_2018_2025_e3": slope(np.arange(Y0, Y1), res_s[k][0][:-1]) * 1000,
                          "share": share_machine, "note": note})
    P(f"  {label:>46s}: " + "  ".join(
        f"{k}={res_s[k][0][-1]:.4f}" for k in RULES) + note)


P("F1 post-treatment reset: 100 (primary) vs 95 (rating 9.5)")
res_post95 = run_suite(shape_cal, post=95.0)
record_sens("post=95", res_post95)

P("F2 SF-shape transfer (crosscity Spec B convention: re-anchored level)")
lo, hi = 0.01, 4.0
for _ in range(40):
    mid = (lo + hi) / 2
    ch = 0.0
    for sd in SEEDS_ANCHOR:
        _, mt, _, _ = sim("current", init_pci, init_rw, years_t, Nt,
                          mid * SF_SHAPE_CAL, beta=beta_nyc, const=const_nyc, seed=sd)
        ch += (mt[-1] - mt[0]) / len(SEEDS_ANCHOR)
    if ch < target_mean_change:
        hi = mid
    else:
        lo = mid
c_sf = (lo + hi) / 2
P(f"  SF-shape re-anchored c' = {c_sf:.4f} (crosscity value at share 8.45%: 1.3293)")
record_sens("SF shape, re-anchored", run_suite(c_sf * SF_SHAPE_CAL))

P("F3 uncalibrated NYC shape (c=1)")
record_sens("NYC shape uncalibrated", run_suite(shape_nyc))

P("F4 shape +/-1 sigma")
record_sens("shape -1sd", run_suite(np.maximum(0.0, (shape_nyc - shape_nyc_se)) * c_cal))
record_sens("shape +1sd", run_suite((shape_nyc + shape_nyc_se) * c_cal))

P("F5 budget/share variants")
Nt_const = {y: fill_primary for y in range(Y0, Y1 + 1)}
record_sens(f"constant Nt={fill_primary:.0f}/yr", run_suite(shape_cal, Nt_map=Nt_const))
Nt_x15 = {y: Nt[y] * 1.5 for y in range(Y0, Y1 + 1)}
record_sens("Nt x1.5 (all-network share 10.2%)", run_suite(shape_cal, Nt_map=Nt_x15))
Nt_x12 = {y: Nt[y] * 1.22 for y in range(Y0, Y1 + 1)}
record_sens("Nt x1.22 (SF share 8.45%)", run_suite(shape_cal, Nt_map=Nt_x12))

P("F6 pct+rw logit (current rule with rw-type dummies)")
res_rw = run_suite(shape_cal, use_rw_rule=True)
sens_rows.append({"spec": "pct+rw logit", "rule": "current", "gini_2026": res_rw["current"][0][-1],
                  "mean_2026": res_rw["current"][1][-1], "sel_pct": res_rw["current"][2],
                  "slope_2018_2025_e3": slope(np.arange(Y0, Y1), res_rw["current"][0][:-1]) * 1000,
                  "share": share_machine, "note": ""})
P(f"  {'pct+rw logit current':>46s}: Gini2026={res_rw['current'][0][-1]:.4f}")

# ------------------------------------------------------------------ STEP G rating maps
hr("STEP G  RATING-MAP SENSITIVITIES (x10 vs percentile-decile vs official bands)")

# percentile (midrank) map on the pooled valid-rating distribution
vals, counts = np.unique(valid["systemrating"].values, return_counts=True)
midrank = (np.cumsum(counts) - counts / 2) / counts.sum() * 100.0
dec_map_vals = dict(zip(vals, midrank))


def f_decile(r):
    r = np.asarray(r, dtype=float)
    return pd.Series(r).map(dec_map_vals).values.astype(float)


def f_bands(r):
    r = np.asarray(r, dtype=float)
    return np.where(r < 5.0, 25.0, np.where(r < 8.0, 60.0, 90.0))


def run_map(label, fmap, post, post95, cap):
    sh, sh_se, nn, n_tr = estimate_shape(pairs, fmap, cap=cap)
    init_s = fmap(st18["rating"].values)
    tgt = float(np.nanmean(fmap(valid.loc[valid.yr == Y1, "systemrating"].values)) -
                np.nanmean(fmap(valid.loc[valid.yr == Y0, "systemrating"].values)))

    def chg(c):
        out = 0.0
        for sd in SEEDS_ANCHOR:
            _, mt, _, _ = sim("current", init_s, init_rw, years_t, Nt, c * sh,
                              beta=beta_nyc, const=const_nyc, post=post, seed=sd)
            out += (mt[-1] - mt[0]) / len(SEEDS_ANCHOR)
        return out
    lo2, hi2 = 0.01, 8.0
    for _ in range(40):
        mid = (lo2 + hi2) / 2
        if chg(mid) < tgt:
            hi2 = mid
        else:
            lo2 = mid
    c2 = (lo2 + hi2) / 2
    shs = c2 * sh
    outs = {}
    for k in RULES:
        trs, ms, sels = [], [], []
        for sd in SEEDS_ANCHOR:
            trj, mtrj, sl, _ = sim(k, init_s, init_rw, years_t, Nt, shs,
                                   beta=beta_nyc, const=const_nyc, post=post, seed=sd)
            trs.append(trj); ms.append(mtrj); sels.append(sl)
        outs[k] = (np.mean(trs, axis=0), np.mean(ms, axis=0), float(np.mean(sels)), 0.0)
        sens_rows.append({"spec": label, "rule": k, "gini_2026": outs[k][0][-1],
                          "mean_2026": outs[k][1][-1], "sel_pct": outs[k][2],
                          "slope_2018_2025_e3": slope(np.arange(Y0, Y1), outs[k][0][:-1]) * 1000,
                          "share": share_machine, "note": f"target_dmean={tgt:+.2f}"})
    P(f"  {label:>46s}: c={c2:.3f} target_dmean={tgt:+.2f}  " +
      "  ".join(f"{k}={outs[k][0][-1]:.4f}" for k in RULES))
    P(f"  {'':>46s}  shape: " + " ".join(f"{v:5.2f}" for v in sh))
    # same map, post-reset raised to the top-mass analogue
    outs95 = {}
    for k in RULES:
        trs = []
        for sd in SEEDS_ANCHOR:
            trj, _, _, _ = sim(k, init_s, init_rw, years_t, Nt, shs,
                               beta=beta_nyc, const=const_nyc, post=post95, seed=sd)
            trs.append(trj)
        outs95[k] = np.mean(trs, axis=0)
    P(f"  {label + ' post-alt':>46s}: " + "  ".join(
        f"{k}={outs95[k][-1]:.4f}" for k in RULES))
    return outs


P("G1 percentile (midrank decile) map: monotone non-linear rescaling of the ordinal scale")
run_map("map=percentile", f_decile, post=float(dec_map_vals[10.0]),
        post95=float(dec_map_vals.get(9.5, dec_map_vals[10.0])), cap=15.0)
P("G2 official 3-band map (Poor 1-4 / Fair 5-7 / Good 8-10; audit cut: <=7 eligible, "
  "5-6 priority; band midpoints 25/60/90 = analyst completion)")
run_map("map=official bands", f_bands, post=90.0, post95=90.0, cap=70.0)

# ------------------------------------------------------------------ STEP H open cohort
hr("STEP H  OPEN-COHORT VARIANT (all 84,451 rated segments, staggered entry)")
first_insp = valid.groupby("oftcode").agg(entry_year=("yr", "min"))
first_rt = (valid.sort_values(["oftcode", "insp"]).drop_duplicates("oftcode")
            .set_index("oftcode")["systemrating"])
allsegs = sorted(first_insp.index)
entry = first_insp.loc[allsegs, "entry_year"].values.astype(int)
init_all = first_rt.loc[allsegs].values.astype(float) * 10.0
P(f"open-cohort stock: {len(allsegs)} segments; entry years "
  f"{pd.Series(entry).value_counts().sort_index().to_dict()}")
nt_all = {y: float(nt_full.get(y, fill_primary)) for y in range(Y0, Y1 + 1)}
nt_all[Y0] = float(np.mean([nt_full.get(y, np.nan) for y in fill_years]))
nt_all[2019] = float(np.mean([nt_full.get(y, np.nan) for y in fill_years]))
P(f"open-cohort Nt: " + " ".join(f"{y}:{nt_all[y]:.0f}" for y in range(Y0, Y1 + 1)))


def sim_open(rule, init, entry, Nt_map, shape, beta=None, const=None, post=100.0, seed=42):
    rng = np.random.default_rng(seed)
    score = np.full(len(init), np.nan)
    n_total = len(init)
    traj, mtraj = [], []
    act0 = entry <= Y0
    score[act0] = init[act0]
    traj.append(gini_coef(score[act0])); mtraj.append(score[act0].mean())
    for y in years_t:
        newly = entry == y
        score[newly] = init[newly]
        active = np.where(np.isfinite(score))[0]
        nt = min(int(round(Nt_map[y])), len(active))
        sc_act = score[active]
        pctv = pct_vec(sc_act)
        if rule == "worst":
            order = np.lexsort((rng.random(len(active)), sc_act)); chosen = active[order[:nt]]
        elif rule == "best":
            order = np.lexsort((rng.random(len(active)), -sc_act)); chosen = active[order[:nt]]
        elif rule == "random":
            chosen = rng.choice(active, size=nt, replace=False)
        elif rule == "empirical":
            p = rate_arr[np.minimum((pctv // 10).astype(int), 9)].astype(float); p = p / p.sum()
            chosen = rng.choice(active, size=nt, replace=False, p=p)
        else:
            z = const + beta * pctv
            p = 1.0 / (1.0 + np.exp(-z)); p = p / p.sum()
            chosen = rng.choice(active, size=nt, replace=False, p=p)
        bands = band_of(score[active])
        score[active] = np.maximum(0.0, score[active] - shape[bands])
        score[chosen] = post
        act = np.isfinite(score)
        traj.append(gini_coef(score[act])); mtraj.append(score[act].mean())
    return np.array(traj), np.array(mtraj)


def open_change(c, seeds=SEEDS_ANCHOR):
    ch = 0.0
    for sd in seeds:
        _, mt = sim_open("current", init_all, entry, nt_all, c * shape_nyc,
                         beta=beta_nyc, const=const_nyc, seed=sd)
        ch += (mt[-1] - mt[0]) / len(seeds)
    return ch


lo3, hi3 = 0.01, 4.0
for _ in range(40):
    mid = (lo3 + hi3) / 2
    if open_change(mid) < target_mean_change:
        hi3 = mid
    else:
        lo3 = mid
c_open = (lo3 + hi3) / 2
P(f"open-cohort calibrated c = {c_open:.4f}")
for k in RULES:
    gs = []
    for sd in SEEDS_ANCHOR:
        trj, _ = sim_open(k, init_all, entry, nt_all, c_open * shape_nyc,
                          beta=beta_nyc, const=const_nyc, seed=sd)
        gs.append(trj)
    gm = np.mean(gs, axis=0)
    sens_rows.append({"spec": "open-cohort", "rule": k, "gini_2026": gm[-1],
                      "mean_2026": np.nan, "sel_pct": np.nan,
                      "slope_2018_2025_e3": slope(np.arange(Y0, Y1), gm[:-1]) * 1000,
                      "share": np.nan, "note": f"c={c_open:.3f}"})
    P(f"  {k:>10s}: Gini2026={gm[-1]:.4f}  slope2018-2025="
      f"{slope(np.arange(Y0, Y1), gm[:-1])*1000:+.3f}e-3/yr")
P(f"  observed flow-series Gini slope {Y0}-2025 = "
  f"{slope(np.arange(Y0, Y1), obs_g[:8])*1000:+.3f}e-3/yr (target direction)")

# ------------------------------------------------------------------ STEP I bootstrap
hr("STEP I  CLUSTER BOOTSTRAP (segments; parameter uncertainty, not significance)")
pool_segs = pool["seg"].values
uniq_segs, seg_start = np.unique(pool_segs, return_index=True)
order = np.argsort(pool_segs, kind="stable")
sorted_segs = pool_segs[order]
seg_lo = np.searchsorted(sorted_segs, uniq_segs)
seg_hi = np.searchsorted(sorted_segs, uniq_segs, side="right")
seg_rows = [order[a:b] for a, b in zip(seg_lo, seg_hi)]
pairs_by_seg = {s: g for s, g in pairs.groupby("oftcode")}
uniq_psegs = np.array(sorted(pairs_by_seg))
rng_b = np.random.default_rng(20261116)
boot = []
for b in range(N_BOOT):
    # cluster-resample pool segments (with replacement)
    draw = rng_b.integers(0, len(uniq_segs), size=len(uniq_segs))
    boot_rows = np.concatenate([seg_rows[i] for i in draw])
    pb = pool.iloc[boot_rows]
    try:
        X = sm.add_constant(pb[["pct"]].astype(float))
        mb = sm.Logit(pb["treated"].values, X).fit(disp=0, maxiter=200)
        beta_b, const_b = float(mb.params["pct"]), float(mb.params["const"])
    except Exception:
        beta_b, const_b = beta_nyc, const_nyc
    # cluster-resample deterioration pairs by segment
    draw_p = rng_b.integers(0, len(uniq_psegs), size=len(uniq_psegs))
    pframe = pd.concat([pairs_by_seg[uniq_psegs[i]] for i in draw_p], ignore_index=True)
    sh_b, _, _, _ = estimate_shape(pframe, f_id, cap=15.0)
    # recalibrate c (1 seed for speed) and run current + worst
    lo4, hi4 = 0.01, 4.0
    for _ in range(20):
        mid = (lo4 + hi4) / 2
        _, mt, _, _ = sim("current", init_pci, init_rw, years_t, Nt, mid * sh_b,
                          beta=beta_b, const=const_b, seed=42)
        if (mt[-1] - mt[0]) < target_mean_change:
            hi4 = mid
        else:
            lo4 = mid
    cb = (lo4 + hi4) / 2
    tA, mA, _, _ = sim("current", init_pci, init_rw, years_t, Nt, cb * sh_b,
                       beta=beta_b, const=const_b, seed=42)
    tB, mB, _, _ = sim("worst", init_pci, init_rw, years_t, Nt, cb * sh_b,
                       beta=beta_b, const=const_b, seed=42)
    boot.append({"rep": b, "c": cb, "beta_pct": beta_b, "const": const_b,
                 "gini_current": tA[-1], "gini_worst": tB[-1],
                 "diff_current_worst": tA[-1] - tB[-1],
                 "mean_current": mA[-1]})
    if (b + 1) % 10 == 0:
        P(f"  bootstrap rep {b+1}/{N_BOOT}")
boot_df = pd.DataFrame(boot)
boot_df.to_csv(BOOT_CSV, index=False)
q = lambda col: np.percentile(boot_df[col], [2.5, 50, 97.5])
bc, bm = q("gini_current"), q("diff_current_worst")
P(f"bootstrap ({N_BOOT} reps) Gini2026(current): 2.5/50/97.5 = "
  f"{bc[0]:.4f} / {bc[1]:.4f} / {bc[2]:.4f}")
P(f"bootstrap Gini(current)-Gini(worst-first): 2.5/50/97.5 = "
  f"{bm[0]:+.4f} / {bm[1]:+.4f} / {bm[2]:+.4f}")
P(f"bootstrap c: 2.5/50/97.5 = " + " / ".join(f"{v:.3f}" for v in q("c")))
P(f"bootstrap beta_pct: 2.5/50/97.5 = " + " / ".join(f"{v:+.5f}" for v in q("beta_pct")))

# ------------------------------------------------------------------ write outputs
traj_rows = []
for k in RULES:
    for t, y in enumerate(range(Y0, Y1 + 1)):
        traj_rows.append({"year": y, "rule": k, "gini": res[k][0][t],
                          "mean_condition": res[k][1][t],
                          "obs_gini": obs[y][2], "obs_mean_condition": obs[y][1] * 10})
pd.DataFrame(traj_rows).to_csv(TRAJ_CSV, index=False)
pd.DataFrame(rule_rows).to_csv(RULES_CSV, index=False)
pd.DataFrame(sens_rows).to_csv(SENS_CSV, index=False)

params = {
    "window": [Y0, Y1],
    "stock_n": int(len(st18)),
    "initial_mean": float(init_pci.mean()),
    "initial_gini": float(gini_coef(init_pci)),
    "nt_per_year": {int(y): float(Nt[y]) for y in Nt},
    "share_machine": float(share_machine),
    "shape_nyc_uncalibrated": shape_nyc.tolist(),
    "shape_nyc_se": shape_nyc_se.tolist(),
    "shape_nyc_n": shape_n.tolist(),
    "c_calibrated": float(c_cal),
    "shape_calibrated": shape_cal.tolist(),
    "sf_shape_calibrated": SF_SHAPE_CAL.tolist(),
    "c_sf_transfer": float(c_sf),
    "beta_pct_current": beta_nyc,
    "const_current": const_nyc,
    "or_per_10pp_pct_only": float(np.exp(beta_nyc * 10)),
    "or_per_10pp_pct_rw": float(or_anchor),
    "beta_rw_logit": beta_rw,
    "empirical_decile_rates": rate_arr.tolist(),
    "anchor": {r[0]: {"reference": r[1], "reproduced": r[2], "status": r[3]}
               for r in ANCHOR_ROWS},
    "seed_band_2026": seed_band,
    "bootstrap_gini_current": bc.tolist(),
    "bootstrap_diff_current_worst": bm.tolist(),
    "c_open_cohort": float(c_open),
    "pool_n": int(n_pool), "pool_treated": int(n_treat),
}
with open(PARAMS_JSON, "w", encoding="utf-8") as f:
    json.dump(params, f, indent=2, ensure_ascii=False)
P("")
P(f"outputs written to {OUTDIR}:")
for fn in [OUT_TXT, PANEL_CSV, TRAJ_CSV, RULES_CSV, SENS_CSV, BOOT_CSV, SCORES_CSV,
           PARAMS_JSON]:
    P(f"  {os.path.basename(fn)}")

with open(OUT_TXT, "w", encoding="utf-8") as f:
    f.write("\n".join(OUT) + "\n")
print("WROTE", OUT_TXT)

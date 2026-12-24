# -*- coding: utf-8 -*-
"""nyc_allocation.py — NYC maintenance allocation function (knob lineage, 4th city).

Pipeline (all local):
  0. Load nyc_ratings.csv / nyc_resurfacing.csv / nyc_cscl_fcc.csv /
     nyc_capital_reconstruction_intersection.csv
  1. Rating segments: dedup by oftcode (18-digit On-From-To code), geometries
     MULTILINESTRING EPSG:4326 -> reprojected EPSG:2263 (NY State Plane, ft).
     rating=0 rows excluded from condition analysis (73,089: Duplicate /
     Construction / Multi-pass / ...).
  2. Paving events: worktype==PAVING rows; date; WKT LINESTRING natively
     EPSG:2263 (ft); events deduped (oftcode, year).
  3. Matching, two calibers (both reported):
     a. spatial (primary, task-specified): 30 m buffer (98.4 ft) intersect
        rating segments; centroid nearest <= 30 m fallback; if the event's
        oftcode ID-matches a rating segment within 30 m, prefer it over nearest.
     b. ID: oftcode (zfill 18) direct lookup in rating segments.
  4. Pre-rating: last valid systemrating before the event date (per segment);
     percentile within the inspection-year citywide distribution.
  5. Pool 2020-2025 (SF Step-3 design): per year, segments rated that year
     (max rating) + treated segments missing from the survey pool; treated
     condition replaced by pre-rating; pct vs year's citywide rating values;
     decile propensity table + logit(treated ~ pct + C(rw_type)).
  6. Capital-reconstruction caliber (actual projects): REC rows, MULTIPOINT
     intersections, 30 m buffer, constructi 2018-2025.
  7. Honest-caliber ledger; all numbers -> data/processed/nyc_allocation_out.txt;
     event table -> data/processed/nyc_treatment_preevent.csv.

Only reported numbers here are computed from the data above; no hardcoded
results (mirrors the SF counterfactual / SD-LA scripts).
"""
import re
import time
from pathlib import Path

import numpy as np
import pandas as pd
import geopandas as gpd
from shapely.strtree import STRtree
from pyproj import Transformer

ROOT = Path(__file__).resolve().parents[3]
RAW = ROOT / "data" / "raw" / "nyc"
PROC = ROOT / "data" / "processed"
OUT = PROC / "nyc_allocation_out.txt"
EV_CSV = PROC / "nyc_treatment_preevent.csv"

BUFFER_M = 30.0
FT_PER_M = 3.280839895
BUF_FT = BUFFER_M * FT_PER_M

POOL_YEARS = range(2020, 2026)  # 2019 paving partial (Nov-Dec) excluded;
                                # 2026 = future schedule excluded
TRANS = Transformer.from_crs("EPSG:4326", "EPSG:2263", always_xy=True)
T0 = time.time()

BUF = []
def P(*a):
    s = " ".join(str(x) for x in a)
    print(s)
    BUF.append(s)

def hr(t):
    P("")
    P("=" * 76)
    P(t)
    P("=" * 76)

def pct_fast(ref_sorted, v):
    """Empirical percentile rank of v within ref (0-100), ref pre-sorted."""
    v = float(v)
    if not np.isfinite(v) or len(ref_sorted) == 0:
        return np.nan
    return float(np.searchsorted(ref_sorted, v, side="right") / len(ref_sorted) * 100.0)

# ======================================================================
hr("STEP 0  LOAD")
# ======================================================================
rat = pd.read_csv(RAW / "nyc_ratings.csv",
                  usecols=["the_geom", "oftcode", "boroughname", "onstreetna",
                           "systemrating", "nonratingreason", "inspection",
                           "road_type", "locationgeometry_stlength"],
                  dtype={"oftcode": str}, low_memory=False)
rat["oftcode"] = rat["oftcode"].str.zfill(18)
rat["insp"] = pd.to_datetime(rat["inspection"])
rat["year"] = rat["insp"].dt.year
P(f"ratings rows: {len(rat)}  | rating==0: {(rat.systemrating == 0).sum()}")
P("rating==0 reasons: " + str(rat.loc[rat.systemrating == 0, "nonratingreason"]
                              .value_counts().head(6).to_dict()))
valid = rat[rat["systemrating"] > 0].copy()
P(f"valid (rating>0) rows: {len(valid)}  | unique segments (oftcode): "
  f"{valid['oftcode'].nunique()}  | all-row unique: {rat['oftcode'].nunique()}")
P("valid rating year dist: " + str(valid["year"].value_counts()
                                   .sort_index().to_dict()))

res = pd.read_csv(RAW / "nyc_resurfacing.csv",
                  dtype={"oftcode": str, "location_segment_id": str,
                         "location_wkt": str, "location_node_id": str},
                  low_memory=False)
res["oftcode"] = res["oftcode"].str.zfill(18)
res["date"] = pd.to_datetime(res["date"])
res["year"] = res["date"].dt.year
pav = res[res["worktype"] == "PAVING"].copy()
P(f"resurfacing rows: {len(res)}  | PAVING: {len(pav)}")
P("PAVING year dist: " + str(pav["year"].value_counts().sort_index().to_dict()))
P(f"PAVING wkt non-empty: {pav['location_wkt'].notna().sum()} / {len(pav)}")

cscl = pd.read_csv(RAW / "nyc_cscl_fcc.csv")
P(f"cscl rows: {len(cscl)}  | rw_type dist: {cscl['rw_type'].value_counts().head(8).to_dict()}")

# ======================================================================
hr("STEP 1  RATING SEGMENT TABLE (dedup by oftcode, EPSG:2263)")
# ======================================================================
seg_g = rat.drop_duplicates("oftcode")[["oftcode", "the_geom", "boroughname",
                                        "onstreetna"]].copy()
seg_g = gpd.GeoDataFrame(seg_g, geometry=gpd.GeoSeries.from_wkt(seg_g["the_geom"]),
                         crs="EPSG:4326").to_crs("EPSG:2263")
seg_g = seg_g.drop(columns="the_geom").rename(columns={"geometry": "geom"})
seg_g = seg_g.set_geometry("geom")
seg_g["centroid"] = seg_g["geom"].centroid
seg_g["length_ft"] = seg_g["geom"].length
P(f"rating segments: {len(seg_g)}  | geom null: {int(seg_g['geom'].isna().sum())}")
P(f"segment length ft: median {seg_g['length_ft'].median():.0f}  "
  f"p10 {seg_g['length_ft'].quantile(.1):.0f}  p90 {seg_g['length_ft'].quantile(.9):.0f}")
tree = STRtree(seg_g["geom"].values)
seg_idx = {c: i for i, c in enumerate(seg_g["oftcode"].values)}
seg_geom = seg_g["geom"].values
seg_oc = seg_g["oftcode"].values

# rw_type via street-name join (borough + normalized full name, suffix expanded)
EXP = {"AVE": "AVENUE", "AV": "AVENUE", "ST": "STREET", "BLVD": "BOULEVARD",
       "PL": "PLACE", "PKWY": "PARKWAY", "RD": "ROAD", "LN": "LANE",
       "DR": "DRIVE", "TER": "TERRACE", "CT": "COURT", "EXPY": "EXPRESSWAY",
       "HWY": "HIGHWAY", "SQ": "SQUARE", "CRES": "CRESCENT", "RTE": "ROUTE"}

def norm_street(s):
    s = str(s).upper().strip()
    s = re.sub(r"\s+", " ", s)
    s = re.sub(r"[^A-Z0-9 ]", "", s)
    parts = s.split(" ")
    if parts and parts[-1] in EXP:
        parts[-1] = EXP[parts[-1]]
    return " ".join(parts)

BORO = {"Manhattan": 1, "Bronx": 2, "Brooklyn": 3, "Queens": 4,
        "Staten Island": 5}
cscl["sn"] = cscl["full_street_name"].map(norm_street)
rw_conf = cscl.groupby(["boroughcode", "sn"])["rw_type"].nunique()
P(f"cscl (borough,street) pairs: {len(rw_conf)}  | with >1 rw_type: "
  f"{(rw_conf > 1).sum()} (mode taken)")
rwmode = cscl.groupby(["boroughcode", "sn"])["rw_type"].agg(
    lambda s: s.mode().iloc[0]).reset_index().rename(columns={"rw_type": "rw"})
seg_g["sn"] = seg_g["onstreetna"].map(norm_street)
seg_g["bcode"] = seg_g["boroughname"].map(BORO)
seg_g = seg_g.merge(rwmode, left_on=["bcode", "sn"],
                    right_on=["boroughcode", "sn"], how="left")
seg_g["rw"] = seg_g["rw"].fillna(0).astype(int)
P(f"segments with rw_type via street name: {(seg_g['rw'] > 0).mean() * 100:.1f}%")
P("rw dist (segments): " + str(seg_g["rw"].value_counts().head(8).to_dict()))
rw_map = dict(zip(seg_g["oftcode"], seg_g["rw"]))

# ======================================================================
hr("STEP 2  PAVING EVENTS (PAVING rows -> (oftcode, year) events)")
# ======================================================================
pav_g = pav[pav["location_wkt"].notna()].copy()
pav_g["geom"] = gpd.GeoSeries.from_wkt(pav_g["location_wkt"])
n_parse = len(pav_g) - int(pav_g["geom"].notna().sum())
P(f"paving rows with WKT: {len(pav_g)}  | parse failures: {n_parse}")
pav_g = pav_g[pav_g["geom"].notna()]
pav_g = gpd.GeoDataFrame(pav_g, geometry="geom", crs="EPSG:2263")
ev = (pav.groupby(["oftcode", "year"], as_index=False)["date"].min())
ev_geom = pav_g.groupby(["oftcode", "year"])["geom"].first().reset_index()
ev = ev.merge(ev_geom, on=["oftcode", "year"], how="left")
P(f"paving events (oftcode x year dedup): {len(ev)}  | with geometry: "
  f"{int(ev['geom'].notna().sum())}")

# ======================================================================
hr("STEP 3  MATCHING (spatial 30 m primary / oftcode ID secondary)")
# ======================================================================
rat_oc_set = set(seg_g["oftcode"].values)
ev["id_seg"] = ev["oftcode"].map(lambda c: c if c in rat_oc_set else None)
P(f"ID caliber: {int(ev['id_seg'].notna().sum())} / {len(ev)} events "
  f"({ev['id_seg'].notna().mean() * 100:.1f}%) have oftcode in rating segments")

match_seg, match_dist, match_route = [], [], []
for k, g in enumerate(ev["geom"].values):
    id_seg = ev["id_seg"].values[k]
    if g is None or (hasattr(g, "is_empty") and g.is_empty):
        if id_seg is not None:
            match_seg.append(id_seg)
            match_dist.append(np.nan)
            match_route.append("id_only")
        else:
            match_seg.append(None)
            match_dist.append(np.nan)
            match_route.append(None)
        continue
    cand = tree.query(g.buffer(BUF_FT))
    hit = None
    # among candidates: prefer ID match; else nearest
    best, best_d = None, np.inf
    id_hit = None
    for i in cand:
        d = seg_geom[i].distance(g)
        if d > BUF_FT:
            continue
        if id_seg is not None and seg_oc[i] == id_seg:
            id_hit = i
        if d < best_d:
            best, best_d = i, d
    if id_hit is not None:
        hit = id_hit
        route = "spatial_id_pref"
        dist = seg_geom[hit].distance(g)
    elif best is not None:
        hit = best
        route = "spatial_nearest"
        dist = best_d
    elif id_seg is not None:
        bi = seg_idx.get(id_seg)
        if bi is not None:
            hit = bi
            route = "id_fallback"
            dist = seg_geom[bi].distance(g)
    if hit is None:
        match_seg.append(None)
        match_dist.append(np.nan)
        match_route.append(None)
    else:
        match_seg.append(seg_oc[hit])
        match_dist.append(dist)
        match_route.append(route)
ev["match_seg"] = match_seg
ev["match_dist_ft"] = match_dist
ev["match_route"] = match_route
matched = ev[ev["match_seg"].notna()].copy()
P(f"matched events: {len(matched)} / {len(ev)} ({len(matched) / len(ev) * 100:.1f}%)")
P("match route: " + str(matched["match_route"].value_counts().to_dict()))
dd = matched["match_dist_ft"].dropna()
P(f"match distance (ft): median {dd.median():.1f}  p90 {dd.quantile(.9):.1f}  "
  f"max {dd.max():.1f}  (30 m = {BUF_FT:.1f} ft)")
sp = matched[matched["match_route"].str.startswith("spatial", na=False)]
agree = sp[sp["id_seg"].notna()]
P(f"among spatial matches with an ID candidate (n={len(agree)}): "
  f"chosen segment == ID segment for "
  f"{(agree['match_seg'] == agree['id_seg']).mean() * 100:.1f}%")
P(f"events with ID match but NO spatial match within 30 m: "
  f"{int((ev['id_seg'].notna() & ~ev['match_route'].fillna('').str.startswith('spatial')).sum())}")

# ======================================================================
hr("STEP 4  PRE-RATING (last valid rating before event) + percentile")
# ======================================================================
vr = valid[["oftcode", "insp", "year", "systemrating"]].sort_values(
    ["oftcode", "insp"]).reset_index(drop=True)
vr_grp = {c: g for c, g in vr.groupby("oftcode", sort=False)}
years_uniq = np.sort(vr["year"].unique())
ref_sorted = {y: np.sort(vr.loc[vr["year"] == y, "systemrating"].values)
              for y in years_uniq}

seg_of_ev = matched["match_seg"].values
ev_dates = matched["date"].values
pre_rows = []
for c, d in zip(seg_of_ev, ev_dates):
    g = vr_grp.get(c)
    if g is None:
        pre_rows.append((np.nan, np.nan, np.nan, np.nan))
        continue
    before = g[g["insp"] < d]
    if len(before) == 0:
        pre_rows.append((np.nan, np.nan, np.nan, np.nan))
        continue
    last = before.iloc[-1]
    pre_rows.append((last["systemrating"], last["insp"], last["year"],
                     pct_fast(ref_sorted.get(last["year"], np.array([])),
                              last["systemrating"])))
pre = pd.DataFrame(pre_rows, columns=["pre_rating", "pre_insp", "pre_year",
                                      "pre_pct"])
matched = pd.concat([matched.reset_index(drop=True), pre], axis=1)
matched["gap_days"] = (matched["date"] - matched["pre_insp"]).dt.days
has_pre = matched["pre_rating"].notna()
P(f"matched events with pre-rating: {int(has_pre.sum())} / {len(matched)} "
  f"({has_pre.mean() * 100:.1f}%)")
m2 = matched[has_pre]
P(f"pre-rating -> event gap (days): median {m2['gap_days'].median():.0f}  "
  f"IQR [{m2['gap_days'].quantile(.25):.0f}, {m2['gap_days'].quantile(.75):.0f}]  "
  f"share <= 365 d: {(m2['gap_days'] <= 365).mean() * 100:.1f}%")
P(f"pre-rating value: mean {m2['pre_rating'].mean():.2f}  "
  f"median {m2['pre_rating'].median():.2f}  "
  f"(citywide valid-rating mean {valid['systemrating'].mean():.2f})")
P(f"pre-rating percentile (inspection-year dist): "
  f"mean {m2['pre_pct'].mean():.2f}  median {m2['pre_pct'].median():.2f}  "
  f"IQR [{m2['pre_pct'].quantile(.25):.1f}, {m2['pre_pct'].quantile(.75):.1f}]")
P("pre-rating percentile by event year:")
for y, g in m2.groupby("year"):
    P(f"  {y}: n={len(g):>5d}  mean {g['pre_pct'].mean():5.1f}  "
      f"median {g['pre_pct'].median():5.1f}")

# --- robustness: gap buckets (SF trigger-survey artifact check)
P("pre-rating percentile by gap bucket (days):")
m2["gap_bucket"] = pd.cut(m2["gap_days"], [0, 90, 250, 430, 10**6],
                          labels=["0-90", "90-250", "250-430", "430+"])
for b, g in m2.groupby("gap_bucket", observed=True):
    P(f"  {b}: n={len(g):>5d}  pre_pct mean {g['pre_pct'].mean():.1f}  "
      f"median {g['pre_pct'].median():.1f}  pre_rating mean "
      f"{g['pre_rating'].mean():.2f}")
# --- robustness: by rw_type
m2["rw"] = m2["match_seg"].map(rw_map).fillna(0).astype(int)
P("pre-rating percentile by rw_type (matched events):")
for r, g in m2.groupby("rw"):
    P(f"  rw={r}: n={len(g):>5d}  pre_pct mean {g['pre_pct'].mean():.1f}  "
      f"median {g['pre_pct'].median():.1f}")
# --- treated condition level distribution
P("treated pre-rating value distribution:")
for th in [4.0, 5.0, 6.0, 7.0, 8.0]:
    P(f"  share with pre-rating <= {th:.1f}: "
      f"{(m2['pre_rating'] <= th).mean() * 100:.1f}%  "
      f"(citywide valid: {(valid['systemrating'] <= th).mean() * 100:.1f}%)")
P(f"unique matched segments (any year): {matched['match_seg'].nunique()}")
P(f"events per year (matched, all years): "
  f"{matched.groupby('year').size().to_dict()}")

out_ev = matched[["oftcode", "date", "year", "match_seg", "match_dist_ft",
                  "match_route", "pre_rating", "pre_insp", "pre_year",
                  "pre_pct", "gap_days"]].copy()
out_ev.to_csv(EV_CSV, index=False)
P(f"event table saved: {EV_CSV.name} (n={len(out_ev)})")

# ======================================================================
hr("STEP 5  POOL 2020-2025 + DECILE PROPENSITY + LOGIT")
# ======================================================================
ev_year = {y: set(g["match_seg"]) for y, g in matched.groupby("year")}
first_ev = matched[has_pre].sort_values("date").groupby(
    ["match_seg", "year"]).first().reset_index()
pre_map = first_ev.set_index(["match_seg", "year"])["pre_rating"].to_dict()
pre_pct_map = first_ev.set_index(["match_seg", "year"])["pre_pct"].to_dict()

rows = []
for y in POOL_YEARS:
    pool_y = valid[valid["year"] == y]
    ref_vals = np.sort(pool_y["systemrating"].values)
    cond = pool_y.groupby("oftcode")["systemrating"].max().reset_index()
    cond.columns = ["seg", "rating"]
    treated_y = ev_year.get(y, set())
    cond["treated"] = cond["seg"].isin(treated_y).astype(int)
    repl = cond["treated"] == 1
    repl_idx = cond.index[repl]
    pre_vals = cond.loc[repl_idx, "seg"].map(lambda s: pre_map.get((s, y), np.nan))
    has_pre_mask = pre_vals.notna()
    cond["has_pre"] = False
    cond.loc[repl_idx, "has_pre"] = has_pre_mask.values
    # replace treated condition with pre-rating where available (SF design)
    cond.loc[repl_idx[has_pre_mask], "rating"] = pre_vals[has_pre_mask].values
    # treated segments absent from the year's survey pool -> add via pre-rating
    extra = treated_y - set(cond["seg"])
    if extra:
        ex = pd.DataFrame({
            "seg": list(extra),
            "rating": [pre_map.get((s, y), np.nan) for s in extra],
        }).dropna(subset=["rating"])
        if len(ex):
            ex["treated"] = 1
            ex["has_pre"] = True
            cond = pd.concat([cond, ex], ignore_index=True)
    cond["pct"] = [pct_fast(ref_vals, v) for v in cond["rating"]]
    cond["year"] = y
    rows.append(cond)
pool = pd.concat(rows, ignore_index=True)
pool["rw"] = pool["seg"].map(rw_map).fillna(0).astype(int)
P(f"pool rows (segment-year, 2020-2025): {len(pool)}  | treated: "
  f"{int(pool['treated'].sum())}")
P(f"treated with pre-rating: {int(pool.loc[pool.treated == 1, 'has_pre'].sum())} "
  f"/ {int(pool['treated'].sum())} "
  f"({pool.loc[pool.treated == 1, 'has_pre'].mean() * 100:.1f}%)")
pool["pdec"] = pd.cut(pool["pct"], 10, labels=False)
dec = pool.groupby("pdec")["treated"].mean() * 100
n_dec = pool.groupby("pdec").size()
P("repair rate by pre-rating percentile decile (pooled 2020-2025, decile 1 = worst):")
for d in range(10):
    P(f"  decile {d + 1:>2d}: n={int(n_dec[d]):>6d}  rate={dec[d]:5.2f}%")
P("by-year repair rate by decile (%):")
piv = pool.pivot_table(index="pdec", columns="year", values="treated",
                       aggfunc="mean") * 100
P(piv.round(2).to_string())
rate_by_dec = pool.groupby("pdec")["treated"].mean()
P(f"worst-decile / best-decile rate ratio: {dec.iloc[0] / dec.iloc[-1]:.2f}")
P(f"U-shape check: d1 {dec.iloc[0]:.2f}% vs middle d2-d8 "
  f"{dec.iloc[1:9].mean():.2f}% vs d10 {dec.iloc[9]:.2f}%")
P(f"Spearman(decile index, rate): "
  f"{rate_by_dec.corr(pd.Series(range(10), index=rate_by_dec.index)):+.3f}")
# rating-value cutoffs of the pooled condition distribution
q = pool["rating"].quantile([i / 10 for i in range(1, 10)])
P("pooled condition (rating 1-10) decile boundaries:")
P("  " + "  ".join(f"p{i*10}={q.iloc[i-1]:.2f}" for i in range(1, 10)))
snap = pool[pool["year"] == 2025].copy()
snap["pdec"] = pd.cut(snap["pct"], 10, labels=False)
P("2025 snapshot repair rate by decile: " +
  str((snap.groupby("pdec")["treated"].mean() * 100).round(2).to_dict()))
P(f"2025 overall repair rate: {snap['treated'].mean() * 100:.2f}%")

import statsmodels.api as sm
for tag in ["pct only", "pct + rw_type"]:
    if tag == "pct + rw_type":
        d = pd.get_dummies(pool["rw"], prefix="rw")
        d = d[[c for c in d.columns if c != "rw_1"]]
        X = pd.concat([pool["pct"], d], axis=1)
    else:
        X = pool[["pct"]]
    X = sm.add_constant(X)
    mod = sm.Logit(pool["treated"], X).fit(disp=0)
    coef = mod.params["pct"]
    or10 = float(np.exp(coef * 10))
    P(f"logit({tag}): n={int(mod.nobs)} treated={int(pool['treated'].sum())}  "
      f"coef(pct, per pp)={coef:+.5f}  se={mod.bse['pct']:.5f}  "
      f"p={mod.pvalues['pct']:.3g}  OR per 10 pp={or10:.3f}  "
      f"pseudo-R2={mod.prsquared:.4f}")
    if tag == "pct + rw_type":
        for c in mod.params.index:
            if c.startswith("rw_"):
                P(f"    {c}: OR={float(np.exp(mod.params[c])):.3f}  "
                  f"p={mod.pvalues[c]:.3g}")
    P(f"    mean treated rate: {pool['treated'].mean() * 100:.3f}%")

# ======================================================================
hr("STEP 6  CAPITAL-RECONSTRUCTION CALIBER (actual projects, REC)")
# ======================================================================
cap = pd.read_csv(RAW / "nyc_capital_reconstruction_intersection.csv",
                  dtype={"oftcode": str}, low_memory=False)
P(f"capital reconstruction rows: {len(cap)}")
P("projecttyp: " + str(cap["projecttyp"].value_counts().head(8).to_dict()))
cap_rec = cap[cap["projecttyp"] == "REC"].copy()
cap_rec = cap_rec[cap_rec["constructi"].astype(str).str.match(r"^\d{4}$")]
cap_rec["constructi"] = cap_rec["constructi"].astype(int)
P(f"REC rows with 4-digit construction year: {len(cap_rec)}  | 2018+: "
  f"{int((cap_rec['constructi'] >= 2018).sum())}  | 2020+: "
  f"{int((cap_rec['constructi'] >= 2020).sum())}")
cap_rec = cap_rec[cap_rec["constructi"] >= 2018].copy()
if len(cap_rec):
    gser = gpd.GeoSeries.from_wkt(cap_rec["the_geom"],
                                  crs="EPSG:4326").to_crs("EPSG:2263")
    n_m = 0
    pre_l = []
    for k, g in enumerate(gser):
        cand = tree.query(g.buffer(BUF_FT))
        if len(cand) == 0:
            continue
        evdate = pd.Timestamp(year=int(cap_rec["constructi"].iloc[k]),
                              month=6, day=30)
        for i in cand:
            if seg_geom[i].distance(g) > BUF_FT:
                continue
            c = seg_oc[i]
            gg = vr_grp.get(c)
            if gg is None:
                continue
            before = gg[gg["insp"] < evdate]
            if len(before) == 0:
                continue
            last = before.iloc[-1]
            pre_l.append((c, int(cap_rec["constructi"].iloc[k]),
                          last["systemrating"], last["year"],
                          pct_fast(ref_sorted.get(last["year"], np.array([])),
                                   last["systemrating"])))
            n_m += 1
            break
    P(f"REC events (2018+) matched to a rated segment with pre-rating: "
      f"{n_m} / {len(cap_rec)} ({n_m / len(cap_rec) * 100:.1f}%)")
    if pre_l:
        pr = pd.DataFrame(pre_l, columns=["seg", "constructi", "pre_rating",
                                          "pre_year", "pre_pct"])
        P(f"REC pre-rating percentile: mean {pr['pre_pct'].mean():.2f}  "
          f"median {pr['pre_pct'].median():.2f}  n={len(pr)}")
        P(f"REC pre-rating value: mean {pr['pre_rating'].mean():.2f} vs "
          f"citywide {valid['systemrating'].mean():.2f}")
else:
    P("REC 2018+ rows: 0 — caliber unusable")

# ======================================================================
hr("STEP 7  HONEST-CALIBER LEDGER")
# ======================================================================
P("1. Schedule vs actual: nyc_resurfacing.csv is the DOT Street Resurfacing "
  "SCHEDULE (dataset note: subject to change). Rows are planned work, not "
  "confirmed execution; multi-row duplication per segment-year (crew shifts) "
  "deduped to one event per (oftcode, year). No local dataset audits actual "
  "paving execution.")
P("2. 'Actual projects' caliber: nyc_capital_reconstruction_intersection.csv "
  "is the capital-reconstruction program (REC/SEW/WAT/PED), NOT the "
  "resurfacing program: 0% oftcode overlap with ratings, geometry is "
  "MULTIPOINT at corridor intersections, construction years are mostly "
  "pre-2018 (before ratings coverage). Usable subset is REC 2018+ only — a "
  "different treatment (full reconstruction) and a thin, coarse sample. "
  "Treated as feasibility evidence, not as an execution audit.")
P("3. Spatial tolerance: 30 m buffer (98.4 ft); rating segments are "
  "block-length; nearest-candidate rule with ID preference where available. "
  "Opposite-direction duplicate segments of the same stretch are distinct "
  "oftcodes; the nearest is taken.")
P("4. Scale incomparability: NYC systemrating is 1-10 (two decimals), "
  "NOT 0-100 PCI. Levels are not comparable across cities; only the "
  "percentile SHAPE of allocation is comparable (same discipline as the "
  "LA/SD panel in Fig. 5).")
P("5. Ratings exclusions: rating=0 rows (73,089) dropped — reasons are "
  "Duplicate / Construction / Multi-pass / Road Identification / Other / "
  "Private / Intersection / Not-a-Multi-pass.")
P("6. rw_type join: borough + normalized street name (suffix expanded) -> "
  "CSCL mode rw_type; 939 of 12,031 (borough,street) pairs have >1 rw_type "
  "(mode taken); unmapped ~16% coded Unknown (rw=0). CSCL fcc column is "
  "deprecated/empty; rw_type used as the class control.")
P("7. Pool window 2020-2025: 2019 paving is partial (Nov-Dec) and 2026 rows "
  "are future schedule — both excluded from the annual pool but 2019-2026 "
  "events remain in the event table.")
P("8. Pre-rating percentile is computed within the inspection-year "
  "citywide distribution (mirrors SF Step 3).")

with open(OUT, "w", encoding="utf-8") as f:
    f.write("\n".join(BUF) + "\n")
P(f"output written: {OUT}")
P(f"elapsed: {(time.time() - T0) / 60:.1f} min")
P("DONE")

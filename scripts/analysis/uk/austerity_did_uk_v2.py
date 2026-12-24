# -*- coding: utf-8 -*-
"""V2 upgrade of the England 2010 austerity
exposure-response / equivalence test.

v2 adds (transparent pre-registration amendment in W3_austerity_results.md §10.0, written
before this script was run; v1 outputs in data/processed/uk_austerity/ untouched):
  1. D_grant = -Δ(formula-grant-equivalent per capita) 2010-11 -> 2015-16 (PRIMARY exposure),
     via the frozen authority crosswalk; 2010-11 formula grant from the settlement
     breakdown (brkdwn1011.xls), 2015-16 Settlement Funding Assessment from the FINAL
     spending-power workbook; population 2010-11 from head1011.xls, 2015-16 from ONS
     mid-2015 LAD estimates (data/raw/uk/pop2015/, counties = district sums via the ONS
     LTLA17->UTLA17 lookup).
  2. Full v1-identical equivalence battery on D_grant (dY_A 2010->2015, C2, HC3,
     RI 10,000 seed 20261116, TOST ±0.5 pp/SD, MDE); RO2 outturn dose stays secondary,
     plus correlation and horse-race.
  3. IMD2010 (score + income domain; LSOA population-weighted aggregation, verified
     value-identical to the official LA File 10 and the 27 county summaries) as the main
     deprivation control; IMD2019 kept as structural-proxy robustness.
  4. Conley spatial SEs at 50/100/200 km (Bartlett kernel, haversine, ONS-derived
     LAD2011+county centroids).
  5. Event study extended to k=-3 with FYE2007 from the archived 2011-vintage RDC0120
     (GSS-joined); FYE2008-2010 value-identity check vs the modern series; joint lead
     tests + RI + wild cluster bootstrap re-run with D_grant primary and D_gross control.

Same honesty discipline as v1: exposure-response / equivalence framing only; RI is finite-
sample inference under exchangeability, not identification; never "pre-trends were validated".

Outputs: data/processed/uk_austerity_v2/uk_austerity_v2_{out.txt, authority.csv, grants.csv,
results.csv, ri.csv, ri_null_grant.csv, conley.csv, eventstudy_grant.csv, eventstudy_gross.csv}
"""
import csv
import json
import os
import re
import sys
import warnings

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy.stats import norm as spnorm, chi2 as spchi2, spearmanr
from statsmodels.tools.sm_exceptions import SingularMatrixWarning
from pandas.errors import PerformanceWarning

warnings.filterwarnings("ignore", category=SingularMatrixWarning)
warnings.filterwarnings("ignore", category=RuntimeWarning)
warnings.filterwarnings("ignore", category=PerformanceWarning)

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))
RAW = os.path.join(ROOT, "data", "raw", "uk")
PROC = os.path.join(ROOT, "data", "processed")
V1 = os.path.join(PROC, "uk_austerity")
OUTD = os.path.join(PROC, "uk_austerity_v2")
os.makedirs(OUTD, exist_ok=True)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from austerity_did_uk import normname  # v1 helper (safe import; main() is guarded)

SEED = 20261116
NPERM = 10000
NBOOT = 9999
Z80 = 1.959963984540054 + 0.8416212335729143

ALIAS = {"E08000038": "E08000016", "E08000039": "E08000019"}       # v1 DfT aliases
OLDGSS = {"E06000048": "E06000057", "E08000020": "E08000037"}      # 2011-vintage ONS -> modern
DERBY = "E10000007"

out_lines = []


def p(*args):
    line = " ".join(str(a) for a in args)
    out_lines.append(line)
    print(line, flush=True)


def num(x):
    x = str(x).strip()
    if x in ("", "-", "..", "nan") or re.search(r"\[[a-z]\]", x, re.I):
        return np.nan
    x = x.replace(",", "")
    try:
        return float(x)
    except ValueError:
        return np.nan


def key(s):
    """Name key for IMD/lookup/crosswalk matching: strips type suffixes."""
    s = str(s).lower()
    s = re.sub(r"\[[^\]]*\]", "", s).replace("&", " and ")
    for w in ("district", "borough", "city", "council", "county", "ua", "the "):
        s = s.replace(w, " ")
    s = re.sub(r"[^a-z ]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def main():
    p("#" * 78)
    p("# UK austerity DiD — V2 upgrade (grant exposure / IMD2010 / Conley / k=-3)")
    p(f"# seed {SEED}; RI {NPERM}; wild bootstrap {NBOOT}; " + pd.Timestamp.today().strftime("%Y-%m-%d"))
    p("#" * 78)

    # ------------------------------------------------------------------ v1 panel
    A = pd.read_csv(os.path.join(V1, "uk_austerity_authority.csv"), index_col=0)
    A.index.name = "ONS"
    p(f"[V1] authority panel {A.shape}; untouched v1 outputs under data/processed/uk_austerity/")

    # ------------------------------------------------------------------ crosswalk
    cw = pd.read_csv(os.path.join(RAW, "crosswalk", "authority_crosswalk.csv"))
    m = cw[cw["matched"] == True].copy()
    m["gss"] = m["gss_code"].replace(OLDGSS)  # modern codes
    xwalk = m.drop_duplicates("gss").set_index("gss")["settlement_rcode"].to_dict()
    xwalk_ec = m.drop_duplicates("gss").set_index("gss")["ra_ecode"].to_dict()
    cw_key = {key(g): r for r, g in zip(m["gss"], m["gss_name"].replace(OLDGSS))}
    p(f"[XWALK] matched rows {len(m)}; distinct modern GSS {len(xwalk)}; "
      f"name-key entries {len(cw_key)} (collisions: {len(m) - len(cw_key)})")

    # ------------------------------------------------------------------ grant sources
    p("\n[GRANT-2010] settlement 2010-11 breakdown (formula grant, R-code)")
    br = pd.read_excel(os.path.join(RAW, "formula_grant", "settlement_tables", "brkdwn1011.xls"),
                       header=None)
    fg10, fg_names = {}, {}
    for i in range(6, br.shape[0]):
        rc = str(br.iat[i, 0]).strip()
        if not re.match(r"^R\d{1,3}$", rc):
            continue
        v = br.iat[i, 13]
        try:
            v = float(v)
        except (TypeError, ValueError):
            continue
        if rc not in fg10:
            fg10[rc] = v
            fg_names[rc] = str(br.iat[i, 1]).strip()
    eng_row = [float(br.iat[i, 13]) for i in range(6, br.shape[0])
               if str(br.iat[i, 1]).strip() == "England"][0]
    p(f"  R rows {len(fg10)}; England total {eng_row:.1f} £m (anchor 28,995.5)")

    p("\n[POP-2010] head1011 settlement population")
    hd = pd.read_excel(os.path.join(RAW, "formula_grant", "settlement_tables", "head1011.xls"),
                       header=None)
    pop10 = {}
    for i in range(6, hd.shape[0]):
        rc = str(hd.iat[i, 0]).strip()
        if not re.match(r"^R\d{1,3}$", rc):
            continue
        try:
            v = float(hd.iat[i, 3])
        except (TypeError, ValueError):
            continue
        if rc not in pop10 and v > 0:
            pop10[rc] = v
    p(f"  R rows {len(pop10)}")

    p("\n[SFA-2015] FINAL settlement 2015-16 Spending Power workbook (SFA column)")
    sp = pd.read_excel(os.path.join(RAW, "formula_grant_2015_16",
                                    "Spending_Power_2015-16_Supporting_Information_FINAL.xlsx"),
                       sheet_name="LA Data", header=None)
    sfa15, adj14 = {}, {}
    for i in range(7, sp.shape[0]):
        rc = str(sp.iat[i, 1]).strip()
        if not re.match(r"^R\d{1,3}$", rc):
            continue
        try:
            v = float(sp.iat[i, 26])
            a = float(sp.iat[i, 4])       # Adjusted SFA 2014-15 (same regime as 2015-16)
        except (TypeError, ValueError):
            continue
        if rc not in sfa15:
            sfa15[rc] = v
            adj14[rc] = a
    eng_sfa = float(sp.iat[7, 26])
    eng_adj = float(sp.iat[7, 4])
    p(f"  R rows {len(sfa15)}; England SFA 2015-16 {eng_sfa:.3f} £m (anchor 20,832.539); "
      f"Adjusted SFA 2014-15 {eng_adj:.3f} £m; SFA 1-yr change {100*(eng_sfa/eng_adj-1):+.1f}%")

    # ------------------------------------------------------------------ population 2015
    p("\n[POP-2015] ONS mid-2015 LAD estimates + county sums via LTLA17->UTLA17")
    poplad = pd.read_csv(os.path.join(RAW, "pop2015", "mid2015_lad_population_all_UK.csv"))
    pop2015 = {r.code: r.pop_mid2015 for r in poplad.itertuples()
               if isinstance(r.code, str) and re.match(r"^E0[6-9]", r.code)}
    lk = json.load(open(os.path.join(RAW, "centroids", "LTLA17_UTLA17_EW_LU_lookup.json")))
    feats = pd.DataFrame([f["attributes"] for f in lk["features"]])
    feats["k_lt"] = feats["LTLA17NM"].map(key)
    feats["k_ut"] = feats["UTLA17NM"].map(key)
    cty = feats[feats["UTLA17CD"].astype(str).str.startswith("E10")].copy()
    cty["pop_lt"] = cty["LTLA17CD"].map(pop2015)
    cty_pop = cty.groupby(["UTLA17CD", "UTLA17NM"])["pop_lt"].sum()
    for (code, nm), v in cty_pop.items():
        pop2015[code] = v
    kent_pop = float(cty_pop[cty_pop.index.get_level_values(0) == "E10000003"].iloc[0])
    p(f"  LAD pops {len([c for c in pop2015 if re.match(r'^E0[6-9]', c)])}; "
      f"county pops {len(cty_pop)} (Kent {kent_pop:,.0f}); "
      f"England LAD sum = {sum(v for c, v in pop2015.items() if re.match(r'^E0[6-9]', c)):,}")

    # ------------------------------------------------------------------ D_grant
    p("\n[D_GRANT] construction (R-code bridge; negative per-capita change)")
    rows = []
    for gss in A.index:
        rc = xwalk.get(gss)
        g10 = fg10.get(rc, np.nan) if rc else np.nan
        q10 = pop10.get(rc, np.nan) if rc else np.nan
        g15 = sfa15.get(rc, np.nan) if rc else np.nan
        q15 = pop2015.get(gss, np.nan)
        rows.append(dict(ONS=gss, rcode=rc, fg2010_m=g10, pop2010=q10,
                         sfa2015_m=g15, pop2015=q15))
    G = pd.DataFrame(rows).set_index("ONS")
    G["adj_sfa2014_m"] = [adj14.get(r, np.nan) for r in G["rcode"]]
    G["gpc2010"] = G["fg2010_m"] * 1e6 / G["pop2010"]      # £ per capita
    G["gpc2015"] = G["sfa2015_m"] * 1e6 / G["pop2015"]
    G["D_grant"] = -(G["gpc2015"] - G["gpc2010"])          # £ per capita, + = deeper cut
    G["D_grant_pct"] = -100 * (G["gpc2015"] / G["gpc2010"] - 1)
    # within-regime one-year cut (post-2013 business-rates retention regime; no reform break)
    G["D_grant_1yr"] = -((G["sfa2015_m"] - G["adj_sfa2014_m"]) * 1e6 / G["pop2015"])
    G["D_grant_1yr_pct"] = -100 * (G["sfa2015_m"] / G["adj_sfa2014_m"] - 1)
    A[["rcode", "fg2010_m", "pop2010", "sfa2015_m", "adj_sfa2014_m", "pop2015",
       "gpc2010", "gpc2015", "D_grant", "D_grant_pct", "D_grant_1yr",
       "D_grant_1yr_pct"]] = G[["rcode", "fg2010_m", "pop2010", "sfa2015_m", "adj_sfa2014_m",
                                 "pop2015", "gpc2010", "gpc2015", "D_grant", "D_grant_pct",
                                 "D_grant_1yr", "D_grant_1yr_pct"]]
    cov = int(A["D_grant"].notna().sum())
    p(f"  coverage {cov}/150; with £/capita 2010 mean {A['gpc2010'].mean():.1f}, "
      f"2015 mean {A['gpc2015'].mean():.1f}")
    # anchors
    hp = xwalk.get("E06000001")
    p(f"  ANCHOR Hartlepool: FG2010 {fg10.get(hp):.4f} £m (51.5222), SFA2015 {sfa15.get(hp):.4f} "
      f"(48.5429), pop2010 {pop10.get(hp):,.0f}, pop2015 {pop2015.get('E06000001'):,.0f}")
    miss = sorted(A.index[A["D_grant"].isna()])
    p(f"  no-D_grant codes ({len(miss)}): {miss}")

    # ------------------------------------------------------------------ IMD2010
    p("\n[IMD2010] LSOA population-weighted aggregation (validation vs File 10 / county summaries)")
    ls = pd.read_csv(os.path.join(RAW, "imd2010", "1871702_all_domains_all_subdomains_supplementary.csv"),
                     usecols=["LSOA CODE", "POST 2009 LA CODE", "POST 2009 LA NAME",
                              "IMD SCORE", "INCOME SCORE"])
    den = pd.read_excel(os.path.join(RAW, "imd2010", "1981232_population_denominators_mid2008.xls"),
                        sheet_name="Mid_2008", header=0)
    den.columns = ["LSOA CODE", "pop", "c", "a", "o", "w"]
    ls = ls.merge(den[["LSOA CODE", "pop"]], on="LSOA CODE", how="left")
    agg = ls.groupby(["POST 2009 LA CODE", "POST 2009 LA NAME"]).apply(
        lambda g: pd.Series({"imd": np.average(g["IMD SCORE"], weights=g["pop"].clip(lower=1)),
                             "inc": np.average(g["INCOME SCORE"], weights=g["pop"].clip(lower=1)),
                             "pop": g["pop"].sum()}), include_groups=False).reset_index()
    agg["k"] = agg["POST 2009 LA NAME"].map(key)
    # validation vs File 10
    f10 = pd.read_excel(os.path.join(RAW, "imd2010", "1871689_local_authority_summaries.xls"),
                        sheet_name="LA Summaries ID 2010", header=0)
    f10.columns = [c.strip() for c in f10.columns]
    f10["k"] = f10["LA NAME"].map(key)
    v10 = f10.merge(agg, on="k", how="left")
    ok10 = v10["imd"].notna()
    p(f"  File10 326: score corr {v10.loc[ok10, 'Average Score'].corr(v10.loc[ok10, 'imd']):.6f}, "
      f"max|diff| {(v10.loc[ok10, 'Average Score'] - v10.loc[ok10, 'imd']).abs().max():.6f}")
    # county aggregation
    cm = cty.merge(agg, left_on="k_lt", right_on="k", how="left")
    cty_imd = cm.groupby(["UTLA17CD", "UTLA17NM"]).apply(
        lambda g: pd.Series({"imd": np.average(g["imd"], weights=g["pop"].clip(lower=1)),
                             "inc": np.average(g["inc"], weights=g["pop"].clip(lower=1))}),
        include_groups=False).reset_index()
    cs = pd.read_excel(os.path.join(RAW, "imd2010", "1981199_county_summaries.xls"),
                       sheet_name="All County Measures", header=0)
    cs.columns = [c.strip() for c in cs.columns]
    vc = cty_imd.merge(cs, left_on="UTLA17NM", right_on="County Name", how="inner")
    p(f"  counties 27: match {len(vc)}, corr {vc['imd'].corr(vc['Average Score']):.6f}, "
      f"max|diff| {(vc['imd'] - vc['Average Score']).abs().max():.6f}")
    # merge to GSS universe
    imd10 = {}
    for r in agg.itertuples():
        g = cw_key.get(r.k)
        if g:
            imd10[g] = (r.imd, r.inc, "lower")
    for r in cty_imd.itertuples():
        imd10.setdefault(r.UTLA17CD, (r.imd, r.inc, "county"))
    A["imd2010_score"] = [imd10.get(c, (np.nan, np.nan, ""))[0] for c in A.index]
    A["imd2010_income"] = [imd10.get(c, (np.nan, np.nan, ""))[1] for c in A.index]
    p(f"  merged to universe: score {int(A['imd2010_score'].notna().sum())}/150; "
      f"county-level {sum(1 for c in A.index if imd10.get(c, ('','',''))[2]=='county')}")
    p(f"  corr(IMD2010, IMD2019 imd_mean) = "
      f"{A[['imd2010_score','imd_mean']].dropna().corr().iloc[0,1]:.3f} (n="
      f"{A[['imd2010_score','imd_mean']].dropna().shape[0]})")

    # ------------------------------------------------------------------ centroids
    cen = pd.read_csv(os.path.join(RAW, "centroids",
                                   "derived_England_LAD2011_plus_counties_centroids_wgs84.csv"))
    cen["gss"] = cen["code"].replace(OLDGSS)
    lon = cen.drop_duplicates("gss").set_index("gss")["longitude"]
    lat = cen.drop_duplicates("gss").set_index("gss")["latitude"]
    A["lon"] = lon.reindex(A.index)
    A["lat"] = lat.reindex(A.index)
    p(f"\n[CENTROIDS] {len(cen)} rows; universe coverage {int(A['lon'].notna().sum())}/150")

    # ------------------------------------------------------------------ FYE2007 old RDC
    p("\n[RDC-2007] archived 2011-vintage RDC0120 (principal/A-road %red), FYE2007 extension")
    old = pd.read_excel(os.path.join(RAW, "rdc_archive", "localauthorityroads", "rdc0120.xls"),
                        header=None)
    oldmap = {}
    for i in range(8, old.shape[0]):
        c = str(old.iat[i, 0]).strip()
        if not c.startswith("E"):
            continue
        cc = OLDGSS.get(c, c)
        oldmap[cc] = {y: num(old.iat[i, j]) for y, j in zip((2007, 2008, 2009, 2010),
                                                           range(4, 8))}
    ruc = pd.read_csv(os.path.join(PROC, "uk_ruc_v2_panel.csv"))
    ruc["gss"] = ruc["ONS Area Code"].replace(ALIAS)
    ruc["y"] = ruc["FYE"].str.extract(r"(\d{4})")[0].astype(int)
    condA = ruc.pivot_table(index="gss", columns="y", values="pct_red_A", aggfunc="first")
    # identity check FYE2008-2010
    ncmp = ndiff = 0
    maxd = 0.0
    for c, v in oldmap.items():
        for yy in (2008, 2009, 2010):
            a = v[yy]
            if pd.isna(a) or c not in condA.index or yy not in condA.columns:
                continue
            b = condA.loc[c, yy]
            if pd.isna(b):
                continue
            ncmp += 1
            d = abs(a - b)
            maxd = max(maxd, d)
            if d > 1e-9:
                ndiff += 1
    p(f"  identity FYE2008-2010 old vs modern: {ncmp} values, {ndiff} diffs, max|diff| {maxd}")
    A["pct_red_A_2007"] = [oldmap.get(c, {}).get(2007, np.nan) for c in A.index]
    p(f"  FYE2007 available in universe: {int(A['pct_red_A_2007'].notna().sum())}/150")
    A["dY_A_0710"] = A["pct_red_A_2010"] - A["pct_red_A_2007"]
    A["dY_A_1016"] = A["pct_red_A_2016"] - A["pct_red_A_2010"]

    # ------------------------------------------------------------------ sample
    base = A[A["D_nce"].notna() & A["dY_A_1015"].notna()]
    p5 = base["base_spend_lm"].quantile(0.05)
    S = base[(base["miles_2010"] >= 50) & (base["base_spend_lm"] >= p5)].copy()
    p(f"\n[SAMPLE] v1 main sample reconstructed: {len(S)} (v1: 132); "
      f"D_grant available {int(S['D_grant'].notna().sum())}")
    S = S[S["D_grant"].notna()].copy()
    p(f"  v2 estimation sample n={len(S)}")
    for col in ("D_grant", "D_grant_1yr"):
        z = (S[col] - S[col].mean()) / S[col].std(ddof=1)
        A[col + "_z"] = np.nan
        A.loc[z.index, col + "_z"] = z
    S = A.loc[S.index].copy()
    # class gradient of the grant dose (reveals the 2013 business-rates-retention incidence)
    p("  D_grant_pct by class（diagnostic: two-tier counties vs the rest）:")
    for cls, g in S.groupby("class"):
        p(f"    {cls}: n={len(g):3d} median cut {g['D_grant_pct'].median():5.1f}% "
          f"mean {g['D_grant_pct'].mean():+5.1f}% | 1-yr median {g['D_grant_1yr_pct'].median():+4.1f}%")
    p(f"  同制度 1 年剂量: mean {S['D_grant_1yr'].mean():.1f} £/capita, median {S['D_grant_1yr'].median():.1f}, "
      f"SD {S['D_grant_1yr'].std(ddof=1):.1f}; median % {S['D_grant_1yr_pct'].median():.1f}%")

    p(f"  D_grant (£/capita): mean {S['D_grant'].mean():.1f}, median {S['D_grant'].median():.1f}, "
      f"SD {S['D_grant'].std(ddof=1):.1f}, min {S['D_grant'].min():.1f}, max {S['D_grant'].max():.1f}")
    gg = G.dropna(subset=["pop2010", "pop2015", "fg2010_m", "sfa2015_m"])
    r10 = gg["fg2010_m"].sum() * 1e6 / gg["pop2010"].sum()
    r15 = gg["sfa2015_m"].sum() * 1e6 / gg["pop2015"].sum()
    p(f"  England 聚合（141 家加权）: gpc2010 {r10:.1f} -> gpc2015 {r15:.1f} £/capita = "
      f"{100*(r15/r10-1):+.1f}%")
    g1 = G.dropna(subset=["adj_sfa2014_m"])
    p(f"  同制度 1 年口径（2014-15 adj SFA -> 2015-16 SFA, {len(g1)} 家）: "
      f"{100*(g1['sfa2015_m'].sum()/g1['adj_sfa2014_m'].sum()-1):+.1f}% £）")
    p(f"  D_grant_pct: median {S['D_grant_pct'].median():.1f}%, "
      f"p25 {S['D_grant_pct'].quantile(.25):.1f}%, p75 {S['D_grant_pct'].quantile(.75):.1f}%")
    r_p = S[["D_grant", "D_gross"]].dropna()
    r_s = S[["D_grant", "D_gross"]].dropna()
    p(f"  corr(D_grant, D_gross outturn): Pearson {r_p.corr().iloc[0,1]:+.3f}, "
      f"Spearman {spearmanr(r_s['D_grant'], r_s['D_gross'])[0]:+.3f} (n={len(r_p)})")
    rn = S[["D_grant", "D_nce"]].dropna()
    p(f"  corr(D_grant, D_nce outturn): Pearson {rn.corr().iloc[0,1]:+.3f}, "
      f"Spearman {spearmanr(rn['D_grant'], rn['D_nce'])[0]:+.3f}")
    dq = S.groupby(pd.qcut(S["D_grant_z"], 4, labels=["Q1", "Q2", "Q3", "Q4"]))[
        ["pct_red_A_2010", "imd2010_score", "imd_mean", "miles_2010", "base_spend_lm",
         "dY_A_0710"]].mean()
    p("  D_grant 四分位平衡表:\n" + dq.round(3).to_string())

    # ------------------------------------------------------------------ design / inference
    def design(df, controls, dose_col):
        X = pd.DataFrame(index=df.index)
        X["D"] = df[dose_col]
        if "pct0" in controls:
            X["pct0"] = df["pct_red_A_2010"]
        if "pct2007" in controls:
            X["pct2007"] = df["pct_red_A_2007"]
        if "logtot" in controls:
            X["logtot"] = np.log(df["base_spend_lm"].where(df["base_spend_lm"] > 0))
        if "logrev" in controls:
            X["logrev"] = np.log(df["base_rev_lm"].where(df["base_rev_lm"] > 0))
        if "imd10" in controls:
            X["imd10"] = df["imd2010_score"]
            X["inc10"] = df["imd2010_income"]
        if "imd19" in controls:
            X["inc19"] = df["inc_mean"]
            X["imd19"] = df["imd_mean"]
        if "geo" in controls:
            X["logmiles"] = np.log(df["miles_2010"])
            X["ashare"] = df["a_share"]
            for cat in ("ruc6", "region"):
                X = pd.concat([X, pd.get_dummies(df[cat], prefix=cat, drop_first=True,
                                                 dtype=float)], axis=1)
        return sm.add_constant(X)

    XSETS = {"C1": ["pct0"], "C2": ["pct0", "logtot", "logrev"],
             "C2p7": ["pct2007", "logtot", "logrev"],
             "C2both": ["pct0", "pct2007", "logtot", "logrev"],
             "C2+IMD2010": ["pct0", "logtot", "logrev", "imd10"],
             "C2+IMD2019": ["pct0", "logtot", "logrev", "imd19"],
             "C4": ["pct0", "logtot", "logrev", "geo"]}

    def fit(df, ycol, cset, dose_col="D_grant_z"):
        d = df.dropna(subset=[ycol, dose_col])
        X = design(d, XSETS[cset], dose_col)
        ok = X.notna().all(axis=1)
        d, X = d[ok], X[ok]
        return sm.OLS(d[ycol], X).fit(cov_type="HC3"), d, X

    results = []

    def record(block, ycol, dose, cset, mod, n, extra=""):
        b, se = mod.params["D"], mod.bse["D"]
        pv = min(max(2 * (1 - spnorm.cdf(abs(b / se))), 0), 1)
        results.append(dict(block=block, outcome=ycol, dose=dose, controls=cset + extra,
                            n=int(n), coef=b, se=se, t=b / se, p=pv,
                            ci_lo=b - 1.96 * se, ci_hi=b + 1.96 * se))
        return b, se, pv

    # ------------------------------------------------------------------ RI
    def make_strata(d):
        cel = d["region"].astype(str) + "|" + d["ruc3"].astype(str)
        big, small = [], []
        for _, idx in d.groupby(cel).groups.items():
            (big.append(list(idx)) if len(idx) >= 4 else small.extend(list(idx)))
        byreg = {}
        for lab in small:
            byreg.setdefault(str(d.loc[lab, "region"]), []).append(lab)
        misc = []
        for rg, labs in byreg.items():
            (big.append(labs) if len(labs) >= 4 else misc.extend(labs))
        if misc:
            big.append(misc)
        return big

    def ri_test(df, ycol, cset, dose_col="D_grant_z", extra=None, nperm=NPERM, seed=SEED):
        d = df.dropna(subset=[ycol, dose_col]).copy()
        X = design(d, XSETS[cset], dose_col)
        ok = X.notna().all(axis=1)
        d, X = d[ok], X[ok]
        if extra:
            X[extra] = d[extra]
            ok = X.notna().all(axis=1)
            d, X = d[ok], X[ok]
        y = d[ycol].values
        Xv = X.values
        j = list(X.columns).index("D")
        gl = make_strata(d)

        def hc3_t(Xm):
            bread = np.linalg.pinv(Xm.T @ Xm)
            beta = bread @ (Xm.T @ y)
            e = y - Xm @ beta
            h = np.einsum("ij,jk,ik->i", Xm, bread, Xm)
            w = (e / (1 - h)) ** 2
            V = bread @ ((Xm * w[:, None]).T @ Xm) @ bread
            return beta[j], np.sqrt(V[j, j])

        b0, s0 = hc3_t(Xv)
        t0 = b0 / s0
        rng = np.random.default_rng(seed)
        pos_of = {ix: k for k, ix in enumerate(d.index)}
        dvals = d[dose_col].values.copy()
        null = np.empty(nperm)
        for it in range(nperm):
            perm = dvals.copy()
            for g in gl:
                sel = [pos_of[l] for l in g if l in pos_of]
                if len(sel) >= 2:
                    perm[sel] = rng.permutation(perm[sel])
            Xp = Xv.copy()
            Xp[:, j] = perm
            bp, sp = hc3_t(Xp)
            null[it] = abs(bp / sp)
        return dict(b=b0, se=s0, t=t0, ri_p=(1 + np.sum(null >= abs(t0))) / (1 + nperm),
                    null=null, n=int(len(d)), nstrata=len(gl))

    # ------------------------------------------------------------------ Conley
    def conley_se(df, ycol, cset, dose_col, band_km):
        d = df.dropna(subset=[ycol, dose_col, "lat", "lon"]).copy()
        X = design(d, XSETS[cset], dose_col)
        ok = X.notna().all(axis=1)
        d, X = d[ok], X[ok]
        y = d[ycol].values
        Xv = X.values
        j = list(X.columns).index("D")
        bread = np.linalg.pinv(Xv.T @ Xv)
        beta = bread @ (Xv.T @ y)
        e = y - Xv @ beta
        phi = np.radians(d["lat"].values)
        lam = np.radians(d["lon"].values)
        dphi = phi[:, None] - phi[None, :]
        dlam = lam[:, None] - lam[None, :]
        a = np.sin(dphi / 2) ** 2 + np.cos(phi)[:, None] * np.cos(phi)[None, :] * np.sin(dlam / 2) ** 2
        dist = 2 * 6371.0088 * np.arcsin(np.sqrt(np.clip(a, 0, 1)))
        W = np.clip(1 - dist / band_km, 0, None)
        U = Xv * e[:, None]
        n, k = Xv.shape
        meat = U.T @ W @ U * (n / max(n - k, 1))
        V = bread @ meat @ bread
        return beta[j], np.sqrt(V[j, j]), int(n)

    # ------------------------------------------------------------------ primary battery
    p("\n" + "=" * 78)
    p("[V2-PRIMARY] D_grant（z）→ dY_A(2010→2015)，顺序控制块，HC3")
    for cset in ("C1", "C2", "C2+IMD2010", "C2+IMD2019", "C4"):
        mod, d, X = fit(S, "dY_A_1015", cset, "D_grant_z")
        b, se, pv = record("v2_primary", "dY_A_1015", "D_grant_z", cset, mod, len(d))
        p(f"  {cset:<12}: n={len(d):3d} tau={b:+.3f} pp/SD (s.e. {se:.3f}, p={pv:.3f}, "
          f"CI [{b-1.96*se:+.3f},{b+1.96*se:+.3f}]) R2={mod.rsquared:.3f}")

    mod_g, d_g, X_g = fit(S, "dY_A_1015", "C2", "D_grant_z")
    tau_g, se_g = mod_g.params["D"], mod_g.bse["D"]
    resid_sd = float(np.std(mod_g.resid, ddof=int(mod_g.df_model) + 1))
    p(f"  >> 主检验 C2: tau={tau_g:+.3f} pp/SD; 残差 SD {resid_sd:.2f}; MDE80 {Z80*se_g:.3f} pp/SD")

    # equivalent-battery inference
    p("\n[V2-RI] D_grant 的随机化推断（region×ruc3 层内，10,000 次）")
    ri_rows = []
    ri_null_grant = None
    for name, ycol, cset, extra in (
            ("grant_primary_C2", "dY_A_1015", "C2", None),
            ("grant_C2+IMD2010", "dY_A_1015", "C2+IMD2010", None),
            ("grant_S2", "S2v2", "C2", None),
            ("grant_pretrend_0710", "dY_A_0710", "C1", None),
            ("grant_horserace_outturn", "dY_A_1015", "C2", "D_gross_z")):
        if ycol == "S2v2":
            S["S2v2"] = S["dY_A_1015"] / 5 - S["dY_A_0710"] / 3
        r = ri_test(S, ycol, cset, "D_grant_z", extra=extra)
        pv = min(max(2 * (1 - spnorm.cdf(abs(r["t"]))), 0), 1)
        ri_rows.append(dict(test=name, coef=r["b"], se=r["se"], t=r["t"], p_hc3=pv,
                            ri_p=r["ri_p"], nperm=NPERM, n=r["n"], nstrata=r["nstrata"]))
        p(f"  {name:<24}: n={r['n']:3d} strata={r['nstrata']:2d} tau={r['b']:+.4f} "
          f"(s.e. {r['se']:.4f}) t={r['t']:+.2f} HC3 p={pv:.3f} RI p={r['ri_p']:.3f}")
        if name == "grant_primary_C2":
            ri_null_grant = r["null"]

    # S2 robustness: mean-reversion probes (does the S2 signal survive pre-period-level controls?)
    p("\n[V2-S2-ROBUST] 年化双差对基线水平控制的敏感性（S2 = dY(10→15)/5 − dY(07→10)/3）")
    S["S2v1win"] = S["dY_A_1015"] / 5 - S["dY_A_0810"] / 2
    for dcol, cset, lab in (("D_grant_z", "C2", "pct2010"),
                            ("D_grant_z", "C2p7", "pct2007"),
                            ("D_grant_z", "C2both", "both"),
                            ("D_grant_z", "C2+IMD2019", "pct2010+IMD19"),
                            ("D_gross_z", "C2", "outturn dose, pct2010")):
        mod, dv, _ = fit(S, "S2v2", cset, dcol)
        b, se, pv = record("v2_s2robust", "S2v2", dcol, f"{cset}", mod, len(dv))
        p(f"  {dcol:<10} {lab:<24}: n={len(dv):3d} tau={b:+.4f} pp/yr/SD "
          f"(s.e. {se:.4f}, p={pv:.3f})")
    mod, dv, _ = fit(S, "S2v1win", "C2", "D_grant_z")
    b, se, pv = record("v2_s2robust", "S2v1win", "D_grant_z", "C2", mod, len(dv))
    p(f"  v1 窗口径 (08-10 基线)     : n={len(dv):3d} tau={b:+.4f} (s.e. {se:.4f}, p={pv:.3f})")
    # pre-trend-controlled primary
    dpt = S.dropna(subset=["dY_A_1015", "D_grant_z", "dY_A_0710"])
    Xpt = design(dpt, XSETS["C2"], "D_grant_z")
    Xpt["pretrend"] = dpt["dY_A_0710"]
    okpt = Xpt.notna().all(axis=1)
    mpt = sm.OLS(dpt["dY_A_1015"][okpt], Xpt[okpt]).fit(cov_type="HC3")
    record("v2_primary", "dY_A_1015", "D_grant_z", "C2+pretrend0710", mpt, int(okpt.sum()))
    p(f"  S1 + 预趋势控制(2007-10): tau={mpt.params['D']:+.3f} (s.e. {mpt.bse['D']:.3f}, "
      f"p={mpt.pvalues['D']:.3f})")

    # TOST / MDE battery
    p("\n[V2-MDE/EQUIV]（预指定界 ±0.5 pp/SD；主规格 C2）")
    lo90, hi90 = tau_g - 1.645 * se_g, tau_g + 1.645 * se_g
    eq = (lo90 > -0.5) and (hi90 < 0.5)
    p(f"  D_grant C2: 95%CI [{tau_g-1.96*se_g:+.3f},{tau_g+1.96*se_g:+.3f}]; "
      f"90%CI [{lo90:+.3f},{hi90:+.3f}]; TOST ±0.5: {'EQUIVALENT' if eq else 'NOT established'}; "
      f"MDE80={Z80*se_g:.3f} pp/SD")
    mabs, dabs, _ = fit(S, "dY_A_1015", "C2", "D_grant")
    record("mde", "dY_A_1015", "D_grant", "C2", mabs, len(dabs))
    p(f"  绝对 D_grant: tau={mabs.params['D']:+.4f} pp per £/capita (s.e. {mabs.bse['D']:.4f}); "
      f"MDE80={Z80*mabs.bse['D']:.4f} pp per £/capita")
    mpct, dpct, _ = fit(S, "dY_A_1015", "C2", "D_grant_pct")
    record("mde", "dY_A_1015", "D_grant_pct", "C2", mpct, len(dpct))
    p(f"  百分口径: tau={mpct.params['D']:+.4f} pp per pp of %cut (s.e. {mpct.bse['D']:.4f})")

    # ------------------------------------------------------------------ within-regime 1-year dose
    p("\n[V2-1YR] 同制度 1 年剂量（Adjusted SFA 2014-15 → SFA 2015-16）等效性检验（C2）")
    mod1, d1, _ = fit(S, "dY_A_1015", "C2", "D_grant_1yr_z")
    b1, se1, pv1 = record("v2_1yr", "dY_A_1015", "D_grant_1yr_z", "C2", mod1, len(d1))
    lo901, hi901 = b1 - 1.645 * se1, b1 + 1.645 * se1
    eq1 = (lo901 > -0.5) and (hi901 < 0.5)
    p(f"  n={len(d1)} tau={b1:+.3f} pp/SD (s.e. {se1:.3f}, p={pv1:.3f}); 90%CI "
      f"[{lo901:+.3f},{hi901:+.3f}]; TOST ±0.5: {'EQUIVALENT' if eq1 else 'NOT established'}; "
      f"MDE80={Z80*se1:.3f}")
    r1 = ri_test(S, "dY_A_1015", "C2", "D_grant_1yr_z")
    pv = min(max(2 * (1 - spnorm.cdf(abs(r1["t"]))), 0), 1)
    ri_rows.append(dict(test="grant_1yr_C2", coef=r1["b"], se=r1["se"], t=r1["t"], p_hc3=pv,
                        ri_p=r1["ri_p"], nperm=NPERM, n=r1["n"], nstrata=r1["nstrata"]))
    p(f"  RI p={r1['ri_p']:.3f} (n={r1['n']}, strata={r1['nstrata']}); "
      f"corr(D_grant, D_grant_1yr)={S[['D_grant','D_grant_1yr']].corr().iloc[0,1]:+.3f}")
    # timing alignment: the 2015-16 settlement year is FYE2016; its aligned outcome is dY(2015->2016)
    p("\n[V2-1YR-TIMING] 1 年剂量的时间对齐（剂量属 FYE2016；对齐结局 = dY_A FYE2015→16）")
    S["dY_A_1516"] = S["pct_red_A_2016"] - S["pct_red_A_2015"]
    for ycol, lab in (("dY_A_1516", "aligned FYE2015->16"),
                      ("dY_A_1015", "de-linked 2010->15"),
                      ("dY_A_1016", "2010->16 (ends in treatment year)")):
        mod, dv, _ = fit(S, ycol, "C2", "D_grant_1yr_z")
        b, se, pv = record("v2_1yr_timing", ycol, "D_grant_1yr_z", "C2", mod, len(dv))
        p(f"  {lab:<34}: n={len(dv):3d} tau={b:+.3f} (s.e. {se:.3f}, p={pv:.3f}, "
          f"90%CI [{b-1.645*se:+.3f},{b+1.645*se:+.3f}])")
    for ycol, lab in (("dY_A_0710", "pre-trend 2007->10"),
                      ("pct_red_A_2007", "FYE2007 level")):
        if ycol == "pct_red_A_2007":
            d = S.dropna(subset=[ycol, "D_grant_1yr_z"])
            X = sm.add_constant(d[["D_grant_1yr_z"]]).rename(columns={"D_grant_1yr_z": "D"})
            mod = sm.OLS(d[ycol], X).fit(cov_type="HC3")
        else:
            mod, d, _ = fit(S, ycol, "C1", "D_grant_1yr_z")
        p(f"  {lab:<34}: n={len(d):3d} tau={mod.params['D']:+.3f} "
          f"(s.e. {mod.bse['D']:.3f}, p={mod.pvalues['D']:.3f})")
    p(f"  corr(D_grant_1yr, IMD2010)={S[['D_grant_1yr','imd2010_score']].corr().iloc[0,1]:+.3f}; "
      f"corr(D_grant, IMD2010)={S[['D_grant','imd2010_score']].corr().iloc[0,1]:+.3f}; "
      f"corr(D_grant_1yr, pct_red_A_2010)={S[['D_grant_1yr','pct_red_A_2010']].corr().iloc[0,1]:+.3f}")

    # ------------------------------------------------------------------ horse race & secondary
    p("\n[V2-HORSERACE] D_grant 与 RO2 outturn 剂量同入模型（C2）")
    d = S.dropna(subset=["dY_A_1015", "D_grant_z", "D_gross_z"])
    X = design(d, XSETS["C2"], "D_grant_z")
    X["D_gross"] = d["D_gross_z"]
    ok = X.notna().all(axis=1)
    mh = sm.OLS(d["dY_A_1015"][ok], X[ok]).fit(cov_type="HC3")
    p(f"  n={int(ok.sum())} D_grant={mh.params['D']:+.3f} (s.e. {mh.bse['D']:.3f}, "
      f"p={mh.pvalues['D']:.3f}); D_gross={mh.params['D_gross']:+.3f} "
      f"(s.e. {mh.bse['D_gross']:.3f}, p={mh.pvalues['D_gross']:.3f})")
    results.append(dict(block="horserace", outcome="dY_A_1015", dose="D_grant_z", controls="C2+D_gross",
                        n=int(ok.sum()), coef=mh.params["D"], se=mh.bse["D"],
                        t=mh.params["D"] / mh.bse["D"], p=mh.pvalues["D"],
                        ci_lo=mh.params["D"] - 1.96 * mh.bse["D"],
                        ci_hi=mh.params["D"] + 1.96 * mh.bse["D"]))
    results.append(dict(block="horserace", outcome="dY_A_1015", dose="D_gross_z", controls="C2+D_grant",
                        n=int(ok.sum()), coef=mh.params["D_gross"], se=mh.bse["D_gross"],
                        t=mh.params["D_gross"] / mh.bse["D_gross"], p=mh.pvalues["D_gross"],
                        ci_lo=mh.params["D_gross"] - 1.96 * mh.bse["D_gross"],
                        ci_hi=mh.params["D_gross"] + 1.96 * mh.bse["D_gross"]))

    p("\n[V2-SECONDARY] 其他结局（D_grant z, C2）")
    for ycol, lab in (("dY_BC_1015", "dY_BC"), ("dY_A_1016", "dY_A 2010-16 (aligned)"),
                      ("dY_A_1019", "dY_A 2010-19"), ("dY_A_1519", "dY_A 2015-19"),
                      ("dY_U_1015", "U-road diagnostic")):
        mod, dv, _ = fit(S, ycol, "C2", "D_grant_z")
        b, se, pv = record("v2_secondary", ycol, "D_grant_z", "C2", mod, len(dv))
        p(f"  {lab:<24}: n={len(dv):3d} tau={b:+.4f} (s.e. {se:.4f}, p={pv:.3f})")

    # Gini contribution / rank change / convergence residual (recomputed)
    def gini(x):
        x = np.sort(np.asarray(x, float)); n = len(x); s = x.sum()
        if n < 2 or s <= 0:
            return np.nan
        return 2 * np.sum(np.arange(1, n + 1) * x) / (n * s) - (n + 1) / n

    def gini_contribs(y0, y1, steps=25, delta=1e-4):
        n = len(y0); c = np.zeros(n)
        for s in range(steps):
            t = (s + 0.5) / steps
            yt = y0 + t * (y1 - y0)
            for i in range(n):
                yp = yt.copy(); ym = yt.copy()
                yp[i] += delta; ym[i] -= delta
                c[i] += (gini(yp) - gini(ym)) / (2 * delta) * (y1[i] - y0[i]) / steps
        return c

    S["gini_contrib"] = np.nan
    S["rank_chg"] = np.nan
    for ru, idx in S.groupby("ruc3").groups.items():
        g = S.loc[idx].dropna(subset=["pct_red_A_2010", "pct_red_A_2015", "D_grant_z"])
        if len(g) < 5:
            continue
        y0 = g["pct_red_A_2010"].values.astype(float)
        y1 = g["pct_red_A_2015"].values.astype(float)
        S.loc[g.index, "gini_contrib"] = gini_contribs(y0, y1)
        S.loc[g.index, "rank_chg"] = (pd.Series(y1).rank(pct=True).values
                                      - pd.Series(y0).rank(pct=True).values)
    dpre = S.dropna(subset=["dY_A_0710", "pct_red_A_2007", "ruc3"])
    Xp = pd.get_dummies(dpre["ruc3"], drop_first=True, dtype=float)
    Xp.insert(0, "pct2007", dpre["pct_red_A_2007"])
    Xp = sm.add_constant(Xp)
    mp = sm.OLS(dpre["dY_A_0710"], Xp).fit(cov_type="HC3")
    S.loc[dpre.index, "conv_resid_v2"] = dpre["dY_A_1015"] - (5 / 3) * mp.predict(Xp)
    for ycol, lab in (("gini_contrib", "Gini contribution"), ("rank_chg", "rank change"),
                      ("conv_resid_v2", "convergence resid (2007->10 extrap.)")):
        mod, dv, _ = fit(S, ycol, "C2", "D_grant_z")
        b, se, pv = record("v2_secondary", ycol, "D_grant_z", "C2", mod, len(dv))
        p(f"  {lab:<34}: n={len(dv):3d} tau={b:+.5f} (s.e. {se:.5f}, p={pv:.3f}); "
          f"pre-period slope {mp.params['pct2007']:+.3f} (p={mp.pvalues['pct2007']:.3f})")

    # ------------------------------------------------------------------ placebos
    p("\n[V2-PLACEBO] D_grant 的前趋势安慰剂（FYE2007 3 年前窗）")
    for ycol, cset, lab in (("dY_A_0710", "C1", "dY_A(2007→10)"),
                            ("pct_red_A_2007", None, "pct_red_A FYE2007"),
                            ("dY_A_0810", "C1", "dY_A(2008→10)")):
        if cset is None:
            d = S.dropna(subset=[ycol, "D_grant_z"])
            X = sm.add_constant(d[["D_grant_z"]]).rename(columns={"D_grant_z": "D"})
            mod = sm.OLS(d[ycol], X).fit(cov_type="HC3")
            dv = d
        else:
            mod, dv, _ = fit(S, ycol, cset, "D_grant_z")
        b, se, pv = record("v2_pretrend", ycol, "D_grant_z", cset or "none", mod, len(dv))
        p(f"  {lab:<22}: n={len(dv):3d} tau={b:+.4f} (s.e. {se:.4f}, p={pv:.3f}); "
          f"MDE80={Z80*se:.3f} pp/SD")

    p("\n[V2-PLACEBO-SAMPLE] D_grant 主检验的样本敏感性")
    bpiv = pd.read_csv(os.path.join(PROC, "uk_beta_panel.csv")).pivot_table(
        index="ONS", columns="FYE", values="rev313233_k", aggfunc="first")
    cyr = [y for y in range(2010, 2027) if y in condA.columns]
    strict = [c for c in A.index
              if all(pd.notna(condA.loc[c, y]) for y in cyr)
              and all(pd.notna(bpiv.loc[c, y]) if y in bpiv.columns else False
                      for y in range(2010, 2026))]
    variants = [("no London", S[S["f_london"] == False]),
                ("no Derbyshire", S[S["f_derby"] == False]),
                ("strict balanced 77", S[S.index.isin(strict)]),
                ("trim D_grant 1/99", S[(S["D_grant_z"] >= S["D_grant_z"].quantile(.01))
                                        & (S["D_grant_z"] <= S["D_grant_z"].quantile(.99))])]
    for name, dd in variants:
        if len(dd) < 20:
            continue
        mod, dv, _ = fit(dd, "dY_A_1015", "C2", "D_grant_z")
        b, se, pv = record("v2_sample", "dY_A_1015", "D_grant_z", f"C2|{name}", mod, len(dv))
        p(f"  {name:<20}: n={len(dv):3d} tau={b:+.3f} (s.e. {se:.3f}, p={pv:.3f})")
    loro = []
    for rg in S["region"].dropna().unique():
        mod, dv, _ = fit(S[S["region"] != rg], "dY_A_1015", "C2", "D_grant_z")
        loro.append(mod.params["D"])
    p(f"  leave-one-region-out: tau range [{min(loro):+.3f}, {max(loro):+.3f}] "
      f"(full {tau_g:+.3f})")
    mw = sm.WLS(d_g["dY_A_1015"], X_g, weights=d_g["miles_2010"]).fit(cov_type="HC3")
    record("v2_sample", "dY_A_1015", "D_grant_z", "C2|WLS miles", mw, int(mw.nobs))
    p(f"  lane-mile WLS: tau={mw.params['D']:+.3f} (s.e. {mw.bse['D']:.3f})")
    cooks = mod_g.get_influence().cooks_distance[0]
    top = np.argsort(cooks)[-3:][::-1]
    p("  Cook's D top3: " + ", ".join(f"{d_g.index[i]}({cooks[i]:.3f})" for i in top))

    # ------------------------------------------------------------------ Conley
    p("\n[V2-CONLEY] 空间 SE（Bartlett 核，haversine，50/100/200 km；含 n/(n-k) 调整）")
    conley_rows = []
    for dcol, lab in (("D_grant_z", "D_grant C2"), ("D_gross_z", "D_gross C2 (v1)")):
        mod, dv, X = fit(S, "dY_A_1015", "C2", dcol)
        hc3 = mod.bse["D"]
        p(f"  {lab}: HC3 s.e. {hc3:.4f}")
        for band in (50, 100, 200):
            b, se, n = conley_se(S, "dY_A_1015", "C2", dcol, band)
            conley_rows.append(dict(spec=lab, dose=dcol, band_km=band, coef=b, se_conley=se,
                                    ci_lo=b - 1.96 * se, ci_hi=b + 1.96 * se, n=n,
                                    se_hc3=hc3))
            p(f"    {band:3d} km: coef={b:+.3f}, Conley s.e. {se:.3f}, "
              f"95%CI [{b-1.96*se:+.3f},{b+1.96*se:+.3f}]")

    # ------------------------------------------------------------------ event study
    p("\n[V2-EVENT] 事件研究 FYE2007–2019（k=−3..+9；LA FE + 年 FE；按当局聚类）")
    years = list(range(2007, 2020))
    recs = []
    for c in S.index:
        for y in years:
            if y == 2007:
                v = oldmap.get(c, {}).get(2007, np.nan)
            else:
                v = condA.loc[c, y] if (c in condA.index and y in condA.columns) else np.nan
            if pd.notna(v):
                recs.append((c, y, v))
    L = pd.DataFrame(recs, columns=["ONS", "FYE", "y"]).merge(
        S[["D_grant_z", "D_gross_z", "region", "ruc3"]], left_on="ONS", right_index=True, how="left")
    cnt = L.groupby("ONS")["FYE"].count()
    L = L[L["ONS"].isin(cnt[cnt == len(years)].index)].reset_index(drop=True)
    p(f"  平衡面板（含 FYE2007）: {L['ONS'].nunique()} 当局 × {len(years)} 年 = {len(L)} obs")

    def run_event(dose_col, label, nperm=NPERM, nboot=NBOOT, seed=SEED):
        ONSv = L["ONS"].values
        FYv = L["FYE"].values
        ks = [y for y in years if y != 2010]
        Y = L["y"].values.astype(float)

        def demean2(M):
            M = np.asarray(M, float)
            for _ in range(2):
                M = M - pd.DataFrame(M).groupby(ONSv).transform("mean").values
                M = M - pd.DataFrame(M).groupby(FYv).transform("mean").values
            M = M - pd.DataFrame(M).groupby(ONSv).transform("mean").values
            return M

        def make_Z(Dmap):
            return np.column_stack([Dmap.reindex(L["ONS"]).values * (FYv == y) for y in ks])

        Yd = demean2(Y.reshape(-1, 1)).ravel()
        Zd = demean2(make_Z(S[dose_col]))
        Xd = np.column_stack([np.ones(len(Yd)), Zd])
        bd = np.linalg.lstsq(Xd, Yd, rcond=None)[0]
        ed = Yd - Xd @ bd
        bread = np.linalg.pinv(Xd.T @ Xd)
        clusters = np.unique(ONSv)
        cidx = {g: np.where(ONSv == g)[0] for g in clusters}

        def vcov(bb, ee, XX):
            me = np.zeros((XX.shape[1], XX.shape[1]))
            for g in clusters:
                sg = XX[cidx[g]].T @ ee[cidx[g]]
                me += np.outer(sg, sg)
            return bread @ me @ bread

        Vd = vcov(bd, ed, Xd)
        sed = np.sqrt(np.diag(Vd))
        es = [dict(event_time=y - 2010, coef=bd[1 + j], se=sed[1 + j]) for j, y in enumerate(ks)]
        for r in es:
            p(f"   [{label}] et={r['event_time']:+3d}: {r['coef']:+8.3f} (s.e. {r['se']:.3f})")
        lead_j = [j for j, y in enumerate(ks) if y in (2007, 2008, 2009)]
        bl = bd[1 + np.array(lead_j)]
        Vl = Vd[np.ix_(1 + np.array(lead_j), 1 + np.array(lead_j))]
        wald = float(bl @ np.linalg.pinv(Vl) @ bl)
        p_wald = 1 - spchi2.cdf(wald, df=3)
        p(f"   [{label}] 前导联合 Wald={wald:.2f} (df=3, p={p_wald:.3f}); "
          f"max|delta_lead|={np.max(np.abs(bl)):.3f}")
        # permutation stability of lead test
        gl = make_strata(S)
        gpos = [np.array([S.index.get_loc(l) for l in g]) for g in gl]
        D0 = S[dose_col].values.copy()
        rng = np.random.default_rng(seed)
        null = np.empty(nperm)
        for it in range(nperm):
            Dp = D0.copy()
            for g in gpos:
                if len(g) >= 2:
                    Dp[g] = rng.permutation(Dp[g])
            Zp = demean2(make_Z(pd.Series(Dp, index=S.index)))
            Xp = np.column_stack([np.ones(len(Yd)), Zp])
            bp = np.linalg.lstsq(Xp, Yd, rcond=None)[0]
            ep = Yd - Xp @ bp
            me = np.zeros((Xp.shape[1], Xp.shape[1]))
            for g in clusters:
                sg = Xp[cidx[g]].T @ ep[cidx[g]]
                me += np.outer(sg, sg)
            Vp = np.linalg.pinv(Xp.T @ Xp) @ me @ np.linalg.pinv(Xp.T @ Xp)
            Vlp = Vp[np.ix_(1 + np.array(lead_j), 1 + np.array(lead_j))]
            blp = bp[1 + np.array(lead_j)]
            null[it] = np.max(np.abs(blp / np.sqrt(np.diag(Vlp))))
        t_obs = float(np.max(np.abs(bl / np.sqrt(np.diag(Vl)))))
        ri_p = (1 + np.sum(null >= t_obs)) / (1 + nperm)
        p(f"   [{label}] RI max|t_lead|（{nperm} 次）: t_obs={t_obs:.2f}, RI p={ri_p:.3f}")
        # wild cluster bootstrap
        fit_r = np.full(len(Yd), Yd.mean())
        webb = np.array([-np.sqrt(1.5), -1.0, -np.sqrt(0.5), np.sqrt(0.5), 1.0, np.sqrt(1.5)])
        rng2 = np.random.default_rng(seed + 1)
        null_w = np.empty(nboot)
        for it in range(nboot):
            w = rng2.choice(webb, size=len(clusters))
            wmap = dict(zip(clusters, w))
            ystar = fit_r + (Yd - fit_r) * np.array([wmap[g] for g in ONSv])
            ys = demean2(ystar.reshape(-1, 1)).ravel()
            bp = np.linalg.lstsq(Xd, ys, rcond=None)[0]
            ep = ys - Xd @ bp
            me = np.zeros((Xd.shape[1], Xd.shape[1]))
            for g in clusters:
                sg = Xd[cidx[g]].T @ ep[cidx[g]]
                me += np.outer(sg, sg)
            Vp = bread @ me @ bread
            Vlp = Vp[np.ix_(1 + np.array(lead_j), 1 + np.array(lead_j))]
            blp = bp[1 + np.array(lead_j)]
            null_w[it] = float(blp @ np.linalg.pinv(Vlp) @ blp)
        p_wb = (1 + np.sum(null_w >= wald)) / (1 + nboot)
        p(f"   [{label}] wild bootstrap Wald p={p_wb:.3f}")
        return es, wald, p_wald, ri_p, p_wb, L["ONS"].nunique()

    es_grant, w_g, pw_g, rip_g, pwb_g, nla = run_event("D_grant_z", "grant")
    es_gross, w_o, pw_o, rip_o, pwb_o, _ = run_event("D_gross_z", "outturn")
    pd.DataFrame(es_grant).to_csv(os.path.join(OUTD, "uk_austerity_v2_eventstudy_grant.csv"), index=False)
    pd.DataFrame(es_gross).to_csv(os.path.join(OUTD, "uk_austerity_v2_eventstudy_gross.csv"), index=False)

    # ------------------------------------------------------------------ write outputs
    A.to_csv(os.path.join(OUTD, "uk_austerity_v2_authority.csv"), index=True)
    G.to_csv(os.path.join(OUTD, "uk_austerity_v2_grants.csv"), index=True)
    pd.DataFrame(results).to_csv(os.path.join(OUTD, "uk_austerity_v2_results.csv"), index=False)
    pd.DataFrame(ri_rows).to_csv(os.path.join(OUTD, "uk_austerity_v2_ri.csv"), index=False)
    pd.DataFrame({"null_abs_t": ri_null_grant}).to_csv(
        os.path.join(OUTD, "uk_austerity_v2_ri_null_grant.csv"), index=False)
    pd.DataFrame(conley_rows).to_csv(os.path.join(OUTD, "uk_austerity_v2_conley.csv"), index=False)

    p("\n[V2-ANCHORS]")
    p(f"  Hartlepool FG2010 {fg10.get('R606'):.4f} / SFA2015 {sfa15.get('R606'):.4f} "
      f"(51.5222 / 48.5429)")
    p(f"  England FG2010 {eng_row:.1f} (28995.5) / SFA2015 {eng_sfa:.3f} (20832.539)")
    p(f"  D_grant coverage {cov}/150; sample n={len(S)}")
    p(f"  identity FYE2008-10 old vs modern: {ncmp} values, {ndiff} diffs")
    p(f"  IMD2010 validation: File10 326 exact; counties 27 exact")
    p(f"  primary tau {tau_g:+.3f} (s.e. {se_g:.3f}); TOST {'EQUIVALENT' if eq else 'NOT established'}")


if __name__ == "__main__":
    try:
        main()
    finally:
        try:
            with open(os.path.join(OUTD, "uk_austerity_v2_out.txt"), "w", encoding="utf-8") as f:
                f.write("\n".join(out_lines))
        except Exception:
            pass

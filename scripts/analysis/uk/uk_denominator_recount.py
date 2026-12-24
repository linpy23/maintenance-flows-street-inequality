# -*- coding: utf-8 -*-
"""uk_denominator_recount.py — England authority-count audit (2026-11-16)

Recomputes every England authority-count denominator used in the manuscript
(77, 81, 93, 120, 121, 150, 151, 160, plus auxiliary 113/116/117/139/158/163)
from the raw RDC0120 files and the processed panels that feed uk_counterfactual.py.
Also audits: (a) the Barnsley/Sheffield DfT-alias code seam across RDC/COR/RO2/RDL;
(b) the RDL 2024 missing-year handling.
Read-only on data/raw/**; writes only data/processed/uk_denominators/.
"""
import csv
import glob
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import numpy as np
import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))
RAW = os.path.join(ROOT, "data", "raw", "uk")
PROC = os.path.join(ROOT, "data", "processed")
OUT = os.path.join(PROC, "uk_denominators")
os.makedirs(OUT, exist_ok=True)
out_lines = []


def p(*a):
    line = " ".join(str(x) for x in a)
    out_lines.append(line)
    print(line)


def clean_num(s):
    return pd.to_numeric(
        s.astype(str).str.replace(r"[\[\]x-z]", "", regex=True), errors="coerce")


def load_rdc(fname, keep_region=False):
    r = pd.read_csv(os.path.join(RAW, "rdc", fname), low_memory=False)
    n_raw = len(r)
    r = r.loc[:, ~r.columns.duplicated()].copy()
    fy_cols = [c for c in r.columns if c.startswith("FYE")][:19]
    keep = ["ONS Area Code", "Local Authority"] + (["Region"] if keep_region else []) + fy_cols
    r = r[keep].copy()
    for c in fy_cols:
        r[c] = clean_num(r[c])
    r = r.dropna(subset=["ONS Area Code"])
    return r, fy_cols, n_raw


def gini(x):
    x = np.asarray(x, dtype=float)
    x = x[~np.isnan(x)]
    if len(x) < 2 or x.sum() <= 0:
        return np.nan
    xs = np.sort(x)
    n = len(xs)
    return (2.0 * np.dot(np.arange(1, n + 1), xs) - (n + 1) * xs.sum()) / (n * xs.sum())


p("#" * 90)
p("# SECTION 1 — RDC0120 A-road raw census")
p("#" * 90)
r, fy_cols, n_raw = load_rdc("rdc0120__RDC0120_A_Road_and_Motorway.csv", keep_region=True)
p(f"raw CSV rows (as read) = {n_raw}; rows after dedup+ONS-nonnull = {len(r)}; "
  f"unique ONS codes = {r['ONS Area Code'].nunique()}")
p(f"FYE columns = {fy_cols[0]} .. {fy_cols[-1]} (n={len(fy_cols)})")
eng = r[r["ONS Area Code"] == "E92000001"]
p(f"England aggregate row present = {len(eng) == 1}; LA-type rows = {(r['ONS Area Code'] != 'E92000001').sum()}")
prefix = r["ONS Area Code"].str[:3].value_counts().sort_index()
p("code-prefix census: " + ", ".join(f"{k}={v}" for k, v in prefix.items()))

r["n_recent"] = r[fy_cols[-3:]].notna().sum(axis=1)
p(f"n_recent uses {fy_cols[-3:]} (>=2 rule)")
n_all = int((r["n_recent"] >= 2).sum())
n_la = int(((r["n_recent"] >= 2) & (r["ONS Area Code"] != "E92000001")).sum())
eng_recent = int(eng[fy_cols[-3:]].notna().sum(axis=1).iloc[0]) if len(eng) else -1
p(f"n_recent>=2 all rows = {n_all}  (England row has {eng_recent}/3 recent values)")
p(f"n_recent>=2 LA-only = {n_la}")
fail = r[r["n_recent"] < 2][["ONS Area Code", "Local Authority"] + fy_cols[-3:]]
p(f"rows failing n_recent filter (n={len(fail)}):")
for _, row in fail.iterrows():
    p("   " + f"{row['ONS Area Code']} | {row['Local Authority']} | " +
      " | ".join(f"{c[-4:]}={row[c]}" for c in fy_cols[-3:]))
fail.to_csv(os.path.join(OUT, "rdc_A_rows_failing_n_recent.csv"), index=False, encoding="utf-8-sig")

p("")
p("per-FYE non-missing count (%red, A roads):")
cnt = pd.DataFrame({
    "all_rows": r[fy_cols].notna().sum(),
    "la_only": r.loc[r["ONS Area Code"] != "E92000001", fy_cols].notna().sum(),
    "among_n_recent_all": r.loc[r["n_recent"] >= 2, fy_cols].notna().sum(),
    "among_n_recent_la": r.loc[(r["n_recent"] >= 2) & (r["ONS Area Code"] != "E92000001"), fy_cols].notna().sum(),
})
p(cnt.to_string())
cnt.to_csv(os.path.join(OUT, "rdc_A_per_year_coverage.csv"), encoding="utf-8-sig")

p("")
p("#" * 90)
p("# SECTION 2 — IMD2019 join (uk_panel_v1.py replication)")
p("#" * 90)
imd = pd.read_csv(os.path.join(RAW, "imd",
    "File_7_-_All_IoD2019_Scores__Ranks__Deciles_and_Population_Denominators.csv"),
    low_memory=False)
lad_code = "Local Authority District code (2019)"
inc_score = "Income Score (rate)"
la = imd.groupby(lad_code).agg(inc_mean=(inc_score, "mean")).reset_index()
p(f"IMD File 7: {len(imd)} LSOA rows -> {len(la)} LAD2019 units")
rn = r[r["n_recent"] >= 2].copy()
j = rn.merge(la, left_on="ONS Area Code", right_on=lad_code, how="inner")
p(f"n_recent>=2 rows = {len(rn)} -> IMD inner join = {len(j)}")
un = rn[~rn["ONS Area Code"].isin(la[lad_code])][["ONS Area Code", "Local Authority"]]
p(f"unmatched in IMD join (n={len(un)}):")
for _, row in un.iterrows():
    p(f"   {row['ONS Area Code']} | {row['Local Authority']}")
un.to_csv(os.path.join(OUT, "rdc_A_imd_unmatched.csv"), index=False, encoding="utf-8-sig")
p(f"England aggregate row in IMD-joined frame: {'E92000001' in set(j['ONS Area Code'])}")

j3 = j.dropna(subset=["FYE 2025", "inc_mean"])
p(f"cross-section (FYE2025 non-missing, IMD matched) n = {len(j3)}")
from scipy.stats import spearmanr
rho, pv = spearmanr(j3["FYE 2025"], j3["inc_mean"])
p(f"Spearman(%red FYE2025, income score) rho={rho:.4f} p={pv:.4g} n={len(j3)}")

j22 = j["FYE 2022"].notna().sum()
p(f"FYE2022 non-missing among IMD-joined panel (121) = {int(j22)}")
p("per-year Gini n on the IMD-joined panel (the 'divergence panel' series):")
gy = []
for c in fy_cols:
    g = gini(j[c].values)
    gy.append((c, g, int(j[c].notna().sum())))
for c, g, n in gy:
    p(f"   {c}: Gini={g:.4f} n={n}")
gser = np.array([x[1] for x in gy])
k, b = np.polyfit(np.arange(len(gser), dtype=float), gser, 1)
p(f">> 121-panel Gini trend = {k*1000:+.4f}e-3/yr; endpoints {gser[0]:.4f} -> {gser[-1]:.4f}")

p("")
p("#" * 90)
p("# SECTION 3 — cleaned condition panel (uk_ruc_v2_panel.csv, producer uk_ruc_v2.py)")
p("#" * 90)
cond = pd.read_csv(os.path.join(PROC, "uk_ruc_v2_panel.csv"), encoding="utf-8-sig")
cond["FYEint"] = cond["FYE"].str.replace("FYE ", "").astype(int)
p(f"panel rows = {len(cond)}; LAs = {cond['ONS Area Code'].nunique()}; "
  f"FYE {cond['FYEint'].min()}-{cond['FYEint'].max()}")
cw = cond.pivot_table(index="ONS Area Code", columns="FYEint", values="pct_red_A", aggfunc="first")
p(f"pivot: {cw.shape[0]} LAs x {cw.shape[1]} years")
yrs17 = list(range(2010, 2027))
yrs19 = list(range(2008, 2027))
c17 = cw[yrs17].dropna()
c19 = cw[yrs19].dropna()
p(f"condition-complete FYE2010-2026 (17 years) = {len(c17)}")
p(f"condition-complete FYE2008-2026 (19 years) = {len(c19)}")
p(f"Derbyshire E10000007 in panel = {'E10000007' in cw.index}")
p("per-year non-missing count on the 150-LA condition panel:")
cov = cond.groupby("FYEint")["pct_red_A"].apply(lambda s: s.notna().sum())
p(cov.to_string())
p(f"coverage min = {cov.min()} (FYE {cov.idxmin()}), max = {cov.max()} (FYE {cov.idxmax()})")
c17.index.to_series().to_csv(os.path.join(OUT, "condition_complete_fye2010_2026.csv"),
                             index_label="ONS", header=["ONS"], encoding="utf-8-sig")
c19.index.to_series().to_csv(os.path.join(OUT, "condition_complete_fye2008_2026.csv"),
                             index_label="ONS", header=["ONS"], encoding="utf-8-sig")

p("")
p("#" * 90)
p("# SECTION 4 — beta panel (uk_beta_panel.csv, producer uk_beta.py)")
p("#" * 90)
beta = pd.read_csv(os.path.join(PROC, "uk_beta_panel.csv"))
p(f"beta panel: {len(beta)} rows; {beta['ONS'].nunique()} authorities; "
  f"FYE {beta['FYE'].min()}-{beta['FYE'].max()}")
s_years = list(range(2010, 2026))
beta["S"] = (beta["rev313233_k"] + beta["cap_sm_k"]) / 1e3
bw = beta.pivot_table(index="ONS", columns="FYE", values="rev313233_k")
cw2 = beta.pivot_table(index="ONS", columns="FYE", values="cap_sm_k")
mw = beta.pivot_table(index="ONS", columns="FYE", values="miles")
sw = beta.pivot_table(index="ONS", columns="FYE", values="S")
s_complete = sw.reindex(columns=s_years).dropna().index
p(f"spending-complete FYE2010-2025 (S=rev+cap both present) = {len(s_complete)}")
p(f"  of which also condition-complete FYE2010-2026 = {len(set(s_complete) & set(c17.index))}")
p(f"  of which also condition-complete FYE2008-2026 = {len(set(s_complete) & set(c19.index))}")
in_cond = set(cw.index)
p(f"condition-complete-17 not spending-complete: "
  f"{sorted(set(c17.index) - set(s_complete))}")
p(f"all-19-year-complete not spending-complete: "
  f"{sorted(set(c19.index) - set(s_complete))}")
pref = beta.groupby(beta["ONS"].str[:3]).size()
p("beta ONS prefix census: " + ", ".join(f"{k}={v}" for k, v in pref.items()))

p("")
p("#" * 90)
p("# SECTION 5 — machine universe (exact reproduction of uk_counterfactual.main)")
p("#" * 90)
p(f"condition pivot cols: {sorted(cw.columns)[0]}..{sorted(cw.columns)[-1]}")
bal = set(cw.loc[:, yrs17].dropna().index)
bal &= set(sw.loc[:, s_years].dropna().index)
univ = sorted(bal)
p(f"universe = condition-complete FYE2010-2026 AND spending-complete FYE2010-2025 -> n = {len(univ)}")
pd.DataFrame({"ONS": univ}).to_csv(os.path.join(OUT, "machine_universe_77.csv"),
                                   index=False, encoding="utf-8-sig")
p(f"Derbyshire in universe: {'E10000007' in univ}")
p(f"Barnsley-family codes in universe: "
  f"{[c for c in univ if c in ('E08000016', 'E08000019', 'E08000038', 'E08000039')]}")

p("")
p("#" * 90)
p("# SECTION 6 — Barnsley / Sheffield alias-code seam")
p("#" * 90)
alias_codes = ["E08000016", "E08000019", "E08000038", "E08000039"]
p("RDC0120 A raw rows containing Barnsley/Sheffield:")
for _, row in r[r["Local Authority"].str.contains("Barnsley|Sheffield", case=False, na=False)].iterrows():
    p(f"   {row['ONS Area Code']} | {row['Local Authority']} | n_recent={int(row['n_recent'])}")
Aclass = pd.read_csv(os.path.join(PROC, "uk_ruc_v2_A_classified.csv"), encoding="utf-8-sig")
p("uk_ruc_v2_A_classified rows:")
for _, row in Aclass[Aclass["Local Authority"].str.contains("Barnsley|Sheffield", case=False, na=False)].iterrows():
    nred = row[fy_cols].notna().sum()
    p(f"   {row['ONS Area Code']} | {row['Local Authority']} | ruc6={row['ruc6']} | years_with_red={nred}")
sub = r[r["Local Authority"].str.contains("Barnsley|Sheffield", case=False, na=False)]
p("condition-year coverage for the alias rows (FYE2010-2026 non-missing):")
for _, row in sub.iterrows():
    nn = [int(c.split()[-1]) for c in fy_cols[2:] if pd.notna(row[c])]
    p(f"   {row['ONS Area Code']}: {len(nn)}/17 complete; missing years="
      f"{[y for y in yrs17 if y not in nn]}")
p("beta panel presence:")
for c in alias_codes:
    present = c in set(beta["ONS"])
    p(f"   {c} in uk_beta_panel: {present}")
row2 = pd.read_csv(os.path.join(RAW, "funding", "ro_multiyear",
    "Revenue_Outturn_time_series_data_v4.csv"), low_memory=False,
    usecols=["year_ending", "ONS_code", "LA_name", "status"])
for nm in ("Barnsley", "Sheffield"):
    q = row2[row2["LA_name"].astype(str).str.fullmatch(nm)]
    codes = sorted(q["ONS_code"].dropna().unique())
    p(f"   RO multiyear LA_name=='{nm}': ONS codes {codes} (rows={len(q)}, "
      f"statuses={sorted(q['status'].dropna().unique())})")
p("COR 2024-25 roads file codes for Barnsley/Sheffield:")
with open(os.path.join(RAW, "funding", "cor", "2024-25_COR_A2__roads_sup.csv"),
          encoding="utf-8-sig", errors="replace") as fh:
    cro = list(csv.reader(fh))
hidx = next(i for i, x in enumerate(cro) if str(x[0]).strip() in ("LGF Code", "la_lgf_code"))
for x in cro[hidx + 1:]:
    if len(x) > 2 and any(nm in str(x[2]) for nm in ("Barnsley", "Sheffield")):
        p(f"   {x[1]} | {x[2]}")
p("RDL0102a 2025 codes for Barnsley/Sheffield:")
with open(os.path.join(RAW, "funding", "rdl", "rdl0102__RDL0102a.csv"),
          encoding="utf-8-sig", errors="replace") as fh:
    rdl = list(csv.reader(fh))
hdr_i = next(i for i, x in enumerate(rdl)
             if x and re.sub(r"[^a-z]", "", str(x[0]).lower()) in ("onsareacode", "onscode"))
for x in rdl[hdr_i + 1:]:
    if x and any(nm in str(x[2]) for nm in ("Barnsley", "Sheffield")):
        p(f"   {x[0]} | {x[2]}")
p("IMD2019 LAD codes for Barnsley/Sheffield:")
for _, row in la[la[lad_code].isin(alias_codes)].iterrows():
    p(f"   {row[lad_code]} | inc_mean={row['inc_mean']:.4f}")

p("")
p("#" * 90)
p("# SECTION 6b — alias code usage per RDL year source and per RO2/COR year")
p("#" * 90)
rdl_dir = os.path.join(RAW, "funding", "rdl")
p("RDL0102a membership of the four codes, per year source:")
for label, path, sheet in [
    ("2023", os.path.join(rdl_dir, "2023_extracted", "2023", "RDL0102.ods"), "RDL0102a")]:
    od = pd.read_excel(path, engine="odf", sheet_name=sheet, header=None)
    codes = set(od.iloc[:, 0].astype(str).str.strip())
    p(f"   {label}: " + ", ".join(f"{c}={'yes' if c in codes else 'no'}" for c in alias_codes))
p(f"   (2021/2022 zips exist; beta miles series for FYE2010-2024 implies 2009-2023 RDL years all carry E08000016/19)")
codes25 = set()
with open(os.path.join(rdl_dir, "rdl0102__RDL0102a.csv"), encoding="utf-8-sig",
          errors="replace") as fh:
    for x in csv.reader(fh):
        if x and re.match(r"^E\d{8}$", str(x[0]).strip()):
            codes25.add(str(x[0]).strip())
p("   2025: " + ", ".join(f"{c}={'yes' if c in codes25 else 'no'}" for c in alias_codes))

p("RO2 multiyear: non-null net-current expenditure (lines 31+32+33, GBPk) by code-year:")
rm = pd.read_csv(os.path.join(RAW, "funding", "ro_multiyear",
    "Revenue_Outturn_time_series_data_v4.csv"), low_memory=False,
    usecols=["year_ending", "ONS_code", "LA_name", "status",
             "RO2_transrdsmnt_prn_rds_net_cur_exp",
             "RO2_transrdsmnt_oth_rds_net_cur_exp",
             "RO2_transrdsmnt_brd_net_cur_exp"])
rm = rm[rm["status"] == "submitted"]
for c in alias_codes:
    q = rm[rm["ONS_code"] == c]
    vals = {}
    for _, row in q.iterrows():
        v = row["RO2_transrdsmnt_prn_rds_net_cur_exp"]
        if pd.notna(v):
            vals[int(row["year_ending"])] = round(float(v), 1)
    p(f"   {c}: {len(vals)} non-null years; " +
      ", ".join(f"{y}:{v}" for y, v in sorted(vals.items())[:4]) +
      (" ..." if len(vals) > 4 else ""))
p("COR year files: which of the four codes appear")
cor_dir = os.path.join(RAW, "funding", "cor")
cor_files = {
    2010: "2009-10_1821122__09-10_expenditure_on_roads.csv",
    2016: "2015-16_LA_drop-down_capital_expenditure_on_roads__street_lighting_2015-16__Roads_street_lighting_data.csv",
    2017: "2016-17_CORSUPP_Gross_expenditure_Roads_Lighting___Safety__Roads_Lighting_&_Safety.csv",
    2018: "2017-18_201803_COR_A2_REVISED__Roads_sup.csv",
    2021: "2020-21_2_COR_2020-21_outputs_COR_A2__roads_sup.csv",
    2025: "2024-25_COR_A2__roads_sup.csv",
}
for fy, fname in cor_files.items():
    with open(os.path.join(cor_dir, fname), encoding="utf-8-sig", errors="replace") as fh:
        rows = list(csv.reader(fh))
    txt = "\n".join(",".join(r) for r in rows)
    hits = [c for c in alias_codes if c in txt]
    p(f"   COR FYE{fy}: codes present {hits}")

p("")
p("#" * 90)
p("# SECTION 7 — RDL 2024 missing-year handling")
p("#" * 90)
rdl_dir = os.path.join(RAW, "funding", "rdl")


def sheet_years(rows):
    return [x[0] for x in rows if x and str(x[0]).startswith("ONS Area Code")]


import zipfile  # noqa: E402

p("RDL source inventories:")
pre = os.path.join(rdl_dir, "pre-2021-tables_extracted", "Pre-2021 tables", "rdl0102.ods")
names = zipfile.ZipFile(pre).namelist()
p(f"   pre-2021 rdl0102.ods sheets: {len(names)} entries (years via sheet names)")
for yr in (2021, 2022, 2023):
    z = os.path.join(rdl_dir, f"{yr}_extracted", str(yr), "RDL0102.ods")
    p(f"   {yr}_extracted/.../RDL0102.ods exists: {os.path.exists(z)}")
p(f"   2024 extracted dir exists: {os.path.exists(os.path.join(rdl_dir, '2024_extracted'))}")
p("   top-level rdl010*.ods (2025 publication): " +
  ", ".join(sorted(os.path.basename(x) for x in glob.glob(os.path.join(rdl_dir, 'rdl010*.ods')))))
p("   => year labels assembled in uk_beta.py: 2009-2020 (pre-2021 sheets) + 2021,2022,2023 + 2025")
p("   uk_beta.py line: length[2024] = (length[2023][k] + length[2025][k]) / 2 for k in both(2023,2025)")


def rdl_extract(rows):
    i_hdr = next((i for i, x in enumerate(rows)
                  if x and re.sub(r"[^a-z]", "", str(x[0]).lower()) in ("onsareacode", "onscode")), None)
    hdr = [re.sub(r"[^a-z]", "", str(c).lower()) for c in rows[i_hdr]]

    def col(prefix):
        for jj, h in enumerate(hdr):
            if h.startswith(prefix):
                return jj
        return None
    c_pr = col("principalrurala") or col("locallymanagedrurala")
    c_pu = col("principalurbana") or col("locallymanagedurbana")
    cc = [col("ruralb"), col("urbanb"), col("ruralc"), col("urbanc"), col("ruralu"), col("urbanu")]
    d = {}
    for x in rows[i_hdr + 1:]:
        if not x or not re.match(r"^E\d{8}$", str(x[0]).strip()):
            continue
        tot = 0.0
        for c in [c_pr, c_pu] + cc:
            if c is not None:
                v = clean_num(pd.Series([x[c]])).iloc[0]
                tot += v if not pd.isna(v) else 0.0
        d[str(x[0]).strip()] = tot
    return d


# 2023 comes from an ODS: parse via pandas odf
try:
    od23 = pd.read_excel(os.path.join(rdl_dir, "2023_extracted", "2023", "RDL0102.ods"),
                         engine="odf", sheet_name="RDL0102a", header=None)
    L2023 = rdl_extract([list(od23.iloc[i].astype(str)) for i in range(len(od23))])
except Exception as e:  # noqa: BLE001
    p(f"   [warn] 2023 ODS parse failed: {e}")
    L2023 = {}
with open(os.path.join(rdl_dir, "rdl0102__RDL0102a.csv"), encoding="utf-8-sig",
          errors="replace") as fh:
    L2025 = rdl_extract(list(csv.reader(fh)))
both = set(L2023) & set(L2025)
p(f"RDL 2023 LAs = {len(L2023)}, 2025 LAs = {len(L2025)}, intersection = {len(both)}")
only23 = set(L2023) - set(L2025)
only25 = set(L2025) - set(L2023)
p(f"in 2023 only = {len(only23)} {sorted(only23)[:8]}...; in 2025 only = {len(only25)} {sorted(only25)[:8]}...")
L2024 = {k: (L2023[k] + L2025[k]) / 2 for k in both}
tot23 = sum(L2023[k] for k in both)
tot25 = sum(L2025[k] for k in both)
p(f"England length (intersection set): 2023 = {tot23:,.0f} mi, 2025 = {tot25:,.0f} mi, "
  f"interp 2024 = {sum(L2024.values()):,.0f} mi")
diff = pd.Series({k: L2025[k] - L2023[k] for k in both})
p(f"per-LA |2025-2023| change: median {diff.abs().median():.2f} mi, "
  f"p90 {diff.abs().quantile(.9):.2f} mi, max {diff.abs().max():.2f} mi")
p(f"LAs with zero change 2023->2025: {(diff == 0).sum()}/{len(both)}")
p("Does rdl0102__RDL0102a.csv contain a 2024 column/label? " +
  f"{any('2024' in str(x) for x in rdl[:3])}")

p("")
p("#" * 90)
p("# SECTION 8 — related auxiliary counts (B/C, U, UK panel v2; '113-121' range)")
p("#" * 90)
for fname, lab in [("rdc0120__RDC0120_B_and_C_Road.csv", "B/C"),
                   ("rdc0130__RDC0130.csv", "U")]:
    rr, _, _ = load_rdc(fname)
    rr["n_recent"] = rr[fy_cols[-3:]].notna().sum(axis=1)
    rrn = rr[rr["n_recent"] >= 2]
    jj = rrn.merge(la, left_on="ONS Area Code", right_on=lad_code, how="inner")
    jj25 = jj.dropna(subset=["FYE 2025", "inc_mean"])
    p(f"{lab} roads: n_recent>=2 all={len(rrn)} (LA-only={int((rrn['ONS Area Code']!='E92000001').sum())}); "
      f"IMD join={len(jj)}; FYE2025 n={len(jj25)}")

with open(os.path.join(OUT, "uk_denominators_out.txt"), "w", encoding="utf-8") as f:
    f.write("\n".join(out_lines) + "\n")
print(f"\n[DONE] -> {os.path.join(OUT, 'uk_denominators_out.txt')}")

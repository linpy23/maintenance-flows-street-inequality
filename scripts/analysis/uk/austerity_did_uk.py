# -*- coding: utf-8 -*-
"""England 2010 austerity continuous exposure-response / equivalence test.

Pre-registered design (frozen 2026-11-16, before any estimation):
  Primary test : gross structural-maintenance revenue (RO2 lines 31+32+33, C3)
                 FYE2010->FYE2015 change per FYE2010 lane-mile, z-scored, sign-flipped
                 (positive = deeper cut), regressed on dY_A (%red A roads 2015-2010, pp);
                 controls C2 (baseline %red_A 2010 + log baseline maintenance spend/lane-mile
                 + log baseline revenue spend/lane-mile); HC3 SE; RI 10,000 permutations.
  Co-primary   : NCE z dose; trunk-aligned dose (RO2 line 31 + COR SM principal, per A-road
                 lane-mile); early-window dose FYE2010->FYE2012 -> dY_A(2012->2016).
  Inference    : HC3 for cross-sections (one obs per authority, so clustering degenerates);
                 event study FYE2008-2019 (LA FE + year FE) clustered by authority;
                 RI (region x ruc3 strata, studentised |t|, seed 20261116);
                 wild cluster bootstrap (Webb 6-point, 9,999) for joint lead test.
  Placebos     : future-dose, pre-dose (FYE2009 parse), fake timing, pre-trend outcomes,
                 sample placebos, U-road diagnostic, spec curve.
  Equivalence  : +-0.5 pp per SD bound, TOST (90% CI).

This is an exposure-response / equivalence test with null/bound framing. It is NOT a causal
claim about austerity: two clean pre-years only, realised-outturn dose, post-shock IMD.

Data note: COR columns are re-parsed here directly from the raw files and verified against
each file's own England row. The processed uk_beta_panel.csv cap_sm_k is NOT reused: its
2013-16 and 2017-18+ COR column offsets are off by one (see report).

Outputs: data/processed/uk_austerity/
"""
import csv
import os
import re
import sys
import warnings

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from statsmodels.tools.sm_exceptions import SingularMatrixWarning
warnings.filterwarnings("ignore", category=SingularMatrixWarning)
warnings.filterwarnings("ignore", category=RuntimeWarning)

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy.stats import norm as spnorm, chi2 as spchi2

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))
FUND = os.path.join(ROOT, "data", "raw", "uk", "funding")
RAWUK = os.path.join(ROOT, "data", "raw", "uk")
PROC = os.path.join(ROOT, "data", "processed")
OUTD = os.path.join(PROC, "uk_austerity")
os.makedirs(OUTD, exist_ok=True)

SEED = 20261116
NPERM = 10000
NBOOT = 9999
Z80 = 1.959963984540054 + 0.8416212335729143  # two-sided 5% + 80% power
ONS_RE = re.compile(r"^E\d{8}$")
ECODE_RE = re.compile(r"^E\d{4}$")
EXCL_ONS = {"E92000001", "E61000001"}
HIGHWAY_PREFIX = ("E06", "E08", "E09", "E10")
ALIAS = {"E08000038": "E08000016", "E08000039": "E08000019"}  # DfT RDC alias -> ONS
DERBY = "E10000007"
LANES = 2.0

out_lines = []


def p(*args):
    line = " ".join(str(a) for a in args)
    out_lines.append(line)
    print(line, flush=True)


def num(x):
    x = str(x).strip()
    if x in ("", "-", "..") or re.search(r"\[[a-z]\]", x, re.I):
        return np.nan
    x = x.replace(",", "").replace("£", "")
    try:
        return float(x)
    except ValueError:
        return np.nan


def normname(s):
    s = str(s).lower()
    s = re.sub(r"\[[^\]]*\]", "", s)
    s = s.replace("&", " and ").replace("middlesborough", "middlesbrough")
    for w in ("council", " ua", "county", "london borough", "metropolitan",
              "city of", "royal borough of", "the "):
        s = s.replace(w, " ")
    s = re.sub(r"[^a-z ]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


# ---------------------------------------------------------------- RO2 parsing
def ro2_group_cols(path):
    rows = list(csv.reader(open(path, encoding="utf-8-sig", errors="replace")))
    i_name = next((i for i, r in enumerate(rows[:30])
                   if any("Highways maintenance p" in str(c) for c in r)), None)
    if i_name is None:
        raise ValueError(f"name row not found: {os.path.basename(path)}")
    names, cur = [], None
    for j, c in enumerate(rows[i_name]):
        s = str(c).strip()
        if s and s != cur:
            names.append((s, j))
            cur = s
    i_hdr = next(i for i, r in enumerate(rows) if str(r[0]).strip() == "E-code")
    l11 = next(j for s, j in names if "highways maintenance p" in s.lower())
    sm = sorted(j for s, j in names if s.lower().startswith("structural maintenance"))
    if len(sm) < 3:
        raise ValueError(f"{os.path.basename(path)}: {len(sm)} SM groups")
    return rows, i_hdr, {"l11": l11, "l31": sm[0], "l32": sm[1], "l33": sm[2]}


def _extract(path, offsets):
    """offsets: {'te': +2, 'ti': +5, 'nce': +6} style; returns {ecode: {name, line: {field: val}}}"""
    rows, i_hdr, cols = ro2_group_cols(path)
    d = {}
    for r in rows[i_hdr + 1:]:
        if len(r) < 3 or not ECODE_RE.match(str(r[0]).strip()):
            continue
        ec = str(r[0]).strip()
        rec = {"name": str(r[1]).strip()}
        for k, c in cols.items():
            rec[k] = {}
            for fld, off in offsets.items():
                rec[k][fld] = num(r[c + off]) if c + off < len(r) else np.nan
        d[ec] = rec
    return d


def ro2_parse_year(fy, spec):
    """Combine block files into {ecode: {line: {te, ti, nce}}}; single-block FYE2009 handled."""
    if spec[0] == "single":
        rows, i_hdr, cols = ro2_group_cols(spec[1])
        d = {}
        for r in rows[i_hdr + 1:]:
            if len(r) < 3 or not ECODE_RE.match(str(r[0]).strip()):
                continue
            ec = str(r[0]).strip()
            rec = {"name": str(r[1]).strip()}
            for k, c in cols.items():
                rec[k] = {f: (num(r[c + off]) if c + off < len(r) else np.nan)
                          for f, off in (("te", 2), ("ti", 5), ("nce", 6))}
            d[ec] = rec
        return d
    exp = _extract(spec[1], {"te": 2})
    inc = _extract(spec[2], {"ti": 2})
    nce = _extract(spec[3], {"nce": 0})
    d = {}
    for ec, rec in nce.items():
        d[ec] = {"name": rec["name"]}
        for k in ("l11", "l31", "l32", "l33"):
            d[ec][k] = {"te": exp.get(ec, {}).get(k, {}).get("te", np.nan),
                        "ti": inc.get(ec, {}).get(k, {}).get("ti", np.nan),
                        "nce": rec[k].get("nce", np.nan)}
    return d


def ro2_map(d, ec2ons, name2ons):
    """Aggregate E-code rows to ONS (sum duplicates); returns (agg, unmatched)."""
    agg, unmatched = {}, []
    for ec, rec in d.items():
        ons = ec2ons.get(ec) or name2ons.get(normname(rec.get("name", "")))
        if not ons:
            unmatched.append((ec, rec.get("name", "")))
            continue
        a = agg.setdefault(ons, {})
        for k in ("l11", "l31", "l32", "l33"):
            cur = a.setdefault(k, {"te": [], "ti": [], "nce": []})
            for f in ("te", "ti", "nce"):
                v = rec[k].get(f, np.nan)
                if isinstance(v, float) and not np.isnan(v):
                    cur[f].append(v)
    return agg, unmatched


def line_agg(a, lines, field):
    if isinstance(lines, str):
        lines = (lines,)
    vals = []
    for k in lines:
        vals += a.get(k, {}).get(field, [])
    return float(np.sum(vals)) if vals else np.nan


# ---------------------------------------------------------------- COR parsing
def cor_parse(path, era):
    """Column layouts verified against each file's own header/England row.
    era A (2009-10..2011-12): Ecode 0, class 3, SM 5/6, bridges 7
    era B (2012-13..2014-15) : Ecode 0, class 2, SM 4/5, bridges 6
    era C (2015-16)          : ONS 0, Ecode 1, class 3, SM 5/6, bridges 7
    era D (2016-17)          : Ecode 0, ONS 1, class 3, SM 5/6, bridges 7
    era E (A2 2017-18+)      : LGF 0, ONS 1, class 3, subcls 4, SM 6/7, bridges 8
    Only highway-authority ONS prefixes are retained."""
    rows = list(csv.reader(open(path, encoding="utf-8-sig", errors="replace")))
    hi = next(i for i, r in enumerate(rows)
              if str(r[0]).strip() in ("Ecode", "LGF Code", "la_lgf_code"))
    sm_cols, br_col = {"A": ((5, 6), 7), "B": ((4, 5), 6), "C": ((5, 6), 7),
                       "D": ((5, 6), 7), "E": ((6, 7), 8)}[era]
    d = {}
    for r in rows[hi + 1:]:
        if len(r) <= br_col:
            continue
        if era == "E":
            ons, ec, nm = str(r[1]).strip(), str(r[0]).strip(), str(r[2]).strip()
        elif era == "C":
            ons, ec, nm = str(r[0]).strip(), str(r[1]).strip(), str(r[2]).strip()
        elif era == "D":
            ons, ec, nm = str(r[1]).strip(), str(r[0]).strip(), str(r[2]).strip()
        else:
            ons, ec, nm = "", str(r[0]).strip(), str(r[1]).strip()
        if not ONS_RE.match(ons) or not ons.startswith(HIGHWAY_PREFIX):
            continue
        smp, smo, br = num(r[sm_cols[0]]), num(r[sm_cols[1]]), num(r[br_col])
        cur = d.setdefault(ons, {"sm": 0.0, "smpr": 0.0, "br": 0.0})
        if not np.isnan(smp):
            cur["sm"] += smp
            cur["smpr"] += smp
        if not np.isnan(smo):
            cur["sm"] += smo
        if not np.isnan(br):
            cur["br"] += br
    return d


def cor_parse_ecode_era(path, era, ec2ons, name2ons):
    """Era A-D keyed by E-code with name fallback -> ONS (highway prefixes only)."""
    rows = list(csv.reader(open(path, encoding="utf-8-sig", errors="replace")))
    hi = next(i for i, r in enumerate(rows) if str(r[0]).strip() == "Ecode")
    sm_cols, br_col = {"A": ((5, 6), 7), "B": ((4, 5), 6),
                       "C": ((5, 6), 7), "D": ((5, 6), 7)}[era]
    ec_col, nm_col = (1, 2) if era == "C" else (0, 1)
    d = {}
    for r in rows[hi + 1:]:
        if len(r) <= br_col:
            continue
        ec = str(r[ec_col]).strip()
        if not ECODE_RE.match(ec):
            continue
        ons = ec2ons.get(ec) or name2ons.get(normname(r[nm_col]))
        if not ons or not ons.startswith(HIGHWAY_PREFIX) or ons in EXCL_ONS:
            continue
        smp, smo, br = num(r[sm_cols[0]]), num(r[sm_cols[1]]), num(r[br_col])
        cur = d.setdefault(ons, {"sm": 0.0, "smpr": 0.0, "br": 0.0})
        if not np.isnan(smp):
            cur["sm"] += smp
            cur["smpr"] += smp
        if not np.isnan(smo):
            cur["sm"] += smo
        if not np.isnan(br):
            cur["br"] += br
    return d


# ---------------------------------------------------------------- RDL 2009
def rdl_2009():
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from uk_funding_download import parse_ods
    pret = os.path.join(FUND, "rdl", "pre-2021-tables_extracted",
                        "Pre-2021 tables", "rdl0102.ods")
    rows = parse_ods(pret)["RDL0102a_(2009)"]
    hi = next(i for i, r in enumerate(rows) if str(r[0]).strip() == "ONS AreaCode")
    hdr = [re.sub(r"[^a-z]", "", str(c).lower()) for c in rows[hi]]

    def col(*cands):
        for c in cands:
            for j, h in enumerate(hdr):
                if h.startswith(c):
                    return j
        return None

    def g(r, j):
        return num(r[j]) if (j is not None and j < len(r)) else np.nan

    c_tr, c_tu = col("trunkrurala"), col("trunkurbana")
    c_pr, c_pu = col("principalrurala", "locallymanagedrurala"), col("principalurbana", "locallymanagedurbana")
    rest = [col("ruralb"), col("urbanb"), col("ruralc"), col("urbanc"), col("ruralu"), col("urbanu")]
    d = {}
    for r in rows[hi + 1:]:
        ons = str(r[0]).strip() if r else ""
        if not ONS_RE.match(ons):
            continue
        a_miles = np.nansum([g(r, c_tr), g(r, c_tu), g(r, c_pr), g(r, c_pu)])
        tot = a_miles + np.nansum([g(r, c) for c in rest])
        d[ons] = {"miles": tot, "a_miles": a_miles,
                  "region": str(r[1]).strip() if len(r) > 1 else "",
                  "name": str(r[2]).strip() if len(r) > 2 else ""}
    return d


# ================================================================ main
def main():
    p("#" * 78)
    p("# UK 2010 austerity exposure-response / equivalence test (austerity_did_uk.py)")
    p(f"# seed {SEED}; RI {NPERM}; wild bootstrap {NBOOT}; " + pd.Timestamp.today().strftime("%Y-%m-%d"))
    p("#" * 78)

    ro2dir = os.path.join(FUND, "ro2")
    cordir = os.path.join(FUND, "cor")

    # master E-code/name -> ONS
    rows = list(csv.reader(open(os.path.join(
        ro2dir, "RO2_2015-16_data_by_LA_-_Revision__RO2_LA_Data_2015-16.csv"),
        encoding="utf-8-sig", errors="replace")))
    ec2ons, name2ons = {}, {}
    for r in rows:
        if len(r) > 2 and ECODE_RE.match(str(r[0]).strip()) and ONS_RE.match(str(r[1]).strip()):
            ec2ons[str(r[0]).strip()] = str(r[1]).strip()
            name2ons[normname(r[2])] = str(r[1]).strip()
    p(f"[MAP] E-code->ONS {len(ec2ons)}; name->ONS {len(name2ons)}（FYE2016 RO2）")

    # ---------------- RO2 rebuild: FYE2009 / 2010 / 2012 / 2015 ----------------
    xls = {
        2009: ("single", os.path.join(ro2dir, "Revenue_Outturn__RO2__data_2008-09_by_LA_-_Revised_17-Nov-2011__RO2_LA_Data_2008-09_(1).csv")),
        2010: ("tri", os.path.join(ro2dir, "RO2__RO2_LA_Data_2009-10_(1).csv"),
               os.path.join(ro2dir, "RO2__RO2_LA_Data_2009-10_(2).csv"),
               os.path.join(ro2dir, "RO2__RO2_LA_Data_2009-10_(3).csv")),
        2012: ("tri", os.path.join(ro2dir, "Revenue_Outturn__RO2__data_2011-12_by_LA_-_Revised_28-Nov-2013__RO2_LA_Data_2011-12_(1).csv"),
               os.path.join(ro2dir, "Revenue_Outturn__RO2__data_2011-12_by_LA_-_Revised_28-Nov-2013__RO2_LA_Data_2011-12_(2).csv"),
               os.path.join(ro2dir, "Revenue_Outturn__RO2__data_2011-12_by_LA_-_Revised_28-Nov-2013__RO2_LA_Data_2011-12_(3).csv")),
        2015: ("tri", os.path.join(ro2dir, "Revenue_Outturn__RO2__data_2014-15_by_LA_-_02-Feb-2016__RO2_LA_Data_2014-15_(1).csv"),
               os.path.join(ro2dir, "Revenue_Outturn__RO2__data_2014-15_by_LA_-_02-Feb-2016__RO2_LA_Data_2014-15_(2).csv"),
               os.path.join(ro2dir, "Revenue_Outturn__RO2__data_2014-15_by_LA_-_02-Feb-2016__RO2_LA_Data_2014-15_(3).csv")),
    }
    ro2 = {}
    p("\n[RO2] rebuild FYE2009/2010/2012/2015（E-code + name 匹配；含恒等式检验）")
    for fy, spec in xls.items():
        raw = ro2_parse_year(fy, spec)
        raw_tot = np.nansum([sum(rec[k]["nce"] for k in ("l31", "l32", "l33")
                                 if isinstance(rec[k]["nce"], float) and not np.isnan(rec[k]["nce"]))
                             for rec in raw.values()])
        agg, unmatched = ro2_map(raw, ec2ons, name2ons)
        ro2[fy] = agg
        dev = [abs(line_agg(a, ("l31", "l32", "l33"), "te") - line_agg(a, ("l31", "l32", "l33"), "ti")
                   - line_agg(a, ("l31", "l32", "l33"), "nce"))
               for a in agg.values()
               if not np.isnan(line_agg(a, ("l31", "l32", "l33"), "te"))
               and not np.isnan(line_agg(a, ("l31", "l32", "l33"), "ti"))
               and not np.isnan(line_agg(a, ("l31", "l32", "l33"), "nce"))]
        tot = np.nansum([line_agg(a, ("l31", "l32", "l33"), "nce") for a in agg.values()])
        p(f"  FYE{fy}: E-code {len(raw)}, ONS {len(agg)}, 未匹配 {len(unmatched)}; "
          f"NCE31+32+33 映射后 = {tot/1e3:.3f} £m（原始未映射 {raw_tot/1e3:.3f} £m）; "
          f"|TE-TI-NCE| max {max(dev) if dev else np.nan:.1f} £k")
        if fy == 2009:
            p(f"    ANCHOR FYE2009 405 行 £423,323k（原始 E-code 口径）: {raw_tot:.1f}k -> "
              f"{'PASS' if abs(raw_tot-423323) < 1 else 'FAIL'}; 未匹配 {len(unmatched)} 行多为区级/已废当局")

    # multiyear FYE2019
    p("\n[RO2-multi] FYE2019（time_series v4, status=submitted）")
    mcols = ["year_ending", "ONS_code", "status", "RO2_transpln_hghwys_mnt_net_cur_exp",
             "RO2_transrdsmnt_prn_rds_net_cur_exp", "RO2_transrdsmnt_oth_rds_net_cur_exp",
             "RO2_transrdsmnt_brd_net_cur_exp"]
    multi = pd.read_csv(os.path.join(FUND, "ro_multiyear", "Revenue_Outturn_time_series_data_v4.csv"),
                        usecols=mcols, low_memory=False)
    multi = multi[(multi["status"] == "submitted")
                  & multi["ONS_code"].astype(str).str.match(ONS_RE)
                  & ~multi["ONS_code"].isin(EXCL_ONS)].copy()
    multi["fy"] = (multi["year_ending"] // 100).astype(int)
    m19 = multi[multi["fy"] == 2019]
    ro2[2019] = {}
    for _, r in m19.iterrows():
        ro2[2019][str(r["ONS_code"])] = {
            "l31": {"te": [], "ti": [], "nce": [r["RO2_transrdsmnt_prn_rds_net_cur_exp"]]
                    if pd.notna(r["RO2_transrdsmnt_prn_rds_net_cur_exp"]) else []},
            "l32": {"te": [], "ti": [], "nce": [r["RO2_transrdsmnt_oth_rds_net_cur_exp"]]
                    if pd.notna(r["RO2_transrdsmnt_oth_rds_net_cur_exp"]) else []},
            "l33": {"te": [], "ti": [], "nce": [r["RO2_transrdsmnt_brd_net_cur_exp"]]
                    if pd.notna(r["RO2_transrdsmnt_brd_net_cur_exp"]) else []},
            "l11": {"te": [], "ti": [], "nce": [r["RO2_transpln_hghwys_mnt_net_cur_exp"]]
                    if pd.notna(r["RO2_transpln_hghwys_mnt_net_cur_exp"]) else []},
        }
    t19 = np.nansum([line_agg(a, ("l31", "l32", "l33"), "nce") for a in ro2[2019].values()])
    p(f"  FYE2019: {len(ro2[2019])} 当局, NCE31+32+33 = {t19/1e3:.1f} £m "
      f"（UK panel FYE2019 收入锚 ~ 见下）")

    # ---------------- COR FYE2010 / 2012 / 2015 / 2019 ----------------
    p("\n[COR] 资本结构养护（逐列核对；不复用 uk_beta_panel 的 cap_sm_k，其列位有 off-by-one）")
    cor_files = {
        2010: ("A", os.path.join(cordir, "2009-10_1821122__09-10_expenditure_on_roads.csv")),
        2012: ("A", os.path.join(cordir, "2011-12_Capital_Expenditure_on_Roads__Street_Lighting_and_Flood_Safety_by_local_authorities_2011-12__11-12_expenditure_on_roads.csv")),
        2015: ("B", os.path.join(cordir, "2014-15_LA_drop-down_capital_expenditure_on_roads__street_lighting_2014-15__roads_street_lighting_data.csv")),
        2019: ("E", os.path.join(cordir, "2018-19_COR_2018-19_outputs_COR_A2__Roads_sup.csv")),
    }
    cor = {}
    for fy, (era, path) in cor_files.items():
        cor[fy] = cor_parse_ecode_era(path, era, ec2ons, name2ons) if era != "E" else cor_parse(path, era)
        p(f"  FYE{fy}: {len(cor[fy])} 当局, SM(p+o) = {sum(v['sm'] for v in cor[fy].values())/1e3:.1f} £m, "
          f"SM 主干 = {sum(v['smpr'] for v in cor[fy].values())/1e3:.1f} £m, "
          f"桥梁 = {sum(v['br'] for v in cor[fy].values())/1e3:.1f} £m")

    # ---------------- mileage FYE2010 ----------------
    p("\n[RDL] FYE2010 里程（RDL0102a 2009；旧 ONS 码按名称恢复，如 Northumberland E06000048/Gateshead E08000020）")
    rdl_raw = rdl_2009()
    budget_codes = {ALIAS.get(x, x) for x in
                    pd.read_csv(os.path.join(PROC, "uk_beta_panel.csv"))["ONS"].unique()}
    rdl = {}
    rdl_renamed = []
    for code, v in rdl_raw.items():
        ons = ALIAS.get(code, code)
        if not ONS_RE.match(ons) or not ons.startswith(HIGHWAY_PREFIX):
            continue
        if ons not in budget_codes and v.get("name"):
            n = name2ons.get(normname(v["name"]))
            if n and n.startswith(HIGHWAY_PREFIX):
                rdl_renamed.append((code, v["name"], n))
                ons = n
        rdl[ons] = v
    p(f"  RDL 2009: {len(rdl_raw)} 行 -> {len(rdl)} 码; LA 总里程 "
      f"{sum(v['miles'] for v in rdl.values())/1e3:.0f}k miles; 名称恢复 {rdl_renamed}")

    # ---------------- condition panels ----------------
    ruc = pd.read_csv(os.path.join(PROC, "uk_ruc_v2_panel.csv"))
    ruc["ONS"] = ruc["ONS Area Code"].replace(ALIAS)
    ruc["y"] = ruc["FYE"].str.extract(r"(\d{4})")[0].astype(int)
    condA = ruc.pivot_table(index="ONS", columns="y", values="pct_red_A", aggfunc="first")
    condBC = ruc.pivot_table(index="ONS", columns="y", values="pct_red_BC", aggfunc="first")
    clas = pd.read_csv(os.path.join(PROC, "uk_ruc_v2_A_classified.csv"))
    clas["ONS"] = clas["ONS Area Code"].replace(ALIAS)
    ruc3 = clas.drop_duplicates("ONS").set_index("ONS")["ruc3"]
    ruc6 = clas.drop_duplicates("ONS").set_index("ONS")["ruc6"]

    rows = list(csv.reader(open(os.path.join(RAWUK, "rdc", "rdc0130__RDC0130.csv"),
                                encoding="utf-8-sig", errors="replace")))
    ycols = {int(re.search(r"(\d{4})", h).group(1)): j
             for j, h in enumerate(rows[0]) if re.match(r"FYE \d{4}", str(h).strip())}
    condU = {}
    for r in rows[1:]:
        if not r or not ONS_RE.match(str(r[0]).strip()):
            continue
        ons = ALIAS.get(str(r[0]).strip(), str(r[0]).strip())
        condU[ons] = {y: num(r[j]) for y, j in ycols.items()}
    condU = pd.DataFrame(condU).T
    p(f"\n[COND] A {len(condA)} 当局, BC {len(condBC)}, U 诊断 {len(condU)}; ruc3 均值来源 {len(ruc3)}")

    rows = list(csv.reader(open(os.path.join(RAWUK, "rdc", "rdc0120__RDC0120_A_Road_and_Motorway.csv"),
                                encoding="utf-8-sig", errors="replace")))
    region = {}
    for r in rows[1:]:
        if len(r) > 1 and ONS_RE.match(str(r[0]).strip()):
            region[ALIAS.get(str(r[0]).strip(), str(r[0]).strip())] = str(r[1]).strip()

    bet = pd.read_csv(os.path.join(PROC, "uk_beta_panel.csv"))
    summ = pd.read_csv(os.path.join(PROC, "uk_beta_la_summary.csv"))
    imd = summ.set_index("ONS")[["inc_mean", "imd_mean"]]

    # ---------------- universe + funnel ----------------
    budget_raw = set(bet["ONS"].unique())
    budget = {ALIAS.get(x, x) for x in budget_raw}
    cond_univ = set(condA.index)
    inter = budget & cond_univ
    p(f"\n[FUNNEL] 预算宇宙 {len(budget_raw)} 码（{len(budget)} 真实当局）-> 状况宇宙 {len(cond_univ)} "
      f"-> 交集 {len(inter)}")

    codes = sorted(inter)
    A = pd.DataFrame(index=pd.Index(codes, name="ONS"))
    A["region"] = pd.Series(region).reindex(codes)
    A["ruc3"] = ruc3.reindex(codes)
    A["ruc6"] = ruc6.reindex(codes)
    A["class"] = [{"E06": "UA", "E08": "MD", "E09": "LB", "E10": "CC"}.get(c[:3], "?") for c in codes]
    A["miles_2010"] = [rdl.get(c, {}).get("miles", np.nan) for c in codes]
    A["a_miles_2010"] = [rdl.get(c, {}).get("a_miles", np.nan) for c in codes]
    for y in (2008, 2009, 2010, 2012, 2015, 2016, 2019, 2025, 2026):
        A[f"pct_red_A_{y}"] = condA[y].reindex(codes) if y in condA.columns else np.nan
        A[f"pct_red_BC_{y}"] = condBC[y].reindex(codes) if y in condBC.columns else np.nan
    for y in (2010, 2015):
        A[f"pct_red_U_{y}"] = condU[y].reindex(codes) if y in condU.columns else np.nan
    for fy in (2009, 2010, 2012, 2015, 2019):
        A[f"nce_{fy}"] = [line_agg(ro2[fy].get(c, {}), ("l31", "l32", "l33"), "nce") for c in codes]
        A[f"l11_{fy}"] = [line_agg(ro2[fy].get(c, {}), "l11", "nce") for c in codes]
        A[f"l31_{fy}"] = [line_agg(ro2[fy].get(c, {}), "l31", "nce") for c in codes]
        if fy in (2010, 2012, 2015):
            A[f"gross_{fy}"] = [line_agg(ro2[fy].get(c, {}), ("l31", "l32", "l33"), "te") for c in codes]
            A[f"inc_{fy}"] = [line_agg(ro2[fy].get(c, {}), ("l31", "l32", "l33"), "ti") for c in codes]
    for fy in (2010, 2012, 2015, 2019):
        A[f"cap_{fy}"] = [cor[fy].get(c, {}).get("sm", np.nan) for c in codes]
        A[f"cap_pr_{fy}"] = [cor[fy].get(c, {}).get("smpr", np.nan) for c in codes]
    A[["inc_mean", "imd_mean"]] = imd.reindex(codes)
    A["f_london"] = [c.startswith("E09") for c in codes]
    A["f_derby"] = [c == DERBY for c in codes]

    dev = (A["gross_2015"] - A["inc_2015"] - A["nce_2015"]).abs()
    p(f"[IDENTITY] 毛额 − 收入 − NCE（FYE2015，当局级行31+32+33）: n={dev.notna().sum()}, max {dev.max():.1f} £k")

    # national aggregates: full highway-authority universe (both-year revenue), incl. abolished
    # counties that are absent from the condition panel; reported alongside the analysis universe
    nat_codes = {c for c in ro2[2010] if c.startswith(HIGHWAY_PREFIX)
                 and not np.isnan(line_agg(ro2[2010][c], ("l31", "l32", "l33"), "nce"))}
    nat_codes &= {c for c in ro2[2015] if c.startswith(HIGHWAY_PREFIX)
                  and not np.isnan(line_agg(ro2[2015][c], ("l31", "l32", "l33"), "nce"))}
    rev10 = np.nansum([line_agg(ro2[2010][c], ("l31", "l32", "l33"), "nce") for c in nat_codes])
    rev15 = np.nansum([line_agg(ro2[2015][c], ("l31", "l32", "l33"), "nce") for c in nat_codes])
    cap10 = np.nansum([cor[2010].get(c, {}).get("sm", np.nan) for c in nat_codes])
    cap15 = np.nansum([cor[2015].get(c, {}).get("sm", np.nan) for c in nat_codes])
    p(f"\n[NATIONAL] 公路当局全域（{len(nat_codes)} 家两年度均有收入；含状况面板外的 7 个废止郡）:")
    p(f"  revenue NCE : {rev10/1e3:.1f}m -> {rev15/1e3:.1f}m = {100*(rev15/rev10-1):+.1f}%  (brief 428.6->352.7, -17.7%)")
    p(f"  capital SM  : {cap10/1e3:.1f}m -> {cap15/1e3:.1f}m = {100*(cap15/cap10-1):+.1f}%  (brief 1056.5->1699.3, +60.8% — 见报告)")
    p(f"  maintenance : {(rev10+cap10)/1e3:.1f}m -> {(rev15+cap15)/1e3:.1f}m = "
      f"{100*((rev15+cap15)/(rev10+cap10)-1):+.1f}%  (brief +38.2%)")
    rev10a, rev15a = np.nansum(A["nce_2010"]), np.nansum(A["nce_2015"])
    cap10a, cap15a = np.nansum(A["cap_2010"]), np.nansum(A["cap_2015"])
    p(f"  [分析宇宙 = 状况面板∩预算, {A['nce_2010'].notna().sum()} 家] 收入 {rev10a/1e3:.1f}->{rev15a/1e3:.1f}m "
      f"({100*(rev15a/rev10a-1):+.1f}%), 资本 {cap10a/1e3:.1f}->{cap15a/1e3:.1f}m "
      f"({100*(cap15a/cap10a-1):+.1f}%)")
    # reconciliation: brief-era universe lacked the 2 name-recovered authorities
    rec2 = {"E06000057", "E08000037"}
    nat2 = nat_codes - rec2
    r10 = np.nansum([line_agg(ro2[2010][c], ("l31", "l32", "l33"), "nce") for c in nat2])
    r15 = np.nansum([line_agg(ro2[2015][c], ("l31", "l32", "l33"), "nce") for c in nat2])
    k10 = np.nansum([cor[2010].get(c, {}).get("sm", np.nan) for c in nat2])
    k15 = np.nansum([cor[2015].get(c, {}).get("sm", np.nan) for c in nat2])
    p(f"  [对账] 剔除名称恢复的 2 家（Northumberland/Gateshead）: 收入 {r10/1e3:.1f}->{r15/1e3:.1f}m "
      f"({100*(r15/r10-1):+.1f}%), 资本 {k10/1e3:.1f}->{k15/1e3:.1f}m ({100*(k15/k10-1):+.1f}%)"
      f"  -> brief 收入锚 428.6->352.7 复现程度 {r10/428.6e3:.3f}/{r15/352.7e3:.3f}; "
      f"资本起点 {k10/1056.5e3:.3f}")

    # ---------------- doses ----------------
    def dose(x0, x1, denom):
        return -(x1 - x0) / denom

    A["denom_lm"] = A["miles_2010"] * LANES
    A["D_nce"] = dose(A["nce_2010"], A["nce_2015"], A["denom_lm"])
    A["D_gross"] = dose(A["gross_2010"], A["gross_2015"], A["denom_lm"])
    A["D_inc"] = dose(A["inc_2010"], A["inc_2015"], A["denom_lm"])
    A["D_cap"] = dose(A["cap_2010"], A["cap_2015"], A["denom_lm"])
    A["D_tot"] = dose(A["nce_2010"] + A["cap_2010"], A["nce_2015"] + A["cap_2015"], A["denom_lm"])
    A["D_nce_early"] = dose(A["nce_2010"], A["nce_2012"], A["denom_lm"])
    A["D_nce_long"] = dose(A["nce_2010"], A["nce_2019"], A["denom_lm"])
    A["D_nce_fut"] = dose(A["nce_2015"], A["nce_2019"], A["denom_lm"])
    A["D_nce_pre"] = dose(A["nce_2009"], A["nce_2010"], A["denom_lm"])
    A["D_l11_pre"] = dose(A["l11_2009"], A["l11_2010"], A["denom_lm"])
    A["D_trunk"] = dose(A["l31_2010"] + A["cap_pr_2010"], A["l31_2015"] + A["cap_pr_2015"],
                        A["a_miles_2010"] * LANES)
    A["D_gross_pct"] = np.where((A["gross_2010"] > 0) & (A["gross_2015"] > 0),
                                -100 * (A["gross_2015"] - A["gross_2010"]) / A["gross_2010"], np.nan)
    A["base_spend_lm"] = (A["nce_2010"] + A["cap_2010"]) / A["denom_lm"]
    A["base_rev_lm"] = A["nce_2010"] / A["denom_lm"]
    A["a_share"] = A["a_miles_2010"] / A["miles_2010"]

    A["dY_A_1015"] = A["pct_red_A_2015"] - A["pct_red_A_2010"]
    A["dY_BC_1015"] = A["pct_red_BC_2015"] - A["pct_red_BC_2010"]
    A["dY_A_0810"] = A["pct_red_A_2010"] - A["pct_red_A_2008"]
    A["dY_A_1012"] = A["pct_red_A_2012"] - A["pct_red_A_2010"]
    A["dY_A_1216"] = A["pct_red_A_2016"] - A["pct_red_A_2012"]
    A["dY_A_1019"] = A["pct_red_A_2019"] - A["pct_red_A_2010"]
    A["dY_A_1519"] = A["pct_red_A_2019"] - A["pct_red_A_2015"]
    A["dY_U_1015"] = A["pct_red_U_2015"] - A["pct_red_U_2010"]

    # ---------------- funnel ----------------
    p("\n[SAMPLE FUNNEL]（brief: 163 -> 150 -> 136 -> 116 -> 77/81）")
    f2 = int(A["D_nce"].notna().sum())
    out_ok_idx = A.index[A["D_nce"].notna() & A["dY_A_1015"].notna()]
    f3 = len(out_ok_idx)
    f4 = int(A.loc[out_ok_idx, "inc_mean"].notna().sum())
    p(f"  预算 {len(budget_raw)} -> 状况 {len(cond_univ)} -> 剂量(收入 FYE2010&2015) {f2} "
      f"-> +结局 {f3} -> +IMD {f4}")
    p("  偏差说明: brief 的 136/116 是未做 Barnsley/Sheffield 别名映射的口径（−2）；"
      "本表映射后 +2，逐级一致。")
    # per-year merged counts using rebuild where available, beta panel otherwise (FYE2010-2025)
    bpiv = bet.pivot_table(index="ONS", columns="FYE", values="rev313233_k", aggfunc="first")
    per = []
    for y in range(2010, 2026):
        col = bpiv[y].reindex(A.index) if y in bpiv.columns else pd.Series(np.nan, index=A.index)
        if f"nce_{y}" in A:
            col = col.copy()
            col.loc[A[f"nce_{y}"].notna()] = A.loc[A[f"nce_{y}"].notna(), f"nce_{y}"]
        cy = condA[y].reindex(A.index) if y in condA.columns else pd.Series(np.nan, index=A.index)
        n = int((col.notna() & cy.notna()).sum())
        per.append(f"{y}:{n}")
    p("  逐年合并（支出+状况）: " + "  ".join(per) + "   （brief: 136/122/134/132/138/139/138/137/137/138/120/116/113/141/147/146/0）")
    cyr = [y for y in range(2010, 2027) if y in condA.columns]
    bal_cond = int(sum(all(pd.notna(condA.loc[c, y]) for y in cyr) for c in A.index))
    bal_strict = int(sum(all(pd.notna(condA.loc[c, y]) for y in cyr)
                         and all(pd.notna(bpiv.loc[c, y]) if y in bpiv.columns else False
                                 for y in range(2010, 2026)) for c in A.index))
    p(f"  状况平衡 FYE2010–2026: {bal_cond}（brief 81）; 严格平衡: {bal_strict}（brief 77）")

    # ---------------- main sample ----------------
    base = A.loc[out_ok_idx].copy()
    p5 = base["base_spend_lm"].quantile(0.05)
    support = (base["miles_2010"] >= 50) & (base["base_spend_lm"] >= p5)
    S = base[support].copy()
    p(f"\n[SAMPLE] 剂量+结局 {len(base)}; 共同支撑 (miles>=50 & spend/lm>=p5={p5:.2f}) -> {len(S)}; "
      f"剔除 {sorted(base.index[~support])}")

    zcols = ("D_nce", "D_gross", "D_inc", "D_cap", "D_tot", "D_nce_early", "D_nce_long",
             "D_nce_fut", "D_nce_pre", "D_trunk", "D_l11_pre")
    for col in zcols:
        A[col + "_z"] = np.nan
        s = S[col]
        z = (s - s.mean()) / s.std(ddof=1)
        A.loc[z.dropna().index, col + "_z"] = z.dropna()
    dg = S["D_gross_pct"]
    lo, hi = dg.quantile(0.01), dg.quantile(0.99)
    A["D_gross_pct_w"] = np.nan
    A.loc[dg.dropna().index, "D_gross_pct_w"] = dg.clip(lo, hi)
    A["D_rank"] = np.nan
    _cell = S["region"].astype(str) + "|" + S["ruc3"].astype(str)
    for cell, idx in S.groupby(_cell).groups.items():
        if len(idx) >= 2:
            A.loc[idx, "D_rank"] = S.loc[idx, "D_gross"].rank(pct=True) * 100
    S = A.loc[S.index].copy()  # refresh S with z / winsor / rank columns written to A
    p(f"  z 在主样本（n={len(S)}）内标准化；百分比剂量缩尾 [{lo:.0f},{hi:.0f}]%; "
      f"秩剂量可用 {int(A['D_rank'].notna().sum())}")
    p(f"  D_gross SD={S['D_gross'].std(ddof=1):.2f} £k/lane-mile（brief 2.93）; "
      f"D_nce SD={S['D_nce'].std(ddof=1):.2f}; D_gross_pct 中位 {S['D_gross_pct'].median():.0f}% "
      f"(p25 {S['D_gross_pct'].quantile(.25):.0f}%, p75 {S['D_gross_pct'].quantile(.75):.0f}%)")
    dq = S.groupby(pd.qcut(S["D_gross_z"], 4, labels=["Q1", "Q2", "Q3", "Q4"]))[
        ["pct_red_A_2010", "inc_mean", "miles_2010", "base_spend_lm", "dY_A_0810"]].mean()
    p("  剂量四分位平衡表（D_gross_z）:\n" + dq.round(3).to_string())

    # ---------------- estimation helpers ----------------
    def design(df, controls, dose_col):
        X = pd.DataFrame(index=df.index)
        X["D"] = df[dose_col]
        if "pct0" in controls:
            X["pct0"] = df["pct_red_A_2010"]
        if "logtot" in controls:
            X["logtot"] = np.log(df["base_spend_lm"].where(df["base_spend_lm"] > 0))
        if "logrev" in controls:
            X["logrev"] = np.log(df["base_rev_lm"].where(df["base_rev_lm"] > 0))
        if "imd" in controls:
            X["inc"] = df["inc_mean"]
            X["imd"] = df["imd_mean"]
        if "geo" in controls:
            X["logmiles"] = np.log(df["miles_2010"])
            X["ashare"] = df["a_share"]
            for cat in ("ruc6", "region"):  # class FE dropped: collinear with region x ruc6
                X = pd.concat([X, pd.get_dummies(df[cat], prefix=cat, drop_first=True, dtype=float)], axis=1)
        return sm.add_constant(X)

    def fit(df, ycol, controls, dose_col="D_gross_z", cluster=None):
        d = df.dropna(subset=[ycol, dose_col])
        X = design(d, controls, dose_col)
        ok = X.notna().all(axis=1)
        d, X = d[ok], X[ok]
        m = sm.OLS(d[ycol], X)
        m = m.fit(cov_type="cluster", cov_kwds={"groups": d[cluster]}) if cluster else m.fit(cov_type="HC3")
        return m, d

    results = []

    def record(block, ycol, dose_col, controls, m, n, scale="z"):
        b, se = m.params["D"], m.bse["D"]
        t = b / se
        pv = 2 * (1 - spnorm.cdf(abs(t)))
        pv = min(max(pv, 0.0), 1.0)
        results.append(dict(block=block, outcome=ycol, dose=dose_col, controls=controls,
                            n=int(n), coef=b, se=se, t=t, p=pv,
                            ci_lo=b - 1.96 * se, ci_hi=b + 1.96 * se, scale=scale))
        return b, se, pv

    # ---------------- S1 ----------------
    p("\n" + "=" * 78)
    p("[S1] 主检验：毛额收入剂量 z -> dY_A(2010-2015)，顺序控制块，HC3")
    for lab, cs in (("C1: pct0", ["pct0"]),
                    ("C2: +logtot+logrev", ["pct0", "logtot", "logrev"]),
                    ("C3: +IMD", ["pct0", "logtot", "logrev", "imd"]),
                    ("C4: +geo FE", ["pct0", "logtot", "logrev", "geo"])):
        m, d = fit(S, "dY_A_1015", cs, "D_gross_z")
        b, se, pv = record("S1_primary", "dY_A_1015", "D_gross_z", lab, m, len(d))
        p(f"  {lab:<22}: n={len(d)}  tau={b:+.3f} pp/SD (HC3 s.e. {se:.3f}, p={pv:.3f}, "
          f"CI [{b-1.96*se:+.3f},{b+1.96*se:+.3f}]) R2={m.rsquared:.3f}")
    m_c2, d_c2 = fit(S, "dY_A_1015", ["pct0", "logtot", "logrev"], "D_gross_z")
    tau_main, se_main = m_c2.params["D"], m_c2.bse["D"]
    resid_sd = float(np.std(m_c2.resid, ddof=int(m_c2.df_model) + 1))
    p(f"  >> 主检验 C2: tau={tau_main:+.3f} pp/SD; 残差 SD {resid_sd:.2f} pp; MDE80 {Z80*se_main:.3f} pp/SD")
    p(f"  C2 缺失剔除（logtot/logrev 需 >0）: {sorted(set(S.index) - set(d_c2.index))}")

    # ---------------- co-primary ----------------
    p("\n[CO-PRIMARY]")
    for name, dcol, ycol in (("NCE z -> dY_A", "D_nce_z", "dY_A_1015"),
                             ("trunk-aligned z -> dY_A", "D_trunk_z", "dY_A_1015"),
                             ("early NCE (2010-12) z -> dY_A(2012-16)", "D_nce_early_z", "dY_A_1216")):
        m, d = fit(S, ycol, ["pct0", "logtot", "logrev"], dcol)
        b, se, pv = record("co_primary", ycol, dcol, "C2", m, len(d))
        p(f"  {name:<42}: n={len(d)} tau={b:+.3f} (s.e. {se:.3f}, p={pv:.3f}, "
          f"CI [{b-1.96*se:+.3f},{b+1.96*se:+.3f}])")

    p("\n[SECONDARY] 其他剂量/结局（C2）")
    for dcol, ycol, lab in (("D_gross_pct_w", "dY_A_1015", "gross % (wins)"),
                            ("D_rank", "dY_A_1015", "rank (region x ruc3)"),
                            ("D_inc_z", "dY_A_1015", "income C6 z"),
                            ("D_cap_z", "dY_A_1015", "capital SM z"),
                            ("D_tot_z", "dY_A_1015", "total (rev+cap) z"),
                            ("D_gross_z", "dY_BC_1015", "gross z -> dY_BC"),
                            ("D_gross_z", "dY_A_1019", "gross z -> dY_A 2010-19"),
                            ("D_gross_z", "dY_A_1519", "gross z -> dY_A 2015-19")):
        dd = S[S["D_rank"].notna()] if dcol == "D_rank" else S
        m, d = fit(dd, ycol, ["pct0", "logtot", "logrev"], dcol)
        b, se, pv = record("secondary", ycol, dcol, "C2", m, len(d))
        p(f"  {lab:<24}: n={len(d)} tau={b:+.4f} (s.e. {se:.4f}, p={pv:.3f})")
    m, d = fit(S[S["f_derby"] == False], "dY_A_1019", ["pct0", "logtot", "logrev"], "D_gross_z")
    b, se, pv = record("secondary", "dY_A_1019", "D_gross_z", "C2|no Derby", m, len(d))
    p(f"  {'gross z -> dY_A 2010-19 noDerby':<24}: n={len(d)} tau={b:+.4f} (s.e. {se:.4f}, p={pv:.3f})")

    # ---------------- S2 ----------------
    p("\n[S2] 年化双差 [dY(2010-15)/5 - dY(2008-10)/2]（GRILL：原式未年化有量纲错误）")
    S["S2"] = S["dY_A_1015"] / 5 - S["dY_A_0810"] / 2
    m_s2g, d_s2g = fit(S, "S2", ["pct0", "logtot", "logrev"], "D_gross_z")
    b, se, pv = record("S2_annualised", "S2", "D_gross_z", "C2", m_s2g, len(d_s2g))
    p(f"  毛额 z: n={len(d_s2g)} tau={b:+.4f} pp/yr per SD (s.e. {se:.4f}, p={pv:.3f})")
    m_s2n, d_s2n = fit(S, "S2", ["pct0", "logtot", "logrev"], "D_nce_z")
    b, se, pv = record("S2_annualised", "S2", "D_nce_z", "C2", m_s2n, len(d_s2n))
    p(f"  NCE z : n={len(d_s2n)} tau={b:+.4f} pp/yr per SD (s.e. {se:.4f}, p={pv:.3f})")

    # ---------------- pre-trend battery ----------------
    p("\n[PRETREND] 前导安慰剂（纪律：不写 validated；报 MDE）")
    m_pre, d_pre = fit(S, "dY_A_0810", ["pct0"], "D_gross_z")
    b, se, pv = record("pretrend", "dY_A_0810", "D_gross_z", "C1", m_pre, len(d_pre))
    p(f"  dY_A(2008-10) ~ D: n={len(d_pre)} tau={b:+.4f} (s.e. {se:.4f}, p={pv:.3f}); MDE80={Z80*se:.3f} pp/SD")
    for ycol in ("pct_red_A_2008", "pct_red_A_2009"):
        m, d = fit(S, ycol, [], "D_gross_z")
        b, se, pv = record("pretrend", ycol, "D_gross_z", "none", m, len(d))
        p(f"  {ycol} ~ D: n={len(d)} tau={b:+.4f} (s.e. {se:.4f}, p={pv:.3f})")
    S["d_0809"] = S["pct_red_A_2009"] - S["pct_red_A_2008"]
    m, d = fit(S, "d_0809", [], "D_gross_z")
    b, se, pv = record("pretrend", "d_0809", "D_gross_z", "none", m, len(d))
    p(f"  dY_A(2008-09) ~ D: n={len(d)} tau={b:+.4f} (s.e. {se:.4f}, p={pv:.3f})")
    dS = S.dropna(subset=["dY_A_1015", "D_gross_z", "dY_A_0810"])
    X = design(dS, ["pct0", "logtot", "logrev"], "D_gross_z")
    X["pretrend"] = dS["dY_A_0810"]
    ok = X.notna().all(axis=1)
    mm = sm.OLS(dS["dY_A_1015"][ok], X[ok]).fit(cov_type="HC3")
    p(f"  S1+预趋势控制: tau={mm.params['D']:+.3f} (s.e. {mm.bse['D']:.3f}) vs 无条件 {tau_main:+.3f}")
    record("pretrend", "dY_A_1015", "D_gross_z", "C2+pretrend", mm, int(ok.sum()))

    # ---------------- Gini / rank / convergence ----------------
    p("\n[GINI] ruc3 层内跨当局 Gini 贡献（固定样本，数值导数 delta=0.1pp，Σ检验）")

    def gini(x):
        x = np.sort(np.asarray(x, float))
        n = len(x)
        s = x.sum()
        if n < 2 or s <= 0:
            return np.nan
        return 2 * np.sum(np.arange(1, n + 1) * x) / (n * s) - (n + 1) / n

    S["gini_contrib"] = np.nan
    S["rank_chg"] = np.nan
    gact, gpred = [], []

    def gini_contribs(y0, y1, steps=25, delta=1e-4):
        """Path-integral additive decomposition: sum_i c_i = G(y1) - G(y0).
        Central-difference derivative at interior path points (ties are rife: %red is integer)."""
        n = len(y0)
        c = np.zeros(n)
        for s in range(steps):
            t = (s + 0.5) / steps
            yt = y0 + t * (y1 - y0)
            for i in range(n):
                yp = yt.copy()
                ym = yt.copy()
                yp[i] += delta
                ym[i] -= delta
                c[i] += (gini(yp) - gini(ym)) / (2 * delta) * (y1[i] - y0[i]) / steps
        return c

    for ru, idx in S.groupby("ruc3").groups.items():
        g = S.loc[idx].dropna(subset=["pct_red_A_2010", "pct_red_A_2015", "D_gross_z"])
        if len(g) < 5:
            continue
        y0 = g["pct_red_A_2010"].values.astype(float)
        y1 = g["pct_red_A_2015"].values.astype(float)
        G0, G1 = gini(y0), gini(y1)
        if np.isnan(G0) or np.isnan(G1):
            continue
        pred = gini_contribs(y0, y1)
        S.loc[g.index, "gini_contrib"] = pred
        S.loc[g.index, "rank_chg"] = (pd.Series(y1).rank(pct=True).values
                                      - pd.Series(y0).rank(pct=True).values)
        gact.append(G1 - G0)
        gpred.append(pred.sum())
        p(f"  ruc3={ru:<30} n={len(g):3d} Gini {G0:.3f}->{G1:.3f} (dG {G1-G0:+.4f}), "
          f"Sum c_i {pred.sum():+.4f}")
    p(f"  Σ检验: 实际 ΣdG={np.nansum(gact):+.4f} vs 分解 {np.nansum(gpred):+.4f}")
    m_g, d_g = fit(S, "gini_contrib", ["pct0", "logtot", "logrev"], "D_gross_z")
    b, se, pv = record("gini", "gini_contrib", "D_gross_z", "C2", m_g, len(d_g))
    p(f"  Gini 贡献 ~ D: n={len(d_g)} tau={b:+.5f} Gini/SD (s.e. {se:.5f}, p={pv:.3f})")
    m_r, d_r = fit(S, "rank_chg", ["pct0", "logtot", "logrev"], "D_gross_z")
    b, se, pv = record("gini", "rank_chg", "D_gross_z", "C2", m_r, len(d_r))
    p(f"  秩变化 ~ D:  n={len(d_r)} tau={b:+.4f} (s.e. {se:.4f}, p={pv:.3f})")

    p("\n[CONVERGENCE] 收敛残差（前期年化外推 ×2.5；窗内版）")
    dpre = S.dropna(subset=["dY_A_0810", "pct_red_A_2008", "ruc3"])
    Xp = pd.get_dummies(dpre["ruc3"], drop_first=True, dtype=float)
    Xp.insert(0, "pct2008", dpre["pct_red_A_2008"])
    Xp = sm.add_constant(Xp)
    mp = sm.OLS(dpre["dY_A_0810"], Xp).fit(cov_type="HC3")
    S.loc[dpre.index, "conv_resid"] = dpre["dY_A_1015"] - 2.5 * mp.predict(Xp)
    m_cv, d_cv = fit(S, "conv_resid", ["pct0", "logtot", "logrev"], "D_gross_z")
    b, se, pv = record("convergence", "conv_resid", "D_gross_z", "C2", m_cv, len(d_cv))
    p(f"  前期外推残差 ~ D: n={len(d_cv)} tau={b:+.3f} (s.e. {se:.3f}, p={pv:.3f}); "
      f"前期斜率 b={mp.params['pct2008']:+.3f} (p={mp.pvalues['pct2008']:.3f})")
    dw = S.dropna(subset=["dY_A_1015", "pct_red_A_2010", "ruc3"])
    Xw = pd.get_dummies(dw["ruc3"], drop_first=True, dtype=float)
    Xw.insert(0, "pct2010", dw["pct_red_A_2010"])
    Xw = sm.add_constant(Xw)
    mw = sm.OLS(dw["dY_A_1015"], Xw).fit(cov_type="HC3")
    S.loc[dw.index, "conv_resid_w"] = dw["dY_A_1015"] - mw.predict(Xw)
    m_cw, d_cw = fit(S, "conv_resid_w", ["logtot", "logrev"], "D_gross_z")
    b, se, pv = record("convergence", "conv_resid_w", "D_gross_z", "C2-ish", m_cw, len(d_cw))
    p(f"  窗内残差 ~ D:    n={len(d_cw)} tau={b:+.3f} (s.e. {se:.3f}, p={pv:.3f})")

    # ---------------- RI ----------------
    p("\n[RI] 随机化推断（region x ruc3 层内置换，10,000 次，studentised |t|，HC3；每检验独立分层）")

    def make_strata(d):
        """region x ruc3 cells, min 4; small cells merged within region; residual pooled."""
        cel = d["region"].astype(str) + "|" + d["ruc3"].astype(str)
        big, small = [], []
        for cell, idx in d.groupby(cel).groups.items():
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

    def ri_test(df, ycol, dose_col, controls, nperm=NPERM, seed=SEED, extra=None):
        d = df.dropna(subset=[ycol, dose_col]).copy()
        X = design(d, controls, dose_col)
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

    strict_codes = [c for c in A.index
                    if all(pd.notna(condA.loc[c, y]) for y in cyr)
                    and all(pd.notna(bpiv.loc[c, y]) if y in bpiv.columns else False
                            for y in range(2010, 2026))]
    ri_rows = []
    ri_primary_null = None
    for name, df_, ycol, dcol, cs, extra in (
            ("primary_gross", S, "dY_A_1015", "D_gross_z", ["pct0", "logtot", "logrev"], None),
            ("coprimary_nce", S, "dY_A_1015", "D_nce_z", ["pct0", "logtot", "logrev"], None),
            ("coprimary_trunk", S, "dY_A_1015", "D_trunk_z", ["pct0", "logtot", "logrev"], None),
            ("S2_annualised", S, "S2", "D_gross_z", ["pct0", "logtot", "logrev"], None),
            ("pretrend_outcome", S, "dY_A_0810", "D_gross_z", ["pct0"], None),
            ("gini_contrib", S, "gini_contrib", "D_gross_z", ["pct0", "logtot", "logrev"], None),
            ("placebo_futureD", S, "dY_A_1015", "D_nce_z", ["pct0", "logtot", "logrev"], "D_nce_fut_z"),
            ("placebo_preD", S, "dY_A_1015", "D_nce_z", ["pct0", "logtot", "logrev"], "D_nce_pre_z"),
            ("strict77_gross", S[S.index.isin(strict_codes)], "dY_A_1015", "D_gross_z",
             ["pct0", "logtot", "logrev"], None)):
        r = ri_test(df_, ycol, dcol, cs, extra=extra)
        pv = min(max(2 * (1 - spnorm.cdf(abs(r["t"]))), 0.0), 1.0)
        ri_rows.append(dict(test=name, coef=r["b"], se=r["se"], t=r["t"], p_hc3=pv,
                            ri_p=r["ri_p"], nperm=NPERM, n=r["n"], nstrata=r["nstrata"]))
        p(f"  {name:<18}: n={r['n']:3d} strata={r['nstrata']:2d} tau={r['b']:+.4f} "
          f"(s.e. {r['se']:.4f}) t={r['t']:+.2f} HC3 p={pv:.3f}  RI p={r['ri_p']:.3f}")
        if name == "primary_gross":
            ri_primary_null = r["null"]

    # ---------------- placebos ----------------
    p("\n[PLACEBO] 未来剂量 / 前剂量（联合模型，条件于实际剂量）")
    for lab, extra in (("future-dose (2015->19)", "D_nce_fut_z"), ("pre-dose (2009->10)", "D_nce_pre_z")):
        d = S.dropna(subset=["dY_A_1015", "D_nce_z", extra])
        X = design(d, ["pct0", "logtot", "logrev"], "D_nce_z")
        X[extra] = d[extra]
        ok = X.notna().all(axis=1)
        m = sm.OLS(d["dY_A_1015"][ok], X[ok]).fit(cov_type="HC3")
        p(f"  {lab:<24}: n={int(ok.sum())} b={m.params[extra]:+.4f} (s.e. {m.bse[extra]:.4f}, "
          f"p={m.pvalues[extra]:.3f}); 主剂量 {m.params['D']:+.4f} (p={m.pvalues['D']:.3f})")
        results.append(dict(block="placebo_dose", outcome="dY_A_1015", dose=extra, controls="C2+mainNCE",
                            n=int(ok.sum()), coef=m.params[extra], se=m.bse[extra],
                            t=m.params[extra] / m.bse[extra], p=m.pvalues[extra],
                            ci_lo=m.params[extra] - 1.96 * m.bse[extra],
                            ci_hi=m.params[extra] + 1.96 * m.bse[extra], scale="z"))
    m, d = fit(S, "dY_A_1012", ["pct0"], "D_nce_pre_z")
    b, se, pv = record("placebo_timing", "dY_A_1012", "D_nce_pre_z", "C1", m, len(d))
    p(f"  假时点 pre-dose -> dY_A(2010-12): n={len(d)} tau={b:+.4f} (s.e. {se:.4f}, p={pv:.3f})")

    p("\n[PLACEBO-SAMPLE] 主检验（毛额 z, C2）")
    q1, q99 = S["D_gross_z"].quantile([0.01, 0.99])
    variants = [("no London", S[S["f_london"] == False]),
                ("no Derbyshire", S[S["f_derby"] == False]),
                ("strict balanced 77", S[S.index.isin(strict_codes)]),
                ("trim D 1/99", S[(S["D_gross_z"] >= q1) & (S["D_gross_z"] <= q99)])]
    for name, dd in variants:
        if len(dd) < 20:
            continue
        m, dv = fit(dd, "dY_A_1015", ["pct0", "logtot", "logrev"], "D_gross_z")
        b, se, pv = record("sample", "dY_A_1015", "D_gross_z", f"C2|{name}", m, len(dv))
        p(f"  {name:<20}: n={len(dv):3d} tau={b:+.3f} (s.e. {se:.3f}, p={pv:.3f})")
        if name == "strict balanced 77":
            dS77 = dv.dropna(subset=["dY_A_0810"])
            X77 = design(dS77, ["pct0", "logtot", "logrev"], "D_gross_z")
            X77["pretrend"] = dS77["dY_A_0810"]
            ok77 = X77.notna().all(axis=1)
            m77 = sm.OLS(dS77["dY_A_1015"][ok77], X77[ok77]).fit(cov_type="HC3")
            mpre77 = sm.OLS(dS77["dY_A_0810"],
                            sm.add_constant(dS77[["D_gross_z"]])).fit(cov_type="HC3")
            p(f"    + 预趋势控制: tau={m77.params['D']:+.3f} (s.e. {m77.bse['D']:.3f}, "
              f"p={m77.pvalues['D']:.3f}); 该子样本预趋势 dY_0810~D = "
              f"{mpre77.params['D_gross_z']:+.3f} (p={mpre77.pvalues['D_gross_z']:.3f})")
            record("sample", "dY_A_1015", "D_gross_z", "C2+pretrend|strict77", m77, int(ok77.sum()))
    loro = []
    for rg in S["region"].dropna().unique():
        m, dv = fit(S[S["region"] != rg], "dY_A_1015", ["pct0", "logtot", "logrev"], "D_gross_z")
        loro.append((rg, m.params["D"]))
    p(f"  leave-one-region-out 范围 [{min(x[1] for x in loro):+.3f}, {max(x[1] for x in loro):+.3f}]"
      f"（全样本 {tau_main:+.3f}）")
    cooks = m_c2.get_influence().cooks_distance[0]
    top = np.argsort(cooks)[-3:][::-1]
    p("  Cook's D top3: " + ", ".join(f"{d_c2.index[i]}({cooks[i]:.3f})" for i in top))
    mwls = sm.WLS(d_c2["dY_A_1015"], design(d_c2, ["pct0", "logtot", "logrev"], "D_gross_z"),
                  weights=d_c2["miles_2010"]).fit(cov_type="HC3")
    record("sample", "dY_A_1015", "D_gross_z", "C2|WLS miles", mwls, int(mwls.nobs))
    p(f"  lane-mile WLS: tau={mwls.params['D']:+.3f} (s.e. {mwls.bse['D']:.3f})")

    m, d = fit(S, "dY_U_1015", ["pct0", "logtot", "logrev"], "D_gross_z")
    b, se, pv = record("placebo_U", "dY_U_1015", "D_gross_z", "C2", m, len(d))
    p(f"\n[PLACEBO-U] U 路诊断（不同调查技术，预期衰减）: n={len(d)} tau={b:+.3f} (s.e. {se:.3f}, p={pv:.3f})")

    p("\n[DUAL] 收入+资本双剂量（资本可能是中介而非混淆）")
    d = S.dropna(subset=["dY_A_1015", "D_nce_z", "D_cap_z"])
    X = design(d, ["pct0", "logtot", "logrev"], "D_nce_z")
    X["D_cap"] = d["D_cap_z"]
    ok = X.notna().all(axis=1)
    mdual = sm.OLS(d["dY_A_1015"][ok], X[ok]).fit(cov_type="HC3")
    p(f"  n={int(ok.sum())} 收入 z={mdual.params['D']:+.3f} (s.e. {mdual.bse['D']:.3f}, "
      f"p={mdual.pvalues['D']:.3f}); 资本 z={mdual.params['D_cap']:+.3f} "
      f"(s.e. {mdual.bse['D_cap']:.3f}, p={mdual.pvalues['D_cap']:.3f})")
    p(f"  [diag] corr(D_nce_z, D_cap_z)={np.corrcoef(d['D_nce_z'], d['D_cap_z'])[0,1]:+.3f}; "
      f"cond(X)={np.linalg.cond(X[ok].values):.1f}")

    # ---------------- stacked endpoints (clustered SE) ----------------
    p("\n[STACK] 端点堆叠（2010->13/15/19），按当局聚类 SE")
    A["dY_1013"] = (condA[2013].reindex(A.index) - A["pct_red_A_2010"]
                    if 2013 in condA.columns else np.nan)
    S["dY_1013"] = A.loc[S.index, "dY_1013"]
    def slog(x):
        return np.log(x) if (pd.notna(x) and x > 0) else np.nan
    st = []
    for c in S.index:
        for ey, ycol in ((2013, "dY_1013"), (2015, "dY_A_1015"), (2019, "dY_A_1019")):
            if pd.notna(S.loc[c, ycol]) and pd.notna(S.loc[c, "D_gross_z"]):
                st.append(dict(ONS=c, endpoint=ey, y=S.loc[c, ycol],
                               Dm=S.loc[c, "D_gross_z"], Dm15=S.loc[c, "D_gross_z"] * (ey == 2015),
                               Dm19=S.loc[c, "D_gross_z"] * (ey == 2019),
                               pct0=S.loc[c, "pct_red_A_2010"],
                               logtot=slog(S.loc[c, "base_spend_lm"]),
                               logrev=slog(S.loc[c, "base_rev_lm"]),
                               e15=float(ey == 2015), e19=float(ey == 2019)))
    st = pd.DataFrame(st).dropna()
    Xst = sm.add_constant(st[["Dm", "Dm15", "Dm19", "pct0", "logtot", "logrev", "e15", "e19"]])
    mst = sm.OLS(st["y"], Xst).fit(cov_type="cluster", cov_kwds={"groups": st["ONS"]})
    p(f"  n_obs={int(mst.nobs)}（{st['ONS'].nunique()} 当局）: D(2013)={mst.params['Dm']:+.3f} "
      f"(p={mst.pvalues['Dm']:.3f}); D(2015)={mst.params['Dm']+mst.params['Dm15']:+.3f} "
      f"(incr p={mst.pvalues['Dm15']:.3f}); D(2019)={mst.params['Dm']+mst.params['Dm19']:+.3f} "
      f"(incr p={mst.pvalues['Dm19']:.3f})")

    # ---------------- event study ----------------
    p("\n[S3] 事件研究 FYE2008-2019（LA FE + 年 FE，剂量×年交互，ref=2010，按当局聚类）")
    years = list(range(2008, 2020))
    recs = []
    for c in S.index:
        for y in years:
            if y in condA.columns and pd.notna(condA.loc[c, y]):
                recs.append((c, y, condA.loc[c, y]))
    L = pd.DataFrame(recs, columns=["ONS", "FYE", "y"]).merge(
        S[["D_gross_z", "region", "ruc3"]], left_on="ONS", right_index=True, how="left")
    cnt = L.groupby("ONS")["FYE"].count()
    L = L[L["ONS"].isin(cnt[cnt == len(years)].index)].reset_index(drop=True)
    ONSv = L["ONS"].values
    FYv = L["FYE"].values
    p(f"  平衡面板 {L['ONS'].nunique()} 当局 × {len(years)} 年 = {len(L)} obs")
    ks = [y for y in years if y != 2010]
    Y = L["y"].values.astype(float)

    def demean2(M):
        M = M - pd.DataFrame(M).groupby(ONSv).transform("mean").values
        M = M - pd.DataFrame(M).groupby(FYv).transform("mean").values
        M = M - pd.DataFrame(M).groupby(ONSv).transform("mean").values
        return np.atleast_2d(M.T).T if M.ndim == 1 else M

    def make_Z(Dmap):
        return np.column_stack([Dmap.reindex(L["ONS"]).values * (FYv == y) for y in ks])

    Yd = np.asarray(demean2(Y.reshape(-1, 1)), float).ravel()
    Zd = demean2(make_Z(S["D_gross_z"]))
    Xd = np.column_stack([np.ones(len(Yd)), Zd])
    bd = np.linalg.lstsq(Xd, Yd, rcond=None)[0]
    ed = Yd - Xd @ bd
    bread = np.linalg.pinv(Xd.T @ Xd)
    clusters = np.unique(ONSv)
    cidx = {g: np.where(ONSv == g)[0] for g in clusters}
    meat = np.zeros((Xd.shape[1], Xd.shape[1]))
    for g in clusters:
        sg = Xd[cidx[g]].T @ ed[cidx[g]]
        meat += np.outer(sg, sg)
    Vd = bread @ meat @ bread
    sed = np.sqrt(np.diag(Vd))
    es_rows = [dict(event_time=y - 2010, coef=bd[1 + j], se=sed[1 + j]) for j, y in enumerate(ks)]
    for r in es_rows:
        p(f"   et={r['event_time']:+3d}: {r['coef']:+8.3f} (s.e. {r['se']:.3f})")
    lead_j = [j for j, y in enumerate(ks) if y in (2008, 2009)]
    bl = bd[1 + np.array(lead_j)]
    Vl = Vd[np.ix_(1 + np.array(lead_j), 1 + np.array(lead_j))]
    wald = float(bl @ np.linalg.pinv(Vl) @ bl)
    p_wald = 1 - spchi2.cdf(wald, df=2)
    p(f"  前导联合 Wald={wald:.2f} (p={p_wald:.3f}); max|delta_lead|={np.max(np.abs(bl)):.3f}")

    groups_lab_es = make_strata(S)
    groups_pos = [np.array([S.index.get_loc(l) for l in g]) for g in groups_lab_es]
    assert set(np.concatenate(groups_pos)) == set(range(len(S)))
    p(f"  事件研究 RI 分层 {len(groups_pos)} 层（n: {sorted(len(g) for g in groups_pos)}）")
    rng = np.random.default_rng(SEED)
    D0 = S["D_gross_z"].values.copy()
    null_lead = np.empty(NPERM)
    for it in range(NPERM):
        Dp = D0.copy()
        for g in groups_pos:
            if len(g) >= 2:
                Dp[g] = rng.permutation(Dp[g])
        Zp = demean2(make_Z(pd.Series(Dp, index=S.index)))
        Xp = np.column_stack([np.ones(len(Yd)), Zp])
        bp = np.linalg.lstsq(Xp, Yd, rcond=None)[0]
        ep = Yd - Xp @ bp
        br_ = np.linalg.pinv(Xp.T @ Xp)
        me = np.zeros((Xp.shape[1], Xp.shape[1]))
        for g in clusters:
            sg = Xp[cidx[g]].T @ ep[cidx[g]]
            me += np.outer(sg, sg)
        Vp = br_ @ me @ br_
        Vlp = Vp[np.ix_(1 + np.array(lead_j), 1 + np.array(lead_j))]
        blp = bp[1 + np.array(lead_j)]
        null_lead[it] = np.max(np.abs(blp / np.sqrt(np.diag(Vlp))))
    t_obs = float(np.max(np.abs(bl / np.sqrt(np.diag(Vl)))))
    ri_p_lead = (1 + np.sum(null_lead >= t_obs)) / (1 + NPERM)
    p(f"  RI max|t_lead|（{NPERM} 次）: t_obs={t_obs:.2f}, RI p={ri_p_lead:.3f}")

    p(f"  wild cluster bootstrap（Webb 6 点, {NBOOT} 次）")
    res_r = Yd.copy()  # restricted = intercept only
    fit_r = np.full(len(Yd), Yd.mean())
    webb = np.array([-np.sqrt(1.5), -1.0, -np.sqrt(0.5), np.sqrt(0.5), 1.0, np.sqrt(1.5)])
    rng2 = np.random.default_rng(SEED + 1)
    null_wb = np.empty(NBOOT)
    for it in range(NBOOT):
        w = rng2.choice(webb, size=len(clusters))
        wmap = dict(zip(clusters, w))
        ystar = fit_r + (Yd - fit_r) * np.array([wmap[g] for g in ONSv])
        ys = np.asarray(demean2(ystar.reshape(-1, 1)), float).ravel()
        bp = np.linalg.lstsq(Xd, ys, rcond=None)[0]
        ep = ys - Xd @ bp
        me = np.zeros((Xd.shape[1], Xd.shape[1]))
        for g in clusters:
            sg = Xd[cidx[g]].T @ ep[cidx[g]]
            me += np.outer(sg, sg)
        Vp = bread @ me @ bread
        Vlp = Vp[np.ix_(1 + np.array(lead_j), 1 + np.array(lead_j))]
        blp = bp[1 + np.array(lead_j)]
        null_wb[it] = float(blp @ np.linalg.pinv(Vlp) @ blp)
    p_wb = (1 + np.sum(null_wb >= wald)) / (1 + NBOOT)
    p(f"  wild bootstrap Wald p={p_wb:.3f}")

    # ---------------- spec curve ----------------
    p("\n[SPEC CURVE] 3 剂量族 × 3 结局 × 4 控制集")
    sc = []
    for dcol in ("D_nce_z", "D_gross_z", "D_tot_z"):
        for ycol in ("dY_A_1015", "dY_BC_1015", "gini_contrib"):
            for cn, cs in (("C1", ["pct0"]), ("C2", ["pct0", "logtot", "logrev"]),
                           ("C3", ["pct0", "logtot", "logrev", "imd"]),
                           ("C4", ["pct0", "logtot", "logrev", "geo"])):
                try:
                    m, dv = fit(S, ycol, cs, dcol)
                    sc.append(dict(dose=dcol, outcome=ycol, controls=cn, n=len(dv),
                                   coef=m.params["D"], se=m.bse["D"],
                                   p=m.pvalues["D"]))
                except Exception:
                    continue
    scdf = pd.DataFrame(sc)
    p(f"  {len(scdf)} 规格; |p<0.05| {100*(scdf['p'] < 0.05).mean():.0f}%; tau 中位 "
      f"{scdf['coef'].median():+.4f}, 范围 [{scdf['coef'].min():+.3f}, {scdf['coef'].max():+.3f}]")
    for k, v in scdf.groupby("outcome"):
        p(f"   {k}: med {v['coef'].median():+.4f}, sig {100*(v['p']<0.05).mean():.0f}%, n_spec {len(v)}")
    scdf.to_csv(os.path.join(OUTD, "uk_austerity_speccurve.csv"), index=False)

    # ---------------- inclusion ----------------
    p("\n[INCLUSION] 主样本纳入的预测（150 状况宇宙内）")
    inc = pd.DataFrame(index=A.index)
    inc["inmain"] = A.index.isin(S.index).astype(float)
    inc["pct0"] = A["pct_red_A_2010"]
    inc["logmiles"] = np.log(A["miles_2010"])
    inc["inc"] = A["inc_mean"]
    inc["D"] = A["D_nce"]
    inc = inc.loc[A["D_nce"].notna()].dropna(subset=["pct0", "logmiles", "D"])
    Xi = (inc[["pct0", "logmiles", "inc", "D"]]
          - inc[["pct0", "logmiles", "inc", "D"]].mean()) / inc[["pct0", "logmiles", "inc", "D"]].std()
    Xi = Xi.fillna(0)
    Xi = sm.add_constant(Xi)
    try:
        ml = sm.Logit(inc["inmain"], Xi).fit(disp=0)
        p(f"  logit n={len(inc)}: " + ", ".join(f"{k}={v:+.3f}(p={ml.pvalues[k]:.2f})"
                                                for k, v in ml.params.items() if k != "const"))
    except Exception as e:
        p(f"  logit 失败: {e}")

    # ---------------- calibration ----------------
    p("\n[CALIBRATION] brief 只读校准复现（未调整收入 NCE 长差分；控制 %red_2010 与基线支出；HC1）")
    dcal = S.dropna(subset=["dY_A_1015", "D_nce", "pct_red_A_2010", "base_spend_lm"])
    Xc = sm.add_constant(pd.DataFrame({"D_nce": dcal["D_nce"], "pct0": dcal["pct_red_A_2010"],
                                       "logbase": np.log(dcal["base_spend_lm"])}))
    mcal = sm.OLS(dcal["dY_A_1015"], Xc).fit(cov_type="HC1")
    p(f"  tau={mcal.params['D_nce']:+.4f} pp per £1k/lane-mile (HC1 s.e. {mcal.bse['D_nce']:.4f}); "
      f"n={int(mcal.nobs)}   [brief: -0.03 (0.05); GRILL: +0.02 (0.06)]")

    # ---------------- MDE / equivalence ----------------
    p("\n[MDE/EQUIV]（预指定等效界 ±0.5 pp/SD）")
    mabs, dabs = fit(S, "dY_A_1015", ["pct0", "logtot", "logrev"], "D_gross")
    record("mde", "dY_A_1015", "D_gross", "C2", mabs, len(dabs), scale="£k/lm")
    p(f"  绝对毛额剂量: tau={mabs.params['D']:+.4f} pp per £1k/lane-mile (s.e. {mabs.bse['D']:.4f}); "
      f"MDE80={Z80*mabs.bse['D']:.3f}  （brief 0.15–0.16）")
    mabs_nce, dabs_nce = fit(S, "dY_A_1015", ["pct0", "logtot", "logrev"], "D_nce")
    p(f"  绝对 NCE 剂量: tau={mabs_nce.params['D']:+.4f} (s.e. {mabs_nce.bse['D']:.4f}); "
      f"MDE80={Z80*mabs_nce.bse['D']:.3f}")
    lo90, hi90 = tau_main - 1.645 * se_main, tau_main + 1.645 * se_main
    eq = (lo90 > -0.5) and (hi90 < 0.5)
    p(f"  主检验: 95%CI [{tau_main-1.96*se_main:+.3f},{tau_main+1.96*se_main:+.3f}]; "
      f"90%CI [{lo90:+.3f},{hi90:+.3f}]; TOST ±0.5: {'EQUIVALENT' if eq else 'NOT established'}; "
      f"含0: {'yes' if tau_main-1.96*se_main <= 0 <= tau_main+1.96*se_main else 'no'}")
    p(f"  MDE80(主, pp/SD)={Z80*se_main:.3f}; 等价 Δβ 口径: 1 £k/lane-mile = 0.1 pp of β")

    # ---------------- write ----------------
    A.to_csv(os.path.join(OUTD, "uk_austerity_authority.csv"), index=True)
    L["D_gross_z"] = L["ONS"].map(S["D_gross_z"])
    L.to_csv(os.path.join(OUTD, "uk_austerity_long.csv"), index=False)
    pd.DataFrame(results).to_csv(os.path.join(OUTD, "uk_austerity_results.csv"), index=False)
    pd.DataFrame(ri_rows).to_csv(os.path.join(OUTD, "uk_austerity_ri.csv"), index=False)
    pd.DataFrame({"null_abs_t": ri_primary_null}).to_csv(
        os.path.join(OUTD, "uk_austerity_ri_null_primary.csv"), index=False)
    pd.DataFrame(es_rows).to_csv(os.path.join(OUTD, "uk_austerity_eventstudy.csv"), index=False)
    pd.DataFrame({"null_wald_lead": null_wb}).to_csv(
        os.path.join(OUTD, "uk_austerity_boot_leads.csv"), index=False)

    p("\n[ANCHORS] brief 验收断言")
    for a, b in (
            ("FYE2009 £423,323k", "见 [RO2] FYE2009 行"),
            ("funnel 163/150/136/116/77/81", f"{len(budget_raw)}/{len(cond_univ)}/{f3}/{f4}/{bal_strict}/{bal_cond}"),
            ("收入 −17.7%", f"{100*(rev15/rev10-1):+.1f}%"),
            ("资本 +60.8%", f"{100*(cap15/cap10-1):+.1f}% (NOT reproducible; see report)"),
            ("D SD 2.93", f"gross {S['D_gross'].std(ddof=1):.2f} / nce {S['D_nce'].std(ddof=1):.2f}"),
            ("MDE 0.15–0.16 pp/£1k", f"{Z80*mabs.bse['D']:.3f}"),
            ("预趋势 MDE ≈0.5 pp/SD", f"{Z80*m_pre.bse['D']:.3f}"),
            ("校准 tau -0.03(0.05)", f"{mcal.params['D_nce']:+.3f}({mcal.bse['D_nce']:.3f})")):
        p(f"  {a:<34} -> {b}")

    with open(os.path.join(OUTD, "uk_austerity_out.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(out_lines))
    p(f"\n[DONE] {OUTD}")


if __name__ == "__main__":
    try:
        main()
    finally:
        try:
            with open(os.path.join(OUTD, "uk_austerity_out.txt"), "w", encoding="utf-8") as f:
                f.write("\n".join(out_lines))
        except Exception:
            pass

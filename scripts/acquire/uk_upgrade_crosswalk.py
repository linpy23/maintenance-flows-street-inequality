# -*- coding: utf-8 -*-
"""Freeze an authority crosswalk for the England austerity panel.

Maps, for every English authority appearing in the 2010-11 settlement tables
or the RA 2010-11 individual LA data:
    DCLG settlement R-code  <->  DCLG RA E-code  <->  ONS GSS code  <->  name

GSS source (frozen reference also written next to the crosswalk):
  - lower-tier LADs: the ONS 'Local Authority Districts (December 2011) GB
    BFE' feature service attributes (LAD11CD/LAD11NM) — the nearest official
    Dec-2010/Dec-2011 names-and-codes product that exists (no standalone
    LAD names-and-codes file for 2010/2011 is published any more).
  - shire counties: ONS LTLA17-UTLA17 lookup (UTLA17CD/NM, E10 codes).

Matching cascade: normalised exact name -> documented override -> source
rules. Police, fire and other non-LAD bodies are flagged, never forced.

Run with: python -I uk_upgrade_crosswalk.py
"""
import csv
import json
import os
import re
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
import site  # noqa: E402
sys.path.append(site.getusersitepackages())
import xlrd  # noqa: E402

BASE = os.path.join(
    os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')),
    "data", "raw", "uk")
OUT = os.path.join(BASE, "crosswalk")

# documented name overrides (source name -> GSS name)
OVERRIDE = {
    "Bedford Unitary": "Bedford",
    "City of Bristol": "Bristol, City of",
    "City of Derby": "Derby",
    "City of Kingston upon Hull": "Kingston upon Hull, City of",
    "City of Leicester": "Leicester",
    "City of Nottingham": "Nottingham",
    "City of Peterborough": "Peterborough",
    "City of Plymouth": "Plymouth",
    "City of Portsmouth": "Portsmouth",
    "City of Southampton": "Southampton",
    "City of Stoke-on-Trent": "Stoke-on-Trent",
    "City of Westminster": "Westminster",
    "City of Wolverhampton District": "Wolverhampton",
    "County of Herefordshire": "Herefordshire, County of",
    "Durham County": "County Durham",
    "The City of Brighton & Hove": "Brighton and Hove",
    "The Medway Towns UA": "Medway",
    "Medway Towns UA": "Medway",
    "Greater London Authority": "GLA",
    "GLA - all functions": "GLA",
    "Durham": "County Durham",
    "Durham UA": "County Durham",
    "Derby City UA": "Derby",
    "Leicester City UA": "Leicester",
    "City of Nottingham UA": "Nottingham",
}

GLA_CODE = "E61000001"


def norm(s):
    s = s.upper().replace("&", "AND")
    s = re.sub(r"\s*,\s*", " ", s)
    for suf in (" CITY OF", " COUNTY OF", " ROYAL BOROUGH OF",
                " LONDON BOROUGH OF", " UA", " BOROUGH", " DISTRICT",
                " COUNCIL", " THE"):
        s = s.replace(suf, "")
    s = re.sub(r"[^A-Z0-9 ]", "", s)
    return re.sub(r"\s+", " ", s).strip()


def load_gss():
    """Return gss rows: (code, name, type) for England lower-tier + counties."""
    rows = {}
    raw = json.load(open(os.path.join(BASE, "centroids",
                                      "lad_dec2011_gb_bfe_centroids_raw.json"),
                        encoding="utf-8"))
    for ft in raw["features"]:
        a = ft["attributes"]
        cd = a.get("LAD11CD") or a.get("lad11cd")
        nm = a.get("LAD11NM") or a.get("lad11nm")
        if cd.startswith(("E06", "E07", "E08", "E09")):
            typ = {"E06": "unitary", "E07": "district", "E08": "met_district",
                   "E09": "london_borough"}[cd[:3]]
            rows[cd] = (cd, nm, typ)
    lk = json.load(open(os.path.join(BASE, "centroids",
                                     "LTLA17_UTLA17_EW_LU_lookup.json"),
                       encoding="utf-8"))
    for ft in lk.get("features", []):
        a = ft["attributes"]
        ucd = a.get("UTLA17CD")
        unm = a.get("UTLA17NM")
        if ucd and ucd.startswith("E10") and ucd not in rows:
            rows[ucd] = (ucd, unm, "county")
    return rows


def load_settlement():
    sh = xlrd.open_workbook(os.path.join(BASE, "formula_grant", "settlement_tables",
                                         "brkdwn1011.xls")).sheet_by_index(0)
    out = []
    for r in range(6, sh.nrows):
        code = str(sh.cell_value(r, 0)).strip()
        nm = str(sh.cell_value(r, 1)).strip()
        fg = sh.cell_value(r, 13)
        if (nm and nm != "England" and isinstance(fg, float)
                and re.match(r"^R\d+$", code) and "GOR" not in nm):
            if (code, nm) not in out:  # source table repeats the GLA row
                out.append((code, nm))
    return out


def load_ra():
    sh = xlrd.open_workbook(os.path.join(BASE, "formula_grant", "1934015.xls"))\
        .sheet_by_name("RA LA Data 2010-11 (1)")
    out = []
    for r in range(9, sh.nrows):
        code = str(sh.cell_value(r, 0)).strip()
        if code.startswith("E"):
            out.append((code, str(sh.cell_value(r, 1)).strip(),
                        str(sh.cell_value(r, 3)).strip()))
    return out


def classify_nonlad(name):
    n = name.lower()
    if "police" in n:
        return "police_authority"
    if "fire" in n:
        return "fire_authority"
    if "gla" in n or "greater london authority" in n:
        return "gla"
    return "other_body"


def match(name, by_norm):
    """Return (code,name,typ,method) or (None,...,reason)."""
    key = OVERRIDE.get(name, name)
    if key == "GLA":
        return (GLA_CODE, "Greater London Authority", "gla", "manual_gla")
    hit = by_norm.get(norm(key))
    if hit:
        method = "name_override" if name in OVERRIDE else "name_exact"
        return hit + (method,)
    if "GOR" in name:
        return None
    return None


def main():
    os.makedirs(OUT, exist_ok=True)
    gss = load_gss()
    # uniqueness of normalised names across the GSS universe
    by_norm, dup = {}, []
    for cd, (c, n, t) in gss.items():
        k = norm(n)
        if k in by_norm and by_norm[k][0] != c:
            dup.append((k, by_norm[k], (c, n, t)))
        by_norm[k] = (c, n, t)
    assert not dup, f"ambiguous normalised names: {dup}"
    print(f"GSS universe: {len(gss)} England codes "
          f"({sum(1 for x in gss.values() if x[2] == 'county')} counties + "
          f"{sum(1 for x in gss.values() if x[2] != 'county')} lower-tier)")

    # frozen reference file
    ref = os.path.join(OUT, "ons_lad_dec2011_gss_names_codes_england.csv")
    with open(ref, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["gss_code", "gss_name", "type",
                    "source"])
        src_lt = "ONS LAD Dec-2011 GB BFE feature service attributes"
        src_ct = "ONS LTLA17-UTLA17 lookup (UTLA17CD/NM)"
        for cd in sorted(gss):
            c, n, t = gss[cd]
            w.writerow([c, n, t, src_ct if t == "county" else src_lt])
    print("frozen reference:", ref)

    st = load_settlement()
    ra = load_ra()
    print(f"settlement authorities (R-codes, GOR excluded): {len(st)}; "
          f"RA authorities: {len(ra)}")

    rowsinfo = []  # merged records keyed by gss code, else by norm name

    def slot(code_key, name_key):
        for rec in rowsinfo:
            if code_key and rec["gss_code"] == code_key:
                return rec
            if not code_key and rec["gss_code"] is None and rec["key"] == name_key:
                return rec
        rec = {"key": name_key, "gss_code": code_key, "gss_name": "",
               "gss_type": "", "settlement_rcode": "", "name_settlement": "",
               "ra_ecode": "", "name_ra": "", "ra_class": "",
               "matched": False, "match_method": "", "note": ""}
        rowsinfo.append(rec)
        return rec

    st_unmatched = []
    for rcode, name in st:
        m = match(name, by_norm)
        if m:
            code, gname, typ, method = m
            rec = slot(code, norm(name))
            rec.update(gss_code=code, gss_name=gname, gss_type=typ,
                       matched=True, match_method=method,
                       settlement_rcode=rcode, name_settlement=name)
        else:
            reason = classify_nonlad(name)
            rec = slot(None, norm(name))
            rec.update(settlement_rcode=rcode, name_settlement=name,
                       matched=False, match_method="none",
                       note=reason)
            st_unmatched.append((rcode, name, reason))

    ra_unmatched = []
    for ecode, name, cls in ra:
        m = match(name, by_norm)
        if m:
            code, gname, typ, method = m
            rec = slot(code, norm(name))
            existed = rec["matched"]
            if not existed:
                rec.update(gss_code=code, gss_name=gname, gss_type=typ,
                           matched=True, match_method=method)
            rec.update(ra_ecode=ecode, name_ra=name, ra_class=cls)
            if existed and rec["match_method"] != method:
                rec["match_method"] = rec["match_method"] + "+" + method
        else:
            reason = classify_nonlad(name)
            rec = slot(None, norm(name))
            rec.update(ra_ecode=ecode, name_ra=name, ra_class=cls,
                       matched=False, match_method="none", note=reason)
            ra_unmatched.append((ecode, name, cls, reason))

    out = os.path.join(OUT, "authority_crosswalk.csv")
    cols = ["gss_code", "gss_name", "gss_type", "settlement_rcode",
            "name_settlement", "ra_ecode", "name_ra", "ra_class",
            "matched", "match_method", "note"]
    with open(out, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for rec in sorted(rowsinfo, key=lambda x: (x["gss_code"] or "Z", x["key"])):
            w.writerow({k: rec[k] for k in cols})
    print("crosswalk:", out, "rows:", len(rowsinfo))

    # ---- verification statistics ----
    st_total, st_ok = len(st), len(st) - len(st_unmatched)
    ra_total, ra_ok = len(ra), len(ra) - len(ra_unmatched)
    both = sum(1 for x in rowsinfo if x["settlement_rcode"] and x["ra_ecode"])
    amb = sum(1 for x in rowsinfo if x["matched"] and
              sum(1 for y in rowsinfo if y["gss_code"] == x["gss_code"]
                  and x["gss_code"]) > 1)
    from collections import Counter as _C
    print(f"settlement: {st_ok}/{st_total} matched to exactly one GSS; "
          f"unmatched {len(st_unmatched)}; reasons: "
          f"{dict(_C(x[2] for x in st_unmatched))}")
    for x in st_unmatched:
        print("   ST miss:", x[0], x[1][:50], "|", x[2])
    print(f"RA: {ra_ok}/{ra_total} matched to exactly one GSS; "
          f"unmatched {len(ra_unmatched)}")
    from collections import Counter
    print("   RA unmatched by reason:", dict(Counter(x[3] for x in ra_unmatched)))
    for x in ra_unmatched[:40]:
        print("   RA miss:", x[0], x[1][:45], "|", x[2], "|", x[3])
    print("settlement+RA merged (both codes present):", both)
    print("ambiguity violations:", amb)

    ids = [x["gss_code"] for x in rowsinfo if x["gss_code"]]
    print("distinct GSS codes in crosswalk:", len(set(ids)))


if __name__ == "__main__":
    main()

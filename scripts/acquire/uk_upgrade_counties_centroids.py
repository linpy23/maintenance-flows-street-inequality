# -*- coding: utf-8 -*-
"""Add England county-council centroids to the ONS-derived LAD centroid set.

The ONS 'Local Authority Districts (December 2011) GB BFE' boundary product
covers lower-tier districts only (E06/E07/E08/E09); the 27 shire county
councils (E10) used in the austerity panel have no polygon there. This script
derives population-weighted centroids for the counties:

  centroid(county) = SUM_d pop_d * centroid(d) / SUM_d pop_d

over the county's constituent districts d, using
  - district centroids from the ONS LAD Dec-2011 BFE service (returnCentroid),
  - district populations from the IMD2010 mid-2008 LSOA denominators joined
    to the IMD2010 LSOA file's POST-2009 LA names,
  - the ONS LTLA17-to-UTLA17 lookup (feature service) for district->county.

Inputs (already downloaded): data/raw/uk/centroids/derived_LAD2011_GB_centroids_
wgs84.csv, lad_dec2011_gb_bfe_centroids_raw.json; data/raw/uk/imd2010/1871702_
*.csv and 1981232_*.xls. Output: centroids/derived_England_LAD2011_plus_counties
_centroids_wgs84.csv plus the raw LTLA17-UTLA17 lookup JSON.

Run with: python -I uk_upgrade_counties_centroids.py
"""
import csv
import json
import os
import re
import subprocess
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
import site  # noqa: E402
sys.path.append(site.getusersitepackages())
import xlrd  # noqa: E402

BASE = os.path.join(
    os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')),
    "data", "raw", "uk")
CEN = os.path.join(BASE, "centroids")
IMD = os.path.join(BASE, "imd2010")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) uk-upgrade/1.0"
SVC = ("https://services1.arcgis.com/ESMARspQHYMw9BZ9/arcgis/rest/services/"
       "LTLA17_UTLA17_EW_LU_45a46a5b8c3c47a6b84418d88aa1626c/FeatureServer/0")

# IMD POST-2009 LA names that do not normalise onto the ONS LAD name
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
    "Isles of Scilly": "Isles of Scilly",
    "The City of Brighton & Hove": "Brighton and Hove",
}


def norm(s):
    s = s.upper().replace("&", "AND")
    s = re.sub(r"\s*,\s*", " ", s)
    for suf in (" CITY OF", " COUNTY OF", " ROYAL BOROUGH OF",
                " LONDON BOROUGH OF", " UA", " BOROUGH", " DISTRICT",
                " COUNCIL", " THE"):
        s = s.replace(suf, "")
    s = re.sub(r"[^A-Z0-9 ]", "", s)
    return re.sub(r"\s+", " ", s).strip()


def fetch_lookup():
    dest = os.path.join(CEN, "LTLA17_UTLA17_EW_LU_lookup.json")
    if not os.path.exists(dest):
        url = SVC + "/query?where=1%3D1&outFields=*&f=json&resultRecordCount=2000"
        subprocess.run(["curl", "-sS", "-A", UA, "--max-time", "120",
                        "-o", dest, url], check=True)
    d = json.load(open(dest, encoding="utf-8"))
    feats = d.get("features", [])
    rows = []
    for ft in feats:
        a = ft["attributes"]
        rows.append((a.get("LTLA17CD"), a.get("LTLA17NM"),
                     a.get("UTLA17CD"), a.get("UTLA17NM")))
    print(f"LTLA17->UTLA17 lookup rows: {len(rows)}")
    return rows


def main():
    # district centroids (true names from the raw service JSON)
    raw = json.load(open(os.path.join(CEN, "lad_dec2011_gb_bfe_centroids_raw.json"),
                        encoding="utf-8"))
    dis = {}
    for ft in raw["features"]:
        a, c = ft["attributes"], ft["centroid"]
        cd = a.get("LAD11CD") or a.get("lad11cd")
        nm = a.get("LAD11NM") or a.get("lad11nm")
        if cd.startswith(("E06", "E07", "E08", "E09")):
            dis[cd] = (nm, c["x"], c["y"])
    print("England lower-tier districts with centroids:", len(dis))

    # district populations from IMD2010 denominators x IMD LSOA geography
    den = {}
    sh = xlrd.open_workbook(os.path.join(IMD, "1981232_population_denominators_mid2008.xls"))\
        .sheet_by_name("Mid_2008")
    for r in range(1, sh.nrows):
        code = str(sh.cell_value(r, 0)).strip()
        try:
            den[code] = float(sh.cell_value(r, 1))
        except (TypeError, ValueError):
            pass
    lsoa_area = {}
    with open(os.path.join(IMD, "1871702_all_domains_all_subdomains_supplementary.csv"),
              encoding="utf-8", errors="replace") as f:
        for row in csv.DictReader(f):
            lsoa_area[row["LSOA CODE"]] = row["POST 2009 LA NAME"]
    pop = {}
    for lsoa, area in lsoa_area.items():
        p = den.get(lsoa)
        if p is not None:
            pop[area] = pop.get(area, 0.0) + p
    print("district areas with mid-2008 population:", len(pop))

    # name -> LAD11CD for the 326 districts
    by_norm = {norm(nm): cd for cd, (nm, _, _) in dis.items()}
    name2cd = {}
    for area in pop:
        key = area if area in OVERRIDE else None
        target = OVERRIDE.get(area, area)
        cd = by_norm.get(norm(target))
        if cd:
            name2cd[area] = cd
    miss = sorted(set(pop) - set(name2cd))
    print(f"IMD areas matched to LAD11 codes: {len(name2cd)}/{len(pop)}; misses={miss}")

    # district -> county via LTLA17 lookup
    lookup = fetch_lookup()
    utla = {r[0]: (r[2], r[3]) for r in lookup if r[0]}
    county = {}
    for area, cd in name2cd.items():
        u = utla.get(cd)
        if not u or not u[0]:
            continue
        ucd, unm = u
        if ucd.startswith("E10") and ucd != cd:  # shire county, not unitary
            w = pop[area]
            lon, lat = dis[cd][1], dis[cd][2]
            acc = county.setdefault(ucd, [unm, 0.0, 0.0, 0.0])
            acc[1] += w
            acc[2] += w * lon
            acc[3] += w * lat
    print("counties derived:", len(county))

    out = os.path.join(CEN, "derived_England_LAD2011_plus_counties_centroids_wgs84.csv")
    with open(out, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["code", "name", "longitude", "latitude", "level", "method"])
        for cd in sorted(dis):
            nm, lon, lat = dis[cd]
            lvl = {"E06": "unitary", "E07": "district", "E08": "met_district",
                   "E09": "london_borough"}[cd[:3]]
            w.writerow([cd, nm, f"{lon:.6f}", f"{lat:.6f}", lvl,
                        "ons_lad_dec2011_bfe_returnCentroid"])
        for cd in sorted(county):
            nm, wsum, lons, lats = county[cd]
            w.writerow([cd, nm, f"{lons / wsum:.6f}", f"{lats / wsum:.6f}",
                        "county_derived",
                        "pop_weighted_mean_of_2011_district_centroids_mid2008_pop"])
    print("written:", out)
    for cd in sorted(county):
        nm, wsum, lons, lats = county[cd]
        print(f"  {cd} {nm}: lon={lons / wsum:.3f} lat={lats / wsum:.3f} pop={wsum:,.0f}")


if __name__ == "__main__":
    main()

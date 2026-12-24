# -*- coding: utf-8 -*-
"""UK upgrade batch: four public datasets for the England 2010 austerity study.

Datasets and destinations under data/raw/uk/:
  1. formula_grant/  -- Revenue Account (RA) Budget 2010-11, individual local
     authority data (MHCLG/DCLG, revised 30 June 2011), plus the national RA
     budget tables and (optional) specific-grants budget. Source pages on
     gov.uk (statistics pages, 2010-2011 releases).
  2. imd2010/        -- English Indices of Deprivation 2010: local authority
     district summaries, all-domains LSOA CSV, population denominators
     (mid-2008), and the full indices-and-domains zip. Source page on gov.uk.
  3. centroids/      -- LAD centroids for Conley spatial standard errors.
     No standalone ONS LAD centroid product exists on the Open Geography
     Portal (checked live portal, ArcGIS Hub/catalog, CKAN, Wayback), so the
     centroids are derived from the ONS-published Local Authority Districts
     (December 2011) GB BFE boundary service via the ArcGIS REST
     `returnCentroid` parameter (outSR=4326). Raw JSON response and service
     metadata are stored alongside the derived CSV.
  4. rdc_archive/    -- DfT Road Condition Statistics tables of the 2011
     vintage (coverage 2006/07-2009/10), recovered from the Internet Archive
     copies of the old dft.gov.uk pages. These extend the FYE2008-FYE2026
     series already held in data/raw/uk/rdc/.

Network: direct requests first; automatic fallback to the local proxy
http://127.0.0.1:7897. Wayback (archive.org) requests use the proxy first.
Files are written unchanged with their original names; a _download_report.json
(size, sha256, URL, status) is written next to each dataset.
"""
import hashlib
import json
import os
import subprocess
import sys
import time

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

BASE = os.path.join(
    os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')),
    "data", "raw", "uk")
PROXY = "http://127.0.0.1:7897"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) uk-upgrade/1.0"

GOV = "https://assets.publishing.service.gov.uk"
WB = "https://web.archive.org/web"

# (dataset_dir, relative_dest, url, prefer_proxy)
TASKS = [
    # ---- 1. formula grant (RA 2010-11 budget, individual LA data) ----
    ("formula_grant", "1934015.xls",
     GOV + "/media/5a75921640f0b6360e4751ef/1934015.xls", False),
    ("formula_grant", "1934018.xls",
     GOV + "/media/5a78be42440f0b63247699d25/1934018.xls", False),
    ("formula_grant", "1846296_table3_financing_since_2004-05.xls",
     GOV + "/media/5a79beaae5274a18ba50e821/1846296.xls", False),
    ("formula_grant", "1846308_annexA_RA10_summary.xls",
     GOV + "/media/5a79874840f0b642860d8d43/1846308.xls", False),
    # DCLG Local Government Finance Settlement 2010/11 tables (Wayback copies
    # of www.local.communities.gov.uk/finance/1011/, October 2010 captures)
    ("formula_grant", "settlement_tables/grant1011_page_20101012.html",
     WB + "/20101012113746id_/http://www.local.communities.gov.uk/finance/1011/grant.htm", True),
    ("formula_grant", "settlement_tables/tabs1011_page_20101019.html",
     WB + "/20101019161309id_/http://www.local.communities.gov.uk/finance/1011/tabs1011.htm", True),
    ("formula_grant", "settlement_tables/brkdwn1011.xls",
     WB + "/20101019161308id_/http://www.local.communities.gov.uk/finance/1011/brkdwn1011.xls", True),
    ("formula_grant", "settlement_tables/keytab1.xls",
     WB + "/20101019161245id_/http://www.local.communities.gov.uk/finance/1011/keytab1.xls", True),
    ("formula_grant", "settlement_tables/keytab2.xls",
     WB + "/20101019id_/http://www.local.communities.gov.uk/finance/1011/keytab2.xls", True),
    ("formula_grant", "settlement_tables/keytab3.xls",
     WB + "/20101019id_/http://www.local.communities.gov.uk/finance/1011/keytab3.xls", True),
    ("formula_grant", "settlement_tables/head1011.xls",
     WB + "/20101019161259id_/http://www.local.communities.gov.uk/finance/1011/head1011.xls", True),
    ("formula_grant", "settlement_tables/chng1011.xls",
     WB + "/20101019161301id_/http://www.local.communities.gov.uk/finance/1011/chng1011.xls", True),

    # ---- 2. English Indices of Deprivation 2010 ----
    ("imd2010", "1871689_local_authority_summaries.xls",
     GOV + "/media/5a79949aed915d0422069858/1871689.xls", False),
    ("imd2010", "1871702_all_domains_all_subdomains_supplementary.csv",
     GOV + "/media/5a78b02440f0b62b22cbbfe9/1871702.csv", False),
    ("imd2010", "1981232_population_denominators_mid2008.xls",
     GOV + "/media/5a78e5fced915d07d35b34cd/1981232.xls", False),
    ("imd2010", "1871807_indices_and_domains.zip",
     GOV + "/media/5a79d0b840f0b670a8025a0b/1871807.zip", False),
    ("imd2010", "1981199_county_summaries.xls",
     GOV + "/media/5a78a35b40f0b63247698f99/1981199.xls", False),

    # ---- 1b. Final settlement 2015-16, per-authority funding (follow-up) ----
    ("formula_grant_2015_16", "Breakdown_of_Settlement_funding_assessment.xls",
     GOV + "/media/5a818d5d40f0b62302697ec8/Breakdown_of_Settlement_funding_assessment.xls", False),
    ("formula_grant_2015_16", "Settlement_funding_assessment_calculation_model.xls",
     GOV + "/media/5a8180eb40f0b62302697a9f/Settlement_funding_assessment_calculation_model.xls", False),
    ("formula_grant_2015_16", "Spending_Power_2015-16_Supporting_Information_FINAL.xlsx",
     GOV + "/media/5a807949e5274a2e87dba03a/Spending_Power_2015-16_Supporting_Information_FINAL.xlsx", False),
    ("formula_grant_2015_16", "Key_Information_for_Local_Authorities.xlsx",
     GOV + "/media/5a8012efe5274a2e8ab4e083/Key_Information_for_Local_Authorities.xlsx", False),
    ("formula_grant_2015_16", "Derivation_of_RSG_-_PRINT_VERSION.xlsx",
     GOV + "/media/5a7f891ded915d74e622b0ea/Derivation_of_RSG_-_PRINT_VERSION.xlsx", False),
    ("formula_grant_2015_16", "Spending_Power_per_Dwelling.xlsx",
     GOV + "/media/5a80a7e5ed915d74e33fba9f/Spending_Power_per_Dwelling.xlsx", False),
    ("formula_grant_2015_16", "Local_Government_Finance_Report_England_2015-16_HC1013.pdf",
     GOV + "/media/5a81b9a9ed915d74e6233cf5/46781_HC_1013_accessible.pdf", False),

    # ---- 4. DfT RDC tables, 2011 vintage (Wayback copies of dft.gov.uk) ----
    ("rdc_archive", "condition_page_20110130.html",
     WB + "/20110130191749id_/http://www.dft.gov.uk/pgr/statistics/datatablespublications/roads/condition/", True),
    ("rdc_archive", "localauthorityroads/rdc0101.xls",
     WB + "/20110504071041id_/http://www.dft.gov.uk/pgr/statistics/datatablespublications/roads/condition/localauthorityroads/rdc0101.xls", True),
    ("rdc_archive", "localauthorityroads/rdc0102.xls",
     WB + "/20110504002158id_/http://www.dft.gov.uk/pgr/statistics/datatablespublications/roads/condition/localauthorityroads/rdc0102.xls", True),
    ("rdc_archive", "localauthorityroads/rdc0103.xls",
     WB + "/20110504002159id_/http://www.dft.gov.uk/pgr/statistics/datatablespublications/roads/condition/localauthorityroads/rdc0103.xls", True),
    ("rdc_archive", "localauthorityroads/rdc0104.xls",
     WB + "/20110504002200id_/http://www.dft.gov.uk/pgr/statistics/datatablespublications/roads/condition/localauthorityroads/rdc0104.xls", True),
    ("rdc_archive", "localauthorityroads/rdc0105.xls",
     WB + "/20110504071042id_/http://www.dft.gov.uk/pgr/statistics/datatablespublications/roads/condition/localauthorityroads/rdc0105.xls", True),
    ("rdc_archive", "localauthorityroads/rdc0106.xls",
     WB + "/20110504071007id_/http://www.dft.gov.uk/pgr/statistics/datatablespublications/roads/condition/localauthorityroads/rdc0106.xls", True),
    ("rdc_archive", "localauthorityroads/rdc0107.xls",
     WB + "/20110504071008id_/http://www.dft.gov.uk/pgr/statistics/datatablespublications/roads/condition/localauthorityroads/rdc0107.xls", True),
    ("rdc_archive", "localauthorityroads/rdc0120.xls",
     WB + "/20110504071009id_/http://www.dft.gov.uk/pgr/statistics/datatablespublications/roads/condition/localauthorityroads/rdc0120.xls", True),
    ("rdc_archive", "localauthorityroads/rdc0130.xls",
     WB + "/20110504071011id_/http://www.dft.gov.uk/pgr/statistics/datatablespublications/roads/condition/localauthorityroads/rdc0130.xls", True),
    ("rdc_archive", "localauthorityroads/rdc0131.xls",
     WB + "/20110504002201id_/http://www.dft.gov.uk/pgr/statistics/datatablespublications/roads/condition/localauthorityroads/rdc0131.xls", True),
    ("rdc_archive", "localauthorityroads/rdc0140.xls",
     WB + "/20110504071043id_/http://www.dft.gov.uk/pgr/statistics/datatablespublications/roads/condition/localauthorityroads/rdc0140.xls", True),
    ("rdc_archive", "trunkroads/rdc0201.xls",
     WB + "/20110504071044id_/http://www.dft.gov.uk/pgr/statistics/datatablespublications/roads/condition/trunkroads/rdc0201.xls", True),
    ("rdc_archive", "trunkroads/rdc0210.xls",
     WB + "/20110504071046id_/http://www.dft.gov.uk/pgr/statistics/datatablespublications/roads/condition/trunkroads/rdc0210.xls", True),
    ("rdc_archive", "expenditure/rdc0310.xls",
     WB + "/20110504071054id_/http://www.dft.gov.uk/pgr/statistics/datatablespublications/roads/condition/expenditure/rdc0310.xls", True),
    ("rdc_archive", "expenditure/rdc0320.xls",
     WB + "/20110504071055id_/http://www.dft.gov.uk/pgr/statistics/datatablespublications/roads/condition/expenditure/rdc0320.xls", True),
    ("rdc_archive", "factors/rdc0301.xls",
     WB + "/20110504071047id_/http://www.dft.gov.uk/pgr/statistics/datatablespublications/roads/condition/factors/rdc0301.xls", True),
    ("rdc_archive", "technical/roadconditionsguide.pdf",
     WB + "/20110504071100id_/http://www.dft.gov.uk/pgr/statistics/datatablespublications/roads/condition/technical/roadconditionsguide.pdf", True),
    ("rdc_archive", "technical/roadconditionstechnote.pdf",
     WB + "/20110504071058id_/http://www.dft.gov.uk/pgr/statistics/datatablespublications/roads/condition/technical/roadconditionstechnote.pdf", True),
    ("rdc_archive", "latest/roadconditions2010.pdf",
     WB + "/20110313085230id_/http://www.dft.gov.uk/pgr/statistics/datatablespublications/roads/condition/latest/roadconditions2010.pdf", True),
    ("rdc_archive", "complete/roadcondition.zip",
     WB + "/20110504071027id_/http://www.dft.gov.uk/pgr/statistics/datatablespublications/roads/condition/complete/roadcondition.zip", True),
]

CENTROIDS_SERVICE = ("https://services1.arcgis.com/ESMARspQHYMw9BZ9/arcgis/rest/services/"
                     "Local_Authority_Districts_December_2011_GB_BFE_2022/FeatureServer/0")


def curl_download(url, dest, use_proxy, timeout=180):
    """Download url to dest via curl; returns (ok, http_code, size)."""
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    tmp = dest + ".part"
    cmd = ["curl", "-sS", "-L", "-A", UA, "--max-time", str(timeout),
           "-o", tmp, "-w", "%{http_code}"]
    if use_proxy:
        cmd += ["-x", PROXY]
    cmd.append(url)
    try:
        code = subprocess.run(cmd, capture_output=True, text=True).stdout.strip()
    except Exception:
        return False, "000", 0
    size = os.path.getsize(tmp) if os.path.exists(tmp) else 0
    if code == "200" and size > 500:
        os.replace(tmp, dest)
        return True, code, size
    if os.path.exists(tmp):
        os.remove(tmp)
    return False, code, 0


def fetch(dataset, rel_dest, url, prefer_proxy, tries=4):
    dest = os.path.join(BASE, dataset, *rel_dest.split("/"))
    if os.path.exists(dest) and os.path.getsize(dest) > 500:
        print(f"  SKIP exists {dataset}/{rel_dest}")
        return {"path": dest, "url": url, "ok": True, "size": os.path.getsize(dest),
                "sha256": sha256(dest), "note": "already present"}
    order = [True, False] if prefer_proxy else [False, True]
    last = ("000", 0)
    for i in range(tries):
        for use_proxy in order:
            ok, code, size = curl_download(url, dest, use_proxy)
            if ok:
                print(f"  OK {dataset}/{rel_dest} ({size:,} B, proxy={use_proxy})")
                return {"path": dest, "url": url, "ok": True, "size": size,
                        "sha256": sha256(dest), "proxy_used": use_proxy}
            last = (code, size)
            if code in ("503", "000", "429"):
                time.sleep(6 + 4 * i)  # Wayback throttling / offline flaps
    print(f"  FAIL {dataset}/{rel_dest} http={last[0]}")
    return {"path": dest, "url": url, "ok": False, "http": last[0]}


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fetch_centroids():
    """Query the ONS LAD Dec-2011 GB BFE feature service for centroids."""
    outdir = os.path.join(BASE, "centroids")
    os.makedirs(outdir, exist_ok=True)
    report = []

    # service metadata for provenance
    meta_url = CENTROIDS_SERVICE + "?f=json"
    meta_dest = os.path.join(outdir, "service_metadata_lad_dec2011_gb_bfe.json")
    ok, code, size = curl_download(meta_url, meta_dest, False, timeout=90)
    report.append({"path": meta_dest, "url": meta_url, "ok": ok,
                   "size": os.path.getsize(meta_dest) if ok else 0,
                   "sha256": sha256(meta_dest) if ok else ""})

    # features with centroids (page through)
    feats, offset, page = [], 0, 1000
    while True:
        q = (f"{CENTROIDS_SERVICE}/query?where=1%3D1&outFields=LAD11CD,LAD11NM"
             f"&returnGeometry=false&returnCentroid=true&outSR=4326&f=json"
             f"&resultOffset={offset}&resultRecordCount={page}")
        tmp = os.path.join(outdir, f"_page_{offset}.json")
        ok, code, size = curl_download(q, tmp, False, timeout=120)
        if not ok:
            print(f"  FAIL centroids page offset={offset} http={code}")
            break
        d = json.load(open(tmp, encoding="utf-8"))
        got = d.get("features", [])
        feats.extend(got)
        os.remove(tmp)
        if len(got) < page:
            break
        offset += page
        time.sleep(1)

    raw = os.path.join(outdir, "lad_dec2011_gb_bfe_centroids_raw.json")
    with open(raw, "w", encoding="utf-8") as f:
        json.dump({"source": CENTROIDS_SERVICE, "retrieved": "2026-11-16",
                   "query": "where=1=1, outFields=LAD11CD,LAD11NM, "
                            "returnGeometry=false, returnCentroid=true, outSR=4326",
                   "features": feats}, f, ensure_ascii=False)
    report.append({"path": raw, "url": CENTROIDS_SERVICE + "/query", "ok": len(feats) > 0,
                   "size": os.path.getsize(raw), "sha256": sha256(raw),
                   "n_features": len(feats)})

    def att(ft, key):
        a = ft["attributes"]
        return a.get(key, a.get(key.lower(), ""))

    csv_path = os.path.join(outdir, "derived_LAD2011_GB_centroids_wgs84.csv")
    with open(csv_path, "w", encoding="utf-8", newline="") as f:
        f.write("LAD11CD,LAD11NM,longitude,latitude\n")
        for ft in sorted(feats, key=lambda x: att(x, "LAD11CD")):
            c = ft["centroid"]
            name = str(att(ft, "LAD11NM")).replace(",", " ")
            f.write(f"{att(ft, 'LAD11CD')},{name},{c['x']:.6f},{c['y']:.6f}\n")
    report.append({"path": csv_path, "url": "derived from " + CENTROIDS_SERVICE,
                   "ok": len(feats) > 0, "size": os.path.getsize(csv_path),
                   "sha256": sha256(csv_path), "n_features": len(feats)})
    print(f"  centroids: {len(feats)} features -> {csv_path}")
    return report


def main():
    results = {}
    for dataset, rel_dest, url, prefer_proxy in TASKS:
        r = fetch(dataset, rel_dest, url, prefer_proxy)
        results.setdefault(dataset, []).append(r)
    results["centroids"] = fetch_centroids()

    for dataset, items in results.items():
        rep = os.path.join(BASE, dataset, "_download_report.json")
        os.makedirs(os.path.dirname(rep), exist_ok=True)
        with open(rep, "w", encoding="utf-8") as f:
            json.dump({"retrieved": "2026-11-16", "items": items}, f,
                      ensure_ascii=False, indent=2)
        ok = sum(1 for x in items if x.get("ok"))
        print(f"{dataset}: {ok}/{len(items)} ok")


if __name__ == "__main__":
    main()

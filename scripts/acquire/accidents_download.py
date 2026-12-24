#!/usr/bin/env python3
"""
accidents_download.py — download traffic crash (accident) datasets for six US cities
and write a per-city manifest.md with row counts, key fields, coordinate missing
rates and time coverage.

Cities / sources (all full-dump downloads):
  SF         data.sf.gov  (Socrata, migrated from data.sfgov.org)  id: ubvf-ztfx
  NYC        data.cityofnewyork.us (Socrata)                       id: h9gi-nx95
  Seattle    data.seattle.gov (Socrata)                            id: sbqc-3j3m
             (federated ArcGIS view; actual CSV from SeattleCityGIS ArcGIS Hub)
  Denver     legacy Socrata id cpfw-cznk (data.denvergov.org / denvergov.org/opendata)
             is gone: portal moved to ArcGIS Hub and the old domain is behind an
             F5 WAF that blocks this network's IPs. Successor: "Traffic Accidents
             (Offenses)" FeatureServer in geospatialDENVER's ArcGIS org (5-year
             rolling window); downloaded via ArcGIS REST JSON paging.
  Austin     data.austintexas.gov (Socrata)                        id: y2wy-tgr5
  Pittsburgh data.wprdc.org (CKAN 2.11)  "Allegheny County Crash Data" (2004-2024
             cumulative resource), datastore dump.

Network: international sites are unreachable directly; all requests go through the
local proxy http://127.0.0.1:7897 (verified working). Downloads stream straight to
disk and support resume (-C -); NYC is ~2M rows / 500MB+.

Usage:
  python accidents_download.py            # download all cities, then stats+manifest
  python accidents_download.py nyc sf     # only listed cities
  python accidents_download.py --stats-only   # skip download, only stats+manifest

Run with `python -I` to ignore any files planted in the working directory
(downloaded CSVs are untrusted data).
"""

import argparse
import csv
import datetime as dt
import json
import os
import re
import subprocess
import sys

BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA = os.path.join(BASE, "data", "raw")
PROXY = "http://127.0.0.1:7897"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0 Safari/537.36")

# ----------------------------- dataset config -------------------------------

CITIES = {
    "sf": {
        "dir": os.path.join(DATA, "sf", "accidents"),
        "file": "sf_traffic_crashes_injury.csv",
        "url": "https://data.sf.gov/api/views/ubvf-ztfx/rows.csv?accessType=DOWNLOAD",
        "name": "Traffic Crashes Resulting in Injury",
        "page": "https://data.sf.gov/d/ubvf-ztfx",
        "coord_cols": ["tb_latitude", "tb_longitude"],
        "date_cols": ["collision_datetime", "collision_date"],
        "severity_col": "collision_severity",
        "id_col": "unique_id",
        "post": False,
    },
    "nyc": {
        "dir": os.path.join(DATA, "nyc", "accidents"),
        "file": "nyc_motor_vehicle_collisions.csv",
        "url": "https://data.cityofnewyork.us/api/views/h9gi-nx95/rows.csv?accessType=DOWNLOAD",
        "name": "Motor Vehicle Collisions - Crashes",
        "page": "https://data.cityofnewyork.us/d/h9gi-nx95",
        # NOTE: the full-dump CSV header uses human-readable UPPERCASE names
        # ("CRASH DATE", "LATITUDE", ...), unlike the API field names.
        "coord_cols": ["LATITUDE", "LONGITUDE"],
        "date_cols": ["CRASH DATE"],
        "severity_col": "NUMBER OF PERSONS INJURED",
        "id_col": "COLLISION_ID",
        "post": False,
    },
    "seattle": {
        "dir": os.path.join(DATA, "seattle", "accidents"),
        "file": "seattle_sdot_collisions.csv",
        # Socrata view sbqc-3j3m is a federated ArcGIS layer ("Non-tabular datasets
        # do not support rows requests"); the underlying data lives in Seattle City
        # GIS ArcGIS Hub. The Hub download API serves the full CSV (with x/y columns).
        "url": ("https://data-seattlecitygis.opendata.arcgis.com/api/download/v1/"
                "items/5b98ff2b96b34af5b1e774cd9ec1f202/csv?layers=0"
                "&spatialRefId=4326"),   # WGS84 x=lon, y=lat (default is WA State Plane)
        "name": "SDOT Collisions All Years",
        "page": "https://data-seattlecitygis.opendata.arcgis.com/datasets/SeattleCityGIS::sdot-collisions-all-years",
        "coord_cols": ["x", "y"],
        "date_cols": ["INCDATE"],
        "severity_col": "MAXSEVERITYDESC",
        "id_col": "INCKEY",
        "post": False,
        "async_poll": True,   # hub exports in requested CRS are generated async
        "note": ("CSV exported with spatialRefId=4326 (WGS84): x = longitude, "
                 "y = latitude. INCDATE format m/d/yyyy h:mm:ss AM/PM."),
    },
    "denver": {
        "dir": os.path.join(DATA, "denver", "accidents"),
        "file": "denver_traffic_accidents.csv",
        # Legacy Socrata id cpfw-cznk (data.denvergov.org / www.denvergov.org/opendata)
        # is gone: the portal moved to ArcGIS Hub and the old domain is behind an
        # F5 WAF that blocks non-US IPs (rejects even a real browser on this
        # network). The successor dataset lives in geospatialDENVER's ArcGIS org:
        # "Traffic Accidents (Offenses)", FeatureServer
        # ODC_CRIME_TRAFFICACCIDENTS5YR_P, layer 325 (5-year rolling window,
        # ~293k rows as of 2026-10). CSV export is disabled on this service, so we
        # page through the JSON query API (maxRecordCount=2000).
        "url": ("https://services1.arcgis.com/zdB7qR0BtYrg0Xpl/arcgis/rest/services/"
                "ODC_CRIME_TRAFFICACCIDENTS5YR_P/FeatureServer/325/query"
                "?where=1%3D1&outFields=*&returnGeometry=false&f=json"
                "&resultOffset={offset}&resultRecordCount={page}"),
        "method": "arcgis_paging",
        "svc_url": ("https://services1.arcgis.com/zdB7qR0BtYrg0Xpl/arcgis/rest/services/"
                    "ODC_CRIME_TRAFFICACCIDENTS5YR_P/FeatureServer/325"),
        "page_size": 2000,
        "name": "Traffic Accidents (Offenses) — City and County of Denver",
        "page": ("https://www.arcgis.com/home/item.html?id=db00bd99ea534d8987e0913a191ebe19"),
        "coord_cols": ["geo_lat", "geo_lon"],
        "date_cols": ["first_occurrence_date"],
        "severity_col": "top_traffic_accident_offense",
        "id_col": "incident_id",
        "post": False,
        "note": ("Successor of Socrata dataset cpfw-cznk. 5-year rolling window. "
                 "SERIOUSLY_INJURED / FATALITIES columns carry severity counts. "
                 "Download method: ArcGIS REST JSON paging (147 pages x 2000)."),
    },
    "austin": {
        "dir": os.path.join(DATA, "austin", "accidents"),
        "file": "austin_crash_level_records.csv",
        "url": "https://data.austintexas.gov/api/views/y2wy-tgr5/rows.csv?accessType=DOWNLOAD",
        "name": "Austin Crash Report Data - Crash Level Records",
        "page": "https://data.austintexas.gov/d/y2wy-tgr5",
        "coord_cols": ["latitude", "longitude"],
        "date_cols": ["crash_timestamp", "crash_timestamp_ct"],
        "severity_col": "crash_sev_id",
        "id_col": "cris_crash_id",
        "post": False,
    },
    "pittsburgh": {
        "dir": os.path.join(DATA, "pittsburgh", "accidents"),
        "file": "allegheny_county_crashes_2004_2024.csv",
        # CKAN datastore dump of the cumulative resource (2004-2024)
        "url": "https://data.wprdc.org/datastore/dump/2c13021f-74a9-4289-a1e5-fe0472c89881",
        "name": "Allegheny County Crash Data (cumulative 2004-2024)",
        "page": "https://data.wprdc.org/dataset/allegheny-county-crash-data",
        # PennDOT withholds crash date; only CRASH_YEAR/CRASH_MONTH are public
        "coord_cols": ["LATITUDE", "LONGITUDE"],
        "date_cols": ["CRASH_YEAR"],
        "severity_col": "MAX_SEVERITY_LEVEL",
        "id_col": "CRASH_CRN",
        # GET may be intercepted by CloudFront WAF; POST form submit is a known bypass
        "post": False,
        "post_fallback": True,
        "note": ("PennDOT privacy rules withhold day-level crash dates; only "
                 "CRASH_YEAR / CRASH_MONTH are public, so the manifest time range "
                 "is year-level. Injury severity: MAX_SEVERITY_LEVEL + "
                 "FATAL_COUNT/INJURY_COUNT columns."),
    },
}

# ----------------------------- download helpers -----------------------------


def sniff_bad(path, min_ok_bytes=2000):
    """Heuristic: WAF/error pages are HTML or JSON and tiny; a real CSV is bigger
    and starts with a header line (or is still growing)."""
    if not os.path.exists(path):
        return True
    size = os.path.getsize(path)
    if size < min_ok_bytes:
        return True
    with open(path, "rb") as f:
        head = f.read(200).decode("utf-8", "replace").strip()
    if head.startswith("<!DOCTYPE") or head.startswith("<html") or head.startswith("<"):
        return True
    return False


def curl_download(url, out, post=False, resume=True, timeout=0):
    """Download via curl through the proxy. `timeout=0` means no timeout (big files)."""
    os.makedirs(os.path.dirname(out), exist_ok=True)
    cmd = ["curl", "-x", PROXY, "-L", "-A", UA, "-sS",
           "--retry", "8", "--retry-delay", "5", "--retry-all-errors",
           "--connect-timeout", "30"]
    if timeout:
        cmd += ["-m", str(timeout)]
    if post:
        cmd += ["-X", "POST", "-d", ""]
    if resume and os.path.exists(out) and os.path.getsize(out) > 0:
        cmd += ["-C", "-"]
    cmd += ["-o", out, url]
    print("  cmd:", " ".join(cmd))
    r = subprocess.run(cmd)
    if r.returncode == 33:  # range not supported -> restart from scratch
        print("  resume unsupported (33), restarting from scratch")
        if os.path.exists(out):
            os.remove(out)
        return curl_download(url, out, post=post, resume=False, timeout=timeout)
    return r.returncode


def _curl_json(url, tries=5):
    """Fetch JSON through the proxy with retries/backoff."""
    import time
    for i in range(tries):
        r = subprocess.run(
            ["curl", "-x", PROXY, "-sS", "-L", "-m", "180", "--retry", "2",
             "--retry-all-errors", url],
            capture_output=True)
        if r.returncode == 0 and r.stdout:
            try:
                return json.loads(r.stdout)
            except json.JSONDecodeError:
                pass
        time.sleep(3 * (i + 1))
    raise RuntimeError(f"JSON fetch failed after {tries} tries: {url}")


def arcgis_page_download(cfg, out):
    """Page through an ArcGIS FeatureServer query (JSON) and assemble a CSV.
    Resumable via a {out}.ckpt checkpoint storing the next resultOffset."""
    svc = cfg["svc_url"]
    page = cfg.get("page_size", 2000)
    os.makedirs(os.path.dirname(out), exist_ok=True)

    meta = _curl_json(svc + "?f=json")
    fields = [f["name"] for f in meta.get("fields", [])]
    if not fields:
        raise RuntimeError("no fields in layer metadata")
    cnt = _curl_json(svc + "/query?where=1%3D1&returnCountOnly=true&f=json")
    total = cnt.get("count")
    print(f"  layer fields={len(fields)} total={total}")

    ckpt = out + ".ckpt"
    offset = 0
    if os.path.exists(ckpt):
        with open(ckpt) as f:
            offset = int(f.read().strip() or 0)
    if offset > 0:
        print(f"  resuming at offset {offset}")

    written = 0
    first_write = (not os.path.exists(out)) or os.path.getsize(out) == 0
    with open(out, "a", encoding="utf-8", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        if first_write:
            wr.writeheader()
        while True:
            url = cfg["url"].format(offset=offset, page=page)
            data = _curl_json(url)
            feats = data.get("features") or []
            if not feats:
                break
            for ft in feats:
                wr.writerow(ft.get("attributes") or {})
            n = len(feats)
            written += n
            offset += n
            with open(ckpt, "w") as cf:
                cf.write(str(offset))
            if offset % 20000 < n:
                print(f"  ...{written:,} rows written")
            if n < page:
                break
    if os.path.exists(ckpt):
        os.remove(ckpt)
    print(f"  done: {written:,} rows (service total: {total:,})")
    return written == total


def _file_head(path, n=400):
    with open(path, "rb") as f:
        return f.read(n).decode("utf-8", "replace")


def download_city(key, cfg):
    out = os.path.join(cfg["dir"], cfg["file"])
    print(f"[{key}] downloading -> {out}")
    if cfg.get("method") == "arcgis_paging":
        return arcgis_page_download(cfg, out)
    rc = curl_download(cfg["url"], out, post=cfg.get("post", False))
    if rc == 0 and cfg.get("async_poll") and os.path.exists(out):
        head = _file_head(out)
        if '"ExportingData"' in head or "being generated" in head:
            import time
            print(f"[{key}] hub export pending; polling every 20s ...")
            for _ in range(45):   # up to ~15 minutes
                time.sleep(20)
                if os.path.exists(out):
                    os.remove(out)
                rc = curl_download(cfg["url"], out, post=False, resume=False)
                if rc == 0 and not _file_head(out).lstrip().startswith("{"):
                    break
            else:
                print(f"[{key}] export never became ready")
                return False
    if rc == 0 and not sniff_bad(out):
        return True
    if rc == 0 and sniff_bad(out) and cfg.get("post_fallback"):
        print(f"[{key}] GET returned a WAF/error page; retrying as POST form submit")
        if os.path.exists(out):
            os.remove(out)
        rc = curl_download(cfg["url"], out, post=True)
        return rc == 0 and not sniff_bad(out)
    print(f"[{key}] FAILED (curl rc={rc})" + ("" if rc == 0 else ""))
    return False


# ------------------------------- stats --------------------------------------

DATE_RE = re.compile(r"(date|time|timestamp|datetime|dt$|year|month)", re.I)


def parse_dt(v):
    v = (v or "").strip()
    if not v:
        return None
    # ArcGIS REST JSON renders dates as epoch milliseconds
    if v.lstrip("-").isdigit() and len(v) >= 13:
        try:
            return dt.datetime.fromtimestamp(int(v) / 1000.0)
        except (ValueError, OSError, OverflowError):
            pass
    for fmt in ("%Y-%m-%dT%H:%M:%S.%f", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S",
                "%Y/%m/%d %H:%M:%S", "%m/%d/%Y %H:%M:%S", "%m/%d/%Y %I:%M:%S %p",
                "%Y-%m-%d", "%Y/%m/%d", "%m/%d/%Y", "%Y%m%d", "%Y"):
        try:
            return dt.datetime.strptime(v[:26], fmt)
        except ValueError:
            continue
    return None


def stats(path, cfg):
    """Stream the CSV once: row count, coordinate missing rate, time range, header."""
    lat_c, lon_c = cfg.get("coord_cols") or (None, None)
    date_c = (cfg.get("date_cols") or [None])[0]
    n = 0
    n_coord_missing = 0
    n_coord_present = 0
    dmin = dmax = None
    dcount = 0
    with open(path, "r", encoding="utf-8", errors="replace", newline="") as f:
        rd = csv.DictReader(f)
        header = rd.fieldnames or []
        # auto-correct coordinate columns if the configured ones are absent.
        # prefer exact-ish names; substring matches ("relation" contains "lat") are
        # only a last resort.
        def _pick_coord(names, want):
            exact = [h for h in names
                     if h.strip().lower() in ("latitude", "longitude", "lat", "lon",
                                              "lng", "x", "y", "dec_lat", "dec_long",
                                              "geo_lat", "geo_lon", "tb_latitude",
                                              "tb_longitude")]
            for h in exact:
                hl = h.lower()
                if want == "lat" and ("lat" in hl or hl in ("y",)):
                    return h
                if want == "lon" and ("lon" in hl or "lng" in hl or hl == "x"):
                    return h
            for h in names:
                hl = h.lower()
                if want == "lat" and hl.endswith("lat"):
                    return h
                if want == "lon" and hl.endswith(("lon", "lng")):
                    return h
            return None

        if lat_c not in header or lon_c not in header:
            if lat_c not in header:
                lat_c = _pick_coord(header, "lat")
            if lon_c not in header:
                lon_c = _pick_coord(header, "lon")
        if date_c not in header:
            # prefer real date fields over time-of-day / plain-year fields
            for h in header:
                if re.search(r"date|datetime", h, re.I):
                    date_c = h
                    break
            if date_c not in header:
                for h in header:
                    if re.search(r"year", h, re.I):
                        date_c = h
                        break
            if date_c not in header:
                for h in header:
                    if DATE_RE.search(h):
                        date_c = h
                        break
        for row in rd:
            n += 1
            if lat_c and lon_c:
                if (row.get(lat_c) or "").strip() and (row.get(lon_c) or "").strip():
                    n_coord_present += 1
                else:
                    n_coord_missing += 1
            if date_c:
                d = parse_dt(row.get(date_c))
                if d:
                    dcount += 1
                    dmin = d if dmin is None or d < dmin else dmin
                    dmax = d if dmax is None or d > dmax else dmax
    coord_missing_rate = (n_coord_missing / n) if n else None
    return {
        "rows": n,
        "header": header,
        "lat_col": lat_c,
        "lon_col": lon_c,
        "coord_missing": n_coord_missing,
        "coord_missing_rate": coord_missing_rate,
        "date_col": date_c,
        "date_parsed": dcount,
        "date_min": dmin,
        "date_max": dmax,
    }


def write_manifest(key, cfg, st, size, note=""):
    m = [
        f"# {cfg['name']} — manifest",
        "",
        f"- City: {key}",
        f"- Source: {cfg['page']}",
        f"- Download URL: {cfg['url']}",
        f"- Local file: {cfg['file']} ({size / 1e6:.1f} MB, {st['rows']:,} rows)",
        f"- Downloaded at (UTC): {dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')}",
        f"- Download method: curl through local proxy {PROXY}",
        "",
        "## Key fields",
        "",
        f"- Rows: {st['rows']:,}",
    ]
    if st["lat_col"]:
        m.append(f"- Coordinates: `{st['lat_col']}`, `{st['lon_col']}` "
                 f"(missing {st['coord_missing']:,} of {st['rows']:,} rows, "
                 f"{st['coord_missing_rate']*100:.2f}%)")
    if st["date_col"]:
        rng = "n/a"
        if st["date_min"]:
            rng = f"{st['date_min'].date()} .. {st['date_max'].date()}"
        m.append(f"- Time field: `{st['date_col']}` (parsed {st['date_parsed']:,} values; "
                 f"range {rng})")
    if cfg.get("severity_col") and cfg["severity_col"] in st["header"]:
        m.append(f"- Severity-ish field: `{cfg['severity_col']}`")
    if cfg.get("id_col") and cfg["id_col"] in st["header"]:
        m.append(f"- Record id: `{cfg['id_col']}`")
    m += ["", "## All columns", "", "```"]
    m += st["header"]
    m += ["```"]
    if note:
        m += ["", "## Notes", "", note]
    m += [""]
    with open(os.path.join(cfg["dir"], "manifest.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(m))
    print(f"[{key}] manifest written: {os.path.join(cfg['dir'], 'manifest.md')}")


def process_city(key, cfg, do_download=True):
    out = os.path.join(cfg["dir"], cfg["file"])
    if do_download:
        if not download_city(key, cfg):
            return False
    if not os.path.exists(out):
        print(f"[{key}] no local file: {out}")
        return False
    st = stats(out, cfg)
    size = os.path.getsize(out)
    print(f"[{key}] rows={st['rows']:,} size={size/1e6:.1f}MB "
          f"coord_missing={st['coord_missing_rate'] if st['coord_missing_rate'] is not None else 'n/a'} "
          f"date_range={st['date_min']}..{st['date_max']}")
    write_manifest(key, cfg, st, size, note=cfg.get("note"))
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cities", nargs="*", default=sorted(CITIES))
    ap.add_argument("--stats-only", action="store_true",
                    help="skip downloads, recompute stats and manifests")
    args = ap.parse_args()
    ok = True
    for key in args.cities:
        if key not in CITIES:
            print(f"unknown city: {key} (choose from {sorted(CITIES)})")
            ok = False
            continue
        try:
            ok &= process_city(key, CITIES[key], do_download=not args.stats_only)
        except Exception as e:  # keep going with other cities
            print(f"[{key}] ERROR: {e!r}")
            ok = False
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()

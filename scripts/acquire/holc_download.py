#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Download Mapping Inequality (HOLC redlining) data for six research cities.

Data landing: data/raw/holc/{city}/

Behaviour:
  1. Downloads the OFFICIAL per-city GeoJSON served by the Mapping Inequality
     site (download page: https://dsl.richmond.edu/panorama/redlining/data/;
     the page's "Download spatial data as GeoJSON" button points to
     /panorama/redlining/static/citiesData/{CityID}/geojson.json).
  2. Generates an ESRI shapefile set (.shp/.shx/.dbf/.prj/.cpg) from that
     GeoJSON with pyshp.  NOTE: the 2023 site revamp removed the official
     shapefile downloads (old /static/downloads/shapefile(s)/ paths now
     return the SPA fallback page; only two unrelated cities were ever
     archived by the Wayback Machine), so shapefiles are produced from the
     official GeoJSON with geometry and attributes unchanged, except that
     MultiPolygon features are split into individual Polygon records
     (the shapefile format cannot store multiple outer rings in one record).
  3. Writes manifest.md per city folder (file list, polygon counts, grade
     distribution, fields, CRS, survey extent, source URLs, licence).

Network: direct egress is not available for international sites; requests go
through the local proxy http://127.0.0.1:7897 (override with --proxy).

Usage:
  python scripts/acquire/holc_download.py                # all six cities
  python scripts/acquire/holc_download.py --cities san_francisco,denver
"""

import argparse
import datetime
import io
import json
import os
import sys
import urllib.request
import zipfile

try:
    import shapefile  # pyshp
    HAS_PYSHP = True
except ImportError:  # pragma: no cover
    HAS_PYSHP = False

BASE_URL = "https://dsl.richmond.edu/panorama/redlining"
DOWNLOAD_PAGE = BASE_URL + "/data/"
GEOJSON_URL = BASE_URL + "/static/citiesData/{city_id}/geojson.json"
LICENSE = ("Creative Commons Attribution-NonCommercial-ShareAlike 4.0 "
           "International (CC BY-NC-SA 4.0)")
PROJECT_URL = "https://dsl.richmond.edu/panorama/redlining/"

# WGS84 WKT used for the .prj (GeoJSON coordinates are unprojected lon/lat).
WGS84_PRJ = ('GEOGCS["WGS 84",DATUM["WGS_1984",SPHEROID["WGS 84",6378137,'
             '298.257223563]],PRIMEM["Greenwich",0],UNIT["degree",'
             '0.0174532925199433]]')

# DBF fields written to the shapefile.  "bounds" and "label_coords" are
# nested arrays and remain GeoJSON-only properties.
DBF_FIELDS = [
    ("area_id", "N", 12, 0),
    ("city_id", "N", 12, 0),
    ("grade", "C", 8, 0),
    ("label", "C", 64, 0),
    ("name", "C", 128, 0),
    ("cat_id", "N", 12, 0),
    ("resid", "L", 1, 0),
    ("commercial", "L", 1, 0),
    ("industrial", "L", 1, 0),
    ("fill", "C", 7, 0),
    ("sheets", "N", 12, 0),
    ("area", "N", 18, 9),
]
# DBF field-name length is capped at 10 bytes, so two GeoJSON property
# names are shortened: category_id -> cat_id, residential -> resid.

# category_id -> HOLC category (from the site's citiesData categories.json)
CATEGORY_NAMES = {
    1: "Best (grade A)",
    2: "Still Desirable (grade B)",
    3: "Definitely Declining (grade C)",
    4: "Hazardous (grade D)",
    276: "Industrial and Commercial (ungraded)",
}

CITIES = {
    "san_francisco": {
        "display": "San Francisco, CA",
        "entries": [
            {
                "city_id": "CASanFrancisco1937",
                "name": "San Francisco",
                "state": "CA",
                "year": "1937",
                "bounds": [[37.70801, -122.51085], [37.80868, -122.36268]],
                "coverage": ("1937 HOLC survey of San Francisco. Polygons "
                             "cover the pre-war built-up city: roughly the "
                             "north-eastern urban core from the Richmond / "
                             "Presidio area in the north-west to Bayview and "
                             "Visitation Valley in the south-east "
                             "(about 37.71-37.81N, 122.51-122.36W)."),
            },
        ],
    },
    "new_york_city": {
        "display": "New York City, NY (five borough surveys)",
        "entries": [
            {
                "city_id": "NYBronx1938",
                "name": "Bronx",
                "state": "NY",
                "year": "1938",
                "bounds": [[40.79781, -73.93316], [40.91325, -73.78127]],
                "coverage": ("1938 HOLC survey of the Bronx, covering the "
                             "developed central/western portion of the "
                             "borough (about 40.80-40.91N, "
                             "73.93-73.78W)."),
            },
            {
                "city_id": "NYBrooklyn1938",
                "name": "Brooklyn",
                "state": "NY",
                "year": "1938",
                "bounds": [[40.57099, -74.04091], [40.73925, -73.85664]],
                "coverage": ("1938 HOLC survey of Brooklyn, covering the "
                             "built-up western portion of the borough "
                             "(about 40.57-40.74N, 74.04-73.86W)."),
            },
            {
                "city_id": "NYManhattan1937",
                "name": "Manhattan",
                "state": "NY",
                "year": "1937",
                "bounds": [[40.70047, -74.01769], [40.87872, -73.90724]],
                "coverage": ("1937 HOLC survey of Manhattan, covering most "
                             "of the island except the far southern tip "
                             "(about 40.70-40.88N, 74.02-73.91W)."),
            },
            {
                "city_id": "NYQueens1938",
                "name": "Queens",
                "state": "NY",
                "year": "1938",
                "bounds": [[40.56741, -73.96187], [40.80224, -73.69995]],
                "coverage": ("1938 HOLC survey of Queens, covering the "
                             "developed western/central portion of the "
                             "borough (about 40.57-40.80N, "
                             "73.96-73.70W)."),
            },
            {
                "city_id": "NYStatenIsland1940",
                "name": "Staten Island",
                "state": "NY",
                "year": "1940",
                "bounds": [[40.49942, -74.25518], [40.64851, -74.05675]],
                "coverage": ("1940 HOLC survey of Staten Island, covering "
                             "the north-eastern developed portion of the "
                             "borough (about 40.50-40.65N, "
                             "74.26-74.06W)."),
            },
        ],
    },
    "pittsburgh": {
        "display": "Pittsburgh, PA",
        "entries": [
            {
                "city_id": "PAPittsburgh1937",
                "name": "Pittsburgh",
                "state": "PA",
                "year": "1937",
                "bounds": [[40.35722, -80.23442], [40.60678, -79.8346]],
                "coverage": ("1937 HOLC survey of Pittsburgh, covering the "
                             "city and the immediately adjacent developed "
                             "areas along the rivers (about 40.36-40.61N, "
                             "80.23-79.83W)."),
            },
        ],
    },
    "denver": {
        "display": "Denver, CO",
        "entries": [
            {
                "city_id": "CODenver1938",
                "name": "Denver",
                "state": "CO",
                "year": "1938",
                "bounds": [[39.62952, -105.06225], [39.79111, -104.87626]],
                "coverage": ("1938 HOLC survey of Denver, covering the "
                             "built-up city within roughly the 1938 city "
                             "limits (about 39.63-39.79N, "
                             "105.06-104.88W)."),
            },
        ],
    },
    "seattle": {
        "display": "Seattle, WA",
        "entries": [
            {
                "city_id": "WASeattle1936",
                "name": "Seattle",
                "state": "WA",
                "year": "1936",
                "bounds": [[47.49582, -122.44463], [47.69125, -122.2376]],
                "coverage": ("1936 HOLC survey of Seattle, covering the "
                             "central built-up area of the city between "
                             "Elliott Bay/Puget Sound and Lake Washington "
                             "(about 47.50-47.69N, 122.44-122.24W)."),
            },
        ],
    },
    "austin": {
        "display": "Austin, TX",
        "entries": [
            {
                "city_id": "TXAustin19xx",
                "name": "Austin",
                "state": "TX",
                "year": "19xx (undated)",
                "bounds": [[30.23548, -97.7849], [30.34254, -97.70573]],
                "coverage": ("Undated (19xx) HOLC survey of Austin, "
                             "covering a small central core of the city "
                             "around downtown (about 30.24-30.34N, "
                             "97.78-97.71W). Note: the survey area is much "
                             "smaller than the modern city; most of today's "
                             "Austin was not graded."),
            },
        ],
    },
}


def http_get(url, proxy, timeout=120):
    """GET a URL through the proxy; returns bytes."""
    handlers = []
    if proxy:
        handlers.append(urllib.request.ProxyHandler(
            {"http": proxy, "https": proxy}))
    opener = urllib.request.build_opener(*handlers)
    req = urllib.request.Request(url, headers={"User-Agent": "holc-download/1.0"})
    with opener.open(req, timeout=timeout) as resp:
        return resp.read()


def download_geojson(city_id, city_dir, proxy, overwrite):
    out_path = os.path.join(city_dir, city_id + ".geojson")
    if os.path.exists(out_path) and not overwrite:
        print("  [skip] %s already exists" % out_path)
        return out_path
    url = GEOJSON_URL.format(city_id=city_id)
    data = http_get(url, proxy)
    doc = json.loads(data.decode("utf-8"))
    assert doc.get("type") == "FeatureCollection", (
        "unexpected payload for %s" % city_id)
    with open(out_path, "wb") as f:
        f.write(data)
    print("  [ok] %s  (%d features)" % (out_path, len(doc["features"])))
    return out_path


def geojson_to_shapefile(geojson_path, shp_dir, overwrite):
    """Write .shp/.shx/.dbf/.prj/.cpg for a GeoJSON FeatureCollection."""
    if not HAS_PYSHP:
        print("  [warn] pyshp not installed; skipping shapefile generation")
        return None
    city_id = os.path.basename(geojson_path).rsplit(".", 1)[0]
    out_base = os.path.join(shp_dir, city_id)
    if (os.path.exists(out_base + ".shp") and not overwrite):
        print("  [skip] shapefile for %s already exists" % city_id)
        return out_base, None, None

    with open(geojson_path, encoding="utf-8") as f:
        doc = json.load(f)

    writer = shapefile.Writer(out_base, shapeType=shapefile.POLYGON,
                              encoding="utf-8")
    for name, typ, size, dec in DBF_FIELDS:
        writer.field(name, typ, size, dec)

    n_multipart = 0
    n_records = 0
    for feat in doc["features"]:
        geom = feat["geometry"]
        if geom is None:
            continue
        if geom["type"] == "Polygon":
            parts = [geom["coordinates"]]
        else:
            parts = geom["coordinates"]
            if len(parts) > 1:
                n_multipart += 1
        props = feat["properties"]
        for part in parts:
            # shapefile spec: outer ring clockwise (negative signed area),
            # holes counter-clockwise (positive signed area).
            outer = part[0]
            if _ring_area(outer) > 0:  # GeoJSON outer is CCW; make it CW
                outer = list(reversed(outer))
            holes = [list(reversed(h)) if _ring_area(h) < 0 else list(h)
                     for h in part[1:]]
            writer.poly([outer] + holes)
            writer.record(
                area_id=props.get("area_id"),
                city_id=props.get("city_id"),
                grade=props.get("grade") or "",
                label=props.get("label") or "",
                name=props.get("name") or "",
                cat_id=props.get("category_id"),
                resid=_bool(props.get("residential")),
                commercial=_bool(props.get("commercial")),
                industrial=_bool(props.get("industrial")),
                fill=props.get("fill") or "",
                sheets=props.get("sheets"),
                area=props.get("area"),
            )
            n_records += 1
    writer.close()

    with open(out_base + ".prj", "w", encoding="utf-8") as f:
        f.write(WGS84_PRJ)
    with open(out_base + ".cpg", "w", encoding="utf-8") as f:
        f.write("UTF-8")
    print("  [ok] %s.*  (%d records, %d multipolygon features split)"
          % (out_base, n_records, n_multipart))
    return out_base, n_records, n_multipart


def _bool(v):
    return bool(v) if v is not None else False


def _ring_area(ring):
    """Signed shoelace area; >0 = counter-clockwise (GeoJSON winding)."""
    area = 0.0
    for (x1, y1), (x2, y2) in zip(ring, ring[1:] + [ring[0]]):
        area += x1 * y2 - x2 * y1
    return area / 2.0


def grade_distribution(geojson_path):
    with open(geojson_path, encoding="utf-8") as f:
        doc = json.load(f)
    dist = {"A": 0, "B": 0, "C": 0, "D": 0, "E": 0, "ungraded": 0}
    for feat in doc["features"]:
        g = feat["properties"].get("grade")
        dist[g if g in ("A", "B", "C", "D", "E") else "ungraded"] += 1
    return dist, len(doc["features"])


def write_manifest(city_dir, city_key, cfg, file_rows, now, proxy):
    entries = cfg["entries"]
    lines = []
    w = lines.append
    w("# Manifest: %s" % cfg["display"])
    w("")
    w("## Source")
    w("- Project: Mapping Inequality - Redlining in New Deal America")
    w("  (University of Richmond Digital Scholarship Lab, Virginia Tech, "
      "University of Maryland, Johns Hopkins University)")
    w("- Download page: %s" % DOWNLOAD_PAGE)
    w("- Project page: %s" % PROJECT_URL)
    w("- Per-city GeoJSON URL pattern: %s" % GEOJSON_URL)
    w("- CityID (dirName) rule: state abbreviation + city name + survey "
      "year, non-alphanumeric characters removed (e.g. San Francisco 1937 "
      "-> CASanFrancisco1937; Austin's undated survey -> TXAustin19xx).")
    w("- Shapefile status: the official shapefile downloads were removed "
      "in the 2023 site revamp (legacy /static/downloads/shapefile(s)/ "
      "paths now return the site's SPA fallback page and the Wayback "
      "Machine only ever archived two unrelated cities).  The shapefiles "
      "in this folder were therefore generated from the official GeoJSON "
      "by scripts/acquire/holc_download.py with geometry and attributes unchanged; "
      "MultiPolygon features are split into individual Polygon records "
      "(shapefile format cannot hold multiple outer rings per record).")
    w("- License: %s" % LICENSE)
    w("- Downloaded: %s (local time) / %s (UTC)"
      % (now.astimezone().isoformat(timespec="seconds"),
         now.astimezone(datetime.timezone.utc).isoformat(timespec="seconds")))
    w("- Proxy used: %s" % (proxy or "none"))
    w("")
    w("## Files")
    w("")
    w("| file | format | records/features | size (bytes) |")
    w("|------|--------|------------------|--------------|")
    for row in file_rows:
        w("| %s | %s | %s | %s |" % tuple(row))
    w("")
    for i, e in enumerate(entries, 1):
        w("## %d. %s (%s)" % (i, e["name"], e["city_id"]))
        w("")
        w("- State: %s; survey year: %s" % (e["state"], e["year"]))
        w("- Polygon bounds (survey polygon extent): "
          "SW [%.5f, %.5f] - NE [%.5f, %.5f] (lon, lat)"
          % (e["bounds"][0][1], e["bounds"][0][0],
             e["bounds"][1][1], e["bounds"][1][0]))
        w("- Coverage: %s" % e["coverage"])
        dist, n_feat = grade_distribution(
            os.path.join(city_dir, e["city_id"] + ".geojson"))
        w("- GeoJSON features: %d" % n_feat)
        w("- Grade distribution: A=%d, B=%d, C=%d, D=%d, E=%d, ungraded=%d"
          % (dist["A"], dist["B"], dist["C"], dist["D"], dist["E"],
             dist["ungraded"]))
        w("- Note: grades are per HOLC area (feature).  The shapefile "
          "splits MultiPolygon features into individual polygon records, "
          "so record-level grade counts in the DBF are higher than these "
          "feature counts.")
        w("- Fields (GeoJSON properties): area_id, city_id, grade, fill, "
          "label, name, category_id, sheets, area, bounds, label_coords, "
          "residential, commercial, industrial")
        w("- Fields (shapefile DBF): " + ", ".join(
            f[0] for f in DBF_FIELDS)
          + " (DBF field names are capped at 10 bytes: cat_id = "
            "category_id, resid = residential; bounds and label_coords "
            "are GeoJSON-only)")
        w("- Note on fields: the per-city GeoJSON does not carry the "
          "city/state/category string columns of the site's master "
          "mappinginequality.json; city and state are identified by the "
          "file's CityID and city_id, and category_id maps to: "
          + "; ".join("%d=%s" % kv for kv in CATEGORY_NAMES.items()) + ".")
        w("- CRS: WGS 84 geographic (EPSG:4326), unprojected lon/lat")
        w("- Source URL: %s" % GEOJSON_URL.format(city_id=e["city_id"]))
        w("")
    manifest_path = os.path.join(city_dir, "manifest.md")
    with open(manifest_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print("  [ok] %s" % manifest_path)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root",
                        default=os.path.join(
                            os.path.dirname(os.path.dirname(os.path.dirname(
                                os.path.abspath(__file__)))),
                            "data", "raw", "holc"),
                        help="destination root (default: "
                             "<project>/data/raw/holc)")
    parser.add_argument("--proxy", default=os.environ.get(
        "HOLC_PROXY", "http://127.0.0.1:7897"),
        help="HTTP(S) proxy for international egress "
             "(default: http://127.0.0.1:7897; set HOLC_PROXY to override)")
    parser.add_argument("--cities",
                        help="comma-separated subset, e.g. "
                             "san_francisco,denver")
    parser.add_argument("--overwrite", action="store_true",
                        help="re-download/re-generate existing files")
    args = parser.parse_args(argv)

    if args.cities:
        keys = [k.strip() for k in args.cities.split(",")]
        bad = [k for k in keys if k not in CITIES]
        if bad:
            parser.error("unknown city key(s): %s" % ", ".join(bad))
    else:
        keys = list(CITIES)

    now = datetime.datetime.now()
    for key in keys:
        cfg = CITIES[key]
        city_dir = os.path.join(args.root, key)
        os.makedirs(city_dir, exist_ok=True)
        print("== %s" % cfg["display"])
        file_rows = []
        for e in cfg["entries"]:
            cid = e["city_id"]
            gj = download_geojson(cid, city_dir, args.proxy, args.overwrite)
            shp_dir = os.path.join(city_dir, "shapefile")
            os.makedirs(shp_dir, exist_ok=True)
            res = geojson_to_shapefile(gj, shp_dir, args.overwrite)
            gj_size = os.path.getsize(gj)
            dist, n_feat = grade_distribution(gj)
            file_rows.append(
                [cid + ".geojson", "GeoJSON", str(n_feat), str(gj_size)])
            if res:
                base, n_rec, _ = res
                for ext in (".shp", ".shx", ".dbf", ".prj", ".cpg"):
                    p = base + ext
                    if os.path.exists(p):
                        if ext == ".shp" and n_rec is None:
                            shx_p = base + ".shx"
                            n_rec = (os.path.getsize(shx_p) - 100) // 8 \
                                if os.path.exists(shx_p) else "-"
                        file_rows.append(
                            [os.path.basename(p), "shapefile",
                             str(n_rec) if ext == ".shp" else "-",
                             str(os.path.getsize(p))])
        write_manifest(city_dir, key, cfg, file_rows, now, args.proxy)
    print("done.")


if __name__ == "__main__":
    main()

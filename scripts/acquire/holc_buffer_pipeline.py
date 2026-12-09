# -*- coding: utf-8 -*-
"""
holc_buffer_pipeline.py  (Paper 18, first-wave spatial prep)
=============================================================
Build HOLC grade-boundary buffers and count road segments on each side.

Per city:
  1. Read HOLC GeoJSON(s) (NYC = 5 borough files concatenated), keep grades A/B/C/D,
     union per grade (handles shared boundaries between adjacent different-grade polygons).
  2. For each grade pair (C-D primary; D-A, D-B backup): extract the shared boundary as
     the linear part of the intersection of the two grade unions.
  3. Buffer the boundary on each side: full buffer of the line, clipped to the respective
     grade polygon (and the other grade's polygon subtracted to keep sides disjoint).
     Buffer widths 50/100/200/300 m, approximated in degrees:
       100 m ~= 0.0009 deg latitude  (1 deg lat ~= 111.32 km)
     NOTE: degree-space buffering makes the east-west half-width ~100 m * cos(lat)
     (e.g. ~79 m at SF lat 37.8, ~76 m at NYC lat 40.7). Reported as approximation.
  4. Road-segment centroids joined (intersects) to each side buffer -> count + mean raw condition.
  5. Boundary total length computed in local UTM (accurate km).

Output: data/processed/holc_buffer_samples.csv
Columns: city, grade_pair, side, buffer_m, n_segments, mean_condition, boundary_km

Notes on condition fields (raw values, per project convention):
  sf        pci_score > 0                         (0-100)
  nyc       systemrating > 0, unique geometry, most recent inspection (1-10)
  pgh       estimatedoci > 0                      (0-100)
  seattle   PVMTCONDINDX1 > 0                     (0-100)
  denver    EstimatedOCR non-null, categorical text mapped to ordinal
            (Failed=0, Very Poor=1, Poor=2, Fair=3, Good=4, Excellent=5)   (0-5)
  austin    RIDE_COMFORT_INDEX non-null           (0-5)

Run from anywhere:  python scripts/holc_buffer_pipeline.py
"""

import os
import glob
import sys

import numpy as np
import pandas as pd
import geopandas as gpd
import shapely
from shapely import get_parts

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
BASE = os.path.join(ROOT, "data", "raw")
HOLC_DIR = os.path.join(BASE, "holc")
OUT_CSV = os.path.join(ROOT, "data", "processed", "holc_buffer_samples.csv")

# degrees per meter latitude approximation
DEG_PER_M_LAT = 1.0 / 111320.0

CITIES = {
    "san_francisco": {
        "holc": [os.path.join("san_francisco", "CASanFrancisco1937.geojson")],
        "utm": "EPSG:32610",
        "seg_file": "sf/sf_pci_current.csv",
        "geom_col": "line",
        "cond_col": "pci_score",
        "cond_filter": "gt0",
    },
    "new_york_city": {
        "holc": sorted(glob.glob(os.path.join(HOLC_DIR, "new_york_city", "NY*.geojson"))),
        "utm": "EPSG:32618",
        "seg_file": "nyc/nyc_ratings.csv",
        "geom_col": "the_geom",
        "cond_col": "systemrating",
        "cond_filter": "gt0",
        "dedupe_geom": True,  # unique geometry, keep most recent inspection
    },
    "pittsburgh": {
        "holc": [os.path.join("pittsburgh", "PAPittsburgh1937.geojson")],
        "utm": "EPSG:32617",
        "seg_file": "pgh/pgh_pavementpublic.csv",
        "geom_col": "geometry_wkt",
        "cond_col": "estimatedoci",
        "cond_filter": "gt0",
    },
    "seattle": {
        "holc": [os.path.join("seattle", "WASeattle1936.geojson")],
        "utm": "EPSG:32610",
        "seg_file": "seattle/seattle_streets.csv",
        "geom_col": "WKT",
        "cond_col": "PVMTCONDINDX1",
        "cond_filter": "gt0",
    },
    "denver": {
        "holc": [os.path.join("denver", "CODenver1938.geojson")],
        "utm": "EPSG:32613",
        "seg_file": "denver/denver_treatments.csv",
        "geom_col": "WKT",
        "cond_col": "EstimatedOCR",
        "cond_filter": "notnull",
        "cond_map": {"Failed": 0, "Very Poor": 1, "Poor": 2, "Fair": 3, "Good": 4, "Excellent": 5},
    },
    "austin": {
        "holc": [os.path.join("austin", "TXAustin19xx.geojson")],
        "utm": "EPSG:32614",
        "seg_file": "austin/austin_condition.csv",
        "geom_col": "WKT",
        "cond_col": "RIDE_COMFORT_INDEX",
        "cond_filter": "notnull",
    },
}

PAIRS = [("C", "D"), ("D", "A"), ("D", "B")]  # primary C-D; D-A, D-B backup
BUFFERS_M = [50, 100, 200, 300]
LINE_TYPES = ("LineString", "MultiLineString")
POLY_TYPES = ("Polygon", "MultiPolygon")


def load_holc(cfg):
    """Read HOLC geojson(s), keep grades A-D, return GeoDataFrame with normalized grade col."""
    frames = []
    for p in cfg["holc"]:
        p = p if os.path.isabs(p) else os.path.join(HOLC_DIR, p)
        g = gpd.read_file(p)
        if "grade" not in g.columns:
            raise KeyError(f"{p}: no 'grade' property")
        frames.append(g[["grade", "geometry"]])
    holc = gpd.GeoDataFrame(pd.concat(frames, ignore_index=True), crs=frames[0].crs)
    holc["grade"] = holc["grade"].astype(str).str.strip().str.upper()
    holc = holc[holc["grade"].isin(list("ABCD"))].copy()
    holc = holc[holc.geometry.notna() & ~holc.geometry.is_empty].reset_index(drop=True)
    return holc.to_crs("EPSG:4326")


def load_segments(cfg):
    """Load road segments, apply condition filter, return point GeoDataFrame (centroids)."""
    extra = ["inspection"] if cfg.get("dedupe_geom") else []
    usecols = [cfg["geom_col"], cfg["cond_col"]] + extra
    df = pd.read_csv(os.path.join(BASE, cfg["seg_file"]), usecols=usecols)

    # condition
    cond = df[cfg["cond_col"]]
    if cfg.get("cond_map"):
        cond_num = cond.map(cfg["cond_map"])
    else:
        cond_num = pd.to_numeric(cond, errors="coerce")
    if cfg["cond_filter"] == "gt0":
        mask = cond_num > 0
    else:  # notnull
        mask = cond_num.notna()
    df = df[mask].copy()
    df["_cond"] = cond_num[mask].astype(float)

    # geometry strings
    wkt = df[cfg["geom_col"]]
    df["_wkt"] = wkt.astype(str).str.strip()
    df = df[df["_wkt"] != ""].copy()

    if cfg.get("dedupe_geom"):
        # NYC: unique geometry, keep most recent inspection
        df["_insp"] = pd.to_datetime(df["inspection"], errors="coerce")
        df = df.sort_values("_insp", na_position="first").drop_duplicates(
            "_wkt", keep="last"
        )
        df = df.drop(columns=["_insp"])

    try:
        geoms = gpd.GeoSeries.from_wkt(df["_wkt"])
    except Exception:
        geoms = []
        for s in df["_wkt"]:
            try:
                geoms.append(shapely.from_wkt(s))
            except Exception:
                geoms.append(None)
        geoms = gpd.GeoSeries(geoms)
    seg = gpd.GeoDataFrame(df, geometry=geoms, crs="EPSG:4326")
    seg = seg[seg.geometry.notna() & ~seg.geometry.is_empty].copy()
    # planar centroids in degree space (fine for point-in-buffer tests; avoids the
    # geopandas geographic-CRS warning)
    seg["_centroid"] = gpd.GeoSeries(
        shapely.centroid(seg.geometry.to_numpy()), crs="EPSG:4326"
    )
    pts = seg.set_geometry("_centroid").drop(columns=["geometry"])
    return pts[["_cond", "_centroid"]]


def linear_parts(geom):
    """Extract LineString/MultiLineString parts from an arbitrary geometry."""
    if geom is None or geom.is_empty:
        return None
    parts = [p for p in get_parts(geom) if p.geom_type in LINE_TYPES]
    if not parts:
        return None
    return shapely.union_all(parts)


def polygonal_parts(geom):
    """Extract Polygon/MultiPolygon parts from an arbitrary geometry, union them."""
    if geom is None or geom.is_empty:
        return None
    parts = [p for p in get_parts(geom) if p.geom_type in POLY_TYPES]
    if not parts:
        return None
    return shapely.union_all(parts)


def run_city(city, cfg):
    print(f"\n===== {city} =====")
    holc = load_holc(cfg)
    print(f"  HOLC polygons (A-D): {len(holc)} | grade counts: "
          f"{holc['grade'].value_counts().to_dict()}")
    unions = {}
    for g in "ABCD":
        sub = holc[holc["grade"] == g]
        unions[g] = None if sub.empty else sub.geometry.union_all()
    segs = load_segments(cfg)
    print(f"  road segments after filter: {len(segs)}")

    rows = []
    for g1, g2 in PAIRS:
        if unions[g1] is None or unions[g2] is None:
            print(f"  pair {g1}-{g2}: skipped (missing grade polygon)")
            continue
        boundary = linear_parts(unions[g1].intersection(unions[g2]))
        if boundary is None:
            print(f"  pair {g1}-{g2}: NO shared boundary -> n=0 rows")
            for buf in BUFFERS_M:
                for side in (g1, g2):
                    rows.append({"city": city, "grade_pair": f"{g1}-{g2}", "side": side,
                                 "buffer_m": buf, "n_segments": 0,
                                 "mean_condition": np.nan, "boundary_km": 0.0})
            continue
        boundary_km = (
            gpd.GeoSeries([boundary], crs="EPSG:4326").to_crs(cfg["utm"]).length.iloc[0]
            / 1000.0
        )
        side_polys = {g1: unions[g1], g2: unions[g2]}
        for buf in BUFFERS_M:
            deg = buf * DEG_PER_M_LAT
            buf_poly = boundary.buffer(deg)
            for side in (g1, g2):
                own = side_polys[side]
                other = side_polys[g2 if side == g1 else g1]
                band = polygonal_parts(buf_poly.intersection(own).difference(other))
                n = 0
                mean = np.nan
                if band is not None:
                    band_gdf = gpd.GeoDataFrame(geometry=[band], crs="EPSG:4326")
                    hit = gpd.sjoin(segs, band_gdf, how="inner", predicate="intersects")
                    n = len(hit)
                    if n:
                        mean = float(hit["_cond"].mean())
                rows.append({"city": city, "grade_pair": f"{g1}-{g2}", "side": side,
                             "buffer_m": buf, "n_segments": int(n),
                             "mean_condition": mean, "boundary_km": round(boundary_km, 3)})
        cd = [r for r in rows if r["grade_pair"] == f"{g1}-{g2}" and r["buffer_m"] == 100]
        d = next(r for r in cd if r["side"] == g1)
        c = next(r for r in cd if r["side"] == g2)
        diff = (d["mean_condition"] - c["mean_condition"]
                if not (pd.isna(d["mean_condition"]) or pd.isna(c["mean_condition"]))
                else np.nan)
        print(f"  pair {g1}-{g2} @100m: boundary {boundary_km:.2f} km | "
              f"{g1}-side n={d['n_segments']} mean={_fmt(d['mean_condition'])} | "
              f"{g2}-side n={c['n_segments']} mean={_fmt(c['mean_condition'])} | "
              f"diff({g1}-{g2})={_fmt(diff)}")
    return rows


def _fmt(x):
    return "NaN" if pd.isna(x) else f"{x:.3f}"


def main():
    os.makedirs(os.path.dirname(OUT_CSV), exist_ok=True)
    all_rows = []
    for city, cfg in CITIES.items():
        try:
            all_rows.extend(run_city(city, cfg))
        except Exception as e:
            print(f"  !! {city} FAILED: {type(e).__name__}: {e}")
    out = pd.DataFrame(all_rows, columns=["city", "grade_pair", "side", "buffer_m",
                                          "n_segments", "mean_condition", "boundary_km"])
    out.to_csv(OUT_CSV, index=False, encoding="utf-8-sig")
    print(f"\nWrote {len(out)} rows -> {OUT_CSV}")


if __name__ == "__main__":
    main()

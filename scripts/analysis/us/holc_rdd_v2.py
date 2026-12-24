# -*- coding: utf-8 -*-
"""HOLC 六城 C-D 边界事故率断点 v2 —— 正式估计 + 安慰剂 + 平衡表 (Task A / blocker A3)

复用 scripts/acquire/holc_buffer_pipeline.py 的边界构建逻辑：
  - 各等级 union 后取线性交集 = 共享边界；带宽 50/100/200/300 m（度数近似，同 pipeline 口径）
  - 路段质心落入双侧带（C 侧 = C∩band−D；D 侧 = D∩band−C）
结果变量：事故率（起/英里/年）
  - SF：cnn_sgmt_fkey 路段级事故数 + 路长（2015–2025，11 年）——任务指定口径（主）
  - 其余五城：事故坐标 → sjoin_nearest 到缓冲带内路段线（25 m 内）→ 路段级计数 + 路长
    （路段级快照不可行，故采用坐标吸附口径；与 SF 键连口径的差异见 analysis/14）
  - SF 另报坐标吸附口径作跨城可比性对照（次）
检验：路段级率 Welch t 检验 + 泊松精确检验（条件二项，双侧）
安慰剂：① 边界平移 +200 m / −200 m 重算（100 m 带）；② 同等级内部假边界（C-C、D-D，等级多边形
        内部沿质心竖切线，100 m 带，西 vs 东）
平衡表（100 m 带）：功能等级构成、路长、状况双侧对比 + p 值

输出：data/processed/holc_rdd_v2_out.txt + data/processed/holc_rdd_v2_estimates.csv
"""
import os
import sys
import glob
import traceback

import numpy as np
import pandas as pd
import geopandas as gpd
import shapely
from shapely import get_parts
from shapely.geometry import box
from pyproj import Geod
from scipy.stats import ttest_ind, chi2_contingency, binomtest

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
BASE = os.path.join(ROOT, "data", "raw")
PROC = os.path.join(ROOT, "data", "processed")
HOLC_DIR = os.path.join(BASE, "holc")
OUT_TXT = os.path.join(PROC, "holc_rdd_v2_out.txt")
OUT_CSV = os.path.join(PROC, "holc_rdd_v2_estimates.csv")

DEG_PER_M_LAT = 1.0 / 111320.0
GEOD = Geod(ellps="WGS84")
LINE_TYPES = ("LineString", "MultiLineString")
POLY_TYPES = ("Polygon", "MultiPolygon")
BUFFERS_M = [50, 100, 200, 300]
MAIN_BUF = 100
PLACEBO_SHIFT_M = [200, -200]
SNAP_M = 25.0

CITIES = {
    "san_francisco": dict(
        holc=[os.path.join("san_francisco", "CASanFrancisco1937.geojson")],
        utm="EPSG:32610",
        seg_file="sf/sf_pci_current.csv", geom_col="line",
        cond_col="pci_score", cond_filter="gt0", cond_map=None,
        fc_col="functional_class", fc_map=None,  # identity; NaN -> Missing
        dedupe=None, sid_col="cnn",
        crash=dict(file="sf/accidents/sf_traffic_crashes_injury.csv",
                   date_col="collision_date", date_kind="parse",
                   lat="tb_latitude", lon="tb_longitude",
                   ymin=2015, ymax=2025, years=11.0, key_col="cnn_sgmt_fkey"),
        pairs=[("C", "D")]),
    "new_york_city": dict(
        holc=sorted(glob.glob(os.path.join(HOLC_DIR, "new_york_city", "NY*.geojson"))),
        utm="EPSG:32618",
        seg_file="nyc/nyc_ratings.csv", geom_col="the_geom",
        cond_col="systemrating", cond_filter="gt0", cond_map=None,
        fc_col="road_type", fc_map=None,  # Main/Service/Missing（fcc 字段下载损坏，见注）
        dedupe="wkt", sid_col=None,
        crash=dict(file="nyc/accidents/nyc_motor_vehicle_collisions.csv",
                   date_col="CRASH DATE", date_kind="parse",
                   lat="LATITUDE", lon="LONGITUDE",
                   ymin=2015, ymax=2026, years=11.5, key_col=None),
        pairs=[("C", "D")]),
    "pittsburgh": dict(
        holc=[os.path.join("pittsburgh", "PAPittsburgh1937.geojson")],
        utm="EPSG:32617",
        seg_file="pgh/pgh_pavementpublic.csv", geom_col="geometry_wkt",
        cond_col="estimatedoci", cond_filter="gt0", cond_map=None,
        fc_col="cfcc", fc_map="cfcc",  # A1/A2=Arterial, A3=Local, A4=Ramp, A5=Alley, A6=Rural
        dedupe=None, sid_col=None,
        crash=dict(file="pittsburgh/accidents/allegheny_county_crashes_2004_2024.csv",
                   date_col="CRASH_YEAR", date_kind="year",
                   lat="DEC_LAT", lon="DEC_LONG",
                   ymin=2015, ymax=2024, years=10.0, key_col=None),
        pairs=[("C", "D")]),
    "seattle": dict(
        holc=[os.path.join("seattle", "WASeattle1936.geojson")],
        utm="EPSG:32610",
        seg_file="seattle/seattle_streets.csv", geom_col="WKT",
        cond_col="PVMTCONDINDX1", cond_filter="gt0", cond_map=None,
        fc_col="ARTCLASS", fc_map=None,  # 原始代码 0-5/9
        dedupe=None, sid_col=None,
        crash=dict(file="seattle/accidents/seattle_sdot_collisions.csv",
                   date_col="INCDATE", date_kind="parse",
                   lat="y", lon="x",
                   ymin=2015, ymax=2026, years=11.0, key_col=None),
        pairs=[("C", "D")]),
    "denver": dict(
        holc=[os.path.join("denver", "CODenver1938.geojson")],
        utm="EPSG:32613",
        seg_file="denver/denver_treatments.csv", geom_col="WKT",
        cond_col="EstimatedOCR", cond_filter="notnull", cond_map=None,
        cond_ordinal={"Failed": 0, "Very Poor": 1, "Poor": 2, "Fair": 3, "Good": 4, "Excellent": 5},
        fc_col="VOLCLASS", fc_map=None,  # LOCAL/ARTERIAL/COLLECTOR/OUTSIDECCD
        dedupe="id", sid_col=None,
        crash=dict(file="denver/accidents/denver_traffic_accidents.csv",
                   date_col="first_occurrence_date", date_kind="epoch_ms",
                   lat="geo_lat", lon="geo_lon",
                   ymin=2015, ymax=2026, years=11.0, key_col=None),
        pairs=[("C", "D")]),
    "austin": dict(
        holc=[os.path.join("austin", "TXAustin19xx.geojson")],
        utm="EPSG:32614",
        seg_file="austin/austin_condition.csv", geom_col="WKT",
        cond_col="RIDE_COMFORT_INDEX", cond_filter="notnull", cond_map=None,
        fc_col=None, fc_map=None,  # 无功能等级字段
        dedupe=None, sid_col=None,
        crash=dict(file="austin/accidents/austin_crash_level_records.csv",
                   date_col="Crash timestamp (US/Central)", date_kind="parse",
                   lat="latitude", lon="longitude",
                   ymin=2015, ymax=2026, years=11.0, key_col=None),
        pairs=[("C", "D"), ("D", "B")]),  # 设计文档：Austin C-D 不足时改用 D-B
}

log_lines = []


def log(s=""):
    log_lines.append(s)
    print(s, flush=True)


def fmt(x, nd=3):
    return "NA" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x:.{nd}f}"


def linear_parts(geom):
    if geom is None or geom.is_empty:
        return None
    parts = [p for p in get_parts(geom) if p.geom_type in LINE_TYPES]
    if not parts:
        return None
    return shapely.union_all(parts)


def polygonal_parts(geom):
    if geom is None or geom.is_empty:
        return None
    parts = [p for p in get_parts(geom) if p.geom_type in POLY_TYPES]
    if not parts:
        return None
    return shapely.union_all(parts)


def load_holc(cfg):
    frames = []
    for p in cfg["holc"]:
        p = p if os.path.isabs(p) else os.path.join(HOLC_DIR, p)
        g = gpd.read_file(p)
        frames.append(g[["grade", "geometry"]])
    holc = gpd.GeoDataFrame(pd.concat(frames, ignore_index=True), crs=frames[0].crs)
    holc["grade"] = holc["grade"].astype(str).str.strip().str.upper()
    holc = holc[holc["grade"].isin(list("ABCD"))].copy()
    holc = holc[holc.geometry.notna() & ~holc.geometry.is_empty].reset_index(drop=True)
    holc = holc.to_crs("EPSG:4326")
    unions = {}
    for g in "ABCD":
        sub = holc[holc["grade"] == g]
        unions[g] = None if sub.empty else sub.geometry.union_all()
    return unions


def load_segments(cfg):
    """加载路段：状况过滤 + WKT 解析 + 测地线长度 + 功能等级 + 质心 (4326)。返回 (pts_gdf, lines_gdf)。"""
    extra = ["inspection"] if cfg.get("dedupe") == "wkt" else []
    dedupe_col = cfg.get("dedupe_col") if cfg.get("dedupe") == "id" else None
    usecols = [cfg["geom_col"], cfg["cond_col"]] + ([cfg["fc_col"]] if cfg["fc_col"] else []) + \
        ([cfg["sid_col"]] if cfg["sid_col"] else []) + extra + ([dedupe_col] if dedupe_col else [])
    df = pd.read_csv(os.path.join(BASE, cfg["seg_file"]), usecols=usecols, low_memory=False)

    cond = df[cfg["cond_col"]]
    if cfg.get("cond_ordinal"):
        cond_num = cond.map(cfg["cond_ordinal"])
    elif cfg.get("cond_map"):
        cond_num = cond.map(cfg["cond_map"])
    else:
        cond_num = pd.to_numeric(cond, errors="coerce")
    mask = cond_num > 0 if cfg["cond_filter"] == "gt0" else cond_num.notna()
    df = df[mask].copy()
    df["_cond"] = cond_num[mask].astype(float)

    wkt = df[cfg["geom_col"]].astype(str).str.strip()
    bad = wkt.isin(["nan", "None", "", "NaN", "null", "NULL"])
    df = df[~bad].copy()
    df["_wkt"] = wkt[~bad]

    if cfg.get("dedupe") == "wkt":
        df["_insp"] = pd.to_datetime(df["inspection"], errors="coerce")
        df = df.sort_values("_insp", na_position="first").drop_duplicates("_wkt", keep="last")
        df = df.drop(columns=["_insp"])
    elif cfg.get("dedupe") == "id" and dedupe_col:
        df = df.drop_duplicates(subset=[dedupe_col])

    geoms = []
    for s in df["_wkt"]:
        try:
            geoms.append(shapely.from_wkt(s))
        except Exception:
            geoms.append(None)
    ok = [g is not None and not g.is_empty for g in geoms]
    df = df[ok].reset_index(drop=True)
    geoms = [g for g, o in zip(geoms, ok) if o]
    lines = gpd.GeoSeries(geoms, crs="EPSG:4326")

    df["_len_mi"] = [GEOD.geometry_length(g) / 1609.344 for g in geoms]
    df["_sid"] = df[cfg["sid_col"]].astype(str) if cfg["sid_col"] else np.arange(len(df))
    if cfg["fc_col"]:
        fc = (df[cfg["fc_col"]].astype(str).str.strip().str.replace(r"\.0$", "", regex=True)
              .replace({"": "Missing", "nan": "Missing", "None": "Missing", "null": "Missing"}))
        fc = fc.fillna("Missing")
        if cfg["fc_map"] == "cfcc":
            def map_cfcc(x):
                if not isinstance(x, str) or x in ("", "nan", "None", "Missing"):
                    return "Missing"
                c = x[:2]
                if c in ("A1", "A2"):
                    return "Arterial"
                if c == "A3":
                    return "Local"
                if c == "A4":
                    return "Ramp"
                if c == "A5":
                    return "Alley"
                if c == "A6":
                    return "Rural"
                return "Other"
            fc = fc.map(map_cfcc)
        df["_fc"] = fc
    else:
        df["_fc"] = "NoFCfield"

    pts = gpd.GeoDataFrame(df, geometry=gpd.GeoSeries(
        shapely.centroid(lines.to_numpy()), crs="EPSG:4326"))
    lines_gdf = gpd.GeoDataFrame({"sid": df["_sid"]}, geometry=lines)
    return pts, lines_gdf


def load_crash_points(cfg, bounds_pad):
    """窗口内 + 有效坐标 + 落在 bbox(带+30m) 内的事故点 (4326)。分块读取防内存失控。"""
    cc = cfg["crash"]
    path = os.path.join(BASE, cc["file"])
    minx, miny, maxx, maxy = bounds_pad
    parts = []
    for chunk in pd.read_csv(path, usecols=[cc["date_col"], cc["lat"], cc["lon"]],
                             low_memory=False, chunksize=500_000):
        if cc["date_kind"] == "year":
            yr = pd.to_numeric(chunk[cc["date_col"]], errors="coerce")
        elif cc["date_kind"] == "epoch_ms":
            v = pd.to_numeric(chunk[cc["date_col"]], errors="coerce")
            yr = pd.to_datetime(v, unit="ms", errors="coerce").dt.year
        else:
            yr = pd.to_datetime(chunk[cc["date_col"]], errors="coerce").dt.year
        lat = pd.to_numeric(chunk[cc["lat"]], errors="coerce")
        lon = pd.to_numeric(chunk[cc["lon"]], errors="coerce")
        m = (yr.between(cc["ymin"], cc["ymax"]) & lat.notna() & lon.notna()
             & lat.between(-90, 90) & lon.between(-180, 180)
             & ~((lat == 0) & (lon == 0))
             & lon.between(minx, maxx) & lat.between(miny, maxy))
        if m.sum():
            parts.append(np.column_stack([lon[m].to_numpy(), lat[m].to_numpy()]))
    if not parts:
        return None
    xy = np.concatenate(parts, axis=0)
    pts = gpd.GeoDataFrame(geometry=gpd.points_from_xy(xy[:, 0], xy[:, 1]), crs="EPSG:4326")
    return pts


def crash_counts_key(cfg, years):
    """SF：cnn_sgmt_fkey 键连事故数（窗口内）。键为 float（如 8700000.0），归一为整数字符串。"""
    cc = cfg["crash"]
    df = pd.read_csv(os.path.join(BASE, cc["file"]),
                     usecols=[cc["date_col"], cc["key_col"]], low_memory=False)
    yr = pd.to_datetime(df[cc["date_col"]], errors="coerce").dt.year
    key = pd.to_numeric(df[cc["key_col"]], errors="coerce")
    m = yr.between(cc["ymin"], cc["ymax"]) & key.notna()
    return key[m].astype("Int64").astype(str).value_counts()


def snap_crashes(crash_pts, lines_gdf):
    """事故点吸附到 25 m 内最近路段线 → 每 sid 计数。"""
    if crash_pts is None or len(crash_pts) == 0:
        return pd.Series(dtype=float)
    j = gpd.sjoin_nearest(crash_pts, lines_gdf[["sid", "geometry"]],
                          how="inner", max_distance=SNAP_M / 111320.0)
    return j["sid"].value_counts()


def evaluate_side(side_poly, pts, lines_gdf, crash_cnt, crash_pts, years):
    """单侧统计：路段数、路长、事故数、率、平均状况、平均段长。"""
    if side_poly is None or side_poly.is_empty:
        return dict(n_seg=0, mi=0.0, n_crash=0, rate=np.nan, cond=np.nan,
                    mean_len=np.nan, rates=None, counts=None, fc=None, conds=None)
    band_gdf = gpd.GeoDataFrame(geometry=[side_poly], crs="EPSG:4326")
    hit = gpd.sjoin(pts, band_gdf, how="inner", predicate="within")
    sids = hit["_sid"]
    sub = pts.loc[hit.index].copy()
    if len(sub) == 0:
        return dict(n_seg=0, mi=0.0, n_crash=0, rate=np.nan, cond=np.nan,
                    mean_len=np.nan, rates=None, counts=None, fc=None, conds=None)
    lens = sub["_len_mi"].astype(float)
    valid_mask = lens > 0
    # 事故数：键连口径（SF，crash_cnt 传入时），否则坐标吸附
    if crash_cnt is not None:
        cnt = crash_cnt.reindex(sids).fillna(0).clip(lower=0).astype(float)
    else:
        cand_lines = lines_gdf[lines_gdf["sid"].isin(sids)]
        snap = snap_crashes(crash_pts, cand_lines)
        cnt = snap.reindex(sids).fillna(0).clip(lower=0).astype(float)
    cnt.index = sids.index  # 对齐到 pts 位置索引（sids 的值索引可能为 cnn 字符串）
    cnt = cnt[valid_mask]
    lens_v = lens[valid_mask]
    n_crash = float(cnt.sum())
    mi = float(lens_v.sum())
    rates = cnt / lens_v / years
    return dict(n_seg=int(len(sub)), mi=mi, n_crash=n_crash,
                rate=(n_crash / mi / years) if mi > 0 else np.nan,
                cond=float(sub["_cond"].mean()) if sub["_cond"].notna().any() else np.nan,
                mean_len=float(lens_v.mean()) if len(lens_v) else np.nan,
                rates=rates.values, counts=cnt, fc=sub["_fc"], lens=lens_v.values,
                conds=sub["_cond"].to_numpy())


def run_comparison(city, cfg, unions, pts, lines_gdf, crash_cnt, crash_pts, years,
                   side_polys, kind, buffer_m, g1, g2, pair_label):
    """双侧比较 + 检验；返回估计行 dict。side_polys: {label: poly}"""
    res = {k: evaluate_side(p, pts, lines_gdf, crash_cnt, crash_pts, years)
           for k, p in side_polys.items()}
    (k1, r1), (k2, r2) = list(res.items())[:2]
    n1, n2 = r1["n_crash"], r2["n_crash"]
    exp1, exp2 = r1["mi"] * years, r2["mi"] * years
    t_p = np.nan
    if r1["rates"] is not None and r2["rates"] is not None and \
            len(r1["rates"]) >= 2 and len(r2["rates"]) >= 2:
        _, t_p = ttest_ind(r1["rates"], r2["rates"], equal_var=False)
    pois_p = np.nan
    if (n1 + n2) >= 10 and (exp1 + exp2) > 0:
        p0 = exp1 / (exp1 + exp2)
        pois_p = binomtest(int(n1), int(n1 + n2), p=p0, alternative="two-sided").pvalue
    cond_p = np.nan
    if r1["conds"] is not None and r2["conds"] is not None and \
            len(r1["conds"]) >= 2 and len(r2["conds"]) >= 2:
        c1 = r1["conds"][~np.isnan(r1["conds"])]
        c2 = r2["conds"][~np.isnan(r2["conds"])]
        if len(c1) >= 2 and len(c2) >= 2:
            _, cond_p = ttest_ind(c1, c2, equal_var=False)
    row = dict(city=city, pair=pair_label, kind=kind, buffer_m=buffer_m,
               side1=k1, side2=k2,
               n_seg1=r1["n_seg"], n_seg2=r2["n_seg"],
               mi1=round(r1["mi"], 3), mi2=round(r2["mi"], 3),
               n_crash1=int(r1["n_crash"]), n_crash2=int(r2["n_crash"]),
               rate1=r1["rate"], rate2=r2["rate"],
               ratio=(r2["rate"] / r1["rate"]) if r1["rate"] and r1["rate"] > 0 else np.nan,
               t_p=t_p, pois_p=pois_p,
               cond1=r1["cond"], cond2=r2["cond"], cond_p=cond_p)
    log(f"[{city}|{pair_label}|{kind}|{buffer_m}m] {k1}: n={r1['n_seg']} mi={r1['mi']:.2f} "
        f"crash={int(r1['n_crash'])} rate={fmt(r1['rate'])} | {k2}: n={r2['n_seg']} "
        f"mi={r2['mi']:.2f} crash={int(r2['n_crash'])} rate={fmt(r2['rate'])} | "
        f"ratio={fmt(row['ratio'])} t_p={fmt(t_p)} pois_p={fmt(pois_p)} "
        f"cond {fmt(r1['cond'], 1)} vs {fmt(r2['cond'], 1)} (p={fmt(cond_p)})")
    return row, res


def band_sides(unions, boundary, buffer_m, g1, g2):
    """主边界双侧带 (4326)。"""
    deg = buffer_m * DEG_PER_M_LAT
    band = boundary.buffer(deg)
    s1 = polygonal_parts(band.intersection(unions[g1]).difference(unions[g2]))
    s2 = polygonal_parts(band.intersection(unions[g2]).difference(unions[g1]))
    return {f"{g1}-side": s1, f"{g2}-side": s2}, band


def shifted_boundary(boundary, utm, dx_m):
    """边界线在 UTM 下平移 dx_m 米后回到 4326。"""
    b = gpd.GeoSeries([boundary], crs="EPSG:4326").to_crs(utm).iloc[0]
    b = shapely.transform(b, lambda c: c + [dx_m, 0])
    return gpd.GeoSeries([b], crs=utm).to_crs("EPSG:4326").iloc[0]


def internal_boundary_sides(unions, grade, utm):
    """同等级内部假边界：最大多边形部分沿质心竖切线，100 m 带，西/东两侧 (4326)。"""
    poly = unions[grade]
    parts = [p for p in get_parts(poly) if p.geom_type in POLY_TYPES]
    if not parts:
        return None
    big = max(parts, key=lambda p: p.area)
    big_utm = gpd.GeoSeries([big], crs="EPSG:4326").to_crs(utm).iloc[0]
    cx = big_utm.centroid.x
    minx, miny, maxx, maxy = big_utm.bounds
    cut = shapely.LineString([(cx, miny), (cx, maxy)])
    band = cut.buffer(MAIN_BUF)
    west = polygonal_parts(band.intersection(box(minx, miny, cx, maxy)).intersection(big_utm))
    east = polygonal_parts(band.intersection(box(cx, miny, maxx, maxy)).intersection(big_utm))
    west = gpd.GeoSeries([west], crs=utm).to_crs("EPSG:4326").iloc[0] if west is not None else None
    east = gpd.GeoSeries([east], crs=utm).to_crs("EPSG:4326").iloc[0] if east is not None else None
    return {f"{grade}-west": west, f"{grade}-east": east}, band, big_utm


def balance_table(res, pts, g1, g2, pair_label):
    """100 m 带双侧平衡表：功能等级构成、路长、状况。"""
    (k1, r1), (k2, r2) = list(res.items())[:2]
    log(f"[{pair_label}|balance@{MAIN_BUF}m] {k1} n={r1['n_seg']} | {k2} n={r2['n_seg']}")
    if r1["n_seg"] == 0 or r2["n_seg"] == 0:
        log("  (单侧为空，跳过平衡检验)")
        return
    if r1["fc"] is not None and r2["fc"] is not None:
        fc1 = r1["fc"].value_counts()
        fc2 = r2["fc"].value_counts()
        cats = sorted(set(fc1.index) | set(fc2.index))
        t1 = [fc1.get(c, 0) for c in cats]
        t2 = [fc2.get(c, 0) for c in cats]
        chi_p = np.nan
        tab = np.array([t1, t2])
        if tab.min() >= 0 and (tab.sum(axis=1) >= 5).all() and len(cats) >= 2:
            try:
                chi_p = chi2_contingency(tab)[1]
            except ValueError:
                chi_p = np.nan
        log(f"  FC 构成 chi2 p={fmt(chi_p)}")
        s1, s2 = sum(t1), sum(t2)
        for c in cats:
            i = cats.index(c)
            log(f"    {c:<12} {k1}: {t1[i]} ({t1[i]/max(s1,1)*100:.0f}%)  "
                f"{k2}: {t2[i]} ({t2[i]/max(s2,1)*100:.0f}%)")
    log(f"  路长合计: {k1}={r1['mi']:.2f} mi | {k2}={r2['mi']:.2f} mi | "
        f"均段长 {fmt(r1['mean_len'], 2)} vs {fmt(r2['mean_len'], 2)} mi")
    if r1["lens"] is not None and r2["lens"] is not None and len(r1["lens"]) >= 2 and len(r2["lens"]) >= 2:
        _, lp = ttest_ind(r1["lens"], r2["lens"], equal_var=False)
        log(f"  段长 t 检验 p={fmt(lp)}")
    log(f"  状况均值: {k1}={fmt(r1['cond'], 2)} | {k2}={fmt(r2['cond'], 2)}")


def bbox_pad(geom):
    b = geom.bounds
    pad = SNAP_M / 111320.0
    return (b[0] - pad, b[1] - pad, b[2] + pad, b[3] + pad)


def run_city(city, cfg):
    log(f"\n===== {city} =====")
    unions = load_holc(cfg)
    log(f"  HOLC grades: " + str({g: (0 if unions[g] is None else 1) for g in 'ABCD'}))
    pts, lines_gdf = load_segments(cfg)
    log(f"  segments (cond-filtered): {len(pts)}")
    cc = cfg["crash"]
    crash_cnt = crash_counts_key(cfg, cc["years"]) if cc["key_col"] else None
    years = cc["years"]

    rows = []
    for g1, g2 in cfg["pairs"]:
        pair_label = f"{g1}-{g2}"
        if unions[g1] is None or unions[g2] is None:
            log(f"  pair {pair_label}: skipped (missing grade)")
            continue
        boundary = linear_parts(unions[g1].intersection(unions[g2]))
        if boundary is None:
            log(f"  pair {pair_label}: NO shared boundary -> skipped")
            continue
        for buf in BUFFERS_M:
            sides, band = band_sides(unions, boundary, buf, g1, g2)
            if any(s is None or s.is_empty for s in sides.values()):
                log(f"  pair {pair_label} @{buf}m: 单侧为空 -> 跳过")
                continue
            snap_pts = None
            if cc["key_col"]:
                # SF：主估计用键连口径；另加载坐标点做吸附口径（跨城可比对照）
                snap_pts = load_crash_points(cfg, bbox_pad(band))
            if crash_cnt is not None:
                row, res = run_comparison(city, cfg, unions, pts, lines_gdf, crash_cnt,
                                          None, years, sides, "main", buf, g1, g2, pair_label)
                rows.append(row)
                if snap_pts is not None:
                    row2, _ = run_comparison(city, cfg, unions, pts, lines_gdf, None,
                                             snap_pts, years, sides, "main_snap", buf,
                                             g1, g2, pair_label)
                    rows.append(row2)
            else:
                crash_pts = load_crash_points(cfg, bbox_pad(band))
                row, res = run_comparison(city, cfg, unions, pts, lines_gdf, None,
                                          crash_pts, years, sides, "main", buf,
                                          g1, g2, pair_label)
                rows.append(row)
            if buf == MAIN_BUF:
                balance_table(res, pts, g1, g2, pair_label)

        # ---- 安慰剂 1：平移边界 ±200 m（100 m 带；坐标吸附口径）----
        for dx in PLACEBO_SHIFT_M:
            sb = shifted_boundary(boundary, cfg["utm"], dx)
            sides, _ = band_sides(unions, sb, MAIN_BUF, g1, g2)
            if any(s is None or s.is_empty for s in sides.values()):
                log(f"  placebo shift {dx:+d}m @100m: 单侧为空 -> 跳过")
                continue
            crash_pts = load_crash_points(cfg, bbox_pad(sb))
            row, _ = run_comparison(city, cfg, unions, pts, lines_gdf, None,
                                    crash_pts, years, sides, f"placebo_shift_{dx:+d}m",
                                    MAIN_BUF, g1, g2, pair_label)
            rows.append(row)

        # ---- 安慰剂 2：同等级内部假边界（C-C、D-D；坐标吸附口径）----
        for g in (g1, g2):
            iret = internal_boundary_sides(unions, g, cfg["utm"])
            if iret is None:
                log(f"  placebo {g}-{g}: 无多边形 -> 跳过")
                continue
            sides, band_utm, _ = iret
            if any(s is None or s.is_empty for s in sides.values()):
                log(f"  placebo {g}-{g}: 单侧为空 -> 跳过")
                continue
            b4326 = gpd.GeoSeries([band_utm], crs=cfg["utm"]).to_crs("EPSG:4326").iloc[0]
            crash_pts = load_crash_points(cfg, bbox_pad(b4326))
            row, _ = run_comparison(city, cfg, unions, pts, lines_gdf, None,
                                    crash_pts, years, sides, f"placebo_{g}{g}",
                                    MAIN_BUF, g1, g2, pair_label)
            rows.append(row)
    return rows


def main():
    os.makedirs(PROC, exist_ok=True)
    all_rows = []
    for city, cfg in CITIES.items():
        try:
            all_rows.extend(run_city(city, cfg))
        except Exception as e:
            log(f"  !! {city} FAILED: {type(e).__name__}: {e}")
            log(traceback.format_exc())
    with open(OUT_TXT, "w", encoding="utf-8") as f:
        f.write("\n".join(log_lines))
    if all_rows:
        pd.DataFrame(all_rows).to_csv(OUT_CSV, index=False, encoding="utf-8-sig")
    log(f"\nWrote {len(log_lines)} lines -> {OUT_TXT}")
    log(f"Wrote {len(all_rows)} estimate rows -> {OUT_CSV}")


if __name__ == "__main__":
    main()

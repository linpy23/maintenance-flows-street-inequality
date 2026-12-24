# -*- coding: utf-8 -*-
"""六城 BG 级 "事故率 × 收入十分位" 统一分析（六城一致口径）

方法（每城一致）:
  1. 事故: 窗口内年份 + 有效坐标 -> gpd.points_from_xy -> sjoin(within) -> BG
  2. 路网: WKT -> pyproj.Geod 测地线长度(米) -> 路段质心 -> BG -> 每 BG 路网英里
  3. 城内核 = 州-县过滤后、有路网且收入非缺失的 BG; 收入 qcut 十分位
  4. 每十分位: n_crash, network_mi, rate_per_mi_per_year = n_crash / network_mi / 年数

时间窗与年数（任务给定，按实际可用年数统一到年率）:
  SF       2015-2025  11 年
  NYC      2015-2026  11.5 年
  Seattle  2015-2026  11 年
  Denver   2015-2026  11 年
  Austin   2015-2026  11 年
  PGH      2015-2024  10 年

输出:
  data/processed/crash_decile_by_city.csv   (city, decile, n_crash, network_mi, rate_per_mi_per_year, mean_inc)
  data/processed/crash_decile_summary.csv   (每城一行 Spearman(decile, rate) 汇总)
  data/processed/crash_bg_analysis_out.txt  (运行日志)
"""
import os
import sys
import traceback

import numpy as np
import pandas as pd
import geopandas as gpd
import shapely.wkt
from pyproj import Geod
from scipy.stats import spearmanr

BASE = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..', 'data//raw'))

PROC = os.path.join(os.path.dirname(BASE), "processed")
TIGER = BASE + r"\acs\tiger\tl_2022_{st}_bg.shp"
ACS_FILE = BASE + r"\acs\acs_income_bg.csv"

GEOD = Geod(ellps="WGS84")
CHUNK = 300_000  # 事故点 sjoin 分块大小（NYC 227 万行防内存/时间失控）

# 各城配置: crash 文件与列、时间窗、路网文件与 WKT 列、州-县过滤
CITIES = {
    "SF": dict(
        crash=r"sf\accidents\sf_traffic_crashes_injury.csv",
        date_col="collision_datetime", date_kind="parse",
        lat="tb_latitude", lon="tb_longitude",
        ymin=2015, ymax=2025, years=11.0,
        net=r"sf\sf_pci_current.csv", wkt_col="line", dedupe=None, dedupe_col=None,
        stfips="06", counties=["075"]),
    "NYC": dict(
        crash=r"nyc\accidents\nyc_motor_vehicle_collisions.csv",
        date_col="CRASH DATE", date_kind="parse",
        lat="LATITUDE", lon="LONGITUDE",
        ymin=2015, ymax=2026, years=11.5,
        net=r"nyc\nyc_ratings.csv", wkt_col="the_geom", dedupe="wkt", dedupe_col=None,
        stfips="36", counties=["005", "047", "061", "081", "085"]),
    "PGH": dict(
        crash=r"pittsburgh\accidents\allegheny_county_crashes_2004_2024.csv",
        date_col="CRASH_YEAR", date_kind="year",
        lat="DEC_LAT", lon="DEC_LONG",  # 注意: LATITUDE/LONGITUDE 列为 DMS 字符串("40 19:05.530"), 需用 DEC_LAT/DEC_LONG 十进制列
        ymin=2015, ymax=2024, years=10.0,
        net=r"pgh\pgh_pavementpublic.csv", wkt_col="geometry_wkt", dedupe=None, dedupe_col=None,
        stfips="42", counties=["003"]),
    "Seattle": dict(
        crash=r"seattle\accidents\seattle_sdot_collisions.csv",
        date_col="INCDATE", date_kind="parse",
        lat="y", lon="x",  # x=经度, y=纬度, 已转 WGS84
        ymin=2015, ymax=2026, years=11.0,
        net=r"seattle\seattle_streets.csv", wkt_col="WKT", dedupe=None, dedupe_col=None,
        stfips="53", counties=["033"]),
    "Denver": dict(
        crash=r"denver\accidents\denver_traffic_accidents.csv",
        date_col="first_occurrence_date", date_kind="epoch_ms",
        lat="geo_lat", lon="geo_lon",  # geo_lat=纬度, geo_lon=经度
        ymin=2015, ymax=2026, years=11.0,
        net=r"denver\denver_treatments.csv", wkt_col="WKT", dedupe="id", dedupe_col="MASTER_ID",
        stfips="08", counties=["031"]),
    "Austin": dict(
        crash=r"austin\accidents\austin_crash_level_records.csv",
        date_col="Crash timestamp (US/Central)", date_kind="parse",
        lat="latitude", lon="longitude",
        ymin=2015, ymax=2026, years=11.0,
        net=r"austin\austin_condition.csv", wkt_col="WKT", dedupe=None, dedupe_col=None,
        stfips="48", counties=["453", "491", "209"]),
}


def safe_wkt(txt):
    """解析单条 WKT; 失败/空返回 None。"""
    try:
        g = shapely.wkt.loads(txt)
        return g if g is not None and not g.is_empty else None
    except Exception:
        return None


def load_bgs(stfips, counties):
    """州-县过滤后的 BG: GEOID + geometry(4326) + ACS 收入(B19013_001E, <0 视为缺失)。"""
    g = gpd.read_file(TIGER.format(st=stfips))
    g = g[g["COUNTYFP"].isin(counties)].copy()
    g = g[["GEOID", "geometry"]].to_crs(4326)
    acs = pd.read_csv(ACS_FILE, dtype={"GEO_ID": str}, low_memory=False)
    acs["inc"] = pd.to_numeric(acs["B19013_001E"], errors="coerce")
    acs.loc[acs["inc"] < 0, "inc"] = np.nan
    b = g.merge(acs[["GEO_ID", "inc"]], left_on="GEOID", right_on="GEO_ID", how="left")
    return b.drop(columns="GEO_ID")


def crash_counts_by_bg(cfg, bgs, log):
    """窗口内 + 有效坐标的事故点 -> sjoin(within) -> 每 BG 事故数。"""
    df = pd.read_csv(BASE + "\\" + cfg["crash"],
                     usecols=[cfg["date_col"], cfg["lat"], cfg["lon"]], low_memory=False)
    log.append(f"  crash rows={len(df)}")
    if cfg["date_kind"] == "year":
        yr = pd.to_numeric(df[cfg["date_col"]], errors="coerce")
    elif cfg["date_kind"] == "epoch_ms":
        v = pd.to_numeric(df[cfg["date_col"]], errors="coerce")
        yr = pd.to_datetime(v, unit="ms", errors="coerce").dt.year
    else:
        yr = pd.to_datetime(df[cfg["date_col"]], errors="coerce").dt.year
    lat = pd.to_numeric(df[cfg["lat"]], errors="coerce")
    lon = pd.to_numeric(df[cfg["lon"]], errors="coerce")
    mask = (yr.between(cfg["ymin"], cfg["ymax"])
            & lat.notna() & lon.notna()
            & lat.between(-90, 90) & lon.between(-180, 180)
            & ~((lat == 0) & (lon == 0)))
    lat_v, lon_v = lat[mask].to_numpy(), lon[mask].to_numpy()
    log.append(f"  crash in window {cfg['ymin']}-{cfg['ymax']} with valid coords={mask.sum()}")
    if mask.sum() == 0:
        return pd.Series(dtype=float)
    # 分块 sjoin（NYC 227 万行防内存/时间失控）
    counts = []
    for i in range(0, len(lat_v), CHUNK):
        pts = gpd.GeoDataFrame(
            geometry=gpd.points_from_xy(lon_v[i:i + CHUNK], lat_v[i:i + CHUNK]),
            crs="EPSG:4326")
        j = gpd.sjoin(pts, bgs[["GEOID", "geometry"]], predicate="within", how="left")
        counts.append(j["GEOID"].value_counts())
    ser = pd.concat(counts)
    ser = ser.groupby(ser.index).sum()  # GEOID 可能跨块出现
    return ser


def network_miles_by_bg(cfg, bgs, log):
    """路网 WKT -> 测地线长度 -> 质心 -> BG -> 每 BG 路网英里。"""
    usecols = [cfg["wkt_col"]] + ([cfg["dedupe_col"]] if cfg["dedupe_col"] else [])
    df = pd.read_csv(BASE + "\\" + cfg["net"], usecols=usecols, low_memory=False)
    log.append(f"  net rows={len(df)}")
    if cfg["dedupe"] == "wkt":
        df = df.drop_duplicates(subset=[cfg["wkt_col"]])
    elif cfg["dedupe"] == "id" and cfg["dedupe_col"]:
        df = df.drop_duplicates(subset=[cfg["dedupe_col"]])
    txt = df[cfg["wkt_col"]].astype(str)
    bad = txt.isin(["nan", "None", "", "NaN", "null", "NULL"])
    log.append(f"  net rows after dedupe={len(df)}, empty wkt={bad.sum()}")
    geoms = []
    for t in txt[~bad].to_numpy():
        g = safe_wkt(t)
        if g is not None:
            geoms.append(g)
    log.append(f"  net parsed={len(geoms)}")
    lens = [GEOD.geometry_length(g) for g in geoms]
    cents = [g.centroid for g in geoms]
    gdf = gpd.GeoDataFrame({"len_m": lens}, geometry=cents, crs="EPSG:4326")
    j = gpd.sjoin(gdf, bgs[["GEOID", "geometry"]], predicate="within", how="left")
    j = j.dropna(subset=["GEOID"])
    miles = j.groupby("GEOID")["len_m"].sum() / 1609.344
    log.append(f"  net segments matched to BG={len(j)}/{len(gdf)}")
    return miles


def process_city(name, cfg):
    """单城全流程; 返回 (decile_df, summary_row, log)。失败抛异常由外层记录。"""
    log = [f"== {name} =="]
    bgs = load_bgs(cfg["stfips"], cfg["counties"])
    log.append(f"  BGs(county-filtered)={len(bgs)}, income nonnull={bgs.inc.notna().sum()}")
    miles = network_miles_by_bg(cfg, bgs, log)
    crash = crash_counts_by_bg(cfg, bgs, log)

    ker = bgs.merge(miles.rename("mi"), left_on="GEOID", right_index=True, how="inner")
    ker = ker[ker["inc"].notna()].copy()
    log.append(f"  kernel BGs (has network & income)={len(ker)}, total network mi={ker.mi.sum():.1f}")
    if len(ker) < 10:
        raise ValueError(f"kernel BGs < 10 ({len(ker)}), 无法分十分位")
    ker["decile"] = pd.qcut(ker["inc"], 10, labels=False, duplicates="drop") + 1
    ker = ker.merge(crash.rename("n_crash"), left_on="GEOID", right_index=True, how="left")
    ker["n_crash"] = ker["n_crash"].fillna(0).astype(int)
    log.append(f"  crashes matched to BG={int(ker.n_crash.sum())}, "
               f"window n={int(crash.sum())}")

    agg = ker.groupby("decile").agg(
        n_crash=("n_crash", "sum"),
        network_mi=("mi", "sum"),
        mean_inc=("inc", "mean"),
        n_bg=("GEOID", "size"))
    agg["rate_per_mi_per_year"] = agg["n_crash"] / agg["network_mi"] / cfg["years"]
    log.append("  decile table:")
    log.append(agg.round(2).to_string())
    rho, p = spearmanr(agg.index.to_numpy(), agg["rate_per_mi_per_year"].to_numpy())
    log.append(f"  Spearman(decile, rate) rho={rho:.4f}, p={p:.4f}")

    dec = agg.reset_index().copy()
    dec.insert(0, "city", name)
    dec = dec[["city", "decile", "n_crash", "network_mi", "rate_per_mi_per_year", "mean_inc"]]
    row = dict(city=name, n_bg=int(len(ker)), n_crash=int(agg.n_crash.sum()),
               network_mi=round(agg.network_mi.sum(), 3), years=cfg["years"],
               spearman_rho=round(rho, 4), spearman_p=round(p, 4),
               rate_d1=round(agg.loc[agg.index.min(), "rate_per_mi_per_year"], 4),
               rate_d10=round(agg.loc[agg.index.max(), "rate_per_mi_per_year"], 4))
    return dec, row, log


def main():
    all_log = []
    dec_frames = []
    summary_rows = []
    failures = []
    for name, cfg in CITIES.items():
        try:
            dec, row, log = process_city(name, cfg)
            dec_frames.append(dec)
            summary_rows.append(row)
            all_log.extend(log)
        except Exception as e:
            failures.append((name, str(e)))
            all_log.append(f"== {name} == FAILED: {e}")
            all_log.append(traceback.format_exc())
            print(f"[FAIL] {name}: {e}", flush=True)
        else:
            print(f"[OK]   {name}: n_bg={row['n_bg']} n_crash={row['n_crash']} "
                  f"rho={row['spearman_rho']} rate_d1={row['rate_d1']} rate_d10={row['rate_d10']}",
                  flush=True)

    out_txt = PROC + r"\crash_bg_analysis_out.txt"
    with open(out_txt, "w", encoding="utf-8") as f:
        f.write("\n".join(all_log))
    if dec_frames:
        dec_all = pd.concat(dec_frames, ignore_index=True)
        dec_all.to_csv(PROC + r"\crash_decile_by_city.csv", index=False)
    if summary_rows:
        pd.DataFrame(summary_rows).to_csv(PROC + r"\crash_decile_summary.csv", index=False)
    if failures:
        print(f"\nFAILURES ({len(failures)}):")
        for n, e in failures:
            print(f"  - {n}: {e}")
    print(f"\nDone. decile rows={sum(len(d) for d in dec_frames)}, summary rows={len(summary_rows)}")


if __name__ == "__main__":
    main()

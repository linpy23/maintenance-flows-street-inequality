# -*- coding: utf-8 -*-
"""A8 稳健性重跑 v2（纯本地）：
1) SF/NYC/Pittsburgh 长度加权空间连接（shapely 交点切分）替代质心法，重算 RQ1
2) tract 层聚合（TIGER 无 tract 文件 → 用 BG GEOID 前 11 位近似），重算 ρ
3) 族裔替代收入（ACS B02001/B03002 原始 .dat 重解析 → 非白人占比），六城重算 ρ
对照基准：质心法管线（复刻 rq1_decile_{city}.csv
"""
import os
import pandas as pd
import numpy as np
import geopandas as gpd
from scipy.stats import spearmanr

BASE = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..', 'data//raw'))

PROC = os.path.join(os.path.dirname(BASE), "processed")
TMP = r"data/raw/acs"

out = []
def log(s):
    out.append(str(s)); print(s)

# ---------------- ACS：收入 + 族裔（重解析原始 .dat 补 B02001_E001 总量与 B03002_E003 非西裔白人） ----------------
acs = pd.read_csv(BASE + r"\acs\acs_income_bg.csv", low_memory=False, dtype={"GEO_ID": str})
acs["inc"] = pd.to_numeric(acs["B19013_001E"], errors="coerce")
acs.loc[acs["inc"] < 0, "inc"] = np.nan
acs["county"] = acs["county"].astype(str).str.zfill(3)
acs["stco"] = acs["state"].astype(str).str.zfill(2) + acs["county"]
log(f"[ACS] BGs={len(acs)} with income={acs['inc'].notna().sum()}")

COUNTIES = {"06075", "36005", "36047", "36061", "36081", "36085", "42003", "53033", "08031", "48453", "48491", "48209"}

def parse_dat(path, colnames):
    rec = {}
    with open(path, encoding="utf-8", errors="replace") as fh:
        header = fh.readline().strip().split("|")
        idx = {h: i for i, h in enumerate(header)}
        keep = [(c, idx[c]) for c in colnames if c in idx]
        for line in fh:
            parts = line.rstrip("\n").split("|")
            geo = parts[0]
            if not geo.startswith("1500000US"):
                continue
            if geo[9:14] not in COUNTIES:
                continue
            r = rec.setdefault(geo[9:21], {})
            for c, i in keep:
                r[c] = parts[i] if i < len(parts) else ""
    return rec

b02001 = parse_dat(TMP + r"\acsdt5y2022-b02001.dat", ["B02001_E001"])
b03002 = parse_dat(TMP + r"\acsdt5y2022-b03002.dat", ["B03002_E003"])
tot = pd.Series({k: pd.to_numeric(v.get("B02001_E001", ""), errors="coerce") for k, v in b02001.items()}, name="tot")
wnh = pd.Series({k: pd.to_numeric(v.get("B03002_E003", ""), errors="coerce") for k, v in b03002.items()}, name="white_nh")
race = pd.concat([tot, wnh], axis=1).reset_index().rename(columns={"index": "GEO_ID"})
log(f"[ACS race] BGs with B02001 total={race['tot'].notna().sum()} with B03002 whiteNH={race['white_nh'].notna().sum()}")
acs = acs.merge(race, on="GEO_ID", how="left")
w_alone = pd.to_numeric(acs["B02001_002E"], errors="coerce")
acs["nonwhite_share"] = (1 - w_alone / acs["tot"]) * 100   # 非白人（任何族裔）占比
acs["minority_share"] = (1 - acs["white_nh"] / acs["tot"]) * 100  # 少数族裔（非西裔白人补集）占比
log(f"[ACS race] BGs with nonwhite_share={acs['nonwhite_share'].notna().sum()}")

# ---------------- TIGER BG 几何 ----------------
state_codes = ["06", "08", "36", "42", "48", "53"]
frames = []
for st in state_codes:
    g = gpd.read_file(BASE + rf"\acs\tiger\tl_2022_{st}_bg.shp")
    frames.append(g[["GEOID", "geometry"]])
bgs = pd.concat(frames, ignore_index=True).to_crs(4326)
bgs = bgs.merge(acs[["GEO_ID", "inc", "stco", "nonwhite_share", "minority_share"]],
                left_on="GEOID", right_on="GEO_ID", how="inner")
log(f"[TIGER] BG geometries joined={len(bgs)}")

CITIES = {
    "SF":         dict(file=r"sf\sf_pci_current.csv", val="pci_score", cls="functional_class",
                       stco=["06075"], vmin=1, gcol="line", utm=32610),
    "NYC":        dict(file=r"nyc\nyc_ratings.csv", val="systemrating", cls="road_type",
                       stco=["36005", "36047", "36061", "36081", "36085"], vmin=0.1,
                       dedupe_geom=True, latest="inspection", gcol="the_geom", utm=32618),
    "Pittsburgh": dict(file=r"pgh\pgh_pavementpublic.csv", val="estimatedoci", cls="domi_class",
                       stco=["42003"], vmin=1, gcol="geometry_wkt", utm=32617),
    "Seattle":    dict(file=r"seattle\seattle_streets.csv", val="PVMTCONDINDX1", cls="ARTCLASS",
                       stco=["53033"], vmin=1, gcol="WKT", utm=32610),
    "Denver":     dict(file=r"denver\denver_treatments.csv", val="EstimatedOCR", cls="VOLCLASS",
                       stco=["08031"], vmin=None, ordinal=True, gcol="WKT", utm=32613),
    "Austin":     dict(file=r"austin\austin_condition.csv", val="RIDE_COMFORT_INDEX", cls="GRADE",
                       stco=["48453", "48491", "48209"], vmin=None, gcol="WKT", utm=32614),
}
LENGTH_CITIES = ["SF", "NYC", "Pittsburgh"]

def load_geom(cfg):
    df = pd.read_csv(BASE + "\\" + cfg["file"], low_memory=False)
    gcol = cfg.get("gcol")
    if gcol not in df.columns:
        cand = [c for c in df.columns if c.lower() in ("the_geom", "geometry_wkt", "wkt", "line") or "geom" in c.lower()]
        gcol = cand[0]
    gdf = gpd.GeoDataFrame(df, geometry=gpd.GeoSeries.from_wkt(df[gcol].astype(str).replace("nan", None)), crs=4326)
    gdf = gdf[gdf.geometry.notna() & ~gdf.geometry.is_empty]
    if cfg.get("dedupe_geom"):
        gdf = gdf.sort_values(cfg["latest"]).drop_duplicates(subset=[gcol], keep="last")
    return gdf

def prep_val(gdf, cfg):
    if cfg.get("ordinal"):
        order = {"Excellent": 6, "Good": 5, "Fair": 4, "Poor": 3, "Very Poor": 2, "Failed": 1}
        gdf["val"] = gdf[cfg["val"]].astype(str).str.strip().map(order)
    else:
        gdf["val"] = pd.to_numeric(gdf[cfg["val"]], errors="coerce")
    if cfg.get("vmin") is not None:
        gdf = gdf[gdf["val"] >= cfg["vmin"]]
    gdf = gdf[gdf["val"].notna()].copy()
    gdf["pct"] = gdf["val"].rank(method="average", pct=True) * 100
    return gdf

def decile_table(bg, weight_col):
    """BG 表 → 收入十分位表（mean_pct 取 BG 间未加权均值，与基准同口径）"""
    bg = bg[bg["inc"].notna()].copy()
    bg["decile"] = pd.qcut(bg["inc"], 10, labels=False, duplicates="drop") + 1
    dec = bg.groupby("decile").agg(n_bg=("inc", "size"),
                                   n_seg=(weight_col, "sum"),
                                   mean_pct=("mean_pct", "mean"),
                                   mean_raw=("mean_raw", "mean"),
                                   mean_inc=("inc", "mean"))
    return dec

bg_store = {}

# ---------------- 主循环：质心法复现 + 长度加权（SF/NYC/PGH） ----------------
repro = {}
for city, cfg in CITIES.items():
    try:
        gdf = prep_val(load_geom(cfg), cfg)
        bgs_city = bgs[bgs.stco.isin(cfg["stco"])].copy()
        # --- 质心法（基准管线复现） ---
        cen = gdf.copy(); cen["geometry"] = cen.geometry.centroid
        j = gpd.sjoin(cen, bgs_city, predicate="within")
        j = j[j["inc"].notna()]
        bg_c = j.groupby("GEOID").agg(n_seg=("pct", "size"), mean_pct=("pct", "mean"),
                                      mean_raw=("val", "mean"), inc=("inc", "first")).reset_index()
        bg_c["nonwhite_share"] = bg_c["GEOID"].map(acs.set_index("GEO_ID")["nonwhite_share"])
        bg_c["minority_share"] = bg_c["GEOID"].map(acs.set_index("GEO_ID")["minority_share"])
        bg_store[(city, "centroid")] = bg_c
        rho_c, p_c = spearmanr(bg_c["inc"], bg_c["mean_pct"])
        repro[city] = (rho_c, p_c, len(bg_c), len(gdf), len(j))
        # 基准存储值
        base = pd.read_csv(PROC + rf"\rq1_decile_{city}.csv")
        rho_b, p_b = base["rho"].iloc[0], base["p"].iloc[0]
        log(f"[{city}] centroid repro rho={rho_c:+.4f} (p={p_c:.2e}) | stored rho={rho_b:+.4f} (p={p_b:.2e}) "
            f"| segs={len(gdf)} joined={len(j)} BGs={len(bg_c)}")
        if not np.isclose(rho_c, rho_b, atol=2e-3):
            log(f"[{city}] WARNING: repro rho != stored rho (data file may have changed since baseline)")
        # --- 长度加权连接（仅 SF/NYC/Pittsburgh） ---
        if city in LENGTH_CITIES:
            utm = cfg["utm"]
            segs_u = gdf[["pct", "val", "geometry"]].to_crs(utm)
            bgs_u = bgs_city[["GEOID", "inc", "geometry"]].to_crs(utm)
            pairs = gpd.sjoin(segs_u, bgs_u, predicate="intersects")
            pairs = pairs[pairs["inc"].notna()]
            seg_len = segs_u.geometry.length
            pairs["seg_len"] = seg_len.reindex(pairs.index).values
            geom_map = bgs_u["geometry"].to_dict()      # index_right 是右表 index 标签而非位置
            pairs["bg_geom"] = pairs["index_right"].map(geom_map)
            inter = pairs["geometry"].intersection(
                gpd.GeoSeries(pairs["bg_geom"].tolist(), index=pairs.index, crs=utm))
            pairs["w"] = inter.length
            pairs = pairs[pairs["w"] > 1e-9].copy()
            pairs["w_eff"] = pairs["w"] / pairs["seg_len"]           # 有效段数（跨 BG 按长度分摊）
            pairs["wp"] = pairs["w"] * pairs["pct"]
            pairs["wr"] = pairs["w"] * pairs["val"]
            bg_l = pairs.groupby("GEOID").agg(w=("w", "sum"), n_eff=("w_eff", "sum"),
                                              wp=("wp", "sum"), wr=("wr", "sum"),
                                              inc=("inc", "first")).reset_index()
            bg_l["mean_pct"] = bg_l["wp"] / bg_l["w"]
            bg_l["mean_raw"] = bg_l["wr"] / bg_l["w"]
            bg_l["nonwhite_share"] = bg_l["GEOID"].map(acs.set_index("GEO_ID")["nonwhite_share"])
            bg_l["minority_share"] = bg_l["GEOID"].map(acs.set_index("GEO_ID")["minority_share"])
            bg_store[(city, "length")] = bg_l
            rho_l, p_l = spearmanr(bg_l["inc"], bg_l["mean_pct"])
            log(f"[{city}] LENGTH-weighted rho={rho_l:+.4f} (p={p_l:.2e}) | pairs={len(pairs)} "
                f"seg_eff={bg_l['n_eff'].sum():.0f} BGs={len(bg_l)} | d_rho={rho_l - rho_c:+.4f}")
    except Exception as e:
        import traceback
        log(f"[{city}] FAILED: {e}\n{traceback.format_exc()[-800:]}")

# ---------------- 输出：长度加权 vs 质心法 对比 ----------------
log("")
log("=" * 100)
log("A1. 长度加权 vs 质心法（SF/NYC/Pittsburgh）：BG 级 ρ 对比")
log("=" * 100)
rows = []
for city in LENGTH_CITIES:
    bc = bg_store[(city, "centroid")]; bl = bg_store[(city, "length")]
    base = pd.read_csv(PROC + rf"\rq1_decile_{city}.csv")
    rho_b, p_b = base["rho"].iloc[0], base["p"].iloc[0]
    rc, pc = spearmanr(bc["inc"], bc["mean_pct"])
    rl, pl = spearmanr(bl["inc"], bl["mean_pct"])
    rows.append([city, rho_b, rc, rl, rl - rho_b, p_b, pc, pl, len(bc), len(bl),
                 int(bc["n_seg"].sum()), float(bl["n_eff"].sum().round(0))])
comp = pd.DataFrame(rows, columns=["city", "rho_stored", "rho_centroid", "rho_length", "d_rho_vs_stored",
                                   "p_stored", "p_centroid", "p_length", "n_bg_c", "n_bg_l", "n_seg_c", "n_seg_l"])
log(comp.round(4).to_string(index=False))
log("")
for city in LENGTH_CITIES:
    bl = bg_store[(city, "length")]
    dec = decile_table(bl, "n_eff")
    log(f"[{city}] 长度加权法十分位表（mean_pct 为 BG 间未加权均值）:")
    log(dec.round(1).to_string())
    g10 = bl[bl["inc"].notna()].copy()
    g10["decile"] = pd.qcut(g10["inc"], 10, labels=False, duplicates="drop") + 1
    d1 = g10[g10.decile == 1]["mean_pct"].mean(); d10 = g10[g10.decile == 10]["mean_pct"].mean()
    log(f"[{city}] 长度加权 D1={d1:.1f} D10={d10:.1f} 差={d10 - d1:+.1f} 百分位点")

# ---------------- A2. tract 层聚合（GEOID 前 11 位近似） ----------------
log("")
log("=" * 100)
log("A2. tract 层聚合（BG GEOID 前 11 位，TIGER 无 tract 文件）")
log("=" * 100)
tract_rows = []
for city in CITIES:
    for method in (["centroid", "length"] if city in LENGTH_CITIES else ["centroid"]):
        b = bg_store[(city, method)].copy()
        b["tract"] = b["GEOID"].str[:11]
        wcol = "n_eff" if method == "length" else "n_seg"
        tr = b.groupby("tract").agg(
            mean_pct=("mean_pct", lambda s: np.average(s, weights=b.loc[s.index, wcol])),
            inc=("inc", lambda s: np.average(s, weights=b.loc[s.index, wcol])),
            n_bg=("GEOID", "size")).reset_index()
        tr = tr[tr[["inc", "mean_pct"]].notna().all(axis=1)]
        rho_t, p_t = spearmanr(tr["inc"], tr["mean_pct"])
        rc, pc = spearmanr(b["inc"], b["mean_pct"])
        tract_rows.append([city, method, len(tr), rho_t, p_t, rc, rho_t - rc])
tr_cmp = pd.DataFrame(tract_rows, columns=["city", "method", "n_tract", "rho_tract", "p_tract",
                                           "rho_bg_same_method", "d_rho_tract_minus_bg"])
log(tr_cmp.round(4).to_string(index=False))

# ---------------- A3. 族裔替代收入 ----------------
log("")
log("=" * 100)
log("A3. 族裔替代收入：BG 非白人占比（1-白人占比）与 BG 平均状况百分位 Spearman")
log("=" * 100)
race_rows = []
for city in CITIES:
    for method in (["centroid", "length"] if city in LENGTH_CITIES else ["centroid"]):
        b = bg_store[(city, method)].copy()
        for race_col, label in [("nonwhite_share", "nonwhite(1-white_alone/total)"),
                                ("minority_share", "minority(1-whiteNH/total)")]:
            sub = b[[race_col, "mean_pct", "inc"]].dropna()
            rho_r, p_r = spearmanr(sub[race_col], sub["mean_pct"])
            rho_i, p_i = spearmanr(sub["inc"], sub["mean_pct"])
            race_rows.append([city, method, label, len(sub), rho_r, p_r, rho_i, rho_r - rho_i])
race_cmp = pd.DataFrame(race_rows, columns=["city", "method", "race_measure", "n_bg", "rho_race",
                                            "p_race", "rho_income_same_n", "d_rho_race_minus_income"])
log(race_cmp.round(4).to_string(index=False))

# ---------------- 保存 BG 级表 ----------------
for (city, method), b in bg_store.items():
    b.to_csv(PROC + rf"\robustness_bg_{city}_{method}.csv", index=False)
log("")
log("saved BG-level tables -> data/processed/robustness_bg_{city}_{method}.csv")

with open(PROC + r"\robustness_v2_out.txt", "w", encoding="utf-8") as f:
    f.write("\n".join(out))
log("written -> data/processed/robustness_v2_out.txt")

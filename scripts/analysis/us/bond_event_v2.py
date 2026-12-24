# -*- coding: utf-8 -*-
"""债券事件研究 v2 (Task B / blocker A4)
  Part 4: NYC 安慰剂断点 —— 对 NYC 评级 Gini 序列（2018–2026 年度 + 季度）做与 SF 相同的
          分段线性 SSE 网格断点搜索 + 置换检验；验证断点方法在无债券冲击城市不产生假断点。
          同时用 SF 序列（1994–2025，v1 同口径）作"真断点"锚定对照。
  Part 5: SF 收入分层 DID —— 债券期（2014–2018）维修路段按收入十分位分组，
          DID = (post 2019-25 − pre 2010-13) 维修段 − 同十分位从未维修对照；
          另报各十分位维修强度（债券维修份额 vs 路网份额）检验分配是否亲富。

输出：data/processed/bond_event_v2_out.txt
"""
import os

import numpy as np
import pandas as pd
import geopandas as gpd
import shapely

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
BASE = os.path.join(ROOT, "data", "raw")
PROC = os.path.join(ROOT, "data", "processed")
OUT_TXT = os.path.join(PROC, "bond_event_v2_out.txt")

log_lines = []


def log(s=""):
    log_lines.append(s)
    print(s, flush=True)


def fmt(x, nd=3):
    return "NA" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x:.{nd}f}"


def gini(x):
    x = np.asarray(x, dtype=float)
    x = x[~np.isnan(x)]
    if len(x) < 2:
        return np.nan
    x = np.sort(x)
    n = len(x)
    return (2 * np.sum(np.arange(1, n + 1) * x) / (n * np.sum(x))) - (n + 1) / n


def break_search(t, vals, min_per_seg):
    """分段线性 SSE 最小化网格断点搜索。t: 整数时间索引；返回 (bk, k1, k2, sse_break, gain)。"""
    sse_lin = np.sum((vals - np.polyval(np.polyfit(t, vals, 1), t)) ** 2)
    best = None
    for bk in range(int(t.min()) + min_per_seg, int(t.max()) - min_per_seg + 1):
        m1 = t <= bk
        m2 = t > bk
        if m1.sum() < min_per_seg or m2.sum() < min_per_seg:
            continue
        k1, b1 = np.polyfit(t[m1], vals[m1], 1)
        k2, b2 = np.polyfit(t[m2], vals[m2], 1)
        sse = (np.sum((vals[m1] - (k1 * t[m1] + b1)) ** 2)
               + np.sum((vals[m2] - (k2 * t[m2] + b2)) ** 2))
        if best is None or sse < best[0]:
            best = (sse, bk, k1, k2)
    if best is None:
        return None
    gain = (sse_lin - best[0]) / sse_lin
    return dict(bk=best[1], k1=best[2], k2=best[3], sse=best[0], gain=gain, sse_lin=sse_lin)


def perm_pvalue(t, vals, min_per_seg, observed_gain, n_perm=10000, seed=42):
    """置换检验：gain 是否显著大于随机重排序列的最大 gain。"""
    rng = np.random.default_rng(seed)
    cnt = 0
    for _ in range(n_perm):
        vp = rng.permutation(vals)
        r = break_search(t, vp, min_per_seg)
        if r is not None and r["gain"] >= observed_gain:
            cnt += 1
    return (cnt + 1) / (n_perm + 1)


# ============================================================ Part 4
def part4():
    log("===== Part 4: NYC 安慰剂断点（Gini 序列网格断点搜索 + 置换检验）=====")

    # --- NYC 年度序列（评级 1-10，排除 0=未评级；n>=1000/年）---
    nyc = pd.read_csv(os.path.join(BASE, "nyc", "nyc_ratings.csv"),
                      usecols=["inspection", "systemrating"], low_memory=False)
    nyc["t"] = pd.to_datetime(nyc["inspection"], errors="coerce")
    nyc = nyc[(nyc.systemrating > 0) & nyc.t.notna()].copy()
    nyc["yr"] = nyc.t.dt.year
    nyc["q"] = nyc.t.dt.year * 4 + nyc.t.dt.quarter
    yr_rows = []
    for y, s in nyc.groupby("yr")["systemrating"]:
        if len(s) >= 1000:
            yr_rows.append((y, len(s), gini(s.values)))
    yr_rows = [r for r in yr_rows if not np.isnan(r[2])]
    log(f"[NYC] 年度 Gini 序列 (n>=1000): {len(yr_rows)} 年 {[int(r[0]) for r in yr_rows]}")
    for y, n, g in yr_rows:
        log(f"    {int(y)}: n={n} gini={g:.4f}")
    ty = np.array([r[0] for r in yr_rows], dtype=float)
    gy = np.array([r[2] for r in yr_rows])
    ry = break_search(ty, gy, min_per_seg=4)
    if ry is not None:
        py = perm_pvalue(ty, gy, 4, ry["gain"])
        log(f"[NYC 年度] 最优断点={int(ry['bk'])} (k1={ry['k1']*1000:+.2f}e-3/yr, "
            f"k2={ry['k2']*1000:+.2f}e-3/yr, SSE gain={ry['gain']*100:.1f}%, "
            f"置换 p={py:.3f})  <- 无债券冲击城市")
    else:
        log("[NYC 年度] 网格内无可用断点（年数过少）")

    # --- NYC 季度序列（n>=1000/季度）---
    q_rows = []
    for q, s in nyc.groupby("q")["systemrating"]:
        if len(s) >= 1000:
            q_rows.append((q, len(s), gini(s.values)))
    q_rows = [r for r in q_rows if not np.isnan(r[2])]
    log(f"[NYC] 季度 Gini 序列 (n>=1000): {len(q_rows)} 个季度 "
        f"{int(min(r[0] for r in q_rows))} .. {int(max(r[0] for r in q_rows))}")
    tq = np.array([r[0] for r in q_rows], dtype=float)
    gq = np.array([r[2] for r in q_rows])
    rq = break_search(tq, gq, min_per_seg=8)
    if rq is not None:
        pq = perm_pvalue(tq, gq, 8, rq["gain"])
        bkq = int(rq["bk"])
        log(f"[NYC 季度] 最优断点={bkq//4}Q{bkq%4} (k1={rq['k1']*1000:+.2f}e-3/q, "
            f"k2={rq['k2']*1000:+.2f}e-3/q, SSE gain={rq['gain']*100:.1f}%, "
            f"置换 p={pq:.3f})")
    else:
        log("[NYC 季度] 网格内无可用断点")

    # --- SF 锚定对照（v1 同口径：1994–2025，n>=1000/年）---
    sfh = pd.read_csv(os.path.join(BASE, "sf", "sf_pci_history.csv"),
                      usecols=["pci_score", "pci_change_date"], low_memory=False)
    sfh["yr"] = pd.to_datetime(sfh["pci_change_date"], errors="coerce").dt.year
    sfh = sfh[(sfh.yr >= 1994) & (sfh.yr <= 2025)]  # v1 同口径窗口
    s_rows = []
    for y, s in sfh[(sfh.pci_score > 0)].groupby("yr")["pci_score"]:
        if len(s) >= 1000:
            s_rows.append((y, len(s), gini(s.values)))
    s_rows = [r for r in s_rows if not np.isnan(r[2])]
    ts = np.array([r[0] for r in s_rows], dtype=float)
    gs = np.array([r[2] for r in s_rows])
    rs = break_search(ts, gs, min_per_seg=4)
    if rs is not None:
        ps = perm_pvalue(ts, gs, 4, rs["gain"])
        log(f"[SF 锚定] 最优断点={int(rs['bk'])} (k1={rs['k1']*1000:+.2f}e-3/yr, "
            f"k2={rs['k2']*1000:+.2f}e-3/yr, SSE gain={rs['gain']*100:.1f}%, "
            f"置换 p={ps:.3f})  <- 真断点（2011 债券）对照")


# ============================================================ Part 5
def part5():
    log("\n===== Part 5: SF 收入分层 DID（债券期 2014–2018 维修路段）=====")
    h = pd.read_csv(os.path.join(BASE, "sf", "sf_pci_history.csv"), low_memory=False,
                    usecols=["cnn", "pci_score", "pci_change_date", "treatment_or_survey"])
    h["yr"] = pd.to_datetime(h["pci_change_date"], errors="coerce").dt.year
    h["cnn"] = pd.to_numeric(h["cnn"], errors="coerce")
    tr = h[h.treatment_or_survey.astype(str).str.strip() == "Treatment"]
    bond_tr = set(tr[(tr.yr >= 2014) & (tr.yr <= 2018)]["cnn"].dropna().astype(int).unique())
    never_tr = set(tr["cnn"].dropna().astype(int).unique())
    h3 = h[(h.pci_score > 0) & h.cnn.notna()].copy()
    h3["cnn"] = h3["cnn"].astype(int)

    def seg_mean(cnn_set, y0, y1):
        sub = h3[(h3.cnn.isin(cnn_set)) & (h3.yr >= y0) & (h3.yr <= y1)]
        return sub.groupby("cnn")["pci_score"].mean()

    pre_t = seg_mean(bond_tr, 2010, 2013)
    post_t = seg_mean(bond_tr, 2019, 2025)
    cand_c = set(h3[h3.yr.between(2010, 2013)].cnn.unique()) - never_tr
    pre_c = seg_mean(cand_c, 2010, 2013)
    post_c = seg_mean(cand_c, 2019, 2025)
    did_all = ((post_t.mean() - pre_t.mean()) - (post_c.mean() - pre_c.mean()))
    log(f"[SF DID 全样本] treated n={len(bond_tr)}: pre={pre_t.mean():.1f} -> "
        f"post={post_t.mean():.1f} | control n={len(cand_c)}: pre={pre_c.mean():.1f} -> "
        f"post={post_c.mean():.1f} | DID={did_all:+.1f}")

    # --- 收入十分位（路段质心 -> CA BG -> ACS 收入 -> 城内十分位）---
    cur = pd.read_csv(os.path.join(BASE, "sf", "sf_pci_current.csv"),
                      usecols=["cnn", "line"], low_memory=False)
    cur["cnn"] = pd.to_numeric(cur["cnn"], errors="coerce")
    cur = cur[cur.line.notna() & cur.cnn.notna()].copy()
    try:
        geoms = gpd.GeoSeries.from_wkt(cur["line"].astype(str))
    except Exception:
        geoms = gpd.GeoSeries(
            [shapely.from_wkt(w) if isinstance(w, str) and w not in ("nan", "") else None
             for w in cur["line"]], crs="EPSG:4326")
    seg = gpd.GeoDataFrame({"cnn": cur["cnn"].astype(int)},
                           geometry=gpd.GeoSeries(
                               shapely.centroid(np.asarray(geoms, dtype=object)),
                               crs="EPSG:4326"))
    seg = seg[seg.geometry.notna() & ~seg.geometry.is_empty].copy()
    bgs = gpd.read_file(os.path.join(BASE, "acs", "tiger", "tl_2022_06_bg.shp"))
    bgs = bgs[bgs.COUNTYFP == "075"][["GEOID", "geometry"]].to_crs(4326)
    acs = pd.read_csv(os.path.join(BASE, "acs", "acs_income_bg.csv"),
                      dtype={"GEO_ID": str}, low_memory=False)
    acs["inc"] = pd.to_numeric(acs["B19013_001E"], errors="coerce")
    acs.loc[acs["inc"] < 0, "inc"] = np.nan
    bgs = bgs.merge(acs[["GEO_ID", "inc"]], left_on="GEOID", right_on="GEO_ID", how="left")
    j = gpd.sjoin(seg, bgs[["GEOID", "inc", "geometry"]], predicate="within", how="left")
    j = j[j.inc.notna()].copy()
    bgs_k = bgs[bgs.inc.notna()]
    decile_of_bg = dict(zip(bgs_k.GEOID,
                            pd.qcut(bgs_k.inc, 10, labels=False, duplicates="drop") + 1))
    j["decile"] = j["GEOID"].map(decile_of_bg)
    j = j[j.decile.notna()]
    cnn_dec = dict(zip(j["cnn"], j["decile"]))
    log(f"[SF 收入分层] 路段->BG 匹配 {len(j)}/{len(seg)}，城内十分位（BG 收入 qcut，"
        f"{len(decile_of_bg)} 个 BG）")

    log("\n[SF DID 分十分位]（treated=债券期 2014-18 维修；control=从未维修且有 pre 观测）")
    log(f"{'dec':>3} {'n_t':>5} {'pre_t':>6} {'post_t':>7} {'n_c':>5} {'pre_c':>6} "
        f"{'post_c':>7} {'DID':>7}")
    for d in range(1, 11):
        t_set = {c for c in bond_tr if cnn_dec.get(c) == d}
        c_set = {c for c in cand_c if cnn_dec.get(c) == d}
        if len(t_set) < 10:
            log(f"{d:>3} treated n={len(t_set)} <10 -> 跳过该十分位")
            continue
        pt = seg_mean(t_set, 2010, 2013)
        pt2 = seg_mean(t_set, 2019, 2025)
        pc = seg_mean(c_set, 2010, 2013)
        pc2 = seg_mean(c_set, 2019, 2025)
        if len(pt) < 5 or len(pt2) < 5 or len(pc) < 5 or len(pc2) < 5:
            log(f"{d:>3} 窗口内观测不足 -> 跳过")
            continue
        did = (pt2.mean() - pt.mean()) - (pc2.mean() - pc.mean())
        log(f"{d:>3} {len(pt):>5} {pt.mean():>6.1f} {pt2.mean():>7.1f} "
            f"{len(pc):>5} {pc.mean():>6.1f} {pc2.mean():>7.1f} {did:>+7.1f}")

    # --- 维修强度 × 收入十分位（亲富检验）---
    log("\n[SF 维修强度 × 收入十分位]（债券期维修路段份额 vs 全路网份额）")
    net = pd.Series(cnn_dec.values()).value_counts()  # 全路网各十分位路段数（有收入匹配者）
    tr_dec = pd.Series([cnn_dec.get(c) for c in bond_tr if c in cnn_dec]).value_counts()
    log(f"{'dec':>3} {'net_n':>6} {'net%':>5} {'tr_n':>6} {'tr%':>5} {'tr_rate':>7}")
    for d in range(1, 11):
        nn = net.get(d, 0)
        nt = tr_dec.get(d, 0)
        log(f"{d:>3} {nn:>6} {nn/net.sum()*100:>5.1f} {nt:>6} {nt/tr_dec.sum()*100:>5.1f} "
            f"{nt/nn*100:>7.1f}%")
    if tr_dec.sum() > 0:
        d_share = [(tr_dec.get(d, 0) / tr_dec.sum(), net.get(d, 0) / net.sum())
                   for d in range(1, 11)]
        over = sum(max(a - b, 0) for a, b in d_share) / 2  # 相对过代表度（0~1）
        log(f"  债券维修份额 vs 路网份额的过度集中度（sum max(share_tr-share_net,0)/2）={over:.3f}")
    else:
        log("  债券维修路段无收入匹配 -> 无法计算集中度")


def main():
    os.makedirs(PROC, exist_ok=True)
    part4()
    part5()
    with open(OUT_TXT, "w", encoding="utf-8") as f:
        f.write("\n".join(log_lines))
    log(f"\nWrote {len(log_lines)} lines -> {OUT_TXT}")


if __name__ == "__main__":
    main()

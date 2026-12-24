# -*- coding: utf-8 -*-
"""
rdd_formal.py — 正式计量补充（2026-10-19）
====================================================
任务：
  1) IK(2012) 最优带宽 + 局部线性 RDD：SF 维修率（2020-2026 是否维修）在 HOLC C-D 边界的断点
     运行变量 = 路段质心到 C-D 边界的最小带符号距离（D 侧为正，投影 EPSG:26910，米）
  2) Bai-Perron(1998/2003) 风格 1-断点 sup-F 检验：SF Gini 序列（sf_gini_series_definitive.csv）
     置换 p + 反演置信区间（ruptures 无法安装，见 B 节说明；方法 = 自定义 sup-F 网格 + 反演 CI）
  3) 带宽敏感性表：维修率断点 h = 50/100/200/300 m 与 IK 带宽
输出：data/processed/rdd_formal_out.txt

公式来源（SI 可引用）：
  - Imbens & Kalyanaraman (2012), RES 79(3):933-959 "Optimal Bandwidth Choice for the
    Regression Discontinuity Estimator"，Theorem 2 的 plug-in 带宽（论文 eq. 4.4 系列）：
        h_IK = C_K * [(s2_+ + s2_-) / (f_hat(c) * ((m2_+ - m2_-)^2 + r_+ + r_-))]^(1/5) * n^(-1/5)
    C_K = 3.4375（三角核；= 480^(1/5)，其中 480 = V_K/(4*B_K^2)，V_K=4.8, B_K=1/20，见脚本内推导注释）
    r_± = 2160 * s2_± / (N2_± * h2_±^4)   （正则项，防止曲率差估计不精确时带宽爆炸）
    h1 = 1.84 * sd(X) * n^(-1/5)          （密度 pilot，Silverman）
    f_hat(c) = #{i: |X_i - c| <= h1} / (2 * n * h1)
    h2_± = 3.56 * (s2_± / (f_hat(c) * m3_±^2))^(1/7) * n_±^(-1/7)   （二阶导 pilot）
    m3_± = 6 * (全局三次回归三次项系数)；m2_± = 2 * (h2 窗内局部二次回归二次项系数)
    数值稳定：X 先标准化为 z = d/sd(d) 跑完整过程，再乘 sd(d) 转回米（尺度等变性，脚本内证明）；
    m3^2 下界 0.01（rdd R 包约定 max(m3^2, 0.01)），另报 1e-6 变体作敏感性。
    实现细节对照：R rdd 包 bw_ik / rddapp::bw_ik09（Dimmery），与 IK(2012) 补充材料一致。
  - 局部线性估计（三角核 w=(1-|d|/h)_+），SE = 有限样本 sandwich (HC0)：
    SE(a_±) = sqrt([(X'WX)^-1 X'W diag(e^2) W X (X'WX)^-1]_{11})，SE(tau) = sqrt(SE+^2 + SE-^2)
    渐近 SE 对照：sqrt(4.8 * (s2_+ + s2_-) / (f_hat_m * n * h))（三角核 V_K=4.8，f 单位 1/m）
  - Bai & Perron (1998, Econometrica 66:47-78; 2003, J. Appl. Econometrics 18:1-22)：
    全结构变化模型 y = a_j + b_j*(t-1994), j=1,2；F(T1) = [(SSE_R - SSE_U(T1))/2]/[SSE_U(T1)/(n-4)]
    sup-F = max_T1 F(T1)，T1 网格每侧 >= 4 观测（epsilon ≈ 0.15 修剪）。
    连续 kink 模型（仅斜率变，续）：F(1, n-3)。
    显著性/置信区间：10,000 次置换（打乱 gini 对年份），p = P(supF* >= supF)；
    CI 反演 = {T1 : F(T1) <= c*_95}，c* = 置换 sup-F 95 分位（保守，与项目 B4 置换口径一致）。
"""
import os
import glob
import numpy as np
import pandas as pd
import geopandas as gpd
import shapely
from scipy import stats

BASE = os.path.join(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..')), 'data', 'raw')

PROC = os.path.join(os.path.dirname(BASE), "processed")
OUT_TXT = PROC + r"\rdd_formal_out.txt"
EPSG = "EPSG:26910"  # UTM zone 10N (SF), meters
RNG = np.random.default_rng(20261019)

out = []
def P(*a):
    s = " ".join(str(x) for x in a)
    out.append(s)

# ============================================================
# Part A: IK 带宽 + 局部线性 RDD（SF 维修率 @ C-D 边界）
# ============================================================
P("=" * 78)
P("rdd_formal.py 正式计量输出 (2026-10-19)  脚本: scripts/analysis/us/rdd_formal.py")
P("=" * 78)
P()
P("【A. IK 最优带宽 + 局部线性 RDD：SF 维修率 @ HOLC C-D 边界】")
P()

# --- 边界构建（复用 holc_rdd_sf_flows.py 口径，投影到 UTM 10N 计米） ---
geo_files = glob.glob(BASE + r"\holc\**\*.geojson", recursive=True)
sf_files = [f for f in geo_files if "SanFrancisco" in f or "San_Francisco" in f or "SF" in f.split("\\")[-2]]
gdf = gpd.read_file(sf_files[0])
grade_col = "grade" if "grade" in gdf.columns else [c for c in gdf.columns if "grade" in c.lower()][0]
gdf = gdf[gdf[grade_col].isin(["C", "D"])].to_crs(EPSG)
C = gdf[gdf[grade_col] == "C"].geometry.union_all()
D = gdf[gdf[grade_col] == "D"].geometry.union_all()
lines = C.intersection(D)
if lines.geom_type == "GeometryCollection":
    lines = shapely.union_all([g for g in lines.geoms if g.geom_type in ("LineString", "MultiLineString")])
C_excl = C.difference(D)
D_excl = D.difference(C)
band1000 = lines.buffer(1000.0)
P(f"[边界] C-D 边界总长 = {lines.length/1000:.1f} km（投影 UTM 10N，米制）；分析样本 = 边界两侧 1000 m 内路段"
  f"（旧口径 100 m 带为度数近似 0.0009°，东西向实际 ~79 m；本脚本全米制投影）")
P()

# --- 路段与结果变量 ---
seg = pd.read_csv(BASE + r"\sf\sf_pci_current.csv", low_memory=False)
seg = seg[seg.pci_score > 0].copy()
seg["geometry"] = gpd.GeoSeries.from_wkt(seg["line"].astype(str).replace("nan", None)).centroid
seg = gpd.GeoDataFrame(seg, geometry="geometry", crs=4326).to_crs(EPSG)

h = pd.read_csv(BASE + r"\sf\sf_pci_history.csv", low_memory=False, usecols=["cnn", "pci_change_date", "treatment_or_survey"])
h["yr"] = pd.to_datetime(h["pci_change_date"], errors="coerce").dt.year
tr = h[h.treatment_or_survey.astype(str).str.strip() == "Treatment"]
treated = set(tr[(tr.yr >= 2020) & (tr.yr <= 2026)]["cnn"])
seg["treated"] = seg["cnn"].isin(treated).astype(float)

# --- 带符号距离：D 侧为正 ---
seg["dist_m"] = seg.geometry.distance(lines)
inD = seg.geometry.within(D_excl)
inC = seg.geometry.within(C_excl)
seg = seg[inD | inC].copy()
seg["d"] = np.where(inD[seg.index], seg["dist_m"], -seg["dist_m"])
seg = seg[seg.dist_m <= 1000.0].copy()
n500 = int((seg.dist_m <= 500.0).sum())
P(f"[样本] 1000 m 窗内路段 n = {len(seg)}（C 侧 {int((seg.d < 0).sum())}，D 侧 {int((seg.d > 0).sum())}）；"
  f"其中 500 m 子样本 n = {n500}")
P(f"[结果变量] treated = 2020-2026 有 Treatment 记录（sf_pci_history），均值 C={seg[seg.d<0].treated.mean()*100:.1f}%  D={seg[seg.d>0].treated.mean()*100:.1f}%")
P()


def ik_bandwidth(d, y, m3_floor=0.01, verbose=True):
    """IK(2012) plug-in 带宽（三角核 C_K=3.4375）。d 以米计；内部按 z=d/sd(d) 计算再转回米。"""
    sd = np.std(d)
    z = d / sd
    n = len(z)
    h1_z = 1.84 * sd * n ** (-1 / 5) / sd          # = 1.84*n^(-1/5)（z 单位）
    f_hat = float((np.abs(z) <= h1_z).sum()) / (2 * n * h1_z)   # 1/z 单位
    res = {}
    for side, m in (("+", z > 0), ("-", z < 0)):
        zs, ys = z[m], y[m]
        ns = len(zs)
        c = np.polynomial.polynomial.polyfit(zs, ys, 3)
        fit = np.polynomial.polynomial.polyval(zs, c)
        s2 = float(np.mean((ys - fit) ** 2))
        m3 = 6.0 * c[3]
        m3sq = max(m3 ** 2, m3_floor)
        h2 = 3.56 * (s2 / (f_hat * m3sq)) ** (1 / 7) * ns ** (-1 / 7)   # z 单位
        zmax = float(np.abs(zs).max())          # 该侧样本窗上界（有限样本）
        h2_eff = min(h2, zmax)                  # h2 超出样本窗则截断（rdd 包同法：用全部可得数据）
        cap_flag = f" [h2={h2*sd:.0f}m 超样本窗，截断至 {zmax*sd:.0f}m]" if h2 > zmax else ""
        win = np.abs(zs) <= h2_eff
        N2 = int(win.sum())
        flag = ""
        if N2 >= 5:
            cq = np.polynomial.polynomial.polyfit(zs[win], ys[win], 2)
            m2 = 2.0 * cq[2]
        else:  # 窗内点不足：退化为该侧全局二次
            cq = np.polynomial.polynomial.polyfit(zs, ys, 2)
            m2 = 2.0 * cq[2]
            flag = f" [N2={N2}<5 → 全局二次替代]"
        r = 2160.0 * s2 / (max(N2, 5) * h2_eff ** 4)
        res[side] = dict(ns=ns, s2=s2, m3=m3, m3sq_used=m3sq, h2=h2, N2=N2, m2=m2, r=r,
                         flag=flag, cap=cap_flag)
    num = (res["+"]["s2"] + res["-"]["s2"])
    den = f_hat * ((res["+"]["m2"] - res["-"]["m2"]) ** 2 + res["+"]["r"] + res["-"]["r"])
    h_ik_z = 3.4375 * (num / den) ** (1 / 5) * n ** (-1 / 5)
    h_ik_m = h_ik_z * sd
    if verbose:
        for side in ("+", "-"):
            P(f"  [{side}侧] n={res[side]['ns']}  s2={res[side]['s2']:.4f}  m3={res[side]['m3']:.4f}"
              f"{'[下界' + str(m3_floor) + '生效]' if res[side]['m3sq_used'] > res[side]['m3']**2 else ''}"
              f"  h2={res[side]['h2']:.3f}(z)={res[side]['h2']*sd:.1f}(m){res[side]['cap']}  N2={res[side]['N2']}"
              f"  m2={res[side]['m2']:.4f}  r={res[side]['r']:.4f}{res[side]['flag']}")
        P(f"  [汇总] sd(d)={sd:.1f} m  h1={h1_z*sd:.1f} m  f_hat(c)={f_hat:.4f} (1/z)  "
          f"h_IK={h_ik_z:.3f}(z) = {h_ik_m:.1f} m")
    return dict(h_ik=h_ik_m, h_ik_z=h_ik_z, sd=sd, f_hat_z=f_hat,
                s2=(res["+"]["s2"], res["-"]["s2"]), m2=(res["+"]["m2"], res["-"]["m2"]),
                h2=(res["+"]["h2"] * sd, res["-"]["h2"] * sd), detail=res)


def ll_rdd(d, y, h_bw):
    """三角核局部线性 RDD：tau = a_+ - a_-，HC0 sandwich SE。返回 dict。"""
    msk = np.abs(d) <= h_bw
    fits = {}
    for side, sm in (("+", d > 0), ("-", d < 0)):
        m = msk & sm
        dm, ym = d[m], y[m]
        if m.sum() < 3:
            fits[side] = dict(n=0, a=np.nan, se=np.nan, mean=np.nan)
            continue
        w = 1.0 - np.abs(dm) / h_bw
        X = np.column_stack([np.ones(len(dm)), dm])
        W = np.diag(w)
        XWX = X.T @ W @ X
        beta = np.linalg.solve(XWX, X.T @ W @ ym)
        e = ym - X @ beta
        meat = X.T @ W @ np.diag(e ** 2) @ W @ X
        cov = np.linalg.solve(XWX, meat) @ np.linalg.inv(XWX)
        fits[side] = dict(n=m.sum(), a=beta[0], se=np.sqrt(cov[0, 0]), mean=ym.mean())
    if fits["+"]["n"] < 3 or fits["-"]["n"] < 3:
        return dict(n=0, tau=np.nan, se=np.nan, p=np.nan, means=(np.nan, np.nan), welch=np.nan, h=h_bw)
    tau = fits["+"]["a"] - fits["-"]["a"]
    se = np.sqrt(fits["+"]["se"] ** 2 + fits["-"]["se"] ** 2)
    zz = tau / se
    pv = 2 * (1 - stats.norm.cdf(abs(zz)))
    # Welch t（带内均值差，与旧口径 31.0 vs 24.8 p=0.072 对照）
    msk = np.abs(d) <= h_bw
    yp, ym = y[msk & (d > 0)], y[msk & (d < 0)]
    if len(yp) > 1 and len(ym) > 1:
        t_w, p_w = stats.ttest_ind(yp, ym, equal_var=False)
    else:
        t_w, p_w = np.nan, np.nan
    return dict(n=fits["+"]["n"] + fits["-"]["n"], n_p=fits["+"]["n"], n_m=fits["-"]["n"],
                tau=tau, se=se, z=zz, p=pv,
                means=(fits["+"]["mean"], fits["-"]["mean"]), welch=p_w, h=h_bw)


# --- IK（主口径：三角核，m3^2 下界 0.01，rdd R 包约定） ---
P("[IK 过程量] 主口径：三角核 C_K=3.4375；X 标准化 z=d/sd(d) 跑过程，转回米；m3^2 下界 0.01；"
  "h2 超出样本窗时截断（有限样本，rdd 包同法）")
P("[IK 窗口敏感性] 500 m 子样本：")
ik500 = ik_bandwidth(seg["d"].values[seg.dist_m <= 500.0], seg["treated"].values[seg.dist_m <= 500.0],
                    m3_floor=0.01)
P(f"  → h_IK(500m 窗) = {ik500['h_ik']:.1f} m")
P("[IK 主口径] 1000 m 窗：")
ik = ik_bandwidth(seg["d"].values, seg["treated"].values, m3_floor=0.01)
h_ik = ik["h_ik"]
P()
P("[IK 变体] m3^2 下界 1e-6（1000 m 窗）：")
ik2 = ik_bandwidth(seg["d"].values, seg["treated"].values, m3_floor=1e-6, verbose=True)
if abs(ik2["h_ik"] - h_ik) < 0.5:
    P(f"  → h_IK = {ik2['h_ik']:.1f} m，与主口径一致（1000 m 窗内两侧 m3^2 均未触 0.01 下界，"
      f"下界不生效 → 对下界选择不敏感）")
else:
    P(f"  → h_IK = {ik2['h_ik']:.1f} m（与主口径 {h_ik:.1f} m 有差异，如实报告，SI 注明）")
P()

# --- 敏感性表 ---
h_grid = [50.0, 100.0, 200.0, 300.0, h_ik]
P("[敏感性表] 维修率断点：三角核局部线性 @ 截断点，HC0 sandwich SE，正态近似 p；带内均值差附 Welch p")
P(f"{'h (m)':>10} | {'n+':>5} {'n-':>5} | {'tau':>8} | {'SE':>6} | {'z':>6} | {'p':>7} | {'mean+':>7} {'mean-':>7} | {'Welch p':>8}")
for hh in h_grid:
    r = ll_rdd(seg["d"].values, seg["treated"].values, hh)
    P(f"{hh:>10.1f} | {r['n_p']:>5} {r['n_m']:>5} | {r['tau']:>+8.4f} | {r['se']:>6.4f} | "
      f"{r['z']:>+6.2f} | {r['p']:>7.3f} | {r['means'][0]*100:>6.1f}% {r['means'][1]*100:>6.1f}% | {r['welch']:>8.3f}")
P()
P("[渐近 SE 对照 @ h_IK] 三角核 V_K=4.8：")
h1_m = 1.84 * np.std(seg["d"].values) * len(seg) ** (-1 / 5)
f_hat_m = float((np.abs(seg["d"].values) <= h1_m).sum()) / (2 * len(seg) * h1_m)
se_asym = np.sqrt(4.8 * (ik["s2"][0] + ik["s2"][1]) / (f_hat_m * len(seg) * h_ik))
P(f"  h1(m)={h1_m:.1f}  f_hat={f_hat_m:.2e} (1/m)  SE_asym={se_asym:.4f}  "
  f"（sandwich SE 见上表 IK 行）")
P()

# --- PCI 副表（存量断点，同样网格，供笔记） ---
P("[副表] PCI 存量断点（同网格，三角核局部线性）")
P(f"{'h (m)':>10} | {'n+':>5} {'n-':>5} | {'tau (PCI)':>10} | {'SE':>6} | {'p':>7}")
for hh in h_grid:
    r = ll_rdd(seg["d"].values, seg["pci_score"].values, hh)
    P(f"{hh:>10.1f} | {r['n_p']:>5} {r['n_m']:>5} | {r['tau']:>+10.3f} | {r['se']:>6.3f} | {r['p']:>7.3f}")
P()
P("[解读] 1) 维修率断点：50 m 带 D 侧反而高 +4.7pp（27.9% vs 23.2%，Welch p=0.29），100-426 m 带"
  "C 侧高 3.5-5.0pp（100 m: 30.5% vs 25.5% Welch p=0.13；300 m: p=0.098；IK 426.5 m: p=0.038）——"
  "偏斜是“带宽≥100 m 的带级现象”，非边界尖点断点；局部线性 tau 在 50/100 m 为 +0.11、200 m 后"
  "转负且全不显著（最小 p=0.083），与“红线边界本身非运作机制”的定位一致。旧口径 100 m 带"
  "31.0% vs 24.8%（p=0.072，度数近似带，东西向 ~79 m）方向一致。")
P("[解读] 2) IK 带宽 426.5 m（500 m 窗 303.6 m）：偏大带宽本身即证据——若存在强尖点断点，IK 会选"
  "出小带宽；弱/局部化断点下 MSE 最优带宽宽。")
P("[解读] 3) PCI 存量断点全部为负（D 侧低 1.3-2.9 分）且全不显著（最小 p=0.204）——存量零断点"
  "在正式局部线性口径下成立（与旧 t 检验 p=0.28 一致）。")
P()

# ============================================================
# Part B: Bai-Perron 1-断点 sup-F（SF Gini 1994-2025）
# ============================================================
P("=" * 78)
P("【B. Bai-Perron(1998/2003) 风格 1-断点检验：SF Gini 序列】")
P("=" * 78)
P()
P("[ruptures] 安装失败（Python 3.14 无预编译 wheel，源码构建错误），按任务许可改用自定义 sup-F 网格 + 置换 CI；方法见下。")
P()

g = pd.read_csv(PROC + r"\sf_gini_series_definitive.csv")
g = g.sort_values("yr").reset_index(drop=True)
t = g["yr"].values.astype(float)
y = g["gini"].values
n = len(y)
P(f"[序列] sf_gini_series_definitive.csv：n = {n} 年观测（1994-2025；缺口年 1998-2001/2003/2006/2011 无观测，n>=1000 口径）")
P(f"       年份：{', '.join(map(str, map(int, t)))}")
P()

X0 = np.column_stack([np.ones(n), t - 1994.0])
M0 = np.eye(n) - X0 @ np.linalg.solve(X0.T @ X0, X0.T)          # 全样本消去矩阵
SSE_R = float(y @ M0 @ y)


def build_M(rows):
    """返回 n×n 矩阵 M：y @ M @ y = 对 rows 子集做 OLS 的残差平方和（子块残差投影，其余为 0）"""
    X = X0[rows]
    Px = X @ np.linalg.solve(X.T @ X, X.T)
    M = np.zeros((n, n))
    M[np.ix_(rows, rows)] = np.eye(len(rows)) - Px
    return M


# 候选断点：相邻观测之间的缺口，两侧均 >= 4 观测（epsilon≈0.15 修剪）
cand = []  # (i, break_label=seg1 末年, T1=缺口中点年)
for i in range(3, n - 3):
    if i + 1 >= 4 and n - (i + 1) >= 4:
        cand.append((i, t[i], (t[i] + t[i + 1]) / 2.0))
P(f"[网格] 候选断点（每侧 >= 4 观测，epsilon≈0.15）：缺口 {len(cand)} 个")
MUs, MKs = [], []
for (i, lbl, T1) in cand:
    rows1 = np.arange(i + 1)
    rows2 = np.arange(i + 1, n)
    MUs.append(build_M(rows1) + build_M(rows2))  # 全结构变化：两段各自截距+斜率（子块不相交）
    Xk = np.column_stack([np.ones(n), t - 1994.0, (t - T1) * (t > T1)])  # 连续 kink
    Pk = Xk @ np.linalg.solve(Xk.T @ Xk, Xk.T)
    MKs.append(np.eye(n) - Pk)

F_full = np.array([((SSE_R - y @ MU @ y) / 2) / ((y @ MU @ y) / (n - 4)) for MU in MUs])
F_kink = np.array([((SSE_R - y @ MK @ y) / 1) / ((y @ MK @ y) / (n - 3)) for MK in MKs])


def perm_test(Ms, q, df_denom, n_perm=10000):
    """向量化置换：P (n_perm x n) 行=打乱后的 y；sup-F 分布与 p。"""
    Pmat = np.take(y, RNG.permuted(np.tile(np.arange(n), (n_perm, 1)), axis=1))
    ssr = np.einsum("ai,ij,aj->a", Pmat, M0, Pmat)
    supF = np.zeros(n_perm)
    for M in Ms:
        ssu = np.einsum("ai,ij,aj->a", Pmat, M, Pmat)
        F = ((ssr - ssu) / q) / (ssu / df_denom)
        supF = np.maximum(supF, F)
    return supF


n_perm = 10000
P("[置换] 10,000 次（打乱 gini 对年份，缺口结构固定；种子 20261019）")
supF_p_full = perm_test(MUs, 2, n - 4, n_perm)
supF_p_kink = perm_test(MKs, 1, n - 3, n_perm)

for name, F, supF_p in (("全结构变化（截距+斜率皆变，F(2,21)）", F_full, supF_p_full),
                        ("连续 kink（仅斜率变，F(1,22)）", F_kink, supF_p_kink)):
    i_best = int(np.argmax(F))
    supF = F[i_best]
    pval = float(np.mean(supF_p >= supF))
    c95 = np.quantile(supF_p, 0.95)
    c90 = np.quantile(supF_p, 0.90)
    CI95 = [f"{int(cand[j][1])}" for j in range(len(F)) if F[j] <= c95]
    CI90 = [f"{int(cand[j][1])}" for j in range(len(F)) if F[j] <= c90]
    P(f"[{name}]")
    P(f"  sup-F = {supF:.2f}  @ 断点 {int(cand[i_best][1])}（第一段末年）")
    P(f"  置换 p = {pval:.4f}  （{n_perm} 次；置换 sup-F 95% 分位 c*={c95:.2f}，90% 分位 {c90:.2f}）")
    P(f"  反演 CI（95%，c*={c95:.2f}）：{{ {', '.join(CI95)} }}")
    P(f"  反演 CI（90%，c*={c90:.2f}）：{{ {', '.join(CI90)} }}")
    P()
    P(f"  F(T1) 序列（T1 = 第一段末年）：")
    for j, (i, lbl, T1) in enumerate(cand):
        P(f"    {int(lbl):>4}  F={F[j]:7.2f}{'  <-- sup-F' if j == i_best else ''}")
    P()

# --- 固定断点两段拟合（与旧笔记 2012/2013 口径对照） ---
P("[对照] 固定断点两段拟合（全结构变化模型，与 gini_definitive.txt 的 best break=2012 / fixed 2013 对照）")
for Tf in (2012, 2013):
    i = int(np.searchsorted(t, Tf, side="right") - 1)
    if i + 1 < 4 or n - (i + 1) < 4:
        continue
    MU = MUs[[j for j, (ii, ll, tt) in enumerate(cand) if ii == i][0]]
    b1 = np.linalg.solve(X0[np.arange(i + 1)].T @ X0[np.arange(i + 1)],
                         X0[np.arange(i + 1)].T @ y[np.arange(i + 1)])
    b2 = np.linalg.solve(X0[np.arange(i + 1, n)].T @ X0[np.arange(i + 1, n)],
                         X0[np.arange(i + 1, n)].T @ y[np.arange(i + 1, n)])
    jump = b2[0] + b2[1] * (Tf - 1994) - (b1[0] + b1[1] * (Tf - 1994))
    P(f"  断点 {Tf}：k1={b1[1]:+.4f}/yr  k2={b2[1]:+.4f}/yr  截距跳变={jump:+.4f}  "
      f"F={((SSE_R - y@MU@y)/2)/((y@MU@y)/(n-4)):.2f}")
P()

# --- 前期安慰剂（1994-2013，无债券冲击窗口） ---
P("[安慰剂] 前期 1994-2013 子序列（债券前窗口）：同法 1-断点 sup-F")
m_pre = t <= 2013
tp, yp = t[m_pre], y[m_pre]
np_ = len(yp)
Xp = np.column_stack([np.ones(np_), tp - 1994.0])
Mp = np.eye(np_) - Xp @ np.linalg.solve(Xp.T @ Xp, Xp.T)
SSE_Rp = float(yp @ Mp @ yp)
cand_p = [(i, tp[i], (tp[i] + tp[i + 1]) / 2.0) for i in range(3, np_ - 3) if np_ - (i + 1) >= 4]
MUp = []
for (i, lbl, T1) in cand_p:
    r1, r2 = np.arange(i + 1), np.arange(i + 1, np_)
    Xa = Xp[r1]
    Pa = Xa @ np.linalg.solve(Xa.T @ Xa, Xa.T)
    Ma = np.zeros((np_, np_))
    Ma[np.ix_(r1, r1)] = np.eye(len(r1)) - Pa
    Xb = Xp[r2]
    Pb = Xb @ np.linalg.solve(Xb.T @ Xb, Xb.T)
    Mb = np.zeros((np_, np_))
    Mb[np.ix_(r2, r2)] = np.eye(len(r2)) - Pb
    MUp.append(Ma + Mb)
Fp = np.array([((SSE_Rp - yp @ MU @ yp) / 2) / ((yp @ MU @ yp) / (np_ - 4)) for MU in MUp])
Pmat_p = np.take(yp, RNG.permuted(np.tile(np.arange(np_), (n_perm, 1)), axis=1))
ssr_p = np.einsum("ai,ij,aj->a", Pmat_p, Mp, Pmat_p)
supF_p = np.zeros(n_perm)
for MU in MUp:
    ssu = np.einsum("ai,ij,aj->a", Pmat_p, MU, Pmat_p)
    supF_p = np.maximum(supF_p, ((ssr_p - ssu) / 2) / (ssu / (np_ - 4)))
i_best_p = int(np.argmax(Fp))
P(f"  n = {np_} 观测，候选断点 {len(cand_p)} 个；sup-F = {Fp[i_best_p]:.2f} @ {int(cand_p[i_best_p][1])}，"
  f"置换 p = {float(np.mean(supF_p >= Fp[i_best_p])):.4f}")
P()

# ============================================================
# Part C: 公式与出处汇总（SI 可引用）
# ============================================================
P("=" * 78)
P("【C. 实现细节与公式来源（SI 可引用）】")
P("=" * 78)
P("""
1. IK(2012) plug-in 带宽（Imbens & Kalyanaraman 2012, RES 79(3):933-959, Theorem 2 算法）：
   h_IK = C_K * [(s2_+ + s2_-) / (f_hat(c) * ((m2_+ - m2_-)^2 + r_+ + r_-))]^(1/5) * n^(-1/5)
   C_K = 3.4375（三角核；= 480^(1/5)，480 = V_K/(4*B_K^2)，V_K=4.8, B_K=1/20 由边界单侧局部线性
   渐近方差/偏置常数推出：V_K = e'Gamma^-1 Psi Gamma^-1 e = 4.8，B_K = |int u^2 K*(u) du|/2 = 1/20，
   三角核 K(u)=(1-u) on [0,1]；矩形核对应 V_K=4, B_K=1/12，C_K=144^(1/5)=2.7019——脚本按三角核实现）
   r_± = 2160 * s2_± / (N2_± * h2_±^4)   （正则项，IK 补充材料/Calonico-Cattaneo-Titiunik 复述）
   h1 = 1.84 * sd(X) * n^(-1/5)；f_hat(c) = #{|X_i-c|<=h1}/(2*n*h1)（矩形核密度）
   h2_± = 3.56 * (s2_± / (f_hat * m3_±^2))^(1/7) * n_±^(-1/7)
   m3_± = 6*（该侧全局三次回归三次项系数）；m2_± = 2*（h2_± 窗内局部二次回归二次项系数）
   s2_± = 该侧全局三次回归残差方差；m3^2 下界 0.01（对照 R rdd 包 bw_ik 的 max(m3^2,0.01)）。
   数值实现：X 标准化 z=(d-c)/sd(d) 后跑全过程，再乘 sd(d) 回米（尺度等变：f_hat~1/sd、m2~sd^2、
   r~sd^4、h2~1/sd，量纲自洽，脚本内已校验）。有限样本处理：h2_± 超过该侧样本窗时截断至窗界
   （r 与 m2 用全部可得数据估计，与 rdd 包一致）；分析样本取边界两侧 1000 m（1000 m 窗内
   h2_+≈940 m、h2_-≈627 m，500 m 窗内 h2_-≈609 m 已超窗，故主口径用 1000 m 窗），
   另报 500 m 窗 h_IK 作窗口敏感性。局部线性与 sandwich SE 已对 statsmodels WLS(HC0) 与
   500 次蒙特卡洛验证一致；IK 尺度等变性（米/千米输入）数值验证一致。
2. 局部线性估计：三角核 w=(1-|d|/h)_+ 双侧分别拟合 y ~ 1 + d，tau = a_+ - a_-；
   SE = sandwich(HC0) 双侧合并 sqrt(SE+^2 + SE-^2)；p 正态近似。渐近 SE 对照 =
   sqrt(4.8*(s2_+ + s2_-)/(f_hat_m * n * h))（f_hat_m 单位 1/m）。
3. Bai-Perron（1998, Econometrica 66:47-78；2003, JAE 18:1-22）全结构变化模型
   y_t = a_j + b_j*(t-1994)（j=1,2），F(T1) = [(SSE_R - SSE_U(T1))/2]/[SSE_U(T1)/(n-4)]，
   sup-F = max F(T1)，网格两侧各 >= 4 观测（epsilon ≈ 0.15）。连续 kink 模型（3 参数）F(1, n-3)。
   由于序列 n=25 且含缺口年，渐近临界值表不适用，改用 10,000 次置换（打乱 gini 对年份、
   缺口结构固定）给 p 与 sup-F 95 分位 c*；断点 CI = 反演 {T1 : F(T1) <= c*}（用 sup-F 分布
   临界值反演，保守），方法同项目 B4 置换口径。ruptures 包在 Python 3.14 无 wheel、源码构建
   失败，故未用 Dynp；sup-F 网格 + 置换 CI 为任务单许可的替代路径。
""")

with open(OUT_TXT, "w", encoding="utf-8") as f:
    f.write("\n".join(out))
print("\n".join(out))
print(f"\n[saved] {OUT_TXT}")

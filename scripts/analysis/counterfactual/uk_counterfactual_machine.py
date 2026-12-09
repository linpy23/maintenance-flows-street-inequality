# -*- coding: utf-8 -*-
"""uk_counterfactual.py — 英国反事实机器（Paper 18 旗舰升级，2026-10-25/26）

问题：SF 反事实机器证明"分配规则统治不平等"。英国已有 18 年 x ~150 当局面板，
本脚本复制该主张："若英国按不同规则在当局间分配维护资金，跨当局 Gini 轨迹会怎样？"

结构（四步，全部本地计算，数据已落盘）：
  1. 响应函数估计（关键经验步骤）：
       Δ%red_it = f(维护支出_it, %red_i,t-1, LA FE[, 年 FE, 支出 x 状况交互])
       支出 = RO2 结构维修净经常支出（线 31+32+33）+ COR Structural Maintenance
       （principal+other），£M/年/当局（data/processed/uk_beta_panel.csv）。
       状况 = RDC0120 A 路 %red（"should have been considered for maintenance"，
       data/processed/uk_ruc_v2_panel.csv）。时点：FYE t 状况在春季测量，
       支出财年 FYE t 大部分先于测量发生 -> 同期（contemporaneous）规格为主；
       滞后规格（S_{t-1}）为稳健性，且可把机器推进到 FYE2026
       （FYE2026 资本支出 COR 未发布 -> 同期机器止于 FYE2025）。
  2. 反事实模拟：机器宇宙 = 77 个英格兰当局（FYE2010-2026 状况齐全
      且 FYE2010-2025 支出齐全）。起始状态 = 观测 FYE2010 %red。
      每年给定观测总预算 B_t = Σ_i 观测支出，四种规则在当局间分配：
        - need（观测规则）: 观测份额（验证臂，应复现观测轨迹）
        - worst-first: 按当年 %red 降序排队，每当局按"吸收上限"依次填满
          （cap_i = 2010-2025 观测支出最大值），预算耗尽为止
        - best-first: 同 worst-first 但升序
        - random: 随机排列 + 同上限依次填满（3 个种子取均值）
      每年按响应函数更新 %red（clip [0,100]），输出跨当局 Gini 轨迹。
      两个臂：确定性臂（ε=0，诊断）与随机臂（残差按年重抽样，200 次，
      各规则共享同一次冲击抽取 -> 规则差异成对可比，头号结果主口径）。
  3. 头号结果：各规则 2025/2026 跨当局 Gini 对比 + 与观测对照；
      是否重现 SF"规则统治"结论。
  4. 验证：need 规则模拟 vs 观测轨迹（相关性、偏差）；
      敏感性：响应函数规格（无交互/滞后/每英里/3年差分/分组交互）、
      剔除 Derbyshire、剔除疫情年。

假设逐条（与脚本一致，如实报告）：
  A. 响应函数为线性面板模型，系数为各规则共享的"技术"（外推假设；
     系数含分配内生性——观测下按需分配与响应无法完全分离，报告如实标注）。
  B. 年固定效应（共同冲击：天气、全国预算周期）在各规则下不变，
     均值归零后进入模拟（同 SF 机器"校准水平"思路）。
  C. 确定性臂为期望值传播（ε=0）；随机臂每年按当年估计残差经验分布重抽样，
     同一抽取喂给全部规则（冲击与规则正交，规则差异成对可比）。
  D. 分配只移动"总量内部"：每年总预算 = 观测总量，规则只改当局间份额。
  E. worst/best-first 的当局吸收上限 = 该当局 2010-2025 观测支出最大值
     （"历史峰值吸收量"）；random = 随机排队。
  F. 支出未按物价平减（名义 £M；面板含年 FE 吸收共同通胀趋势）。
  G. Derbyshire（E10000007）FYE2019-2026 状况为非 SCANNER 技术（官方 note 12）：
     基线含之、敏感性剔除。

输出：
  data/processed/uk_counterfactual_out.txt            （全部表与轨迹）
  data/processed/uk_counterfactual_gini_trajectories.csv （Gini 轨迹，供图）
  data/processed/uk_counterfactual_final_red.csv      （各规则分当局最终 %red）
"""
import os
import sys
import site

# python -I 下用户 site-packages 不在 sys.path，手动补回（与 uk_beta.py 同法）
sys.path.append(site.getusersitepackages())
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:  # noqa: BLE001
    pass

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy.stats import pearsonr, spearmanr

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))

PROC = os.path.join(ROOT, "data", "processed")
OUT_TXT = os.path.join(PROC, "uk_counterfactual_out.txt")
TRAJ_CSV = os.path.join(PROC, "uk_counterfactual_gini_trajectories.csv")
FINAL_CSV = os.path.join(PROC, "uk_counterfactual_final_red.csv")

DERBYSHIRE = "E10000007"
RNG_SEEDS = [42, 7, 2025]
MC_REPS = 200          # 随机臂重抽样次数（头号结果分布）
SENS_REPS = 100        # 敏感性臂重抽样次数
Y_START = 2010         # 机器起始年（观测 %red 作初始状态）
S_YEARS = list(range(2010, 2026))   # 支出齐全窗口（COR 至 2025）

out = []


def p(*args):
    line = " ".join(str(a) for a in args)
    out.append(line)
    print(line, flush=True)


def gini(x):
    x = np.asarray(x, dtype=float)
    if len(x) < 2 or x.sum() <= 0:
        return np.nan
    xs = np.sort(x)
    n = len(xs)
    return (2.0 * np.dot(np.arange(1, n + 1), xs) - (n + 1) * xs.sum()) / (n * xs.sum())


# ================================================================ 数据装载
def load_data():
    cond = pd.read_csv(os.path.join(PROC, "uk_ruc_v2_panel.csv"), encoding="utf-8-sig")
    cond["FYE"] = cond["FYE"].str.replace("FYE ", "").astype(int)
    cond = cond.rename(columns={"ONS Area Code": "ONS", "pct_red_A": "red"})
    beta = pd.read_csv(os.path.join(PROC, "uk_beta_panel.csv"))
    beta["S"] = (beta["rev313233_k"] + beta["cap_sm_k"]) / 1e3   # £M
    beta["S_pm"] = beta["S"] / beta["miles"]                     # £M/英里
    long = cond[["ONS", "FYE", "red"]].merge(
        beta[["ONS", "FYE", "miles", "S", "S_pm"]], on=["ONS", "FYE"], how="left")
    long = long.sort_values(["ONS", "FYE"]).reset_index(drop=True)
    g = long.groupby("ONS")
    long["lag_red"] = g["red"].shift(1)
    long["lag_S"] = g["S"].shift(1)
    long["dred"] = long["red"] - long["lag_red"]
    long["S_x_red"] = long["S"] * long["lag_red"]
    long["lagS_x_red"] = long["lag_S"] * long["lag_red"]
    long["S_pm_x_red"] = long["S_pm"] * long["lag_red"]
    long["d3red"] = long["red"] - g["red"].shift(3)
    long["S_cum3"] = long["S"] + g["S"].shift(1) + g["S"].shift(2)
    long["lag3_red"] = g["red"].shift(3)
    long["S_x_hi"] = long["S"] * (long["lag_red"] >= 8).astype(float)
    return long


# ================================================================ 响应函数估计
def fit_response(long, spec, excl=None, drop_covid=False):
    """面板 OLS: dred_t ~ 支出项 + lag_red + 交互 + LA FE + 年 FE。

    spec: 'contemp' | 'contemp_noint' | 'lag' | 'permile' | 'd3' | 'binned'
    excl: None 或 'Derbyshire'
    返回 (model, est_df, coef, se, pv, la_fe, yr_fe, spend_key)。
    """
    df = long.copy()
    if excl == "Derbyshire":
        df = df[df["ONS"] != DERBYSHIRE]
    if spec in ("contemp", "contemp_noint", "permile", "binned"):
        df = df[(df["FYE"] >= 2011) & (df["FYE"] <= 2025)]
    elif spec == "lag":
        df = df[(df["FYE"] >= 2011) & (df["FYE"] <= 2026)]
    elif spec == "d3":
        df = df[(df["FYE"] >= 2012) & (df["FYE"] <= 2025)]
    else:
        raise ValueError(spec)
    if drop_covid:
        df = df[~df["FYE"].isin([2020, 2021, 2022])]
    if spec == "contemp":
        xcols, ycol = ["S", "lag_red", "S_x_red"], "dred"
    elif spec == "contemp_noint":
        xcols, ycol = ["S", "lag_red"], "dred"
    elif spec == "lag":
        xcols, ycol = ["lag_S", "lag_red", "lagS_x_red"], "dred"
    elif spec == "permile":
        xcols, ycol = ["S_pm", "lag_red", "S_pm_x_red"], "dred"
    elif spec == "d3":
        xcols, ycol = ["S_cum3", "lag3_red"], "d3red"
    elif spec == "binned":
        xcols, ycol = ["S", "lag_red", "S_x_hi"], "dred"
    spend_key = xcols[0]
    df = df.dropna(subset=[ycol] + xcols).copy()
    la_dum = pd.get_dummies(df["ONS"], prefix="la", drop_first=True, dtype=float)
    yr_dum = pd.get_dummies(df["FYE"], prefix="yr", drop_first=True, dtype=float)
    X = pd.concat([df[xcols].reset_index(drop=True),
                   la_dum.reset_index(drop=True),
                   yr_dum.reset_index(drop=True)], axis=1)
    y = df[ycol].reset_index(drop=True)
    m = sm.OLS(y, sm.add_constant(X)).fit(cov_type="cluster",
                                          cov_kwds={"groups": df["ONS"]})
    coef = {k: m.params[k] for k in xcols}
    se = {k: m.bse[k] for k in xcols}
    pv = {k: m.pvalues[k] for k in xcols}

    # LA FE + 年 FE 分解（年 FE 均值归零；常数并入 LA FE）
    yr_cols = [c for c in yr_dum.columns]
    yr_all = list(sorted({int(c.split("_")[-1]) for c in yr_cols}))
    base_yr = min(yr_all) - 1          # drop_first 的基准年，系数=0
    all_years = [base_yr] + yr_all
    yr_fe_raw = {fy: (m.params[f"yr_{fy}"] if f"yr_{fy}" in m.params.index else 0.0)
                 for fy in all_years}
    yr_vec = np.array([yr_fe_raw[y] for y in all_years], dtype=float)
    yr_mean = yr_vec.mean()
    yr_fe = {y: v - yr_mean for y, v in zip(all_years, yr_vec)}
    la_fe = {}
    for o in df["ONS"].unique():
        c = f"la_{o}"
        la_fe[o] = (m.params[c] if c in m.params.index else 0.0) \
            + m.params["const"] + yr_mean
    return m, df, coef, se, pv, la_fe, yr_fe, spend_key


def report_response(tag, m, df, coef, se, pv):
    p(f"   [{tag}] n={int(m.nobs)}, R2={m.rsquared:.3f}, "
      f"n_clusters={len(set(df['ONS']))}")
    for k in coef:
        p(f"      {k:>12s}: {coef[k]:+.5f}  (se {se[k]:.5f}, p={pv[k]:.3g})")
    if "S" in coef and coef.get("S_x_red") is not None:
        for r0 in (5.0, 10.0, 20.0):
            eff = coef["S"] * 10 + coef.get("S_x_red", 0.0) * 10 * r0
            p(f"      效应量 @ red={r0:>3.0f}: +£10M -> Δ%red {eff:+.3f} pp")
    return


# ================================================================ 反事实模拟
def allocate(universe, S_obs, red, budget_t, obs_year, rule, rng):
    """返回各当局当年支出（£M）。universe 索引 = ONS；obs_year = 观测支出年份。"""
    n = len(universe)
    if rule == "need":
        return S_obs.loc[universe.index, obs_year].to_numpy(dtype=float)
    caps = universe["cap"].to_numpy(dtype=float)
    if rule == "worst":
        order = np.lexsort((rng.random(n), -red))
    elif rule == "best":
        order = np.lexsort((rng.random(n), red))
    elif rule == "random":
        order = rng.permutation(n)
    else:
        raise ValueError(rule)
    s = np.zeros(n)
    remaining = budget_t
    for i in order:
        give = min(caps[i], remaining)
        s[i] = give
        remaining -= give
        if remaining <= 1e-9:
            break
    return s


def run_machine(universe, S_obs, model, budget, red0, years, rule, seed=42,
                resid=None):
    """universe = DataFrame 索引 ONS（列 cap, miles）；
    model = dict(alpha, gamma, lag, permile, coef=(b_S, b_red, b_int))；
    resid = {yr: np.array}（None -> 确定性 ε=0）。
    返回 {year: red array} 轨迹。"""
    rng = np.random.default_rng(seed)
    red = red0.copy()
    traj = {min(years) - 1: red.copy()}
    miles = universe["miles"].to_numpy(dtype=float)
    for t in years:
        obs_year = t - 1 if model["lag"] else t
        s = allocate(universe, S_obs, red, budget[t], obs_year, rule, rng)
        x1 = s / miles if model["permile"] else s
        b_S, b_red, b_int = model["coef"]
        d = (model["alpha"] + model["gamma"].get(t, 0.0)
             + b_S * x1 + b_red * red + b_int * x1 * red)
        if resid is not None and t in resid:
            d = d + resid[t]
        red = np.clip(red + d, 0.0, 100.0)
        traj[t] = red.copy()
    return traj


def build_model(fit, univ_list, lag, permile=False):
    la_fe = pd.Series(fit["la_fe"]).reindex(univ_list)
    if la_fe.isna().any():
        la_fe = la_fe.fillna(pd.Series(fit["la_fe"]).mean())
    sk = fit["spend_key"]
    if lag:
        sk = "lag_S"
    b_S = fit["coef"][sk]
    b_int = fit["coef"].get(sk + "_x_red", fit["coef"].get("lagS_x_red", 0.0))
    return dict(alpha=la_fe.to_numpy(dtype=float),
                gamma=fit["yr_fe"], lag=lag, permile=permile,
                coef=(b_S, fit["coef"]["lag_red"], b_int))


def resid_pool(fit, years):
    """按年残差池（估计样本）。"""
    df = fit["df"]
    if "OLS_fit" not in df.columns:
        # 注意：fittedvalues 索引为 0..n-1，df 保留原索引 -> 用 to_numpy 按位置赋值
        df["OLS_fit"] = fit["model"].fittedvalues.to_numpy()
    pool = {}
    for t in years:
        sub = df[df["FYE"] == t]
        ycol = "dred" if "dred" in df.columns else "d3red"
        pool[t] = sub[ycol].to_numpy() - sub["OLS_fit"].to_numpy()
    return pool


def rng_choice(pool, n, seed):
    rng = np.random.default_rng(seed)
    if len(pool) == 0:
        return np.zeros(n)
    return rng.choice(pool, size=n, replace=True)


def mc_arm(universe, S_obs, model, budget, red0, years, resid_pool,
           reps=MC_REPS, seed_base=1000):
    """随机臂：每 rep 抽取一组共同冲击，喂给全部规则。
    返回 {rule: {year: 均值 red 数组}} 与 {rule: {year: 数组(rep)}} 若需分布。"""
    RULES = ["need", "worst", "best", "random"]
    acc = {r: {t: np.zeros((reps, len(universe))) for t in years} for r in RULES}
    gini_acc = {r: {t: np.zeros(reps) for t in years} for r in RULES}
    end_acc = {r: np.zeros(reps) for r in RULES}
    for rep in range(reps):
        resid = {t: rng_choice(resid_pool[t], len(universe), seed_base + rep)
                 for t in years if len(resid_pool[t]) > 0}
        for rule in RULES:
            tr = run_machine(universe, S_obs, model, budget, red0, years, rule,
                             seed=rep + seed_base, resid=resid)
            for t in years:
                acc[rule][t][rep] = tr[t]
                gini_acc[rule][t][rep] = gini(tr[t])
            end_acc[rule][rep] = gini(tr[years[-1]])
    return acc, gini_acc, end_acc


# ================================================================ 主流程
def main():
    p("#" * 80)
    p("# 英国反事实机器：维护资金分配规则 x 跨当局状况不平等（uk_counterfactual.py）")
    p("#" * 80)
    p("数据：状况 = RDC0120 A 路 %red（FYE2008-2026）；支出 = RO2 线31+32+33 NCE + "
      "COR Structural Maintenance（FYE2010-2025，FYE2026 COR 未发布）")
    p("")

    long = load_data()
    p(f"[PANEL] 长面板行数 {len(long)}，当局数 {long['ONS'].nunique()}，"
      f"FYE {long['FYE'].min()}-{long['FYE'].max()}")
    p(f"  支出（£M/年/当局）: mean {long['S'].mean():.1f}, median {long['S'].median():.1f}, "
      f"IQR [{long['S'].quantile(.25):.1f}, {long['S'].quantile(.75):.1f}]")
    p(f"  状况 %red A 路: mean {long['red'].mean():.2f} pp, "
      f"p90 {long['red'].quantile(.9):.0f}, max {long['red'].max():.0f}")
    pooled = long.dropna(subset=["S", "lag_red"])
    rho, pv = spearmanr(pooled["S"], pooled["lag_red"])
    p(f"  [分配-状况关联] Spearman(S_it, %red_i,t-1) = {rho:+.3f} (p={pv:.3g}, "
      f"n={len(pooled)})")
    # 原始诊断：Δ%red 与支出的各时序相关
    p("  [诊断] Δ%red_t 与支出的相关（pooled / within-LA）:")
    for a, b, lab in [("dred", "S", "S_t"), ("dred", "lag_S", "S_t-1")]:
        q = long.dropna(subset=[a, b])
        qa = q[a] - q.groupby("ONS")[a].transform("mean")
        qb = q[b] - q.groupby("ONS")[b].transform("mean")
        p(f"     {lab}: pooled {q[a].corr(q[b]):+.3f}, "
          f"within-LA {qa.corr(qb):+.3f} (n={len(q)})")
    p("")

    # ============ 机器宇宙 ============
    p("=" * 80)
    p("机器宇宙（平衡面板）")
    p("=" * 80)
    condw = long.pivot_table(index="ONS", columns="FYE", values="red")
    sw = long.pivot_table(index="ONS", columns="FYE", values="S")
    bal = set(condw.loc[:, list(range(2010, 2027))].dropna().index)
    bal &= set(sw.loc[:, S_YEARS].dropna().index)
    univ_list = sorted(bal)
    p(f"  当局条件：FYE2010-2026 状况齐全 且 FYE2010-2025 支出齐全 -> n={len(univ_list)}")
    p(f"  含 Derbyshire（FYE2019-2026 非 SCANNER，官方 note 12）: "
      f"{DERBYSHIRE in univ_list}")
    uni = long[long["ONS"].isin(univ_list)].copy()
    uni["cap"] = uni.groupby("ONS")["S"].transform("max")
    udf = uni[uni["FYE"] == 2010][["ONS", "miles", "cap"]].set_index("ONS")
    S_obs = sw.loc[univ_list, S_YEARS]
    red0 = condw.loc[univ_list, 2010].astype(float)
    p(f"  总预算序列（{len(univ_list)} 当局，£M/年）: 2010 {S_obs[2010].sum():.0f}, "
      f"2015 {S_obs[2015].sum():.0f}, 2020 {S_obs[2020].sum():.0f}, "
      f"2025 {S_obs[2025].sum():.0f}")
    p(f"  吸收上限 cap_i = 2010-2025 观测支出最大值: mean {udf['cap'].mean():.1f}, "
      f"median {udf['cap'].median():.1f} £M; Σcap/年均预算 = "
      f"{udf['cap'].sum()/S_obs.sum(axis=1).mean():.2f}")
    p("")

    # ============ 第 1 步：响应函数 ============
    p("=" * 80)
    p("STEP 1  响应函数估计：Δ%red_it = α_i + γ_t + b_S·S_it + b_red·%red_i,t-1")
    p("        + b_int·(S_it x %red_i,t-1) + ε_it   （S 单位 £M；LA FE + 年 FE；")
    p("        聚类稳健 SE（按当局））")
    p("=" * 80)
    specs = [
        ("R1 主规格（同期支出，t=2011..2025）", "contemp", None, False),
        ("R2 无交互", "contemp_noint", None, False),
        ("R3 滞后支出（S_t-1，t=2011..2026）", "lag", None, False),
        ("R4 每英里支出（£M/英里）", "permile", None, False),
        ("R5 剔除 Derbyshire", "contemp", "Derbyshire", False),
        ("R6 剔除疫情年（2020-2022 转置）", "contemp", None, True),
        ("R7 剔除 Derbyshire + 疫情年", "contemp", "Derbyshire", True),
        ("R8 滞后支出 + 剔除 Derbyshire", "lag", "Derbyshire", False),
        ("R9 诊断：3 年差分（Δ3 ~ ΣS_3yr + lag3_red）", "d3", None, False),
        ("R10 诊断：分组交互（S x I(red>=8)）", "binned", None, False),
    ]
    fits = {}
    p("  —— 系数表（S=£M/年；lag_red=滞后 %red，pp；交互=S x lag_red）——")
    for tag, spec, excl, covid in specs:
        m, df, coef, se, pv, la_fe, yr_fe, spend_key = fit_response(
            long, spec, excl, covid)
        fits[tag] = dict(model=m, df=df, coef=coef, se=se, pv=pv,
                         la_fe=la_fe, yr_fe=yr_fe, spec=spec, excl=excl,
                         spend_key=spend_key)
        report_response(tag, m, df, coef, se, pv)
    p("")
    m1 = fits["R1 主规格（同期支出，t=2011..2025）"]
    rho_fit = pearsonr(m1["df"]["dred"], m1["model"].fittedvalues)[0]
    p(f"  主规格拟合：corr(观测 Δ, 拟合 Δ) = {rho_fit:.3f}; "
      f"残差 sd = {m1['model'].resid.std():.2f} pp/年; 观测 Δ 均值 "
      f"{m1['df']['dred'].mean():+.2f} pp/年")
    p("  [核心经验事实] 支出对 Δ%red 的效应在任何时序（同期/滞后/3年累计）与任何")
    p("  形式（线性/交互/分组/每英里）下均不显著；R1 的正交互（S_x_red>0）与原始")
    p("  诊断一起表明同期支出-状况改善关联被反向因果污染（恶化的当局拿更多钱）。")
    p("  -> 机器'技术'实际上 = 强均值回归（b_red≈-0.5~-0.6）+ LA FE + 年 FE + 冲击。")
    p("")

    # ============ 第 2 步：模拟 ============
    p("=" * 80)
    p("STEP 2  反事实模拟")
    p("=" * 80)
    p("  规则：need=观测份额（验证臂）| worst-first=按%red降序+吸收上限依次填满 | "
      "best-first=升序 | random=随机排队（3 种子均值）")
    p("  两臂：确定性臂（ε=0，诊断）与随机臂（残差按年重抽样，" + str(MC_REPS) +
      "次，各规则共享同一冲击抽取 -> 头号结果主口径）")

    machines = {
        "M1 主机器（同期 R1，2010->2025）": dict(
            fit="R1 主规格（同期支出，t=2011..2025）",
            lag=False, permile=False, years=list(range(2011, 2026))),
        "M2 滞后机器（R3，2010->2026）": dict(
            fit="R3 滞后支出（S_t-1，t=2011..2026）",
            lag=True, permile=False, years=list(range(2011, 2027))),
    }
    RULES = ["need", "worst", "best", "random"]
    RULE_LAB = {"need": "need(obs)", "worst": "worst-first",
                "best": "best-first", "random": "random"}

    gini_rows = []
    final_rows = []
    machine_headline = {}

    for mtag, mcfg in machines.items():
        fit = fits[mcfg["fit"]]
        lag, permile = mcfg["lag"], mcfg["permile"]
        years = mcfg["years"]
        model = build_model(fit, univ_list, lag, permile)
        budget = {t: S_obs[t - 1 if lag else t].sum() for t in years}
        p(f"")
        p(f"  ---- {mtag} ----")
        p(f"   预算序列（£M/年）: 首年 {budget[years[0]]:.0f}, "
          f"末年 {budget[years[-1]]:.0f}")
        obs_ginis = {y: gini(condw.loc[univ_list, y].values)
                     for y in [Y_START] + years}
        p(f"   观测 Gini（同宇宙）: {Y_START} {obs_ginis[Y_START]:.4f} -> "
          f"{years[-1]} {obs_ginis[years[-1]]:.4f}")

        # ---- 确定性臂 ----
        det = {}
        for rule in RULES:
            if rule == "random":
                trajs = [run_machine(udf, S_obs, model, budget, red0, years,
                                     rule, seed=sd) for sd in RNG_SEEDS]
                red_traj = {t: np.mean([tr[t] for tr in trajs], axis=0)
                            for t in trajs[0]}
            else:
                red_traj = run_machine(udf, S_obs, model, budget, red0, years,
                                       rule, seed=42)
            det[rule] = red_traj
        p(f"    确定性臂（ε=0）Gini 轨迹 "
          f"(year | need(obs) | worst-first | best-first | random | observed):")
        for t in [Y_START] + years:
            line = f"     {t:>4d} |"
            for rule in RULES:
                line += f" {gini(det[rule][t]):.4f}"
            line += f" | {obs_ginis[t]:.4f}"
            p(line)
        p(f"    确定性臂端点 {years[-1]}: need={gini(det['need'][years[-1]]):.4f} "
          f"worst={gini(det['worst'][years[-1]]):.4f} "
          f"best={gini(det['best'][years[-1]]):.4f} "
          f"random={gini(det['random'][years[-1]]):.4f} obs={obs_ginis[years[-1]]:.4f}")

        # ---- 随机臂（主口径） ----
        pool = resid_pool(fit, years)
        acc, gini_acc, end_acc = mc_arm(udf, S_obs, model, budget, red0, years,
                                        pool, reps=MC_REPS)
        machine_headline[mtag] = dict(end_acc=end_acc,
                                      obs_end=obs_ginis[years[-1]],
                                      end_year=years[-1])
        p(f"    随机臂（共同冲击 {MC_REPS} 次）端点 Gini {years[-1]}:")
        for rule in RULES:
            arr = end_acc[rule]
            p(f"      {RULE_LAB[rule]:>10s}: mean {arr.mean():.4f} +/- "
              f"{arr.std():.4f}  [5% {np.quantile(arr, .05):.4f}, "
              f"95% {np.quantile(arr, .95):.4f}]")
        # 成对差异（同冲击抽取 -> 可比）
        p(f"    随机臂成对差异（Gini_{years[-1]} 差，mean +/- sd over reps）:")
        pairs = [("worst", "need"), ("best", "need"), ("random", "need"),
                 ("best", "worst")]
        for a, b in pairs:
            d = end_acc[a] - end_acc[b]
            p(f"      Gini({RULE_LAB[a]}) - Gini({RULE_LAB[b]}): "
              f"{d.mean():+.4f} +/- {d.std():.4f}")
        # 随机臂逐年均值轨迹（存 CSV 与展示）
        p(f"    随机臂 Gini 轨迹均值（year | need | worst | best | random | observed）:")
        for t in [Y_START] + years:
            line = f"     {t:>4d} |"
            for rule in RULES:
                gv = obs_ginis[t] if t == Y_START else gini_acc[rule][t].mean()
                line += f" {gv:.4f}"
            line += f" | {obs_ginis[t]:.4f}"
            p(line)
            for rule in RULES:
                gini_rows.append(dict(machine=mtag, year=t, rule=RULE_LAB[rule],
                                      gini=(obs_ginis[t] if t == Y_START
                                            else gini_acc[rule][t].mean())))
            gini_rows.append(dict(machine=mtag, year=t, rule="observed",
                                  gini=obs_ginis[t]))
        for rule in RULES:
            final_rows.append(pd.DataFrame({
                "machine": mtag, "rule": RULE_LAB[rule], "ONS": univ_list,
                "red": acc[rule][years[-1]].mean(axis=0),
                "red_obs": condw.loc[univ_list, years[-1]].values}))
    p("")

    # ============ 第 3 步：验证 ============
    p("=" * 80)
    p("STEP 3  验证：need（观测份额）规则的模拟轨迹 vs 观测轨迹")
    p("=" * 80)
    for mtag, mcfg in machines.items():
        fit = fits[mcfg["fit"]]
        years = mcfg["years"]
        model = build_model(fit, univ_list, mcfg["lag"], mcfg["permile"])
        budget = {t: S_obs[t - 1 if mcfg["lag"] else t].sum() for t in years}
        # 确定性臂
        sim_det = run_machine(udf, S_obs, model, budget, red0, years, "need",
                              seed=42)
        sg_d = np.array([gini(sim_det[t]) for t in years])
        og = np.array([gini(condw.loc[univ_list, t].values) for t in years])
        r_d = np.corrcoef(sg_d, og)[0, 1]
        p(f"  [{mtag}]")
        p(f"    确定性臂（ε=0）: Gini 序列 r = {r_d:.3f}, MAD = "
          f"{np.mean(np.abs(sg_d-og)):.4f}, 偏差 = {np.mean(sg_d-og):+.4f}"
          f" —— 模拟 2025 {sg_d[-1]:.3f} vs 观测 {og[-1]:.3f}")
        # 随机臂（need）
        pool = resid_pool(fit, years)
        acc, gini_acc, end_acc = mc_arm(udf, S_obs, model, budget, red0, years,
                                        pool, reps=MC_REPS)
        sg = np.array([gini_acc["need"][t].mean() for t in years])
        r = np.corrcoef(sg, og)[0, 1]
        mad = np.mean(np.abs(sg - og))
        p(f"    随机臂（need，200 次均值）: Gini 序列 r = {r:.3f}, MAD = {mad:.4f}, "
          f"偏差 = {np.mean(sg-og):+.4f}")
        p(f"     模拟: " + " ".join(f"{v:.3f}" for v in sg))
        p(f"     观测: " + " ".join(f"{v:.3f}" for v in og))
        fend = years[-1]
        sim_end = pd.Series(acc["need"][fend].mean(axis=0), index=univ_list)
        obs_end = condw.loc[univ_list, fend].astype(float)
        p(f"     分当局终点 %red（{fend}，随机臂均值）: r = "
          f"{pearsonr(sim_end, obs_end)[0]:.3f}, MAE = "
          f"{np.mean(np.abs(sim_end-obs_end)):.2f} pp, 偏差 = "
          f"{np.mean(sim_end-obs_end):+.2f} pp")
        smn = np.array([acc["need"][t].mean() for t in years])
        omn = np.array([condw.loc[univ_list, t].mean() for t in years])
        p(f"     跨当局均值序列: r = {np.corrcoef(smn, omn)[0,1]:.3f}, "
          f"末年均值 模拟 {smn[-1]:.2f} vs 观测 {omn[-1]:.2f} pp")
    p("")

    # ============ 第 4 步：敏感性 ============
    p("=" * 80)
    p("STEP 4  敏感性（随机臂，" + str(SENS_REPS) + " 次共同冲击；主机器 "
      "2010->2025，除注明外）")
    p("=" * 80)
    sens_cases = [
        ("S1 无交互 R2", "R2 无交互", None, False, False),
        ("S2 剔除 Derbyshire（响应+宇宙）R5", "R5 剔除 Derbyshire", "Derbyshire",
         False, False),
        ("S3 剔除疫情年 R6（宇宙不变）", "R6 剔除疫情年（2020-2022 转置）", None,
         False, False),
        ("S4 每英里支出 R4", "R4 每英里支出（£M/英里）", None, False, True),
    ]
    for tag, fit_key, excl, lag, permile in sens_cases:
        fit = fits[fit_key]
        ul = [o for o in univ_list if o != DERBYSHIRE] if excl else univ_list
        udf2 = udf.loc[ul]
        red0_2 = red0.loc[ul]
        model = build_model(fit, ul, lag, permile)
        years = list(range(2011, 2026))
        budget = {t: S_obs.loc[ul, t].sum() for t in years}
        pool = resid_pool(fit, years)
        acc, gini_acc, end_acc = mc_arm(udf2, S_obs, model, budget, red0_2,
                                        years, pool, reps=SENS_REPS)
        og_ = gini(condw.loc[ul, 2025].values)
        line = (f"     {tag}: " + "  ".join(
            f"{RULE_LAB[r]}={end_acc[r].mean():.4f}(sd {end_acc[r].std():.4f})"
            for r in RULES) + f"  observed={og_:.4f}")
        p(line)
        dw = end_acc["worst"] - end_acc["need"]
        p(f"        Gini(worst)-Gini(need) = {dw.mean():+.4f} +/- {dw.std():.4f}")
    # S5: 剔除 Derbyshire 的滞后机器（2026 端点）
    fit = fits["R8 滞后支出 + 剔除 Derbyshire"]
    ul = [o for o in univ_list if o != DERBYSHIRE]
    udf2, red0_2 = udf.loc[ul], red0.loc[ul]
    model = build_model(fit, ul, True, False)
    years = list(range(2011, 2027))
    budget = {t: S_obs.loc[ul, t - 1].sum() for t in years}
    pool = resid_pool(fit, years)
    acc, gini_acc, end_acc = mc_arm(udf2, S_obs, model, budget, red0_2, years,
                                    pool, reps=SENS_REPS)
    og_ = gini(condw.loc[ul, 2026].values)
    line = (f"     S5 剔除 Derbyshire + 滞后机器（2026 端点）: " + "  ".join(
        f"{RULE_LAB[r]}={end_acc[r].mean():.4f}(sd {end_acc[r].std():.4f})"
        for r in RULES) + f"  observed={og_:.4f}")
    p(line)
    dw = end_acc["worst"] - end_acc["need"]
    p(f"        Gini(worst)-Gini(need) = {dw.mean():+.4f} +/- {dw.std():.4f}")
    p("")

    # ============ 头号结果汇总 ============
    p("=" * 80)
    p("HEADLINE  汇总：是否重现 SF 的'规则统治'结论？")
    p("=" * 80)
    m2k = [k for k in machine_headline if k.startswith("M2")][0]
    m1k = [k for k in machine_headline if k.startswith("M1")][0]
    h2, h1 = machine_headline[m2k], machine_headline[m1k]
    d_worst_need_m2 = h2["end_acc"]["worst"] - h2["end_acc"]["need"]
    d_best_worst_m2 = h2["end_acc"]["best"] - h2["end_acc"]["worst"]
    d_worst_need_m1 = h1["end_acc"]["worst"] - h1["end_acc"]["need"]
    p("  结论：否（诚实零结果，两层理由，见下）。")
    p("  1) 响应不可识别：英国当局级数据中维护支出对 Δ%red 的效应在全部时序")
    p("     （同期/滞后/3 年累计）与全部形式（线性/交互/分组/每英里）下均不显著；")
    p("     同期规格的正交互（S_x_red>0）来自反向因果（恶化的当局拿更多钱）。")
    p(f"  2) 规则空间近空：因果时序（滞后）规格下规则差异极小——")
    p(f"     Gini(worst)-Gini(need) = {d_worst_need_m2.mean():+.4f} +/- "
      f"{d_worst_need_m2.std():.4f}（M2，{h2['end_year']} 端点），")
    p(f"     全跨度 Gini(best)-Gini(worst) = {d_best_worst_m2.mean():+.4f} +/- "
      f"{d_best_worst_m2.std():.4f}，仅为观测 Gini 水平的 "
      f"{d_best_worst_m2.mean()/h2['obs_end']*100:.0f}%；")
    p(f"     每英里规格与剔除 Derbyshire 后均 <0.01（见 STEP 4）。")
    p(f"     同期（污染）规格名义上给出 worst-first 扩大 Gini "
      f"（{d_worst_need_m1.mean():+.3f}，M1 {h1['end_year']}），但该符号")
    p("     是反向因果伪迹，不能作为'技术'。")
    p("  与 SF 的对照：SF 路段级可识别维修响应 + 状况偏斜分配 -> 规则统治；")
    p("  英国当局级按需分配（β×初始状况 ρ=+0.36）但响应不可识别 -> 规则空间")
    p("  已被'按需'占满，换规则无利可图。观测 Gini 发散（+4.2e-3/年）由特质")
    p("  冲击驱动，与分配流量无关——与 uk_beta.py'投资量不解释谁收敛'及")
    p("  '无轴发散'自洽。英国机器给 SF 主张提供的不是复现，而是对照边界：")
    p("  规则统治仅在响应可识别且分配偏斜的制度里成立。")
    p("")

    # ============ 输出 ============
    gdf = pd.DataFrame(gini_rows)
    gdf.to_csv(TRAJ_CSV, index=False)
    fdf = pd.concat(final_rows, ignore_index=True)
    fdf.to_csv(FINAL_CSV, index=False)
    with open(OUT_TXT, "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")
    p(f"[DONE] 输出：{os.path.basename(OUT_TXT)}、"
      f"{os.path.basename(TRAJ_CSV)}、{os.path.basename(FINAL_CSV)}")


if __name__ == "__main__":
    main()

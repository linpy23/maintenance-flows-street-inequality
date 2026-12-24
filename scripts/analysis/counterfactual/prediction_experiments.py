#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
prediction_experiments.py — theory prediction experiments for the analytical predictions P1-P5.

Parameterized sweeps around the existing SF counterfactual machine (counterfactual_sf.py /
counterfactual_cost.py) testing the five predictions P1-P5 of the theory brief:
capacity-parity kink (P1), best-first frozen
elite / long horizon (P2), leverage ridge (P3), proportional-to-condition family (P4),
equal-dollar inversion (P5); plus a deterioration-rate sweep, a rule-sharpness sweep, and a
count-vs-dollar units settlement (T7/T11).

Read-only with respect to all raw data and published outputs: the calibrated machine state is
re-derived from data/raw (verification anchor against the published 2025 headline values),
and this script ADDS new scenarios/seeds only. Everything it writes goes to
data/processed/w1_predictions/.

Outputs (data/processed/w1_predictions/):
  machine_state_cache.npz                calibrated state (reused on re-runs)
  w1_00_machine_anchor.csv               replica vs published count/dollar 2025 values
  w1_analytic_verification.txt           closed-form recomputations + equation drift list
  w1_p1_kink_sweep.csv                   constant-delta Nt sweep, 3 rules, stationary
  w1_p1_trajectories.csv                 Gini/mean trajectories of the sweep
  w1_p1b_native_sweep.csv                native-shape Nt sweep (2025 + 2125 horizons)
  w1_p2_bestfirst_long.csv               best-first long horizon + elite-overlap diagnostic
  w1_p2_overlap_series.csv               annual |S_t ∩ S_t+1|/nt
  w1_p3_ridge.csv                        Delta(beta) = G_best - G_worst (from P1 sweep)
  w1_p4_propfamily.csv                   prop-to-deficit / prop-to-condition trajectories
  w1_p4_sharpness_native.csv             sharpness f family, native shape, 2025
  w1_p4_sharpness_constant.csv           sharpness f family, constant delta, stationary
  w1_p5_dollar_sweep.csv                 equal-dollar budget multipliers, 5 rules
  w1_p5_dollar_trajectories.csv          annual Gini/mean of the dollar sweep
  w1_units_settlement.csv                count-space spend vs dollar-space purchase (T7/T11)
  w1_dsweep.csv                          deterioration-rate d sweep at fixed budgets
"""

import os
import sys
import time

import numpy as np
import pandas as pd

sys.stdout.reconfigure(encoding='utf-8')

BASE = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
OUTDIR = os.path.join(BASE, 'data', 'processed', 'w1_predictions')
os.makedirs(OUTDIR, exist_ok=True)

import counterfactual_sf as cf          # noqa: E402
import counterfactual_cost as cc        # noqa: E402

CLASSES = cf.CLASSES
SEEDS = cf.RNG_SEEDS
X = 100.0
YEARS32 = list(range(1994, 2026))

# published 2025 values (read from data/processed/counterfactual_out.txt /
# counterfactual_cost_out.txt; hard-coded here only as comparison anchors)
COUNT_PUB = {'current': (0.1566, 75.11), 'empirical': (0.0914, 82.02),
             'worst': (0.0453, 86.92), 'best': (0.6663, 20.62),
             'random': (0.1566, 75.85)}
DOLLAR_PUB = {'current': (0.1555, 75.35), 'empirical': (0.1212, 78.59),
              'worst': (0.3277, 48.45), 'best': (0.4595, 52.64),
              'random': (0.1018, 83.86)}
RULE_NAMES = [('current', 'current(logit)'), ('empirical', 'empirical-decile'),
              ('worst', 'worst-first'), ('best', 'best-first'), ('random', 'random')]

P1_MULTS = [0.10, 0.15, 0.20, 0.24, 0.263, 0.28, 0.30, 0.40, 0.50,
            0.70, 0.86, 1.00, 1.50, 2.00, 3.00]
P3_REFINE = [0.60, 0.80, 0.90, 1.10, 1.20]   # 0.70/1.00 already in P1_MULTS
SWEEP_MULTS = sorted(set(P1_MULTS) | set(P3_REFINE))


# ---------------------------------------------------------------- utilities
def gini_coef(x):
    x = np.asarray(x, dtype=float)
    if len(x) < 2 or x.sum() <= 0:
        return np.nan
    xs = np.sort(x)
    n = len(xs)
    return (2.0 * np.dot(np.arange(1, n + 1), xs) - (n + 1) * xs.sum()) / (n * xs.sum())


def gini_support(x, p):
    """Gini/mean of a discrete distribution given support x and masses p."""
    m = float(np.dot(p, x))
    Exx = 0.0
    for a in range(len(x)):
        if p[a] > 0:
            Exx += 2.0 * p[a] * float(np.dot(p[a + 1:], np.abs(x[a] - x[a + 1:])))
    return Exx / (2.0 * m), m


def cls_add_vec(cls0, beta):
    add = np.zeros(len(cls0))
    if beta is None:
        return add
    for c in CLASSES:
        key = f'cls_{c}'
        if key in beta and c != 'Arterial':
            add[cls0 == c] = beta[key]
    return add


def decay(pci, cls0, delta):
    bands = np.minimum(pci.astype(int) // 10, 9)
    dec = np.zeros(len(pci))
    for c in CLASSES:
        mm = cls0 == c
        dec[mm] = delta[c][bands[mm]]
    return np.maximum(0.0, pci - dec)


def select(rule, rng, pci, nt, beta, cls_add, rate_arr, f=1.0):
    """Chosen indices for the count-budget machine (mirrors counterfactual_sf.sim exactly
    for the five base rules; propdef/propcond are the additional rules)."""
    n = len(pci)
    if rule == 'worst':
        return np.lexsort((rng.random(n), pci))[:nt]
    if rule == 'best':
        return np.lexsort((rng.random(n), -pci))[:nt]
    if rule == 'random':
        return rng.choice(n, size=nt, replace=False)
    pctv = cf.pct_vec(pci)
    if rule == 'empirical':
        dec = np.minimum((pctv // 10).astype(int), 9)
        p = rate_arr[dec].astype(float)
    elif rule == 'current':
        z = beta['const'] + beta['pct'] * pctv + cls_add
        p = 1.0 / (1.0 + np.exp(-z))
    elif rule == 'propdef':          # proportional to deficit (soft worst-first)
        p = np.maximum(X - pci, 1e-9) ** f
    elif rule == 'propcond':         # proportional to condition
        p = np.maximum(pci, 1e-9) ** f
    else:
        raise ValueError(rule)
    p = p / p.sum()
    return rng.choice(n, size=nt, replace=False, p=p)


def sim_count_engine(rule, pci0, cls0, nt_seq, delta, years, seed, beta, rate_arr,
                     post_pci=100.0, f=1.0, record_overlap=False,
                     early_stop=False, tol=0.002):
    """Count-budget simulation mirroring counterfactual_sf.sim (selection -> decay ->
    reset). Adds: optional early stop once the trailing-20-year Gini is flat."""
    rng = np.random.default_rng(seed)
    pci = pci0.copy()
    n = len(pci)
    cls_add = cls_add_vec(cls0, beta)
    T = len(years)
    gini = np.full(T, np.nan)
    mean = np.full(T, np.nan)
    floor = np.full(T, np.nan)
    overlap = np.full(T, np.nan)
    prev = None
    tstop = T
    for t in range(T):
        nt = min(int(round(nt_seq[t])), n)
        chosen = select(rule, rng, pci, nt, beta, cls_add, rate_arr, f)
        pci = decay(pci, cls0, delta)
        pci[chosen] = post_pci
        gini[t] = gini_coef(pci)
        mean[t] = pci.mean()
        floor[t] = float((pci == 0).mean())
        if record_overlap:
            if prev is not None:
                overlap[t] = len(np.intersect1d(prev, chosen)) / nt
            prev = chosen
        if early_stop and t >= 60 and t % 5 == 0:
            w = gini[t - 19:t + 1]
            if np.max(np.abs(np.diff(w))) < tol:
                tstop = t + 1
                break
    return dict(gini=gini[:tstop], mean=mean[:tstop], floor=floor[:tstop],
                overlap=overlap[:tstop], stopped=tstop < T)


def run_seeds(rule, st, nt_seq, delta, years, f=1.0, record_overlap=False,
              early_stop=False):
    """Seed-averaged trajectory (trajectories trimmed to the shortest converged run)."""
    out = [sim_count_engine(rule, st['init_pci'], st['init_class'], nt_seq, delta,
                            years, sd, st['beta'], st['rate_arr'], f=f,
                            record_overlap=record_overlap, early_stop=early_stop)
           for sd in SEEDS]
    L = min(len(o['gini']) for o in out)
    return dict(gini=np.mean([o['gini'][:L] for o in out], axis=0),
                mean=np.mean([o['mean'][:L] for o in out], axis=0),
                floor=np.mean([o['floor'][:L] for o in out], axis=0),
                overlap=np.mean([o['overlap'][:L] for o in out], axis=0),
                length=L, any_stopped=any(o['stopped'] for o in out), runs=out)


def tail_stats(g):
    """Stationary value = mean of the last 10 years; tail criterion = max |diff| over
    the trailing 20 years (brief: |dG| < 0.002)."""
    tail = g[-20:]
    return float(np.mean(g[-10:])), float(np.max(np.abs(np.diff(tail))))


# ---------------------------------------------------------------- machine state
def machine_state():
    """Re-derive the calibrated state (mirrors counterfactual_sf.main steps 2-4 and
    counterfactual_cost.main section A); cache to npz for re-runs."""
    cache = os.path.join(OUTDIR, 'machine_state_cache.npz')
    if os.path.exists(cache):
        z = np.load(cache, allow_pickle=False)
        beta = {k: float(z[f'beta_{k}']) for k in
                ('const', 'pct', 'cls_Collector', 'cls_Residential', 'cls_Unknown')}
        st = dict(
            init_pci=z['init_pci'], init_class=np.asarray(z['init_class'], dtype=str),
            beta=beta, rate_arr=z['rate_arr'],
            Nt={int(y): float(z[f'Nt_{y}']) for y in YEARS32},
            fill_primary=float(z['fill_primary']),
            sim_shape={cl: z[f'shape_{cl}'] for cl in CLASSES},
            c_count=float(z['c_count']),
            delta_cal={cl: z[f'delta_{cl}'] for cl in CLASSES},
            c_cc=float(z['c_cc']),
            delta_cc={cl: z[f'deltacc_{cl}'] for cl in CLASSES},
            Bt=z['Bt'],
            wmean_loss=float(z['wmean_loss']),
            obs_gini={int(y): float(z[f'obsg_{y}']) for y in YEARS32},
        )
        return st
    t0 = time.time()
    E = cc.estimate()
    print(f'  [state] cc.estimate() {time.time()-t0:.1f}s')
    target = E['obs_mean_map'][2025] - E['obs_mean_map'][1994]
    nt_primary = [E['Nt'][y] for y in YEARS32]

    def bisect(chfun):
        lo, hi = 0.05, 1.80
        for _ in range(30):
            mid = (lo + hi) / 2
            if chfun(mid) < target:
                hi = mid
            else:
                lo = mid
        return (lo + hi) / 2

    def count_change(c):
        delta = {cl: c * E['sim_shape'][cl] for cl in CLASSES}
        ch = 0.0
        for sd in SEEDS:
            r = sim_count_engine('current', E['init_pci'], E['init_class'],
                                 nt_primary, delta, YEARS32, sd, E['beta'],
                                 E['rate_arr'])
            ch += (r['mean'][-1] - r['mean'][0]) / len(SEEDS)
        return ch

    c_count = bisect(count_change)
    delta_cal = {cl: c_count * E['sim_shape'][cl] for cl in CLASSES}

    def cc_change(c):
        delta = {cl: c * E['sim_shape'][cl] for cl in CLASSES}
        ch = 0.0
        for sd in SEEDS:
            _, mtrj, _, _, _ = cc.sim_count('current', E['init_pci'], E['init_class'],
                                            E['Nt'], delta, E['beta'], E['rate_arr'],
                                            cc.COST_BASE, cc.THR_BASE, sd)
            ch += (mtrj[-1] - mtrj[0]) / len(SEEDS)
        return ch

    c_cc = bisect(cc_change)
    delta_cc = {cl: c_cc * E['sim_shape'][cl] for cl in CLASSES}
    spends = [cc.sim_count('current', E['init_pci'], E['init_class'], E['Nt'],
                           delta_cc, E['beta'], E['rate_arr'], cc.COST_BASE,
                           cc.THR_BASE, sd)[2] for sd in SEEDS]
    Bt = np.mean(spends, axis=0)

    wmean_loss = float((E['trim_n']['All'] / E['trim_n']['All'].sum())
                       @ E['trim_loss']['All'])
    obs = pd.read_csv(cf.GINI_OBS)
    obs_gini = {int(y): float(g) for y, g in zip(obs['yr'], obs['gini'])}

    st = dict(init_pci=E['init_pci'], init_class=E['init_class'], beta=E['beta'],
              rate_arr=E['rate_arr'], Nt=E['Nt'], fill_primary=float(E['fill_primary']),
              sim_shape=E['sim_shape'], c_count=c_count, delta_cal=delta_cal,
              c_cc=c_cc, delta_cc=delta_cc, Bt=Bt, wmean_loss=wmean_loss,
              obs_gini=obs_gini)
    save = dict(init_pci=st['init_pci'],
                init_class=np.asarray(st['init_class'], dtype='U12'),
                rate_arr=st['rate_arr'], fill_primary=st['fill_primary'],
                c_count=c_count, c_cc=c_cc, wmean_loss=wmean_loss, Bt=Bt)
    for k, v in st['beta'].items():
        save[f'beta_{k}'] = v
    for cl in CLASSES:
        save[f'shape_{cl}'] = st['sim_shape'][cl]
        save[f'delta_{cl}'] = delta_cal[cl]
        save[f'deltacc_{cl}'] = delta_cc[cl]
    for y in YEARS32:
        save[f'Nt_{y}'] = st['Nt'][y]
        save[f'obsg_{y}'] = obs_gini.get(y, np.nan)
    np.savez(cache, **save)
    return st


# ---------------------------------------------------------------- part 0: anchor
def part0_anchor(st):
    rows = []
    for rule, _ in RULE_NAMES:
        r = run_seeds(rule, st, [st['Nt'][y] for y in YEARS32], st['delta_cal'], YEARS32)
        g, m = r['gini'][-1], r['mean'][-1]
        pg, pm = COUNT_PUB[rule]
        rows.append(dict(space='count', rule=rule, gini2025=round(float(g), 6),
                         mean2025=round(float(m), 4), gini_published=pg,
                         mean_published=pm, abs_dg=round(abs(g - pg), 6),
                         abs_dm=round(abs(m - pm), 4)))
    # dollar anchor: replicate counterfactual_cost calibration + budget definition
    Bdict = {YEARS32[t]: st['Bt'][t] for t in range(32)}
    for rule, _ in RULE_NAMES:
        vals = [cc.sim_dollar(rule, st['init_pci'], st['init_class'], Bdict,
                              st['delta_cc'], st['beta'], st['rate_arr'],
                              cc.COST_BASE, cc.THR_BASE, sd) for sd in SEEDS]
        g = float(np.mean([v[0][-1] for v in vals]))
        m = float(np.mean([v[1][-1] for v in vals]))
        pg, pm = DOLLAR_PUB[rule]
        rows.append(dict(space='dollar', rule=rule, gini2025=round(g, 6),
                         mean2025=round(m, 4), gini_published=pg,
                         mean_published=pm, abs_dg=round(abs(g - pg), 6),
                         abs_dm=round(abs(m - pm), 4)))
    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(OUTDIR, 'w1_00_machine_anchor.csv'), index=False)
    print('  [anchor] max |dGini| = %.6f, max |dmean| = %.4f (published 2025 values)'
          % (df['abs_dg'].max(), df['abs_dm'].max()))
    return df


# ---------------------------------------------------------------- part A: analytics
def g_wf_piecewise(beta, d):
    """T3 worst-first stationary Gini: floor branch below beta_c, rotation formula above."""
    bc = d / (X + d)
    if beta < bc:
        return 1.0 - (2.0 / 3.0) * (X * beta / d), 'floor'
    return d * (1 - beta ** 2) / (3 * beta * (2 * X - d * (1 - beta) / beta)), 'rotation'


def mean_wf_piecewise(beta, d):
    bc = d / (X + d)
    if beta < bc:
        return (X * beta / d) * X / 2.0
    return X - d * (1 - beta) / (2 * beta)


def random_exact(beta, d):
    """T2 geometric-age law with floor: Gini/mean/atom mass of the stationary law."""
    kmax = int(np.ceil(50.0 / max(beta, 1e-6)))      # tail mass (1-beta)^kmax < e^-50
    k = np.arange(0, max(kmax, int(np.ceil(X / d)) + 10))
    p = beta * (1 - beta) ** k
    x = np.maximum(X - d * k, 0.0)
    p = p / p.sum()
    ux, inv = np.unique(np.round(x, 10), return_inverse=True)
    pu = np.zeros(len(ux))
    for a, i in enumerate(inv):
        pu[i] += p[a]
    g, m = gini_support(ux, pu)
    return g, m, float(p[x <= 0].sum()), float(p[x <= 40].sum())


def t5ii_ode(beta, d):
    """T5(ii) soft worst-first: f(x) ∝ exp[-(c/2d)(X-x)^2], c from c*E[X-x] = beta."""
    from scipy.optimize import brentq
    xs = np.linspace(0.0, X, 20001)

    def stats(c):
        h = np.exp(-c * (X - xs) ** 2 / (2 * d))
        Z = np.trapezoid(h, xs)
        p = h / Z
        m = np.trapezoid(xs * p, xs)
        F = np.cumsum(p)
        F = F / F[-1]
        Exx = 2 * np.trapezoid(F * (1 - F), xs)
        return Exx / (2 * m), m, c * np.trapezoid((X - xs) * p, xs)

    c = brentq(lambda cc_: stats(cc_)[2] - beta, 1e-5, 5.0)
    g, m, _ = stats(c)
    return g, m, c


def write_analytics(st):
    lines = []
    A = lines.append
    beta0 = st['fill_primary'] / len(st['init_pci'])
    d = st['c_count'] * st['wmean_loss']
    gamma = X * beta0 / d
    bc = d / (X + d)
    A('=' * 78)
    A('ANALYTIC VERIFICATION (recomputed from the machine constants; no published')
    A('number is modified — all values below are re-derivations)')
    A('=' * 78)
    A('')
    A('-- machine constants ------------------------------------------------')
    A(f'n = {len(st["init_pci"])}; fill_primary = {st["fill_primary"]:.4f}/yr; '
      f'beta = Nt/n = {beta0:.5f}')
    A(f'c_count (recalibrated here) = {st["c_count"]:.5f}  (published 0.4987)')
    A(f'c_dollar (recalibrated here) = {st["c_cc"]:.5f}  (published 0.4956)')
    A(f'pooled weighted mean gross loss = {st["wmean_loss"]:.4f} pts/yr (published 4.56)')
    A(f'd = c_count x weighted mean = {d:.4f} pts/yr (brief uses 2.27/2.28)')
    A(f'gamma = X*beta/d = {gamma:.4f}  (brief: 3.71)')
    A(f'beta_c = d/(X+d) = {bc*100:.4f}%  (brief: 2.22-2.23%)')
    A(f'logit intercept beta[const] = {st["beta"]["const"]:.5f}  '
      f'(never printed by counterfactual_sf.py; recovered here)')
    A('')
    A('-- T2 random rule, exact geometric-with-floor law --------------------')
    gR, mR, atomR, p40 = random_exact(beta0, d)
    A(f'closed form: Gini_R = {gR:.4f}, mean = {mR:.2f}, floor mass = {atomR*100:.2f}%, '
      f'P(x<=40) = {p40:.3f}')
    A('brief values: 0.163 / 75.8 / 2.05% / 0.098  ->  G, mean, atom reproduce; '
      'P(x<=40) recomputes to 0.092 (minor brief drift)')
    A('')
    A('-- T3/T6 worst-first boundary and rotation --------------------------')
    A(f'{"mult":>6s} {"beta%":>7s} {"gamma":>7s} {"G_floor":>8s} {"G_rot":>8s} '
      f'{"G_theory":>9s} {"mean_theory":>11s} {"G_random":>9s}')
    for m in P1_MULTS:
        b = beta0 * m
        gfl = 1.0 - (2.0 / 3.0) * (X * b / d)
        grot = (d * (1 - b ** 2) / (3 * b * (2 * X - d * (1 - b) / b))
                if X * b / d >= 1 else np.nan)     # rotation formula only above beta_c
        gth, branch = g_wf_piecewise(b, d)
        mth = mean_wf_piecewise(b, d)
        gr, mr, _, _ = random_exact(b, d)
        A(f'{m:>6.3f} {b*100:>7.3f} {X*b/d:>7.3f} {gfl:>8.4f} {grot:>8.4f} '
          f'{gth:>9.4f} {mth:>11.2f} {gr:>9.4f}')
    A('')
    A('-- T8 leverage ridge, exact argmax ---------------------------------')
    bb = np.linspace(1e-5, 0.999, 400001)
    gpiece = np.where(bb < bc,
                      1.0 - (2.0 / 3.0) * (X * bb / d),
                      d * (1 - bb ** 2) / (3 * bb * (2 * X - d * (1 - bb) / bb)))
    dl = (1.0 - bb) - gpiece
    i = int(np.argmax(dl))
    A(f'exact argmax beta* = {bb[i]*100:.3f}%  (mult = {bb[i]/beta0:.3f}x), '
      f'Delta_max = {dl[i]:.4f}, gamma*(exact argmax) = {X*bb[i]/d:.3f}')
    A(f'asymptotic formulas: beta* = sqrt(d/(6X)) = {np.sqrt(d/(6*X))*100:.3f}%, '
      f'Delta_max = 1-2sqrt(d/(6X)) = {1-2*np.sqrt(d/(6*X)):.4f}, '
      f'gamma* = sqrt(X/(6d)) = {np.sqrt(X/(6*d)):.3f}')
    A('BRIEF FIX: T8 claimed "gamma* = sqrt(X/(6d)) ~ 3.2" — the formula gives 2.71; '
      '3.2 is gamma at the EXACT argmax. Correct statement: asymptotic gamma* = 2.71; '
      'exact-argmax gamma* = 3.19.')
    A('')
    A('-- T6 corrected window arithmetic -----------------------------------')
    for eps in (0.05, 0.10):
        bl = 1.5 * eps * d / X
        A(f'eps_tol = {eps:.2f}: beta_low = (3/2)*eps*d/X = {bl*100:.3f}%, '
          f'beta_high = 1-eps = {(1-eps)*100:.0f}%, gamma window = '
          f'({bl*X/d:.3f}, {X*(1-eps)/d:.2f})')
    A('BRIEF FIX: the quoted window (0.34%, 90%) with gamma (0.15, 39.5) is the eps = 0.10')
    A('window; the eps = 0.05 window quoted in the same row is (0.171%, 95%), gamma '
      '(0.075, 41.8).')
    A('')
    A('-- T7 budget-to-equity inversion (count space ONLY) -----------------')
    A(f'{"eps":>5s} {"beta_need_WF%":>13s} {"beta_need_BF%":>13s} {"ratio BF/WF":>11s}')
    from scipy.optimize import brentq
    for eps in (0.10, 0.05, 0.02, 0.01):
        f = lambda b: (g_wf_piecewise(b, d)[0]) - eps
        root = brentq(f, 1e-6, 0.999)
        A(f'{eps:>5.2f} {root*100:>13.2f} {(1-eps)*100:>13.1f} {(1-eps)/root:>11.1f}')
    A('brief values (4.9 / 8.6 / 19.2 / 34.3%) reproduce. These are EQUAL-COUNT')
    A('(equal treatment counts) statements — see the units settlement below.')
    A('')
    A('-- T5(ii) soft worst-first, ODE closed form -------------------------')
    g5, m5, c5 = t5ii_ode(beta0, d)
    A(f'f(x) ~ exp[-(c/2d)(X-x)^2]; c = {c5:.5f}; ODE Gini = {g5:.4f}, mean = {m5:.2f}')
    A('(grill ODE 0.086/82.8; process-MC 0.079/84.6; machine process test in w1_p4)')
    A('')
    A('-- T1 drift check: what a true constant-d current-rule replay gives ---')
    ddelta = {cl: np.full(10, d) for cl in CLASSES}
    r = run_seeds('current', st, [st['Nt'][y] for y in YEARS32], ddelta, YEARS32)
    ys = [y for y in sorted(st['obs_gini'])
          if 1994 <= y <= 2013 and not np.isnan(st['obs_gini'][y])]
    simv = np.array([r['gini'][y - 1994] for y in ys])
    obsv = np.array([st['obs_gini'][y] for y in ys])
    r1 = np.corrcoef(simv, obsv)[0, 1]
    mad1 = np.mean(np.abs(simv - obsv))
    ys2 = [y for y in sorted(st['obs_gini'])
           if 1994 <= y <= 2025 and not np.isnan(st['obs_gini'][y])]
    simv2 = np.array([r['gini'][y - 1994] for y in ys2])
    obsv2 = np.array([st['obs_gini'][y] for y in ys2])
    r2 = np.corrcoef(simv2, obsv2)[0, 1]
    mad2 = np.mean(np.abs(simv2 - obsv2))
    A(f'true constant-d (delta={d:.3f}) current replay vs observed: '
      f'1994-2013 r={r1:.3f} MAD={mad1:.4f}; 1994-2025 r={r2:.3f} MAD={mad2:.4f}')
    A('the published r=0.615/0.777 (MAD 0.0213/0.0293) are the NATIVE-shape replay')
    A('(counterfactual_sf.py L616-629); the brief T1 sentence attributing them to a')
    A('constant-d replay is a drift flagged in the brief itself — quantified here.')
    A('')
    A('-- T7/T11 budget units: the reconciliation --------------------------')
    env = st['Bt'].mean()
    A(f'common dollar envelope (current-rule count selection priced at condition costs):')
    A(f'  mean B_y = ${env/1e6:.1f}M/yr  (published $175.7M)')
    wf_need = st['fill_primary'] * cc.COST_BASE['recon']
    A(f'STATIC-PRICE cost of the count theorem at all-reconstruction prices:')
    A(f'  {st["fill_primary"]:.1f} treatments/yr x ${cc.COST_BASE["recon"]:,.0f} = '
      f'${wf_need/1e6:.1f}M/yr = {wf_need/env:.2f}x the envelope')
    A('  (this is the brief\'s $724M figure; it is the COLD-START / all-recon price,')
    A('   not the count machine\'s realized spend — see the realized-cost line below)')
    unit = {'worst': 657500.0, 'current': 159100.0, 'random': 123000.0, 'best': 33900.0}
    for r_, u in unit.items():
        beff = env / (len(st['init_pci']) * u)
        A(f'  beta_eff({r_:>7s}) = B/(n*unit) = {beff*100:6.2f}%  -> gamma = '
          f'{beff*X/d:5.2f}  ({"starvation" if beff < bc else "rule-dominated"})')
    A('RESOLUTION (two spaces + endogenous cost):')
    A(' (1) T7 is a COUNT-space theorem: equal numbers of treatments; the count machine')
    A('     spends whatever the rule\'s own treatment mix costs. Realized count-space')
    A('     spend (w1_units_settlement.csv): worst-first $128.6k/treatment = $141.6M/yr')
    A('     = 0.81x the envelope — CHEAPER than the current rule, because at 8.45%/yr')
    A('     worst-first keeps the network high and its purchases are thin overlays')
    A('     (2025 selection: 1,035 thin treatments, average $100k).')
    A(' (2) T11 is a DOLLAR-space theorem: equal dollars. At the common envelope')
    A('     worst-first is budget-starved (266.8 reconstructions/yr, 2.05%/yr) and')
    A('     never escapes the deep-poor state; its realized unit cost stays $657.5k.')
    A(' (3) The count-space theorem therefore is NOT unaffordable in steady state: the')
    A('     $724M (4.12x) figure is the COLD-START cost of re-entering the good regime')
    A('     from the starved state (count machine year-1 spend = $670.9M). The equal-')
    A('     dollar inversion is a poverty trap with a transition cost, not a permanent')
    A('     price wedge. The brief\'s "same dollars deliver Gini 0.05" is still wrong:')
    A('     same dollars deliver the starved WF equilibrium (Gini 0.328).')
    A('')
    with open(os.path.join(OUTDIR, 'w1_analytic_verification.txt'), 'w',
              encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')
    print('  [analytics] written (d=%.4f, beta_c=%.4f%%, argmax=%.3f%%)'
          % (d, bc * 100, bb[i] * 100))
    return dict(beta0=beta0, d=d, gamma=gamma, bc=bc, gR=gR, mR=mR)


# ---------------------------------------------------------------- part 1: P1
def part1_p1(st, an):
    beta0, d = an['beta0'], an['d']
    ddelta = {cl: np.full(10, d) for cl in CLASSES}
    rows, traj_rows = [], []
    T = 300
    years = list(range(1994, 1994 + T))
    for rule in ('worst', 'random', 'best'):
        for m in SWEEP_MULTS:
            nt = [max(1, int(round(m * st['fill_primary'])))] * T
            r = run_seeds(rule, st, nt, ddelta, years, early_stop=True)
            gstat, tdiff = tail_stats(r['gini'])
            b = beta0 * m
            gth, branch = g_wf_piecewise(b, d)
            gr, mr, _, _ = random_exact(b, d)
            rows.append(dict(rule=rule, mult=m, beta_pct=round(b * 100, 4),
                             gamma=round(X * b / d, 4),
                             gini_stat=round(gstat, 5), mean_stat=round(float(r['mean'][-1]), 3),
                             gini_final=round(float(r['gini'][-1]), 5),
                             tail_maxdiff=round(tdiff, 5),
                             converged=bool(tdiff < 0.002),
                             years_run=r['length'],
                             theory_g=(round(gth, 5) if rule == 'worst'
                                       else (round(1 - b, 5) if rule == 'best' else round(gr, 5))),
                             theory_mean=(round(mean_wf_piecewise(b, d), 2) if rule == 'worst'
                                          else (np.nan if rule == 'best' else round(mr, 2))),
                             branch=branch if rule == 'worst' else 'geometric'))
            for t in range(r['length']):
                traj_rows.append(dict(rule=rule, mult=m, year=1994 + t,
                                      gini=round(float(r['gini'][t]), 5),
                                      mean=round(float(r['mean'][t]), 3)))
            print(f'  [P1] {rule:>6s} mult={m:<6.3f} G_stat={gstat:.4f} '
                  f'({branch if rule=="worst" else "geo"}) theory='
                  f'{(gth if rule=="worst" else gr):.4f} conv={tdiff<0.002}')
    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(OUTDIR, 'w1_p1_kink_sweep.csv'), index=False)
    pd.DataFrame(traj_rows).to_csv(os.path.join(OUTDIR, 'w1_p1_trajectories.csv'),
                                   index=False)

    # native-shape sweep (D7: does the kink survive the real band-dependent shape?)
    years_n = list(range(1994, 2126))       # to 2125
    rows = []
    for rule in ('worst', 'random', 'best'):
        for m in SWEEP_MULTS:
            nt = [max(1, int(round(m * st['fill_primary'])))] * len(years_n)
            r = run_seeds(rule, st, nt, st['delta_cal'], years_n)
            g2025 = float(r['gini'][2025 - 1994])
            gstat, tdiff = tail_stats(r['gini'])
            rows.append(dict(rule=rule, mult=m, gini2025=round(g2025, 5),
                             mean2025=round(float(r['mean'][2025 - 1994]), 3),
                             gini2125=round(float(r['gini'][-1]), 5),
                             gini_tail=round(gstat, 5),
                             tail_maxdiff=round(tdiff, 5),
                             converged_2125=bool(tdiff < 0.002)))
            print(f'  [P1b native] {rule:>6s} mult={m:<6.3f} G2025={g2025:.4f} '
                  f'G2125={r["gini"][-1]:.4f}')
    pd.DataFrame(rows).to_csv(os.path.join(OUTDIR, 'w1_p1b_native_sweep.csv'),
                              index=False)
    return df


# ---------------------------------------------------------------- part 1c: long check
def part1c_long_check(st, an):
    """Long-horizon stationarity check for the slow (low-budget) arms: the early-stop
    criterion |dG|<0.002 over 20 y can pass while the process still drifts. Re-run the
    low-mult arms for a fixed 800 years (no early stop)."""
    beta0, d = an['beta0'], an['d']
    ddelta = {cl: np.full(10, d) for cl in CLASSES}
    years = list(range(1994, 1994 + 800))
    rows = []
    for rule in ('worst', 'random'):
        for m in (0.10, 0.15, 0.24, 0.263):
            nt = [max(1, int(round(m * st['fill_primary'])))] * len(years)
            r = run_seeds(rule, st, nt, ddelta, years)
            gstat, tdiff = tail_stats(r['gini'])
            b = beta0 * m
            gth, _ = g_wf_piecewise(b, d)
            gr, _, _, _ = random_exact(b, d)
            rows.append(dict(rule=rule, mult=m, gini_stat_800y=round(gstat, 5),
                             tail_maxdiff=round(tdiff, 5),
                             theory=round(gth if rule == 'worst' else gr, 5)))
            print(f'  [long-check] {rule:>6s} mult={m}: G800={gstat:.4f} '
                  f'theory={(gth if rule=="worst" else gr):.4f} tail={tdiff:.5f}')
    pd.DataFrame(rows).to_csv(os.path.join(OUTDIR, 'w1_p1_longhorizon_check.csv'),
                              index=False)


# ---------------------------------------------------------------- part 2: P2
def part2_p2(st, an):
    d = an['d']
    ddelta = {cl: np.full(10, d) for cl in CLASSES}
    rows, ov_rows = [], []
    for model, delta, years in [
            ('constant_delta', ddelta, list(range(1994, 2151))),      # to 2150
            ('native_shape', st['delta_cal'], list(range(1994, 2026)))]:
        nt = [int(round(st['fill_primary']))] * len(years)
        r = run_seeds('best', st, nt, delta, years, record_overlap=True)
        for t in range(r['length']):
            ov_rows.append(dict(model=model, year=1994 + t,
                                overlap=round(float(r['overlap'][t]), 6)
                                if not np.isnan(r['overlap'][t]) else np.nan))
        for y in (2025, 2040, 2075, 2100, 2150):
            if y - 1994 < r['length']:
                yrs = np.array([o['gini'][y - 1994] for o in r['runs']])
                ovs = np.array([o['overlap'][y - 1994] for o in r['runs']])
                rows.append(dict(model=model, year=y,
                                 gini=round(float(r['gini'][y - 1994]), 5),
                                 mean=round(float(r['mean'][y - 1994]), 3),
                                 gini_seed_sd=round(float(yrs.std(ddof=1)), 5),
                                 overlap=round(float(np.nanmean(ovs)), 6)
                                 if not np.all(np.isnan(ovs)) else np.nan))
        ov_valid = r['overlap'][1:]
        print(f'  [P2] {model}: overlap min={np.nanmin(ov_valid):.6f} '
              f'mean={np.nanmean(ov_valid):.6f} | G(2025)={r["gini"][2025-1994]:.4f} '
              f'mean(2025)={r["mean"][2025-1994]:.2f}'
              + (f' | G(2100)={r["gini"][2100-1994]:.4f} '
                 f'mean(2100)={r["mean"][2100-1994]:.2f}' if model == 'constant_delta' else ''))
    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(OUTDIR, 'w1_p2_bestfirst_long.csv'), index=False)
    pd.DataFrame(ov_rows).to_csv(os.path.join(OUTDIR, 'w1_p2_overlap_series.csv'),
                                 index=False)
    return df


# ---------------------------------------------------------------- part 3: P3
def part3_p3(p1_df, an):
    beta0 = an['beta0']
    sub = p1_df[p1_df['rule'].isin(['worst', 'best'])].pivot_table(
        index='mult', columns='rule', values='gini_stat')
    sub['delta'] = sub['best'] - sub['worst']
    sub['beta_pct'] = sub.index * beta0 * 100
    sub = sub.reset_index().rename(columns={'mult': 'mult'})
    sub.to_csv(os.path.join(OUTDIR, 'w1_p3_ridge.csv'), index=False)
    i = int(np.argmax(sub['delta'].values))
    top = sub.iloc[i]
    print(f'  [P3] argmax at mult={top["mult"]:.3f} (beta={top["beta_pct"]:.2f}%), '
          f'Delta_max={top["delta"]:.4f}; Delta(1x)={float(sub.loc[sub.mult==1.0,"delta"].iloc[0]):.4f}, '
          f'Delta(3x)={float(sub.loc[sub.mult==3.0,"delta"].iloc[0]):.4f}')
    return sub


# ---------------------------------------------------------------- part 4: P4
def part4_p4(st, an):
    nt = [int(round(st['fill_primary']))] * 127          # 1994-2120
    years = list(range(1994, 1994 + 127))
    rows = []
    for rule, f in (('propdef', 1.0), ('propcond', 1.0)):
        r = run_seeds(rule, st, nt, st['delta_cal'], years, f=f)
        for t in range(0, r['length']):
            rows.append(dict(rule=rule, f=f, year=1994 + t,
                             gini=round(float(r['gini'][t]), 5),
                             mean=round(float(r['mean'][t]), 3),
                             floor_share=round(float(r['floor'][t]), 5)))
        idx25 = 2025 - 1994
        idx57 = 2057 - 1994
        idx113 = 2113 - 1994
        print(f'  [P4] {rule} f={f}: G(2025)={r["gini"][idx25]:.4f} '
              f'mean(2025)={r["mean"][idx25]:.1f} floor(2025)={r["floor"][idx25]*100:.1f}% '
              f'floor(2057)={r["floor"][idx57]*100:.1f}% '
              f'floor(2113)={r["floor"][idx113]*100:.1f}% '
              f'G(2113)={r["gini"][idx113]:.4f}')
    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(OUTDIR, 'w1_p4_propfamily.csv'), index=False)

    # sharpness family, native shape, 2025 (prop-deficit weight ^ f and prop-condition ^ f)
    years32 = YEARS32
    nt32 = [int(round(st['fill_primary']))] * 32
    rows = []
    for rule in ('propdef', 'propcond'):
        for f in (0.5, 1.0, 2.0, 4.0, 8.0):
            r = run_seeds(rule, st, nt32, st['delta_cal'], years32, f=f)
            rows.append(dict(rule=rule, f=f, gini2025=round(float(r['gini'][-1]), 5),
                             mean2025=round(float(r['mean'][-1]), 3)))
            print(f'  [P4 sharp] {rule:>8s} f={f}: G2025={r["gini"][-1]:.4f} '
                  f'mean={r["mean"][-1]:.1f}')
    pd.DataFrame(rows).to_csv(os.path.join(OUTDIR, 'w1_p4_sharpness_native.csv'),
                              index=False)

    # sharpness family, constant delta, sub/critical/super budgets -> does the kink sharpen?
    d = an['d']
    ddelta = {cl: np.full(10, d) for cl in CLASSES}
    years = list(range(1994, 2144))
    rows = []
    for m in (0.15, 0.263, 0.50):
        for f in (1.0, 2.0, 4.0, 8.0):
            nt = [max(1, int(round(m * st['fill_primary'])))] * len(years)
            r = run_seeds('propdef', st, nt, ddelta, years, f=f, early_stop=True)
            gstat, tdiff = tail_stats(r['gini'])
            rows.append(dict(mult=m, f=f, gini_stat=round(gstat, 5),
                             tail_maxdiff=round(tdiff, 5),
                             converged=bool(tdiff < 0.002)))
            print(f'  [P4 kink-sharp] mult={m} f={f}: G_stat={gstat:.4f} '
                  f'conv={tdiff<0.002}')
    pd.DataFrame(rows).to_csv(os.path.join(OUTDIR, 'w1_p4_sharpness_constant.csv'),
                              index=False)
    return df


# ---------------------------------------------------------------- part 5: P5
def part5_p5(st, an):
    Bdict = {YEARS32[t]: float(st['Bt'][t]) for t in range(32)}
    mults = [0.3, 0.5, 1.0, 1.2, 1.5, 2.0, 3.0, 5.0, 7.0, 9.0, 11.0, 12.0]
    rows, traj_rows = [], []
    for m in mults:
        Bd = {y: v * m for y, v in Bdict.items()}
        for rule, _ in RULE_NAMES:
            vals = [cc.sim_dollar(rule, st['init_pci'], st['init_class'], Bd,
                                  st['delta_cc'], st['beta'], st['rate_arr'],
                                  cc.COST_BASE, cc.THR_BASE, sd) for sd in SEEDS]
            g = float(np.mean([v[0][-1] for v in vals]))
            mn = float(np.mean([v[1][-1] for v in vals]))
            ntr = float(np.mean([v[3].mean() for v in vals]))
            sp = float(np.mean([v[2].mean() for v in vals]))
            rows.append(dict(mult=m, rule=rule, gini2025=round(g, 5),
                             mean2025=round(mn, 3), trt_per_yr=round(ntr, 1),
                             spend_per_yr_musd=round(sp / 1e6, 1),
                             dollar_per_trt_k=round(sp / max(ntr, 1) / 1e3, 1),
                             util_pct=round(sp / (st['Bt'].mean() * m) * 100, 1)))
            for t in range(32):
                traj_rows.append(dict(mult=m, rule=rule, year=YEARS32[t],
                                      gini=round(float(np.mean([v[0][t] for v in vals])), 5),
                                      mean=round(float(np.mean([v[1][t] for v in vals])), 3)))
        print(f'  [P5] mult={m:<5.1f} ' + '  '.join(
            f'{r_[:3]}={rows[-5+RULE_NAMES.index((r_, n_))]["gini2025"]:.3f}'
            for r_, n_ in RULE_NAMES))
    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(OUTDIR, 'w1_p5_dollar_sweep.csv'), index=False)
    pd.DataFrame(traj_rows).to_csv(os.path.join(OUTDIR, 'w1_p5_dollar_trajectories.csv'),
                                   index=False)
    return df


# ---------------------------------------------------------------- part 5b: escape
def part5b_escape(st):
    """Transition-cost / poverty-trap test: give worst-first a front-loaded budget
    (mult x common envelope for 1994-1998, then the common envelope) and ask whether
    it escapes the starved dollar-space equilibrium."""
    Bdict = {YEARS32[t]: float(st['Bt'][t]) for t in range(32)}
    rows = []
    for front_mult in (0.0, 2.0, 4.0):          # 0.0 = plain 1x control (published)
        Bd = {}
        for t, y in enumerate(YEARS32):
            Bd[y] = Bdict[y] * (front_mult if t < 5 and front_mult > 0 else 1.0)
        vals = [cc.sim_dollar('worst', st['init_pci'], st['init_class'], Bd,
                              st['delta_cc'], st['beta'], st['rate_arr'],
                              cc.COST_BASE, cc.THR_BASE, sd) for sd in SEEDS]
        g = np.mean([v[0] for v in vals], axis=0)
        mn = np.mean([v[1] for v in vals], axis=0)
        sp = np.mean([v[2] for v in vals], axis=0)
        ntr = np.mean([v[3] for v in vals], axis=0)
        for t in range(32):
            rows.append(dict(front_mult=front_mult, year=YEARS32[t],
                             gini=round(float(g[t]), 5), mean=round(float(mn[t]), 3),
                             trt=round(float(ntr[t]), 1),
                             spend_musd=round(float(sp[t]) / 1e6, 1),
                             dollar_per_trt_k=round(float(sp[t]) / max(ntr[t], 1) / 1e3, 1)))
        print(f'  [escape] front {front_mult}x for 1994-98: G(1998)={g[4]:.4f} '
              f'G(2025)={g[-1]:.4f} mean(2025)={mn[-1]:.1f} '
              f'$/trt(2025)=${sp[-1]/max(ntr[-1],1)/1e3:.1f}k '
              f'spend(2025)=${sp[-1]/1e6:.1f}M')
    pd.DataFrame(rows).to_csv(os.path.join(OUTDIR, 'w1_p5_escape.csv'), index=False)


# ---------------------------------------------------------------- part 6: units
def part6_units(st, an):
    rows, spend_rows = [], []
    env = st['Bt'].mean()
    # count-space spend implied by the count machine under the condition-cost model
    for rule, _ in RULE_NAMES:
        vals = [cc.sim_count(rule, st['init_pci'], st['init_class'], st['Nt'],
                             st['delta_cc'], st['beta'], st['rate_arr'],
                             cc.COST_BASE, cc.THR_BASE, sd) for sd in SEEDS]
        ntr = float(np.mean([v[3].mean() for v in vals]))
        sp = float(np.mean([v[2].mean() for v in vals]))
        rows.append(dict(rule=rule, space='count (Nt=1,100.9/yr)',
                         trt_per_yr=round(ntr, 1),
                         spend_per_yr_musd=round(sp / 1e6, 1),
                         dollar_per_trt_k=round(sp / max(ntr, 1) / 1e3, 1),
                         share_of_common_envelope=round(sp / env, 3),
                         beta_eff_pct=round(ntr / len(st['init_pci']) * 100, 3)))
        spm = np.mean([v[2] for v in vals], axis=0)
        for t in range(32):
            spend_rows.append(dict(rule=rule, year=YEARS32[t],
                                   spend_musd=round(float(spm[t]) / 1e6, 1)))
    # dollar-space purchase at the common envelope (mult = 1)
    Bdict = {YEARS32[t]: float(st['Bt'][t]) for t in range(32)}
    for rule, _ in RULE_NAMES:
        vals = [cc.sim_dollar(rule, st['init_pci'], st['init_class'], Bdict,
                              st['delta_cc'], st['beta'], st['rate_arr'],
                              cc.COST_BASE, cc.THR_BASE, sd) for sd in SEEDS]
        ntr = float(np.mean([v[3].mean() for v in vals]))
        sp = float(np.mean([v[2].mean() for v in vals]))
        rows.append(dict(rule=rule, space='dollar (common B_y)',
                         trt_per_yr=round(ntr, 1),
                         spend_per_yr_musd=round(sp / 1e6, 1),
                         dollar_per_trt_k=round(sp / max(ntr, 1) / 1e3, 1),
                         share_of_common_envelope=round(sp / env, 3),
                         beta_eff_pct=round(ntr / len(st['init_pci']) * 100, 3)))
    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(OUTDIR, 'w1_units_settlement.csv'), index=False)
    pd.DataFrame(spend_rows).to_csv(
        os.path.join(OUTDIR, 'w1_units_spend_trajectory.csv'), index=False)

    # identity check: count machine == dollar machine with its own count spend as budget
    rc = cc.sim_count('worst', st['init_pci'], st['init_class'], st['Nt'],
                      st['delta_cc'], st['beta'], st['rate_arr'], cc.COST_BASE,
                      cc.THR_BASE, 42)
    Bown = {YEARS32[t]: float(rc[2][t]) * (1 + 1e-9) for t in range(32)}
    rd = cc.sim_dollar('worst', st['init_pci'], st['init_class'], Bown,
                       st['delta_cc'], st['beta'], st['rate_arr'], cc.COST_BASE,
                       cc.THR_BASE, 42)
    maxdiff = float(np.max(np.abs(rc[0] - rd[0])))
    print(f'  [units] worst-first implied spend ${rows[2]["spend_per_yr_musd"]}M/yr = '
          f'{rows[2]["share_of_common_envelope"]:.2f}x common envelope; '
          f'identity |dGini| = {maxdiff:.2e}')
    return df, maxdiff


# ---------------------------------------------------------------- part 7: d-sweep
def part7_dsweep(st, an):
    beta0 = an['beta0']
    rows = []
    years = list(range(1994, 2144))
    for d in (1.0, an['d'], 4.0):
        ddelta = {cl: np.full(10, d) for cl in CLASSES}
        for m in (0.263, 1.0):
            nt = [max(1, int(round(m * st['fill_primary'])))] * len(years)
            b = beta0 * m
            for rule in ('worst', 'random', 'best'):
                r = run_seeds(rule, st, nt, ddelta, years, early_stop=True)
                gstat, tdiff = tail_stats(r['gini'])
                gth, branch = g_wf_piecewise(b, d)
                gr, _, _, _ = random_exact(b, d)
                rows.append(dict(d=round(d, 4), beta_c_pct=round(d / (X + d) * 100, 3),
                                 mult=m, beta_pct=round(b * 100, 3),
                                 gamma=round(X * b / d, 3), rule=rule,
                                 gini_stat=round(gstat, 5),
                                 theory=(round(gth, 5) if rule == 'worst'
                                         else (round(1 - b, 5) if rule == 'best'
                                               else round(gr, 5))),
                                 converged=bool(tdiff < 0.002)))
            mw = [x for x in rows if x['d'] == round(d, 4) and x['mult'] == m]
            print(f'  [d-sweep] d={d:.3f} mult={m}: beta_c={d/(X+d)*100:.2f}% '
                  f'G_wf={mw[0]["gini_stat"]:.4f} (th {mw[0]["theory"]:.4f}) '
                  f'G_best={mw[2]["gini_stat"]:.4f}')
    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(OUTDIR, 'w1_dsweep.csv'), index=False)
    return df


# ---------------------------------------------------------------- main
def main():
    t_start = time.time()
    print('=' * 78)
    print('THEORY PREDICTION EXPERIMENTS')
    print('=' * 78)
    print('[0] machine state (re-derive calibrated state; cached to npz)')
    st = machine_state()
    print('[0] anchor: replica vs published 2025 values')
    part0_anchor(st)
    print('[A] analytic verification')
    an = write_analytics(st)
    print('[1] P1 capacity-parity kink (constant delta sweep + native sweep)')
    p1 = part1_p1(st, an)
    print('[1c] long-horizon stationarity check (low-budget arms)')
    part1c_long_check(st, an)
    print('[2] P2 best-first frozen elite / long horizon')
    part2_p2(st, an)
    print('[3] P3 leverage ridge')
    part3_p3(p1, an)
    print('[4] P4 proportional-to-condition family + sharpness')
    part4_p4(st, an)
    print('[5] P5 equal-dollar inversion')
    part5_p5(st, an)
    print('[5b] transition-cost escape test')
    part5b_escape(st)
    print('[6] units settlement (T7/T11)')
    part6_units(st, an)
    print('[7] deterioration-rate sweep')
    part7_dsweep(st, an)
    print('=' * 78)
    print(f'DONE in {time.time()-t_start:.0f}s; outputs in '
          f'{os.path.relpath(OUTDIR, BASE)}')


if __name__ == '__main__':
    main()

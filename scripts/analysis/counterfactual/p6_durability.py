#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
p6_durability.py — P6 hardening: transition-cost-trap escape under three assumption relaxations.

P6 baseline (scripts/analysis/counterfactual/prediction_experiments.py part5b): equal-dollar worst-first is trapped at
the common envelope (2025 Gini 0.328) but escapes permanently if given 2x the envelope for
1994-1998 (2025 Gini 0.012, then self-financing at $30k seal prices). That baseline rests on
three assumptions: (a) every treatment type resets condition to 100; (b) no durability
differentiation (equal life); (c) unit costs fall as condition rises. This script re-runs the
escape experiment with each relaxation, using the published durability layer's windows and
scenario calibrations (counterfactual_durability.py: CONS seal6/thin10/mill10/recon20, f=0.5,
c=0.8291; LENIENT seal3/thin5/mill15/recon30, f=0.5, c=0.7815) and a partial-reset ladder.

PARTIAL-RESET ASSUMPTION (stated, since the published scripts assume full reset only):
  reconstruction -> 100 (full depth); mill & overlay -> max(pre, 95); thin overlay ->
  max(pre, 92); seal -> min(100, pre + 10). Treatment types are assigned by pre-treatment
  condition exactly as in counterfactual_cost.py (PCI<40 recon; 40-60 mill; 60-80 thin;
  >=80 seal). Applied to the pre-decay condition (the machine convention discards the
  treatment-year decay of treated segments). No published script carries type-specific
  effect sizes (full reset is a documented assumption), so this ladder is the relaxation.
  A STRESS ladder (recon 97 / mill 90 / thin 85 / seal +5) probes where the escape breaks.

FIXED-COST VARIANT: a single unit cost for every treatment equal to the midpoint of the four
documented unit costs, (657.5k+250k+100k+30k)/4 = $259,375, with cost-condition coupling off.

Budget: the observed common envelope B_y (cost_machine_state definition, mean $175.7M/yr,
the durability layer's "observed-policy dollars" robustness definition); front-load = x2/x4
for 1994-1998 only, then 1x. Worst-first rule, seeds {42,7,2025}.

Outputs (data/processed/w1_predictions/p6_escape_variants/):
  p6_escape_variants.csv   variant x arm x year trajectories
  p6_summary.csv           variant x arm summary (2025 outcome, post-1998 self-financing)
"""
import os
import sys

import numpy as np
import pandas as pd

sys.stdout.reconfigure(encoding='utf-8')

BASE = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
OUTDIR = os.path.join(BASE, 'data', 'processed', 'w1_predictions', 'p6_escape_variants')
os.makedirs(OUTDIR, exist_ok=True)

import prediction_experiments as px   # noqa: E402  (machine state + engine conventions)
import counterfactual_sf as cf        # noqa: E402
import counterfactual_cost as cc      # noqa: E402

YEARS32 = list(range(1994, 2026))
SEEDS = cf.RNG_SEEDS
CLASSES = cf.CLASSES
POST_FULL = 100.0
LADDER_BASE = dict(recon=100.0, mill=95.0, thin=92.0, seal_jump=10.0)
LADDER_STRESS = dict(recon=97.0, mill=90.0, thin=85.0, seal_jump=5.0)
C_FIX = (657500.0 + 250000.0 + 100000.0 + 30000.0) / 4.0     # $259,375 midpoint
TIDX = {'none': 0, 'recon': 1, 'mill': 2, 'thin': 3, 'seal': 4}
DUR_CONS = dict(recon=20.0, mill=10.0, thin=10.0, seal=6.0)
DUR_LEN = dict(recon=30.0, mill=15.0, thin=5.0, seal=3.0)


def sim_variant(rule, st, Bt, front, post_mode='full', L=None, f_prot=1.0,
                cost_mode='coupled', c_fix=None, delta=None, seed=42,
                ladder=None):
    """Dollar-budget sim mirroring counterfactual_cost.sim_dollar with optional partial
    reset, durability windows, and a fixed (condition-independent) unit cost."""
    rng = np.random.default_rng(seed)
    pci = st['init_pci'].copy()
    cls0 = st['init_class']
    n = len(pci)
    cls_add = cc._cls_add(n, cls0, st['beta'])
    if delta is None:
        delta = st['delta_cc']
    Larr = np.zeros(5) if L is None else np.array(
        [0.0, L['recon'], L['mill'], L['thin'], L['seal']])
    age = np.full(n, 1e9)
    ttype = np.zeros(n, dtype=np.int8)
    T = len(YEARS32)
    g = np.zeros(T)
    mn = np.zeros(T)
    sp = np.zeros(T)
    nt = np.zeros(T)
    for t, y in enumerate(YEARS32):
        B = Bt[y] * (front if (front and t < 5) else 1.0)
        pctv = cf.pct_vec(pci)
        order = cc._order(rule, n, rng, pci, pctv, st['beta'], cls_add, st['rate_arr'])
        if cost_mode == 'fixed':
            cvec = np.full(n, c_fix)
        else:
            cvec = cc.cost_vec(pci, cc.COST_BASE, cc.THR_BASE)
        cs = np.cumsum(cvec[order])
        k = int(np.searchsorted(cs, B, side='right'))
        chosen = order[:k]
        sp[t] = cs[k - 1] if k else 0.0
        nt[t] = k
        tvec = cc.type_vec(pci[chosen], cc.THR_BASE) if k else np.array([], dtype=object)
        pre = pci.copy()
        # decay (with durability protection)
        bands = np.minimum(pci.astype(int) // 10, 9)
        dec = np.zeros(n)
        for c_ in CLASSES:
            mm = cls0 == c_
            dec[mm] = delta[c_][bands[mm]]
        mult = np.ones(n)
        for ti in range(1, 5):
            if Larr[ti] > 0:
                m2 = ttype == ti
                mult[m2] = np.where(age[m2] <= Larr[ti], f_prot, 1.0)
        pci = np.maximum(0.0, pci - dec * mult)
        # reset (full or partial; partial applied to the pre-decay condition)
        if k:
            if post_mode == 'full':
                pci[chosen] = POST_FULL
            else:
                lad = LADDER_BASE if ladder is None else ladder
                cur = pre[chosen]
                new = cur.copy()
                mm = tvec == 'recon'
                new[mm] = np.maximum(cur[mm], lad['recon'])
                mm = tvec == 'mill'
                new[mm] = np.maximum(cur[mm], lad['mill'])
                mm = tvec == 'thin'
                new[mm] = np.maximum(cur[mm], lad['thin'])
                mm = tvec == 'seal'
                new[mm] = np.minimum(POST_FULL, cur[mm] + lad['seal_jump'])
                pci[chosen] = new
            age[chosen] = 0.0
            for tname in ('recon', 'mill', 'thin', 'seal'):
                mm = tvec == tname
                if mm.any():
                    ttype[chosen[mm]] = TIDX[tname]
        age += 1.0
        g[t] = cf.gini_coef(pci)
        mn[t] = pci.mean()
    return dict(gini=g, mean=mn, spend=sp, ntr=nt)


VARIANTS = [
    ('baseline_full_reset', dict()),
    ('A_partial_reset', dict(post_mode='partial')),
    ('A2_partial_stress', dict(post_mode='partial', ladder=LADDER_STRESS)),
    ('B_CONS_durability', dict(L=DUR_CONS, f_prot=0.5)),
    ('B_LENIENT_durability', dict(L=DUR_LEN, f_prot=0.5)),
    ('AB_partial_CONS', dict(post_mode='partial', L=DUR_CONS, f_prot=0.5)),
    ('AB_partial_LENIENT', dict(post_mode='partial', L=DUR_LEN, f_prot=0.5)),
    ('C_fixed_cost', dict(cost_mode='fixed', c_fix=C_FIX)),
    ('AC_partial_fixed_cost', dict(post_mode='partial', cost_mode='fixed', c_fix=C_FIX)),
]


def variant_delta(name, st):
    """Durability scenarios use the published calibrated levels (counterfactual_durability.py)."""
    if name in ('B_CONS_durability', 'AB_partial_CONS'):
        return {cl: 0.8291 * np.asarray(st['sim_shape'][cl]) for cl in CLASSES}
    if name in ('B_LENIENT_durability', 'AB_partial_LENIENT'):
        return {cl: 0.7815 * np.asarray(st['sim_shape'][cl]) for cl in CLASSES}
    return None


def main():
    st = px.machine_state()
    Bt = {YEARS32[t]: float(st['Bt'][t]) for t in range(32)}
    traj_rows, sum_rows = [], []
    for name, kw in VARIANTS:
        delta = variant_delta(name, st)
        resp = {}
        for front in (1.0, 2.0, 4.0):
            runs = [sim_variant('worst', st, Bt, front, delta=delta, seed=sd, **kw)
                    for sd in SEEDS]
            g = np.mean([r['gini'] for r in runs], axis=0)
            mn = np.mean([r['mean'] for r in runs], axis=0)
            sp = np.mean([r['spend'] for r in runs], axis=0)
            nt = np.mean([r['ntr'] for r in runs], axis=0)
            resp[front] = (g, mn, sp, nt)
            dpt = sp / np.maximum(nt, 1)
            post = g[5:]                       # 1999-2025 (front-load over)
            for t in range(32):
                traj_rows.append(dict(variant=name, front=front, year=YEARS32[t],
                                      gini=round(float(g[t]), 5),
                                      mean=round(float(mn[t]), 3),
                                      trt=round(float(nt[t]), 1),
                                      spend_musd=round(float(sp[t]) / 1e6, 1),
                                      dollar_per_trt_k=round(float(dpt[t]) / 1e3, 1)))
            sum_rows.append(dict(
                variant=name, front=front,
                gini_1998=round(float(g[4]), 5), gini_2025=round(float(g[-1]), 5),
                mean_2025=round(float(mn[-1]), 2),
                rho_2025_vs_control=None,   # filled below
                trt_2025=round(float(nt[-1]), 1),
                dpt_2025_k=round(float(dpt[-1]) / 1e3, 1),
                dpt_mean_1999_2025_k=round(float(np.mean(dpt[5:])) / 1e3, 1),
                spend_2025_musd=round(float(sp[-1]) / 1e6, 1),
                post1998_max_gini=round(float(np.max(post)), 5),
                post1998_gini_min=round(float(np.min(post)), 5),
                relapse=bool(np.max(post) > max(g[4], g[-1]) + 0.03),
            ))
        # ratio of front arms to control
        gc = resp[1.0][0][-1]
        for rrow in sum_rows:
            if rrow['variant'] == name and rrow['front'] != 1.0:
                rrow['rho_2025_vs_control'] = round(rrow['gini_2025'] / gc, 3) if gc > 0 else None
        print(f'  [{name}] control: G1998={resp[1.0][0][4]:.4f} G2025={resp[1.0][0][-1]:.4f} '
              f'mean={resp[1.0][1][-1]:.1f} $/trt={resp[1.0][2][-1]/max(resp[1.0][3][-1],1)/1e3:.0f}k | '
              f'2x: G2025={resp[2.0][0][-1]:.4f} mean={resp[2.0][1][-1]:.1f} '
              f'$/trt(99-25)={np.mean(resp[2.0][2][5:]/np.maximum(resp[2.0][3][5:],1))/1e3:.0f}k | '
              f'4x: G2025={resp[4.0][0][-1]:.4f} mean={resp[4.0][1][-1]:.1f}')
    # fixed-cost reference: is the inversion itself gone? (worst vs random, 1x)
    for ref_rule in ('worst', 'random'):
        runs = [sim_variant(ref_rule, st, Bt, 1.0, cost_mode='fixed', c_fix=C_FIX, seed=sd)
                for sd in SEEDS]
        g = np.mean([r['gini'] for r in runs], axis=0)
        sum_rows.append(dict(variant=f'C_fixed_cost_REF_{ref_rule}', front=1.0,
                             gini_1998=round(float(g[4]), 5),
                             gini_2025=round(float(g[-1]), 5),
                             mean_2025=round(float(np.mean([r['mean'][-1] for r in runs])), 2),
                             rho_2025_vs_control=None, trt_2025=None, dpt_2025_k=None,
                             dpt_mean_1999_2025_k=None, spend_2025_musd=None,
                             post1998_max_gini=None, post1998_gini_min=None, relapse=None))
        print(f'  [C_fixed REF {ref_rule}] G2025={g[-1]:.4f}')
    pd.DataFrame(traj_rows).to_csv(os.path.join(OUTDIR, 'p6_escape_variants.csv'), index=False)
    df = pd.DataFrame(sum_rows)
    df.to_csv(os.path.join(OUTDIR, 'p6_summary.csv'), index=False)
    print('WROTE', OUTDIR)


if __name__ == '__main__':
    main()

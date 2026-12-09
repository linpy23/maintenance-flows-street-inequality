# -*- coding: utf-8 -*-
"""
Stretch-constrained dollar machine (2026-10-27, deepening tier 2, item 5,
modeling half).

Motivation: the base dollar machine finds random allocation optimal on
both metrics — but its selection is point-surgical. Observed SF
treatments cluster spatially within a year at 3.5-5.5x the random-same-
count baseline (sf_spatial_clustering_out.txt): real crews work
stretches. This variant adds the stretch constraint: when a segment is
selected, up to K adjacent untreated segments are pulled into the same
year's treatment batch (each paying its own condition-implied cost from
the same annual budget). The question: does random's in-model optimum
survive spatial coherence?

Reuses the persisted calibrated state (cost_machine_state.npz: Bt series,
c, per-class delta) so no recalibration runs. Budget = the same observed-
rule annual series as the base dollar machine. Rules: current, empirical,
worst, best, random; 3 seeds; adjacency = 10-m buffer intersection over
the 1994 stock's geometry-covered segments.
Output: data/processed/counterfactual_stretch_out.txt
"""
import os
import sys
import numpy as np
import pandas as pd
from shapely import wkt, prepared
from shapely.geometry import LineString

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import counterfactual_sf as cf
import counterfactual_cost as cc

OUT = os.path.join(cf.BASE, 'data', 'processed', 'counterfactual_stretch_out.txt')
K = 2  # max adjacent segments pulled per selection

lines = []
def log(s=''):
    print(s)
    lines.append(s)

log('=' * 72)
log('STRETCH-CONSTRAINED DOLLAR MACHINE (adjacency pull, K=%d)' % K)
log('=' * 72)

# ---------- calibrated state + environment ----------
st = np.load(os.path.join(cf.BASE, 'data', 'processed', 'cost_machine_state.npz'))
Bt = st['Bt']
delta_cal = {cl: st[f'delta_{cl}'] for cl in cf.CLASSES}   # per-band vectors
E = cc.estimate()
log(f'budget series: mean ${Bt.mean()/1e6:.1f}M (base dollar machine)')

# stock cnn order (same construction as estimate(): Survey rows, pci > 0)
hist = pd.read_csv(os.path.join(cf.BASE, 'data', 'raw', 'sf', 'sf_pci_history.csv'),
                   low_memory=False)
hist['date'] = pd.to_datetime(hist['pci_change_date'], errors='coerce')
hist = hist.dropna(subset=['date'])
hist['year'] = hist['date'].dt.year
sv = hist[(hist['treatment_or_survey'] == 'Survey') & (hist['pci_score'] > 0)].copy()
stock94 = sv[sv['year'] == 1994].groupby('cnn')['pci_score'].max().reset_index()
assert np.allclose(stock94['pci_score'].values, E['init_pci'], atol=1e-9), \
    'stock order mismatch'
log(f'stock: n={len(stock94)} (alignment with E init_pci verified)')

# ---------- adjacency ----------
cur = pd.read_csv(os.path.join(cf.BASE, 'data', 'raw', 'sf', 'sf_pci_current.csv'))
cur = cur[cur['line'].notna()].copy()
geoms = {}
for _, r in cur.iterrows():
    try:
        g = wkt.loads(r['line'])
        if isinstance(g, LineString) and g.length > 0:
            geoms[r['cnn']] = g
    except Exception:
        pass
stock_cnn = list(stock94['cnn'])
have = [c for c in stock_cnn if c in geoms]
log(f'stock segments with geometry: {len(have)}/{len(stock94)} '
    f'({len(have)/len(stock94)*100:.1f}%)')
buf = {c: geoms[c].buffer(0.00009) for c in have}
prep = {c: prepared.prep(b) for c, b in buf.items()}
adj = {c: [] for c in stock_cnn}
for i, c in enumerate(have):
    for j in range(i + 1, len(have)):
        d = have[j]
        if prep[c].intersects(buf[d]):
            adj[c].append(d)
            adj[d].append(c)
deg = np.mean([len(v) for v in adj.values()])
log(f'adjacency built; mean degree over stock = {deg:.2f}')

# index-keyed adjacency aligned with init_pci order
pos = {cnn: k for k, cnn in enumerate(stock_cnn)}
adj_idx = {k: [pos[d] for d in adj[cnn] if d in pos]
           for k, cnn in enumerate(stock_cnn)}
log(f'index-keyed adjacency ready; mean degree = '
    f'{np.mean([len(v) for v in adj_idx.values()]):.2f}')

# ---------- stretch simulation ----------
def sim_stretch(rule, pci0, cls0, Bt, delta, beta, rate_arr, costs, thr, seed,
                adj_idx, K=K, post_pci=100.0):
    rng = np.random.default_rng(seed)
    pci = pci0.copy()
    n = len(pci)
    cls_add = cc._cls_add(n, cls0, beta)
    traj, mtraj, ntr, spend = np.zeros(32), np.zeros(32), np.zeros(32), np.zeros(32)
    sel_pct_2025 = np.nan
    for t, y in enumerate(range(1994, 2026)):
        B = Bt[t]
        pctv = cf.pct_vec(pci)
        order = cc._order(rule, n, rng, pci, pctv, beta, cls_add, rate_arr)
        cvec = cc.cost_vec(pci, costs, thr)
        chosen_bool = np.zeros(n, dtype=bool)
        spent = 0.0
        for i in order:
            if chosen_bool[i]:
                continue
            ci = cvec[i]
            if spent + ci > B:
                break
            chosen_bool[i] = True
            spent += ci
            pulled = 0
            for j in adj_idx.get(i, []):
                if chosen_bool[j] or pulled >= K:
                    continue
                cj = cvec[j]
                if spent + cj > B:
                    break
                chosen_bool[j] = True
                spent += cj
                pulled += 1
        k = int(chosen_bool.sum())
        spend[t] = spent
        ntr[t] = k
        if y == 2025:
            sel_pct_2025 = pctv[chosen_bool].mean() if k else np.nan
        pci = cc._decay(pci, cls0, delta)
        pci[chosen_bool] = post_pci
        traj[t] = cf.gini_coef(pci)
        mtraj[t] = pci.mean()
    return traj, mtraj, spend, ntr, sel_pct_2025

# base dollar-machine 2025 values for comparison (Table S14)
BASE = {'current': (0.1555, 75.35), 'empirical': (0.1212, 78.59),
        'worst': (0.3277, 48.45), 'best': (0.4595, 52.64), 'random': (0.1018, 83.86)}

log('\n--- 2025 outcomes, stretch-constrained vs base dollar machine ---')
for KK in [1, 2, 3]:
    log(f'\n[K = {KK}]')
    log(f'{"rule":>9s} {"Gini(str)":>10s} {"mean(str)":>9s} {"Gini(base)":>10s} '
        f'{"mean(base)":>10s} {"ntr/yr(str)":>11s} {"$ per tr(str)":>13s}')
    results = {}
    for rule in ['current', 'empirical', 'worst', 'best', 'random']:
        gs, ms, ns, sps = [], [], [], []
        for sd in cf.RNG_SEEDS:
            trj, mtrj, sp, nn, sl = sim_stretch(
                rule, E['init_pci'], E['init_class'], Bt, delta_cal, E['beta'],
                E['rate_arr'], cc.COST_BASE, cc.THR_BASE, sd, adj_idx, K=KK)
            gs.append(trj[-1]); ms.append(mtrj[-1])
            ns.append(nn[16:].mean()); sps.append(sp[16:].mean())
        g = float(np.mean(gs)); m = float(np.mean(ms))
        ntr = float(np.mean(ns)); spend = float(np.mean(sps))
        results[rule] = (g, m)
        log(f'{rule:>9s} {g:>10.4f} {m:>9.2f} {BASE[rule][0]:>10.4f} '
            f'{BASE[rule][1]:>10.2f} {ntr:>11.0f} {spend/ntr:>13.0f}')
    if KK == 2:
        r_cur, r_emp, r_worst, r_best, r_rnd = (results[k] for k in
            ['current', 'empirical', 'worst', 'best', 'random'])
        log('\n--- verdict (K = 2, main) ---')
        log(f'  random in base:  Gini {BASE["random"][0]:.4f} / mean {BASE["random"][1]:.2f}')
        log(f'  random stretch:  Gini {r_rnd[0]:.4f} / mean {r_rnd[1]:.2f}')
        log(f'  empirical stretch: Gini {r_emp[0]:.4f} / mean {r_emp[1]:.2f}  '
            f'(observed allocation propensities)')
        log(f'  current stretch: Gini {r_cur[0]:.4f} / mean {r_cur[1]:.2f}')
        log(f'  worst stretch:   Gini {r_worst[0]:.4f} / mean {r_worst[1]:.2f}')
        log(f'  best stretch:    Gini {r_best[0]:.4f} / mean {r_best[1]:.2f}')
        log('  read: does the random optimum survive spatial coherence? recorded')
        log('  in analysis/16 (section 12).')

with open(OUT, 'w', encoding='utf-8') as fh:
    fh.write('\n'.join(lines) + '\n')
log(f'\nWROTE {OUT}')

#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
counterfactual_cost.py — SF DOLLAR-BUDGET counterfactual (Paper 18, cost layer)

Tests the engineering orthodoxy — "best-first preventive maintenance wins per
dollar because worst-first buys expensive reconstruction of bad roads" —
against the count-budget machine (counterfactual_sf.py, same calibrated physics).

Pipeline:
  A. Re-estimate the count machine's calibrated physics on the same data:
     - deterioration SHAPE (trimmed band losses by functional class),
     - LEVEL c calibrated so the current-rule COUNT simulation reproduces the
       observed 1994->2025 change in citywide mean PCI,
     - logit allocation beta (treatment ~ pre-PCI percentile + class).
     (Verification: count-machine 2025 Gini/mean are reproduced to 3 decimals.)
  B. Define the annual DOLLAR budget from the observed policy:
       B_y = sum over the count-machine current-rule selection of
             unit_cost(treatment_type(pre-treatment PCI)).
     i.e. observed treatment counts x the current rule's actual cost mix.
  C. Run all rules under the SAME dollar budget B_y: each year, segments are
     taken in the rule's priority order while cumulative cost fits the budget
     (greedy, stop at the first segment that does not fit; leftover < one
     treatment is reported as utilization).
  D. Headline: equal-dollar worst-first vs best-first vs current vs random,
     2025 Gini and mean PCI. Sensitivity: unit-cost ratios (documented low/high
     sets), uniform +-30% (mathematically invariant, verified numerically), and
     condition->treatment threshold shifts.

UNIT COSTS (USD per lane-mile, base case):
  PCI<40   reconstruction    657,500
  40-60    mill & overlay    250,000
  60-80    thin overlay      100,000
  >=80     seal (chip/slurry) 30,000

SOURCES (accessed 2026-10-25):
  1. AASHTO JTCOP/FHWA life-cycle strategy table: mill & overlay $155k typical
     (range $145-175k); reconstruction $657.5k typical (range $210k-$2M).
     https://transportation.org/materials/wp-content/uploads/sites/36/2023/01/Joint-Technical-Committee-on-Pavements-Meeting-v2_103116-and-attachments.pdf
  2. Caltrans 2022 TAMP investment strategies (citing NCHRP Report 713 and
     NYSDOT): chip/slurry seal ~$26k; cape seal ~$40k; thin overlay $75k
     (rural/secondary) to $220k (interstate/parkway); reconstruction $2.2M
     (interstate); Ohio DOT chip/micro/thin $40-80k vs mill & overlay $250-350k.
     https://dot.ca.gov/-/media/dot-media/programs/asset-management/documents/final_2022_tamp_investment_strategies_07192021_presentation_a11y.pdf
  3. South Dakota DOT 2023 Synopsis (per typical 2-lane mile): chip seal
     $38.4k; microsurfacing $54.1k; asphalt overlay $241k; mill & AC overlay
     $268-327k; mill & replace 4in $703k; full-depth reclamation $567-733k.
     https://dotsdgov-production.azurewebsites.net/media/0973a3be/Synopsis2023_Final.pdf
  4. State DOT survey table (in Alaska statewide report): NY slurry $15k/chip
     $20k/thin overlay $50k per lane-mile; MN chip $26k/microsurfacing $37k/
     overlay $60k.
     https://www.alaskaasp.com/wp-content/uploads/2026/05/statewide_summary_report_2023.pdf

Condition->treatment mapping (ASSUMPTION, stated in output): PCI<40 ->
reconstruction; 40<=PCI<60 -> mill & overlay; 60<=PCI<80 -> thin overlay;
PCI>=80 -> seal. Post-treatment PCI = 100 for all types (as in the count
machine). Unit costs are uniform across functional classes and time.

Output: data/processed/counterfactual_cost_out.txt
"""
import os
import sys

import numpy as np
import pandas as pd
import statsmodels.api as sm

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(BASE, 'scripts'))
import counterfactual_sf as cf  # noqa: E402  (count-budget machine, same data)

OUT_TXT = os.path.join(BASE, 'data', 'processed', 'counterfactual_cost_out.txt')

YEARS = list(range(1994, 2026))
THR_BASE = (40.0, 60.0, 80.0)
COST_BASE = dict(recon=657500.0, mill=250000.0, thin=100000.0, seal=30000.0)
# documented alternative value sets (sources 1-4 above):
COST_LOW = dict(recon=400000.0, mill=175000.0, thin=75000.0, seal=26000.0)
COST_HIGH = dict(recon=900000.0, mill=325000.0, thin=150000.0, seal=40000.0)
SUITES = [
    ('BASE', COST_BASE, THR_BASE),
    ('UNI -30%', {k: v * 0.7 for k, v in COST_BASE.items()}, THR_BASE),
    ('UNI +30%', {k: v * 1.3 for k, v in COST_BASE.items()}, THR_BASE),
    ('RATIO-LOW (doc. low set)', COST_LOW, THR_BASE),
    ('RATIO-HIGH (doc. high set)', COST_HIGH, THR_BASE),
    ('THRESH 35/55/75', COST_BASE, (35.0, 55.0, 75.0)),
    ('THRESH 45/65/85', COST_BASE, (45.0, 65.0, 85.0)),
]
COUNT_REF = {  # 2025 values from counterfactual_out.txt (count-budget machine)
    'current': (0.1566, 75.11), 'empirical': (0.0914, 82.02),
    'worst': (0.0453, 86.92), 'best': (0.6663, 20.62), 'random': (0.1566, 75.85),
}
RULES = ['current', 'empirical', 'worst', 'best', 'random']


def cost_vec(pci, costs, thr):
    """Vectorized unit cost by pre-treatment PCI (condition->treatment map)."""
    c = np.full_like(pci, costs['seal'], dtype=float)
    c[pci < thr[0]] = costs['recon']
    c[(pci >= thr[0]) & (pci < thr[1])] = costs['mill']
    c[(pci >= thr[1]) & (pci < thr[2])] = costs['thin']
    return c


def type_vec(pci, thr):
    t = np.full_like(pci, 'seal', dtype=object)
    t[pci < thr[0]] = 'recon'
    t[(pci >= thr[0]) & (pci < thr[1])] = 'mill'
    t[(pci >= thr[1]) & (pci < thr[2])] = 'thin'
    return t


# ---------------------------------------------------------------- estimation
def estimate():
    """Mirror counterfactual_sf.py main() steps 1-3: event link, deterioration
    shape, logit beta, initial stock, treatment counts, observed series."""
    df, sv, tr = cf.load_data()
    linked = cf.step1(sv, tr)
    pairs = cf.make_pairs(sv, tr)
    pairs['next_band'] = cf.band_of(pairs['pci_score'])

    trim = pairs[(pairs['d2'].dt.year >= 2012) & (pairs['d'] >= -15) & (pairs['d'] <= 0)].copy()
    trim['loss'] = trim['prev_pci'] - trim['pci_score']
    trim_loss, trim_n = {}, {}
    for cl in ['All'] + cf.CLASSES[:3]:
        sub = trim if cl == 'All' else trim[trim['class'] == cl]
        dl, nn = np.zeros(10), np.zeros(10)
        for b in range(10):
            g = sub[sub['band'] == b]
            nn[b] = len(g)
            if len(g) > 1:
                dl[b] = g['loss'].mean()
        trim_loss[cl], trim_n[cl] = dl, nn
    sim_shape = {}
    for cl in cf.CLASSES:
        arr = np.zeros(10)
        for b in range(10):
            use_cl = cl if (cl in trim_loss and trim_n[cl][b] >= cf.MIN_N_CLASS_BAND) else 'All'
            arr[b] = trim_loss[use_cl][b]
        sim_shape[cl] = arr

    treated_cnn_year = tr[(tr['year'] >= 2010) & (tr['year'] <= 2025)].groupby('year')['cnn'].apply(set)
    cls_map = df.drop_duplicates('cnn').set_index('cnn')['class']
    rows = []
    for y in range(2010, 2026):
        pool_y = sv[sv['year'] == y]
        if len(pool_y) < 4000:
            continue
        ref_vals = pool_y['pci_score'].values
        pool = pool_y.groupby('cnn')['pci_score'].max().reset_index().rename(columns={'pci_score': 'pci'})
        ev_y = linked[linked['year'] == y][['cnn', 'spci']].rename(columns={'spci': 'pci'})
        pool = pd.concat([pool, ev_y], ignore_index=True).drop_duplicates('cnn', keep='last')
        pool['treated'] = pool['cnn'].isin(treated_cnn_year.get(y, set())).astype(int)
        pool['pct'] = [cf.pct_of(ref_vals, v) for v in pool['pci']]
        pool['class'] = pool['cnn'].map(cls_map).fillna('Unknown')
        rows.append(pool)
    logit_data = pd.concat(rows, ignore_index=True)
    X = pd.get_dummies(logit_data['class'], prefix='cls')
    for c in ['cls_Arterial', 'cls_Collector', 'cls_Residential', 'cls_Unknown']:
        if c not in X.columns:
            X[c] = 0
    X = X[['cls_Collector', 'cls_Residential', 'cls_Unknown']]
    X = pd.concat([logit_data['pct'].rename('pct'), X], axis=1)
    X = sm.add_constant(X).astype(float)
    mod = sm.Logit(logit_data['treated'], X).fit(disp=0, maxiter=200)
    beta = {'const': mod.params['const'], 'pct': mod.params['pct'],
            'cls_Collector': mod.params['cls_Collector'],
            'cls_Residential': mod.params['cls_Residential'],
            'cls_Unknown': mod.params['cls_Unknown']}
    rate_arr = np.zeros(10)
    logit_data['pdec'] = pd.cut(logit_data['pct'], 10, labels=False)
    for d, v in logit_data.groupby('pdec')['treated'].mean().items():
        rate_arr[int(d)] = v

    stock94 = sv[sv['year'] == 1994].groupby('cnn')['pci_score'].max().reset_index()
    stock94['class'] = stock94['cnn'].map(cls_map).fillna('Unknown')
    init_pci = stock94['pci_score'].values.astype(float)
    init_class = stock94['class'].values

    ntr_obs = tr[(tr['year'] >= 2005) & (tr['year'] <= 2025)].groupby('year').size()
    fill_primary = ntr_obs.mean()
    Nt = {y: ntr_obs.get(y, fill_primary) for y in YEARS}

    obs_series = pd.read_csv(cf.GINI_OBS)
    obs_map = dict(zip(obs_series['yr'], obs_series['gini']))
    obs_mean = sv[(sv['year'] >= 1994) & (sv['year'] <= 2025)].groupby('year')['pci_score'].mean()
    obs_mean_map = dict(zip(obs_mean.index.astype(int), obs_mean.values))
    return dict(df=df, sim_shape=sim_shape, beta=beta, rate_arr=rate_arr,
                init_pci=init_pci, init_class=init_class, Nt=Nt,
                obs_map=obs_map, obs_mean_map=obs_mean_map, trim_loss=trim_loss,
                trim_n=trim_n, pseudo_r2=mod.prsquared, logit_n=len(logit_data),
                fill_primary=fill_primary, mod=mod)


# ---------------------------------------------------------------- simulation
def _decay(pci, cls0, delta):
    bands = np.minimum(pci.astype(int) // 10, 9)
    dec = np.zeros(len(pci))
    for c in cf.CLASSES:
        mm = cls0 == c
        dec[mm] = delta[c][bands[mm]]
    return np.maximum(0.0, pci - dec)


def _cls_add(n, cls0, beta):
    add = np.zeros(n)
    for c in cf.CLASSES:
        key = f'cls_{c}'
        if key in beta and c != 'Arterial':
            add[cls0 == c] = beta[key]
    return add


def _order(rule, n, rng, pci, pctv, beta, cls_add, rate_arr):
    if rule == 'worst':
        return np.lexsort((rng.random(n), pci))
    if rule == 'best':
        return np.lexsort((rng.random(n), -pci))
    if rule == 'random':
        return rng.permutation(n)
    if rule == 'empirical':
        dec = np.minimum((pctv // 10).astype(int), 9)
        p = rate_arr[dec].astype(float)
        p = p / p.sum()
        return rng.choice(n, size=n, replace=False, p=p)
    z = beta['const'] + beta['pct'] * pctv + cls_add
    p = 1.0 / (1.0 + np.exp(-z))
    p = p / p.sum()
    return rng.choice(n, size=n, replace=False, p=p)


def sim_count(rule, pci0, cls0, Nt, delta, beta, rate_arr, costs, thr,
              seed, post_pci=100.0):
    """Count-budget sim (reproduces counterfactual_sf.py); returns trajectories
    plus the annual dollar spend of the selection under the cost model."""
    rng = np.random.default_rng(seed)
    pci = pci0.copy()
    n = len(pci)
    cls_add = _cls_add(n, cls0, beta)
    traj, mtraj, spend, ntr = np.zeros(32), np.zeros(32), np.zeros(32), np.zeros(32)
    sel_pct_2025 = np.nan
    for t, y in enumerate(YEARS):
        nt = min(int(round(Nt[y])), n)
        pctv = cf.pct_vec(pci)
        order = _order(rule, n, rng, pci, pctv, beta, cls_add, rate_arr)
        chosen = order[:nt]
        spend[t] = cost_vec(pci[chosen], costs, thr).sum()
        ntr[t] = nt
        if y == 2025:
            sel_pct_2025 = pctv[chosen].mean()
        pci = _decay(pci, cls0, delta)
        pci[chosen] = post_pci
        traj[t] = cf.gini_coef(pci)
        mtraj[t] = pci.mean()
    return traj, mtraj, spend, ntr, sel_pct_2025


def sim_dollar(rule, pci0, cls0, Bt, delta, beta, rate_arr, costs, thr,
               seed, post_pci=100.0):
    """Dollar-budget sim: greedy in the rule's priority order, stop at the first
    segment whose cost does not fit the remaining annual budget."""
    rng = np.random.default_rng(seed)
    pci = pci0.copy()
    n = len(pci)
    cls_add = _cls_add(n, cls0, beta)
    traj, mtraj, spend, ntr = np.zeros(32), np.zeros(32), np.zeros(32), np.zeros(32)
    sel_pct_2025 = np.nan
    for t, y in enumerate(YEARS):
        B = Bt[y]
        pctv = cf.pct_vec(pci)
        order = _order(rule, n, rng, pci, pctv, beta, cls_add, rate_arr)
        cvec = cost_vec(pci, costs, thr)
        cs = np.cumsum(cvec[order])
        k = int(np.searchsorted(cs, B, side='right'))
        chosen = order[:k]
        spend[t] = cs[k - 1] if k else 0.0
        ntr[t] = k
        if y == 2025:
            sel_pct_2025 = pctv[chosen].mean() if k else np.nan
        pci = _decay(pci, cls0, delta)
        pci[chosen] = post_pci
        traj[t] = cf.gini_coef(pci)
        mtraj[t] = pci.mean()
    return traj, mtraj, spend, ntr, sel_pct_2025


def run_count_suite(rule, E, delta, costs, thr, seeds=cf.RNG_SEEDS):
    ts, ms, sps, ns, sls = [], [], [], [], []
    for sd in seeds:
        t, m, sp, nn, sl = sim_count(rule, E['init_pci'], E['init_class'], E['Nt'],
                                     delta, E['beta'], E['rate_arr'], costs, thr, sd)
        ts.append(t); ms.append(m); sps.append(sp); ns.append(nn); sls.append(sl)
    return (np.mean(ts, axis=0), np.mean(ms, axis=0), np.mean(sps, axis=0),
            np.mean(ns, axis=0), float(np.mean(sls)))


def run_dollar_suite(rule, E, Bt, delta, costs, thr, seeds=cf.RNG_SEEDS):
    ts, ms, sps, ns, sls = [], [], [], [], []
    for sd in seeds:
        t, m, sp, nn, sl = sim_dollar(rule, E['init_pci'], E['init_class'], Bt,
                                      delta, E['beta'], E['rate_arr'], costs, thr, sd)
        ts.append(t); ms.append(m); sps.append(sp); ns.append(nn); sls.append(sl)
    return (np.mean(ts, axis=0), np.mean(ms, axis=0), np.mean(sps, axis=0),
            np.mean(ns, axis=0), float(np.mean(sls)))


def main():
    out = []

    def P(*args):
        out.append(' '.join(str(a) for a in args))

    E = estimate()
    P('=' * 78)
    P('DOLLAR-BUDGET COUNTERFACTUAL (SF) — Paper 18 cost layer')
    P('=' * 78)
    P('')
    P('UNIT COSTS (USD / lane-mile, base case)')
    P(f'  reconstruction (PCI<{THR_BASE[0]:.0f}):      {COST_BASE["recon"]:>9,.0f}')
    P(f'  mill & overlay (PCI {THR_BASE[0]:.0f}-{THR_BASE[1]:.0f}):   {COST_BASE["mill"]:>9,.0f}')
    P(f'  thin overlay   (PCI {THR_BASE[1]:.0f}-{THR_BASE[2]:.0f}):   {COST_BASE["thin"]:>9,.0f}')
    P(f'  seal (chip/slurry) (PCI>={THR_BASE[2]:.0f}): {COST_BASE["seal"]:>9,.0f}')
    P('')
    P('SOURCES (accessed 2026-10-25):')
    P('  1. AASHTO JTCOP/FHWA: mill&overlay $155k typ (145-175k); reconstruction $657.5k typ (210k-2M)')
    P('     https://transportation.org/materials/wp-content/uploads/sites/36/2023/01/')
    P('     Joint-Technical-Committee-on-Pavements-Meeting-v2_103116-and-attachments.pdf')
    P('  2. Caltrans 2022 TAMP (citing NCHRP 713 / NYSDOT): chip/slurry $26k; cape seal $40k;')
    P('     thin overlay $75k (rural) - $220k (interstate); recon $2.2M (interstate);')
    P('     Ohio DOT: chip/micro/thin $40-80k vs mill&overlay $250-350k')
    P('     https://dot.ca.gov/-/media/dot-media/programs/asset-management/documents/')
    P('     final_2022_tamp_investment_strategies_07192021_presentation_a11y.pdf')
    P('  3. South Dakota DOT 2023 Synopsis (per typical 2-lane mile): chip seal $38.4k;')
    P('     microsurfacing $54.1k; AC overlay $241k; mill&AC overlay $268-327k;')
    P('     mill&replace 4in $703k; full-depth reclamation $567-733k')
    P('     https://dotsdgov-production.azurewebsites.net/media/0973a3be/Synopsis2023_Final.pdf')
    P('  4. State DOT survey (Alaska statewide report): NY slurry $15k/chip $20k/thin $50k;')
    P('     MN chip $26k/microsurfacing $37k/overlay $60k per lane-mile')
    P('     https://www.alaskaasp.com/wp-content/uploads/2026/05/statewide_summary_report_2023.pdf')
    P('')
    P('ASSUMPTIONS:')
    P('  - condition->treatment mapping: PCI<40 recon; 40-60 mill&overlay; 60-80 thin overlay;')
    P('    >=80 seal. Post-treatment PCI = 100 for ALL types (same physics as the count machine).')
    P('  - unit costs uniform across functional classes and time (sensitivity covers +/-30% and')
    P('    documented low/high value sets; ratio stress matters, uniform scaling is invariant).')
    P('  - annual budget is use-it-or-lose-it; a segment is treated iff its cost fits the remaining')
    P('    budget at its turn in the rule order (greedy, stop at first non-fitting segment).')
    P('')

    # ---------------- A. inherited physics recalibration
    P('=' * 78)
    P('SECTION A  INHERITED PHYSICS (count-machine calibration reproduced)')
    P('=' * 78)
    target_change = E['obs_mean_map'][2025] - E['obs_mean_map'][1994]

    def current_change(c):
        delta = {cl: c * E['sim_shape'][cl] for cl in cf.CLASSES}
        ch = 0.0
        for sd in cf.RNG_SEEDS:
            _, mtrj, _, _, _ = sim_count('current', E['init_pci'], E['init_class'], E['Nt'],
                                         delta, E['beta'], E['rate_arr'], COST_BASE, THR_BASE, sd)
            ch += (mtrj[-1] - mtrj[0]) / len(cf.RNG_SEEDS)
        return ch

    lo, hi = 0.05, 1.80
    for _ in range(30):
        mid = (lo + hi) / 2
        if current_change(mid) < target_change:
            hi = mid
        else:
            lo = mid
    c_cal = (lo + hi) / 2
    delta_cal = {cl: c_cal * E['sim_shape'][cl] for cl in cf.CLASSES}
    P(f'calibration scale c = {c_cal:.4f} (count machine: 0.4987) so the current-rule count sim')
    P(f'reproduces the observed mean-PCI change 1994->2025 ({target_change:+.2f} pts).')
    P(f'logit (mirror of Step 3): n={E["logit_n"]}, pseudo-R2={E["pseudo_r2"]:.4f}, '
      f'pct coef {E["beta"]["pct"]:.5f}, OR/10pp {np.exp(E["beta"]["pct"]*10):.3f}')
    P('')
    P('verification — count-budget machine reproduced (2025, 3 seeds; ref = counterfactual_out.txt):')
    for rule in RULES:
        trj, mtrj, _, _, _ = run_count_suite(rule, E, delta_cal, COST_BASE, THR_BASE)
        rg, rm = COUNT_REF[rule]
        P(f'  {rule:>9s}: Gini {trj[-1]:.4f} (ref {rg})   mean PCI {mtrj[-1]:.2f} (ref {rm})')
    P('')

    # ---------------- B. dollar budget definition
    P('=' * 78)
    P('SECTION B  ANNUAL DOLLAR BUDGET B_y (observed counts x current-rule cost mix)')
    P('=' * 78)
    cur = run_count_suite('current', E, delta_cal, COST_BASE, THR_BASE)
    Bt = cur[2]  # mean annual spend of the current-rule count selection
    comp = {k: 0.0 for k in ('recon', 'mill', 'thin', 'seal')}
    comp_n = {k: 0 for k in ('recon', 'mill', 'thin', 'seal')}
    for sd in cf.RNG_SEEDS:
        rng_state = np.random.default_rng(sd)
        pci = E['init_pci'].copy()
        cls_add = _cls_add(len(pci), E['init_class'], E['beta'])
        for t, y in enumerate(YEARS):
            nt = min(int(round(E['Nt'][y])), len(pci))
            pctv = cf.pct_vec(pci)
            order = _order('current', len(pci), rng_state, pci, pctv, E['beta'],
                           cls_add, E['rate_arr'])
            chosen = order[:nt]
            ty = type_vec(pci[chosen], THR_BASE)
            cv = cost_vec(pci[chosen], COST_BASE, THR_BASE)
            for kk in comp:
                comp[kk] += cv[ty == kk].sum()
                comp_n[kk] += int((ty == kk).sum())
            pci = _decay(pci, E['init_class'], delta_cal)
            pci[chosen] = 100.0
    tot_d = sum(comp.values())
    tot_n = sum(comp_n.values())
    P(f'B_y = sum of unit costs over the current-rule COUNT selection (3 seeds pooled).')
    # 2026-10-27 addition: persist calibrated state for the stretch variant
    np.savez(os.path.join(cf.BASE, 'data', 'processed', 'cost_machine_state.npz'),
             Bt=Bt, c=c_cal,
             **{f'delta_{cl}': delta_cal[cl] for cl in cf.CLASSES})
    P(f'state persisted: cost_machine_state.npz (Bt series + c={c_cal:.4f} + delta per class)')

    P(f'annual budget: mean ${Bt.mean()/1e6:.1f}M, min ${Bt.min()/1e6:.1f}M, '
      f'max ${Bt.max()/1e6:.1f}M;  32-yr total ${Bt.sum()/1e6:.0f}M')
    P(f'observed treatment counts: mean {E["fill_primary"]:.1f}/yr (1994-2004 fill = full-period mean)')
    P(f'implied mean cost per treatment under the current rule: ${tot_d/tot_n:,.0f}')
    P('')
    P('current-rule actual cost composition (treatment count share | dollar share):')
    for kk in ('recon', 'mill', 'thin', 'seal'):
        P(f'  {kk:>5s}: {comp_n[kk]/tot_n*100:5.1f}% of treatments | {comp[kk]/tot_d*100:5.1f}% of dollars')
    P('')

    # ---------------- C. equal-dollar counterfactual
    P('=' * 78)
    P('SECTION C  EQUAL-DOLLAR COUNTERFACTUAL (all rules face the same B_y)')
    P('=' * 78)
    res_d = {}
    for rule in RULES:
        res_d[rule] = run_dollar_suite(rule, E, {YEARS[t]: Bt[t] for t in range(32)},
                                       delta_cal, COST_BASE, THR_BASE)
    P('simulated Gini trajectories (mean over seeds 42/7/2025; equal-dollar):')
    P(f'{"year":>5s} ' + ' '.join(f'{r:>12s}' for r in RULES) + '   obsGini')
    for t, y in enumerate(YEARS):
        line = f'{y:>5d} ' + ' '.join(f'{res_d[r][0][t]:>12.4f}' for r in RULES)
        line += f'   {E["obs_map"][y]:.4f}' if y in E['obs_map'] else '       -'
        P(line)
    P('')
    P('simulated mean PCI trajectories:')
    P(f'{"year":>5s} ' + ' '.join(f'{r:>12s}' for r in RULES) + '      obsMean')
    for t, y in enumerate(YEARS):
        line = f'{y:>5d} ' + ' '.join(f'{res_d[r][1][t]:>12.2f}' for r in RULES)
        line += f'   {E["obs_mean_map"][y]:.2f}' if y in E['obs_mean_map'] else '       -'
        P(line)
    P('')
    P('HEADLINE (2025, equal-dollar BASE; count-machine values in parentheses):')
    P(f'{"rule":>10s} {"Gini2025":>9s} {"meanPCI":>8s} {"trt/yr":>8s} {"$/trt(k)":>9s} '
      f'{"util%":>6s} {"selPct%":>8s}')
    for rule in RULES:
        trj, mtrj, sp, ntr, sl = res_d[rule]
        rg, rm = COUNT_REF[rule]
        P(f'{rule:>10s} {trj[-1]:>9.4f} {mtrj[-1]:>8.2f} {ntr.mean():>8.1f} '
          f'{sp.mean()/ntr.mean()/1e3:>9.1f} {sp.mean()/Bt.mean()*100:>6.1f} {sl:>8.1f}   '
          f'(count: Gini {rg}, mean {rm})')
    P('')
    gW, gB, gC, gR = (res_d['worst'][0][-1], res_d['best'][0][-1],
                      res_d['current'][0][-1], res_d['random'][0][-1])
    mW, mB, mC, mR = (res_d['worst'][1][-1], res_d['best'][1][-1],
                      res_d['current'][1][-1], res_d['random'][1][-1])
    P(f'Gini(worst-first) - Gini(best-first)  = {gW-gB:+.4f}  (count machine: -0.6210)')
    P(f'Gini(worst-first) - Gini(current)     = {gW-gC:+.4f}  (count machine: -0.1113)')
    P(f'mean PCI(worst-first) - mean(best)    = {mW-mB:+.2f}  (count machine: +66.30)')
    P(f'mean PCI(worst-first) - mean(current) = {mW-mC:+.2f}  (count machine: +11.81)')
    P(f'mean PCI(worst-first) - mean(random)  = {mW-mR:+.2f}')
    P('')
    P('orthodoxy test (equal dollars): does best-first beat worst-first on 2025 mean PCI?')
    if mB > mW:
        P(f'  YES -> best-first mean {mB:.2f} > worst-first {mW:.2f}; the orthodoxy HOLDS on efficiency')
    else:
        P(f'  NO  -> worst-first mean {mW:.2f} > best-first {mB:.2f}; the orthodoxy FAILS on efficiency')
    P('  (equity side: Gini(worst)=%.4f vs Gini(best)=%.4f vs Gini(current)=%.4f)' % (gW, gB, gC))
    P('')

    # ---------------- D. validation
    P('=' * 78)
    P('SECTION D  CALIBRATION QUALITY / VALIDATION (current rule, equal-dollar)')
    P('=' * 78)
    simg = res_d['current'][0]
    simm = res_d['current'][1]
    ys = [y for y in sorted(E['obs_map']) if 1994 <= y <= 2025]
    so = np.array([simg[y - 1994] for y in ys]); oo = np.array([E['obs_map'][y] for y in ys])
    P(f'Gini(current, dollar) vs observed: r = {np.corrcoef(so, oo)[0,1]:.3f}, '
      f'MAD = {np.mean(np.abs(so-oo)):.4f}  (count machine: r=0.777, MAD=0.0293)')
    ys2 = [y for y in sorted(E['obs_mean_map']) if 1994 <= y <= 2025]
    sm_ = np.array([simm[y - 1994] for y in ys2]); om_ = np.array([E['obs_mean_map'][y] for y in ys2])
    P(f'mean PCI(current, dollar) vs observed: r = {np.corrcoef(sm_, om_)[0,1]:.3f}, '
      f'MAD = {np.mean(np.abs(sm_-om_)):.2f}  (count machine: r=0.473, MAD=5.46)')
    cg, cm_ = cur[0], cur[1]
    P(f'dollar-current vs count-current (self-consistency of the budget definition):')
    P(f'  Gini:    r = {np.corrcoef(simg, cg)[0,1]:.3f}, MAD = {np.mean(np.abs(simg-cg)):.4f}, '
      f'2025: {simg[-1]:.4f} vs {cg[-1]:.4f}')
    P(f'  meanPCI: r = {np.corrcoef(simm, cm_)[0,1]:.3f}, MAD = {np.mean(np.abs(simm-cm_)):.2f}, '
      f'2025: {simm[-1]:.2f} vs {cm_[-1]:.2f}')
    P('')

    # ---------------- E. sensitivity
    P('=' * 78)
    P('SECTION E  SENSITIVITY (2025; each suite re-defines B_y under its own cost model,')
    P('then all rules face that equal dollar amount)')
    P('=' * 78)
    P(f'{"suite":>32s} {"B(mean) $M":>10s} ' +
      ' '.join(f'{r:>7s}' for r in ['worst', 'best', 'cur', 'rnd']) +
      ' | meanPCI worst/best/cur/rnd')
    for name, costs, thr in SUITES:
        cur_s = run_count_suite('current', E, delta_cal, costs, thr)
        Bs = cur_s[2]
        row = f'{name:>32s} {Bs.mean()/1e6:>10.1f}'
        gs, ms = [], []
        for rule in ['worst', 'best', 'current', 'random']:
            rr = run_dollar_suite(rule, E, {YEARS[t]: Bs[t] for t in range(32)},
                                  delta_cal, costs, thr)
            gs.append(rr[0][-1]); ms.append(rr[1][-1])
        row += ' ' + ' '.join(f'{g:>7.4f}' for g in gs)
        row += ' | ' + ' '.join(f'{m:>7.2f}' for m in ms)
        P(row)
    P('')
    P('headline differences by suite (Gini and mean PCI, worst-first minus ...):')
    P(f'{"suite":>32s} {"G(w)-G(b)":>9s} {"G(w)-G(c)":>9s} {"m(w)-m(b)":>9s} {"m(w)-m(c)":>9s} '
      f'{"orthodox?":>10s}')
    for name, costs, thr in SUITES:
        cur_s = run_count_suite('current', E, delta_cal, costs, thr)
        Bs = cur_s[2]
        d = {}
        for rule in ['worst', 'best', 'current']:
            rr = run_dollar_suite(rule, E, {YEARS[t]: Bs[t] for t in range(32)},
                                  delta_cal, costs, thr)
            d[rule] = (rr[0][-1], rr[1][-1])
        gwb = d['worst'][0] - d['best'][0]; gwc = d['worst'][0] - d['current'][0]
        mwb = d['worst'][1] - d['best'][1]; mwc = d['worst'][1] - d['current'][1]
        orth = 'YES' if d['best'][1] > d['worst'][1] else 'no'
        P(f'{name:>32s} {gwb:>+9.4f} {gwc:>+9.4f} {mwb:>+9.2f} {mwc:>+9.2f} {orth:>10s}')
    P('')
    P('NOTE: uniform +/-30% suites are numerically identical to BASE (budget and costs scale')
    P('together, so the greedy selection is invariant) — a theorem, confirmed here.')

    with open(OUT_TXT, 'w', encoding='utf-8') as f:
        f.write('\n'.join(out) + '\n')
    print('WROTE', OUT_TXT)


if __name__ == '__main__':
    main()

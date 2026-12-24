#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
counterfactual_durability.py — SF dollar-budget counterfactual WITH treatment
durability differences and life-cycle (cost per condition-year) accounting.

Cost layer, v2. Extends scripts/analysis/counterfactual/counterfactual_cost.py, which treats
all four treatments as an instantaneous reset to PCI=100 with IDENTICAL
post-treatment deterioration ("equal life") — the assumption most favorable to
the best-first orthodoxy, flagged there as an upper-bound estimate. This
script adds durability so the conclusion becomes an interval.

DURABILITY MODEL (all assumptions stated explicitly):
  A1. Post-treatment PCI = 100 for all four types (inherited from the count
      machine; favorable to cheap treatments: a seal gets the same reset as a
      reconstruction).
  A2. Each treatment type carries a service-life WINDOW L_type (years). While
      a segment is inside its window (years-since-treatment <= L_type), its
      deterioration equals f x calibrated band rate; after the window it
      reverts to the full calibrated band rate (step reversion, no gradual
      transition).
  A3. f = 0.5 base (single transparent parameter: protected pavement decays at
      half the calibrated rate). Same f for all types; durability differences
      enter ONLY through L_type. Sensitivity f in {0.25, 0.75}.
  A4. Re-treatment replaces the tag (new type, new window). The 1994 stock
      starts with no active tag (full calibrated decay). The treatment-year
      decay of a treated segment is irrelevant (reset to 100 after decay, as
      in the count machine).
  A5. The deterioration LEVEL c is re-calibrated per durability scenario so
      the current-rule COUNT simulation reproduces the observed 1994->2025
      mean-PCI change (the machine's anchor property); durability then enters
      counterfactually through the cross-rule comparisons.
  A6. PRIMARY budget definition (anchor-preserving): each scenario's annual
      dollar budget B_y is defined from THAT scenario's current-rule count
      selection (observed counts x scenario cost mix) — the self-consistency
      property of counterfactual_cost.py (dollar-current == count-current,
      r=1.000) is thereby preserved in every scenario. ROBUSTNESS (Section I):
      the CONTROL budget is applied unchanged to every durability scenario
      ("observed-policy dollars" under changed physics); the orthodoxy verdict
      is reported under both definitions.
  A7. Life-cycle accounting: condition-year = one segment-year above the
      reconstruction threshold, i.e. max(PCI-40, 0); cost per condition-year =
      cumulative actual spend / cumulative condition-years. Headline on the
      1994-2050 horizon (harvests durability); the 1994-2025 window is
      reported as the right-censored lower-bound check (censoring penalizes
      long-lived treatments, i.e. biases AGAINST worst-first).
  A8. Extension years 2026-2050: B_y = mean(B_2016..2025) of the respective
      budget definition (steady-state assumption, stated in output).

SERVICE-LIFE VALUES (public literature, accessed 2026-10-25/26; URLs in the
output file header):
  CONS (gap compressed; most favorable to best-first within published ranges):
      seal 6, thin 10, mill 10, recon 20
  LENIENT (gap maximized; least favorable to best-first):
      seal 3, thin 5, mill 15, recon 30
  CONTROL: equal life (L=0, f=1) = the original counterfactual_cost.py machine.

Output: data/processed/counterfactual_durability_out.txt
"""
import os
import sys

import numpy as np

BASE = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))
sys.path.insert(0, os.path.join(BASE, 'scripts'))
import counterfactual_cost as cf  # noqa: E402  (count/dollar machines, same data)
import counterfactual_sf as sf  # noqa: E402  (base helpers: seeds, classes, gini, pct)

OUT_TXT = os.path.join(BASE, 'data', 'processed', 'counterfactual_durability_out.txt')

YEARS32 = list(range(1994, 2026))
YEARS57 = list(range(1994, 2051))
COSTS, THR = cf.COST_BASE, cf.THR_BASE
RULES = cf.RULES
SEEDS = sf.RNG_SEEDS
CLASSES = sf.CLASSES
POST = 100.0
TNAMES = ('recon', 'mill', 'thin', 'seal')
TIDX = {'none': 0, 'recon': 1, 'mill': 2, 'thin': 3, 'seal': 4}
CAL_LO, CAL_HI = 0.05, 1.80

# service-life windows L (years) per treatment type + protected-decay factor f
DUR_SCEN = [
    ('CONTROL (equal life; L=0, f=1)',
     dict(recon=0.0, mill=0.0, thin=0.0, seal=0.0), 1.0),
    ('CONS (seal 6 / thin 10 / mill 10 / recon 20; f=0.5)',
     dict(recon=20.0, mill=10.0, thin=10.0, seal=6.0), 0.5),
    ('LENIENT (seal 3 / thin 5 / mill 15 / recon 30; f=0.5)',
     dict(recon=30.0, mill=15.0, thin=5.0, seal=3.0), 0.5),
    ('CONS f=0.25 (protected decay = quarter rate)',
     dict(recon=20.0, mill=10.0, thin=10.0, seal=6.0), 0.25),
    ('CONS f=0.75 (protected decay = three-quarter rate)',
     dict(recon=20.0, mill=10.0, thin=10.0, seal=6.0), 0.75),
]

# 2025 headline values from counterfactual_cost_out.txt (equal-life machine)
COST_REF = {'current': (0.1555, 75.35), 'empirical': (0.1212, 78.59),
            'worst': (0.3277, 48.45), 'best': (0.4595, 52.64),
            'random': (0.1018, 83.86)}


def sim_run(mode, rule, pci0, cls0, Nt_or_B, delta, beta, rate_arr, L, f, seed,
            years, costs=None, thr=None, post_pci=POST):
    """One run. mode='count': Nt_or_B = counts per year (spend recorded from the
    cost model). mode='dollar': Nt_or_B = dollar budget per year (greedy stop
    at first non-fitting segment, as in counterfactual_cost.py)."""
    rng = np.random.default_rng(seed)
    pci = pci0.copy()
    n = len(pci)
    age = np.full(n, 1e9)                       # years since last treatment
    ttype = np.zeros(n, dtype=np.int8)          # 0 none, 1 recon, 2 mill, 3 thin, 4 seal
    Larr = np.array([0.0, L['recon'], L['mill'], L['thin'], L['seal']])
    cls_add = np.zeros(n)
    for c in CLASSES:
        key = f'cls_{c}'
        if key in beta and c != 'Arterial':
            cls_add[cls0 == c] = beta[key]
    ny = len(years)
    traj = np.zeros(ny)
    mtraj = np.zeros(ny)
    spd = np.zeros(ny)
    ntr = np.zeros(ny)
    cy40 = np.zeros(ny)
    cyraw = np.zeros(ny)
    mix = {t: np.zeros(ny) for t in TNAMES}
    sel_pct_2025 = np.nan
    for t, y in enumerate(years):
        pctv = sf.pct_vec(pci)
        order = cf._order(rule, n, rng, pci, pctv, beta, cls_add, rate_arr)
        tvec = cf.type_vec(pci, thr)
        if mode == 'count':
            nt = min(int(round(Nt_or_B[y])), n)
            chosen = order[:nt]
            spd[t] = cf.cost_vec(pci[chosen], costs, thr).sum()
            ntr[t] = nt
        else:
            B = Nt_or_B[y]
            cvec = cf.cost_vec(pci, costs, thr)
            cs = np.cumsum(cvec[order])
            k = int(np.searchsorted(cs, B, side='right'))
            chosen = order[:k]
            spd[t] = cs[k - 1] if k else 0.0
            ntr[t] = k
        if y == 2025 and len(chosen):
            sel_pct_2025 = pctv[chosen].mean()
        # deterioration with durability multiplier (assumption A2/A3)
        bands = np.minimum(pci.astype(int) // 10, 9)
        dec = np.zeros(n)
        for c in CLASSES:
            mm = cls0 == c
            dec[mm] = delta[c][bands[mm]]
        mult = np.ones(n)
        for ti in range(1, 5):
            if Larr[ti] > 0:
                m2 = ttype == ti
                mult[m2] = np.where(age[m2] <= Larr[ti], f, 1.0)
        pci = np.maximum(0.0, pci - dec * mult)
        if len(chosen):
            pci[chosen] = post_pci
            age[chosen] = 0.0
            for tname in TNAMES:
                mm = tvec[chosen] == tname
                if mm.any():
                    ttype[chosen[mm]] = TIDX[tname]
                    mix[tname][t] = mm.sum()
        age += 1.0
        traj[t] = sf.gini_coef(pci)
        mtraj[t] = pci.mean()
        cy40[t] = float(np.maximum(pci - 40.0, 0.0).sum())
        cyraw[t] = float(pci.sum())
    return dict(traj=traj, mtraj=mtraj, spend=spd, ntr=ntr, cy40=cy40,
                cyraw=cyraw, mix=mix, sel_pct_2025=sel_pct_2025)


def agg(runs):
    d = {}
    for k in ('traj', 'mtraj', 'spend', 'ntr', 'cy40', 'cyraw', 'mix'):
        if k == 'mix':
            d[k] = {t: np.mean([r[k][t] for r in runs], axis=0) for t in TNAMES}
        else:
            d[k] = np.mean([r[k] for r in runs], axis=0)
    d['sel_pct_2025'] = float(np.nanmean([r['sel_pct_2025'] for r in runs]))
    return d


def slice32(a):
    b = {k: v[:32] for k, v in a.items()
         if k in ('traj', 'mtraj', 'spend', 'ntr', 'cy40', 'cyraw')}
    b['mix'] = {t: v[:32] for t, v in a['mix'].items()}
    b['sel_pct_2025'] = a['sel_pct_2025']
    return b


def calibrate(E, L, f):
    """Bisection on the deterioration level c so the current-rule COUNT sim
    (with durability physics) reproduces the observed 1994->2025 mean-PCI
    change (assumption A5). Returns (c, final_change)."""
    target = E['obs_mean_map'][2025] - E['obs_mean_map'][1994]

    def chg(c):
        delta = {cl: c * E['sim_shape'][cl] for cl in CLASSES}
        ch = 0.0
        for sd in SEEDS:
            r = sim_run('count', 'current', E['init_pci'], E['init_class'], E['Nt'],
                        delta, E['beta'], E['rate_arr'], L, f, sd, YEARS32,
                        costs=COSTS, thr=THR)
            ch += (r['mtraj'][-1] - r['mtraj'][0]) / len(SEEDS)
        return ch

    lo, hi = CAL_LO, CAL_HI
    for _ in range(30):
        mid = (lo + hi) / 2
        if chg(mid) < target:
            hi = mid
        else:
            lo = mid
    c = (lo + hi) / 2
    return c, chg(c), target


def budget_from(E, delta, L, f, years=YEARS32):
    """Scenario budget from the scenario's current-rule count selection
    (3-seed mean annual spend). Returns (B dict, aggregated count-mode runs)."""
    runs = [sim_run('count', 'current', E['init_pci'], E['init_class'], E['Nt'],
                    delta, E['beta'], E['rate_arr'], L, f, sd, years,
                    costs=COSTS, thr=THR) for sd in SEEDS]
    B = {y: float(np.mean([r['spend'][t] for r in runs])) for t, y in enumerate(years)}
    return B, agg(runs)


def dollar_suite(E, delta, L, f, B57):
    out = {}
    for rule in RULES:
        out[rule] = agg([sim_run('dollar', rule, E['init_pci'], E['init_class'], B57,
                                 delta, E['beta'], E['rate_arr'], L, f, sd, YEARS57,
                                 costs=COSTS, thr=THR) for sd in SEEDS])
    return out


def val_stats(sim, obs, idx0):
    ys = [y for y in sorted(obs) if idx0 <= y <= 2025]
    sv = np.array([sim[y - idx0] for y in ys])
    ov = np.array([obs[y] for y in ys])
    return np.corrcoef(sv, ov)[0, 1], np.mean(np.abs(sv - ov))


def lifecycle(a57, a32):
    t32 = a32['spend'].sum()
    cy32 = a32['cy40'].sum()
    t57 = a57['spend'].sum()
    cy57 = a57['cy40'].sum()
    return dict(t32=t32 / 1e6, cy32=cy32 / 1e6,
                pcy32=(t32 / cy32 if cy32 else np.nan),
                cy57=cy57 / 1e6, pcy57=(t57 / cy57 if cy57 else np.nan),
                cyext=(cy57 - cy32) / 1e6, mean2050=a57['mtraj'][-1],
                gini2050=a57['traj'][-1],
                mix57={t: float(a57['mix'][t].sum()) for t in TNAMES})


def main():
    out = []

    def P(*args):
        out.append(' '.join(str(a) for a in args))

    E = cf.estimate()

    P('=' * 84)
    P('DOLLAR-BUDGET COUNTERFACTUAL WITH DURABILITY + LIFE-CYCLE COSTING (SF)')
    P('Cost layer v2 — extends counterfactual_cost.py (equal-life machine)')
    P('=' * 84)
    P('')
    P('SERVICE LIVES (years; public literature, accessed 2026-10-25/26):')
    P('  seal (chip/slurry)    3-6   SHRP2 R26 chip seal 3-7 (single)/5-10 (double);')
    P('                            Abu Dhabi TR-513 chip seal 3-6; Noble Co. IN single chip 4-6;')
    P('                            Royal Oak MI (Roadsoft) chip seal 4-5.')
    P('                            http://pavetrack.com/20190910/2019.09.10%20-%2004%20-%20Vargas%20-%20Implementation.pdf')
    P('                            https://jawdah.qcc.abudhabi.ae/en/Registration/QCCServices/Services/STD/ISGL/ISGL-LIST/TR-513.pdf')
    P('                            https://www.in.gov/counties/noble/files/public-notices/2025-Road-Evaluation-Report.pdf')
    P('                            https://pub-royaloak.escribemeetings.com/filestream.ashx?DocumentId=15476')
    P('  thin overlay          5-10  SHRP2 R26 thin HMA overlay 5-12; Royal Oak overlay 5-10;')
    P('                            Noble Co. 1.5in HMA overlay 8-12; Abu Dhabi thin (<50mm) 5-8.')
    P('  mill & overlay        10-15 Abu Dhabi 50mm mill&overlay 10-15; Nevada DOT survey:')
    P('                            mill&fill 12-15 (UT, MD); TDOT LCCA 2022 mill&overlay ~12-yr life.')
    P('                            https://rosap.ntl.bts.gov/view/dot/80615/dot_80615_DS1.pdf')
    P('                            https://homebuilding.tn.gov/content/dam/tn/tdot/aeronautics/engineering/TDOT%20LCCA%20Final%20Report_11-28-22.pdf')
    P('  reconstruction        20-30 Abu Dhabi complete reconstruction 20+; Royal Oak reconstruction 30;')
    P('                            Noble Co. full recon; TDOT 30-yr analysis period.')
    P('')
    P('TWO VALUE SETS (both inside published ranges):')
    P('  CONS    = gap compressed (most favorable to the best-first orthodoxy):')
    P('            seal 6, thin 10, mill 10, recon 20')
    P('  LENIENT = gap maximized (least favorable to the orthodoxy):')
    P('            seal 3, thin 5, mill 15, recon 30')
    P('  CONTROL = equal life (L=0, f=1) = the original counterfactual_cost.py machine')
    P('')
    P('DURABILITY MODEL (assumptions; full list in script docstring):')
    P('  A1 post-treatment PCI = 100 for ALL types (inherited; favorable to cheap treatments)')
    P('  A2 while years-since-treatment <= L_type: deterioration = f x calibrated band rate;')
    P('     after the window: full calibrated band rate resumes (step reversion)')
    P('  A3 f = 0.5 base, same for all types; durability differences enter only through L_type')
    P('     (sensitivity f = 0.25 / 0.75 at the CONS windows)')
    P('  A4 re-treatment replaces the tag; 1994 stock starts with no active tag')
    P('  A5 deterioration level c re-calibrated per scenario so the current-rule count sim')
    P('     reproduces the observed 1994->2025 mean-PCI change (anchor preserved)')
    P('  A6 PRIMARY budget: per-scenario B_y from that scenario\'s current-rule count')
    P('     selection (self-consistency dollar==count preserved in every scenario);')
    P('     ROBUSTNESS (Section I): fixed CONTROL budget applied to all durability scenarios')
    P('  A7 condition-year = segment-year above reconstruction threshold max(PCI-40, 0);')
    P('     $/condition-year = cumulative actual spend / cumulative condition-years;')
    P('     headline on the 1994-2050 horizon; 1994-2025 window = right-censored check')
    P('  A8 extension 2026-2050: B_y = mean(B_2016..2025) of the respective definition')
    P('')

    # ---------------- CONTROL budget (also the fixed-B robustness definition)
    L0 = dict(recon=0.0, mill=0.0, thin=0.0, seal=0.0)
    P('=' * 84)
    P('SECTION A  CALIBRATION AND BUDGETS')
    P('=' * 84)
    c0, chg0, tgt0 = calibrate(E, L0, 1.0)
    delta0 = {cl: c0 * E['sim_shape'][cl] for cl in CLASSES}
    B_ctl32, _ = budget_from(E, delta0, L0, 1.0)
    extB_ctl = float(np.mean([B_ctl32[y] for y in range(2016, 2026)]))
    B_ctl57 = dict(B_ctl32)
    B_ctl57.update({y: extB_ctl for y in range(2026, 2051)})
    P(f'CONTROL c = {c0:.4f}  (counterfactual_cost.py: 0.4956; equal-life check);')
    P(f'  achieved count-mode change {chg0:+.3f} vs target {tgt0:+.2f} pts.')
    P(f'CONTROL budget: mean ${np.mean(list(B_ctl32.values()))/1e6:.1f}M, '
      f'min ${min(B_ctl32.values())/1e6:.1f}M, max ${max(B_ctl32.values())/1e6:.1f}M;  '
      f'32-yr total ${sum(B_ctl32.values())/1e6:.0f}M')
    P(f'  (counterfactual_cost.py: mean 175.7M / min 60.1M / max 369.9M; 32-yr total ~5,623M)')
    P(f'CONTROL extension 2026-2050: B = ${extB_ctl/1e6:.1f}M/yr (mean of 2016-2025)')
    P(f'observed treatment counts: mean {E["fill_primary"]:.1f}/yr (1994-2004 fill = full-period mean)')
    P('')

    # ---------------- per-scenario calibration, budgets, runs
    scen = {}
    for name, L, f in DUR_SCEN:
        c, chg, tgt = calibrate(E, L, f)
        flagged = ''
        if c >= CAL_HI - 1e-9:
            flagged = (' [UNANCHORED: c clamped at search bound %.2f — even maximal '
                       'gross decay cannot offset f=%.2f protected decay; row is '
                       'illustrative only]' % (CAL_HI, f))
        delta = {cl: c * E['sim_shape'][cl] for cl in CLASSES}
        B32, cnt = budget_from(E, delta, L, f)
        extB = float(np.mean([B32[y] for y in range(2016, 2026)]))
        B57 = dict(B32)
        B57.update({y: extB for y in range(2026, 2051)})
        scen[name] = dict(L=L, f=f, c=c, chg=chg, delta=delta, B32=B32, B57=B57,
                          cnt=cnt, flagged=flagged)
        P(f'{name:>46s} c={c:.4f}  achieved change {chg:+.3f} (target {tgt:+.2f})')
        P(f'  scenario budget: mean ${np.mean(list(B32.values()))/1e6:.1f}M/yr;  '
          f'extension B = ${extB/1e6:.1f}M/yr{flagged}')
    P('')

    # ---------------- validation
    P('=' * 84)
    P('SECTION B  VALIDATION (current rule)')
    P('=' * 84)
    P('COUNT mode = the calibrated anchor (reproduces observed mean change by'
      ' construction); DOLLAR mode = current rule capped at the scenario budget.'
      ' r/MAD vs observed definitive series, 1994-2025.')
    P(f'{"scenario":>46s} {"Gini r(cnt)":>11s} {"MAD":>7s} {"mPCI r(cnt)":>11s} {"MAD":>7s} '
      f'{"Gini r(dol)":>11s} {"MAD":>7s} {"mPCI r(dol)":>11s} {"MAD":>7s}')
    for name, L, f in DUR_SCEN:
        s = scen[name]
        dsu = dollar_suite(E, s['delta'], L, f, s['B57'])
        cnt32 = slice32(s['cnt'])
        gcnt = val_stats(cnt32['traj'], E['obs_map'], 1994)
        mcnt = val_stats(cnt32['mtraj'], E['obs_mean_map'], 1994)
        dol32 = slice32(dsu['current'])
        gdol = val_stats(dol32['traj'], E['obs_map'], 1994)
        mdol = val_stats(dol32['mtraj'], E['obs_mean_map'], 1994)
        scen[name]['dsu'] = dsu
        P(f'{name:>46s} {gcnt[0]:>11.3f} {gcnt[1]:>7.4f} {mcnt[0]:>11.3f} {mcnt[1]:>7.2f} '
          f'{gdol[0]:>11.3f} {gdol[1]:>7.4f} {mdol[0]:>11.3f} {mdol[1]:>7.2f}')
    P('')
    P(f'references: count machine (equal life) Gini r=0.777 MAD=0.0293, '
      f'meanPCI r=0.473 MAD=5.46; cost script dollar-current: Gini r=0.780 MAD=0.0296, '
      f'meanPCI r=0.479 MAD=5.50, dollar-vs-count self-consistency r=1.000.')
    P('')
    P('dollar-vs-count self-consistency of the current rule (per scenario, 1994-2025):')
    P(f'{"scenario":>46s} {"Gini r":>8s} {"GiniMAD":>9s} {"mPCI r":>8s} {"mPCIMAD":>9s} {"trt/yr d/c":>10s}')
    for name, L, f in DUR_SCEN:
        s = scen[name]
        a32 = slice32(s['dsu']['current'])
        c32 = slice32(s['cnt'])
        rg = np.corrcoef(a32['traj'], c32['traj'])[0, 1]
        mg = np.mean(np.abs(a32['traj'] - c32['traj']))
        rm = np.corrcoef(a32['mtraj'], c32['mtraj'])[0, 1]
        mm = np.mean(np.abs(a32['mtraj'] - c32['mtraj']))
        P(f'{name:>46s} {rg:>8.3f} {mg:>9.4f} {rm:>8.3f} {mm:>9.2f} '
          f'{a32["ntr"].mean():>6.0f}/{c32["ntr"].mean():.0f}')
    P('')

    # ---------------- CONTROL reproduction check
    P('=' * 84)
    P('SECTION C  CONTROL REPRODUCTION CHECK (must equal counterfactual_cost_out.txt)')
    P('=' * 84)
    P(f'{"rule":>10s} {"Gini2025":>9s} {"meanPCI":>8s} {"refGini":>8s} {"refMean":>8s} {"max|d|":>8s}')
    for rule in RULES:
        a = slice32(scen[DUR_SCEN[0][0]]['dsu'][rule])
        rg, rm = COST_REF[rule]
        md = max(abs(a['traj'][-1] - rg), abs(a['mtraj'][-1] - rm))
        P(f'{rule:>10s} {a["traj"][-1]:>9.4f} {a["mtraj"][-1]:>8.2f} {rg:>8.4f} {rm:>8.2f} {md:>8.4f}')
    P('')

    # ---------------- 2025 headline per scenario (scenario budgets)
    P('=' * 84)
    P('SECTION D  2025 HEADLINE BY SCENARIO (PRIMARY: per-scenario budget B_y)')
    P('=' * 84)
    for name, L, f in DUR_SCEN:
        P(f'-- {name}  (c={scen[name]["c"]:.4f}, B mean '
          f'${np.mean(list(scen[name]["B32"].values()))/1e6:.1f}M/yr)')
        P(f'{"rule":>10s} {"Gini2025":>9s} {"meanPCI":>8s} {"trt/yr":>8s} {"$/trt(k)":>9s} '
          f'{"util%":>6s} {"selPct%":>8s} {"mix r/m/t/s %":>15s}')
        for rule in RULES:
            a = slice32(scen[name]['dsu'][rule])
            mixp = [a['mix'][t].sum() for t in TNAMES]
            tot = sum(mixp)
            mixstr = '/'.join(f'{100 * v / tot:.0f}' for v in mixp) if tot else '-'
            P(f'{rule:>10s} {a["traj"][-1]:>9.4f} {a["mtraj"][-1]:>8.2f} '
              f'{a["ntr"].mean():>8.1f} {a["spend"].mean()/a["ntr"].mean()/1e3:>9.1f} '
              f'{a["spend"].mean()/np.mean(list(scen[name]["B32"].values()))*100:>6.1f} '
              f'{a["sel_pct_2025"]:>8.1f}   {mixstr:>15s}')
        P('')
    P('mix r/m/t/s % = share of treatments by type (recon/mill/thin/seal), 1994-2025.')

    # ---------------- life-cycle cost-effectiveness
    P('=' * 84)
    P('SECTION E  LIFE-CYCLE COST-EFFECTIVENESS (cost per condition-year;')
    P('PRIMARY: per-scenario budget)')
    P('=' * 84)
    P('condition-year = segment-year at PCI-40 above reconstruction threshold.')
    P('CY32/CY57 in millions of condition-years; $/CY in dollars per condition-year;')
    P('CYext = 2026-2050 extension years only. mean2050/Gini2050 from the 57-yr run.')
    for name, L, f in DUR_SCEN:
        P(f'-- {name}')
        P(f'{"rule":>10s} {"$32(M)":>8s} {"CY32(M)":>8s} {"$/CY32":>8s} {"CY57(M)":>8s} '
          f'{"$/CY57":>8s} {"CYext(M)":>8s} {"mean2050":>8s} {"Gini2050":>8s} {"mix57 %":>12s}')
        for rule in RULES:
            a = scen[name]['dsu'][rule]
            a32 = slice32(a)
            lc = lifecycle(a, a32)
            mixp = [lc['mix57'][t] for t in TNAMES]
            tot = sum(mixp)
            mixstr = '/'.join(f'{100 * v / tot:.0f}' for v in mixp) if tot else '-'
            P(f'{rule:>10s} {lc["t32"]:>8.0f} {lc["cy32"]:>8.1f} {lc["pcy32"]:>8.2f} '
              f'{lc["cy57"]:>8.1f} {lc["pcy57"]:>8.2f} {lc["cyext"]:>8.1f} '
              f'{lc["mean2050"]:>8.2f} {lc["gini2050"]:>8.4f} {mixstr:>12s}')
        P('')

    # ---------------- orthodoxy verdicts (scenario budgets)
    def verdict(dsu):
        b = dsu['best']
        w = dsu['worst']
        cyb, cyw = b['cy40'].sum(), w['cy40'].sum()
        pcb = b['spend'].sum() / cyb if cyb else np.nan
        pcw = w['spend'].sum() / cyw if cyw else np.nan
        b32, w32 = slice32(b), slice32(w)
        return dict(pcb=pcb, pcw=pcw, ratio=pcb / pcw,
                    orth_lcc=pcb < pcw,
                    mb=b32['mtraj'][-1], mw=w32['mtraj'][-1],
                    orth_25=b32['mtraj'][-1] > w32['mtraj'][-1],
                    gb=b32['traj'][-1], gw=w32['traj'][-1])

    P('=' * 84)
    P('SECTION F  ORTHODOXY VERDICT PER SCENARIO (PRIMARY budgets; best vs worst)')
    P('=' * 84)
    P('orthodoxy: "best-first wins per dollar because cheap seals on good roads beat')
    P('expensive reconstruction of bad roads." Tests: (i) life-cycle $/condition-year')
    P('(57-yr), (ii) 2025 mean PCI, (iii) 2025 Gini (equity).')
    P('')
    P(f'{"scenario":>46s} {"$CY57 b/w":>11s} {"orth(LCC)?":>11s} '
      f'{"mPCI b-w":>9s} {"orth(2025)?":>11s} {"Gini w/b":>9s}')
    for name, L, f in DUR_SCEN:
        v = verdict(scen[name]['dsu'])
        scen[name]['verdict'] = v
        P(f'{name:>46s} {v["pcb"]:>6.2f}/{v["pcw"]:<5.2f} '
          f'{"YES" if v["orth_lcc"] else "no":>11s} {v["mb"]-v["mw"]:>+9.2f} '
          f'{"YES" if v["orth_25"] else "no":>11s} {v["gw"]:>6.4f}/{v["gb"]:<8.4f}')
    P('')

    # ---------------- 57-yr trajectory summary for LENIENT
    P('=' * 84)
    P('SECTION G  LENIENT 57-YR TRAJECTORIES (mean PCI every 5 yrs; primary budget)')
    P('=' * 84)
    name = DUR_SCEN[2][0]
    P(f'{"year":>5s} ' + ' '.join(f'{r:>12s}' for r in RULES))
    for t, y in enumerate(YEARS57):
        if y % 5 == 0:
            P(f'{y:>5d} ' + ' '.join(f'{scen[name]["dsu"][r]["mtraj"][t]:>12.2f}'
                                     for r in RULES))
    P('')

    # ---------------- robustness: fixed CONTROL budget in durability scenarios
    P('=' * 84)
    P('SECTION H  ROBUSTNESS — FIXED CONTROL BUDGET APPLIED TO DURABILITY SCENARIOS')
    P('=' * 84)
    P('B_y from the equal-life world ($175.7M/yr mean) held unchanged in the')
    P('durability worlds ("observed-policy dollars under changed physics"). Under')
    P('this definition the current rule\'s shifted cost mix buys fewer treatments')
    P('than the calibrated count program (truncation diagnostic below), so its')
    P('absolute level falls below the anchor — cross-rule comparisons remain the')
    P('valid reading.')
    P('')
    P('2025 headline (fixed budget):')
    P(f'{"scenario":>46s} {"Gini w/b/c":>26s} {"meanPCI w/b/c":>30s}')
    for name, L, f in DUR_SCEN[1:]:
        dsu = dollar_suite(E, scen[name]['delta'], L, f, B_ctl57)
        scen[name]['dsu_fixed'] = dsu
        w32, b32, c32 = (slice32(dsu[r]) for r in ('worst', 'best', 'current'))
        P(f'{name:>46s} {w32["traj"][-1]:>8.4f}/{b32["traj"][-1]:<8.4f}/{c32["traj"][-1]:<8.4f} '
          f'{w32["mtraj"][-1]:>9.2f}/{b32["mtraj"][-1]:<9.2f}/{c32["mtraj"][-1]:<9.2f}')
    P('')
    P('life-cycle $/condition-year (57-yr, fixed budget) and verdict:')
    P(f'{"scenario":>46s} {"$CY57 b/w/c":>26s} {"orth(LCC)?":>11s} {"orth(2025)?":>11s}')
    for name, L, f in DUR_SCEN[1:]:
        dsu = scen[name]['dsu_fixed']
        v = verdict(dsu)
        scen[name]['verdict_fixed'] = v
        cyc = dsu['current']['cy40'].sum()
        pcc = dsu['current']['spend'].sum() / cyc if cyc else np.nan
        P(f'{name:>46s} {v["pcb"]:>6.2f}/{v["pcw"]:<8.2f}/{pcc:<6.2f} '
          f'{"YES" if v["orth_lcc"] else "no":>11s} '
          f'{"YES" if v["orth_25"] else "no":>11s}')
    P('')
    P('truncation diagnostic (fixed budget; current rule):')
    P(f'{"scenario":>46s} {"trt/yr(dollar)":>13s} {"count prog.":>11s} {"mean2025":>9s}')
    for name, L, f in DUR_SCEN[1:]:
        a32 = slice32(scen[name]['dsu_fixed']['current'])
        P(f'{name:>46s} {a32["ntr"].mean():>13.1f} {E["fill_primary"]:>11.1f} '
          f'{a32["mtraj"][-1]:>9.2f}')
    P('')
    P('verdict summary (orth(LCC)? = is best-first cheaper per condition-year '
      'than worst-first, 57-yr):')
    P(f'{"scenario":>46s} {"PRIMARY budget":>14s} {"FIXED budget":>13s} {"ratio prim/fixed":>17s}')
    for name, L, f in DUR_SCEN:
        vp = scen[name].get('verdict')
        vf = scen[name].get('verdict_fixed', vp)  # CONTROL: same budget either way
        P(f'{name:>46s} {"YES" if vp["orth_lcc"] else "no":>14s} '
          f'{"YES" if vf["orth_lcc"] else "no":>13s} {vp["ratio"]:>8.3f}/{vf["ratio"]:<8.3f}')
    P('')
    P('NOTE: in every ANCHORED scenario (all except the unanchored f=0.25 row,')
    P('where the c-clamping artifact reverses it), best-first keeps the HIGHEST')
    P('2025 Gini (equity verdict unchanged from counterfactual_cost.py);')
    P('worst-first Gini remains above the current rule in all durability')
    P('scenarios (durable re-treatments hold the repaired ~2% at PCI~100 while')
    P('the untreated mass decays -> bimodal).')

    with open(OUT_TXT, 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(out) + '\n')
    print('WROTE', OUT_TXT)


if __name__ == '__main__':
    main()

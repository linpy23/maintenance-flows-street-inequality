# -*- coding: utf-8 -*-
"""
Gini slope bootstrap CIs (2026-10-27, deepening item 6b).

The paper reports San Francisco's two-segment Gini slopes (+1.87e-3 per
year 1994-2012, -4.17e-3 per year 2013-2025, data-driven breakpoint
2012) without confidence intervals for the slopes themselves. This
script bootstraps the annual-Gini series at the definitive caliber
(all panel rows with pci_score > 0 per year, n >= 1000): resample the
year's records with replacement, recompute the Gini, refit the two-seg
ment OLS at the fixed 2012 breakpoint, and report percentile CIs plus
bootstrap p-values. Also fits the whole-series single slope for
reference. Rows = record-level bootstrap (the observation unit of the
series). n_boot = 2000.
Output: data/processed/gini_slope_bootstrap_out.txt
"""
import numpy as np
import pandas as pd

PROJ = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))

OUT = f'{PROJ}/data/processed/gini_slope_bootstrap_out.txt'
BREAK = 2012
NB = 2000

lines = []
def log(s=''):
    print(s)
    lines.append(s)

def gini(x):
    x = np.asarray(x, dtype=float)
    x = x[~np.isnan(x)]
    if len(x) < 2:
        return np.nan
    x = np.sort(x)
    n = len(x)
    return (2 * np.sum(np.arange(1, n + 1) * x) / (n * np.sum(x))) - (n + 1) / n

log('=' * 70)
log(f'SF GINI SLOPE BOOTSTRAP (fixed breakpoint {BREAK}, {NB} draws)')
log('=' * 70)

# ---------- observed series at the definitive caliber ----------
h = pd.read_csv(f'{PROJ}/data/raw/sf/sf_pci_history.csv', low_memory=False,
                usecols=['pci_score', 'pci_change_date'])
h['yr'] = pd.to_datetime(h['pci_change_date'], errors='coerce').dt.year
pools = {y: h[(h.yr == y) & (h.pci_score > 0)]['pci_score'].values
         for y in range(1994, 2026) if ((h.yr == y) & (h.pci_score > 0)).sum() >= 1000}
years = sorted(pools)
log(f'years in series: {len(years)} ({years[0]}-{years[-1]}); '
    f'pool sizes {min(len(v) for v in pools.values())}-{max(len(v) for v in pools.values())}')

def fit_slopes(series_years, series_g):
    """Two-segment OLS at fixed breakpoint; returns (slope1, slope2, slope_all)."""
    y1 = [y for y in series_years if y <= BREAK]
    y2 = [y for y in series_years if y > BREAK]
    g1 = np.array([series_g[series_years.index(y)] for y in y1])
    g2 = np.array([series_g[series_years.index(y)] for y in y2])
    s1 = np.polyfit(np.array(y1, dtype=float), g1, 1)[0]
    s2 = np.polyfit(np.array(y2, dtype=float), g2, 1)[0]
    sa = np.polyfit(np.array(series_years, dtype=float), np.array(series_g), 1)[0]
    return s1, s2, sa

obs_g = [gini(pools[y]) for y in years]
s1_obs, s2_obs, sa_obs = fit_slopes(years, obs_g)
log(f'observed series slopes: seg1 {s1_obs*1e3:+.2f}e-3, seg2 {s2_obs*1e3:+.2f}e-3, '
    f'whole {sa_obs*1e3:+.2f}e-3')
log(f'(paper values: +1.87e-3 / -4.17e-3)')

# ---------- bootstrap ----------
rng = np.random.default_rng(20261027)
s1s, s2s, sas = [], [], []
for b in range(NB):
    bg = []
    for y in years:
        pool = pools[y]
        samp = rng.choice(pool, size=len(pool), replace=True)
        bg.append(gini(samp))
    s1, s2, sa = fit_slopes(years, bg)
    s1s.append(s1); s2s.append(s2); sas.append(sa)
    if (b + 1) % 500 == 0:
        log(f'  {b+1}/{NB} done')

s1s, s2s, sas = np.array(s1s), np.array(s2s), np.array(sas)
for name, arr, obs in [('seg1 1994-2012 (+1.87e-3)', s1s, s1_obs),
                       ('seg2 2013-2025 (-4.17e-3)', s2s, s2_obs),
                       ('whole 1994-2025', sas, sa_obs)]:
    lo, hi = np.percentile(arr, [2.5, 97.5])
    p = 2 * min((arr > 0).mean(), (arr < 0).mean())
    log(f'{name}: point {obs*1e3:+.2f}e-3, 95% CI [{lo*1e3:+.2f}, {hi*1e3:+.2f}]e-3, '
        f'two-sided bootstrap p={p:.3f}, sign share {100*(arr>0).mean():.0f}%/{100*(arr<0).mean():.0f}%')

with open(OUT, 'w', encoding='utf-8') as fh:
    fh.write('\n'.join(lines) + '\n')
log(f'\nWROTE {OUT}')

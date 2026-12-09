# -*- coding: utf-8 -*-
"""
Machine stock-gradient closure test (2026-10-27, deepening tier 1, item 1).

Question: does the counterfactual machine's implied cross-sectional
condition gradient by income match the OBSERVED weak-to-zero gradient —
and, discriminatingly, is the observed gradient closest to the current
rule's implied equilibrium among the five rules?

Design:
  simulated: 2025 per-segment PCI under each of the five rules
  (final-state dump from counterfactual_sf.py), converted to the
  within-simulation mid-rank percentile, joined to census block-group
  income (centroid linkage, the RQ1 convention), BG-level Spearman
  (income x mean percentile — the published RQ1 statistic) and decile
  means, averaged over seeds.
  observed:  the same pipeline on the current SF network
  (sf_pci_current.csv) — sanity-checked against the published RQ1
  values (rho = +0.095, p = 0.019; decile raw means 74.4 -> 77.0).

Output: data/processed/machine_stock_gradient_out.txt
"""
import numpy as np
import pandas as pd
import geopandas as gpd
from scipy.stats import spearmanr

PROJ = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))

OUT = f'{PROJ}/data/processed/machine_stock_gradient_out.txt'

lines = []
def log(s=''):
    print(s)
    lines.append(s)

def midrank_pct(x):
    """Within-sample mid-rank percentile (0-100), ties averaged."""
    return pd.Series(x).rank(pct=True).values * 100

def bg_level(df, pct_col, inc_col='bg_income'):
    g = df.groupby('bg_geoid').agg(mean_pct=(pct_col, 'mean'),
                                   bg_income=(inc_col, 'first'),
                                   n_seg=(pct_col, 'size'))
    g = g[g.n_seg >= 1]
    r, p = spearmanr(g.mean_pct, g.bg_income)
    return r, p, len(g)

def decile_spread(df, pct_col):
    n = len(df)
    d = df.sort_values('bg_income').reset_index(drop=True)
    d['decile'] = np.minimum((np.arange(1, n + 1) - 1) // (n // 10), 9).astype(int) + 1
    g = d.groupby('decile').agg(mean_pct=(pct_col, 'mean'))
    return g.mean_pct.values

log('=' * 78)
log('MACHINE STOCK-GRADIENT CLOSURE TEST')
log('simulated 2025 condition percentile x BG income, five rules, vs observed')
log('=' * 78)

# ---------- 1. machine final state (all five rules) ----------
dump = pd.read_csv(f'{PROJ}/data/processed/machine_final_pci_current.csv',
                   dtype={'cnn': str, 'rule': str})
log(f'\nmachine dump rows: {len(dump)}; rules: {sorted(dump.rule.unique())}')

# ---------- 2. current network (geometry + observed condition) ----------
cur = pd.read_csv(f'{PROJ}/data/raw/sf/sf_pci_current.csv', dtype={'cnn': str})
cur = cur[['cnn', 'pci_score', 'latitude', 'longitude']].dropna(
    subset=['latitude', 'longitude'])
cur['pci_score'] = pd.to_numeric(cur['pci_score'], errors='coerce')
log(f'current network rows with coordinates: {len(cur)}')

# ---------- 3. income join (TIGER 06075 + ACS) ----------
acs = pd.read_csv(f'{PROJ}/data/raw/acs/acs_income_bg.csv', dtype={'GEO_ID': str})
inc = acs[['GEO_ID', 'B19013_001E']].rename(columns={'GEO_ID': 'bg_geoid',
                                                     'B19013_001E': 'bg_income'})
inc['bg_income'] = pd.to_numeric(inc['bg_income'], errors='coerce')
inc = inc[(inc.bg_income.notna()) & (inc.bg_income > 0)]
bg = gpd.read_file(f'{PROJ}/data/raw/acs/tiger/tl_2022_06_bg.shp')
bg = bg[bg.GEOID.str.startswith('06075')].copy()
bgp = bg[['GEOID', 'geometry']].rename(columns={'GEOID': 'bg_geoid'}).to_crs(4326)

def join_income(df, lat='latitude', lon='longitude'):
    pts = gpd.GeoDataFrame(
        {'i': np.arange(len(df))},
        geometry=gpd.points_from_xy(df[lon].values, df[lat].values), crs=4326)
    sj = pts.sjoin(bgp, how='left', predicate='within')[['i', 'bg_geoid']]
    out = df.copy()
    out['i'] = np.arange(len(df))
    out = out.merge(sj, on='i', how='left').drop(columns='i')
    out = out.merge(inc, on='bg_geoid', how='left')
    return out

# ---------- 4. observed cross-section (sanity check vs published) ----------
obs = join_income(cur)
obs = obs[obs.bg_income.notna()].copy()
obs['pct'] = midrank_pct(obs['pci_score'])
r_obs_bg, p_obs_bg, n_obs_bg = bg_level(obs, 'pct')
r_obs_seg, p_obs_seg = spearmanr(obs.pct, obs.bg_income)
log(f'\n[observed] segments with BG income: {len(obs)}; BGs: {n_obs_bg}')
log(f'observed BG-level Spearman: rho={r_obs_bg:+.3f}, p={p_obs_bg:.4f}')
log(f'observed segment-level Spearman: rho={r_obs_seg:+.3f}, p={p_obs_seg:.4f}')
log('(published RQ1 SF: rho = +0.095, p = 0.019; decile raw means 74.4 -> 77.0)')

# ---------- 5. machine cross-section, per rule ----------
mdump = dump.merge(cur[['cnn', 'latitude', 'longitude']], on='cnn', how='left')
n_geom = int(mdump.latitude.notna().sum())
log(f'\n[machine] segments with coordinates: {n_geom} / {len(mdump)}')
mm = join_income(mdump)
mm = mm[mm.bg_income.notna()].copy()
log(f'[machine] rows with BG income: {len(mm)} / {len(mdump)} '
    f'({len(mm)/len(mdump)*100:.1f}% coverage)')

log('\n--- implied BG-level gradient by rule (mean over seeds) ---')
summary = {}
for rule in ['current', 'empirical', 'worst', 'best', 'random']:
    sub = mm[mm.rule == rule].copy()
    if len(sub) < 500:
        log(f'{rule:>9s}: INSUFFICIENT coverage ({len(sub)})')
        continue
    r_bg_s, p_bg_s, r_seg_s, spreads = [], [], [], []
    for sd in ['s42', 's7', 's2025']:
        sub['pct'] = midrank_pct(sub[f'pci2025_{sd}'])
        rb, pb, nb = bg_level(sub, 'pct')
        rs, ps = spearmanr(sub.pct, sub.bg_income)
        r_bg_s.append(rb); p_bg_s.append(pb); r_seg_s.append(rs)
        spreads.append(decile_spread(sub, 'pct'))
    rb = float(np.mean(r_bg_s)); pb = float(np.mean(p_bg_s))
    rs = float(np.mean(r_seg_s))
    spread = np.mean(spreads, axis=0)
    summary[rule] = (rb, rs, spread)
    log(f'{rule:>9s}: BG rho={rb:+.3f} (mean p={pb:.3f}); segment rho={rs:+.3f}; '
        f'decile means {np.round(spread, 1).tolist()}')
    log(f'         D1->D10 spread: {spread[0]:.1f} -> {spread[9]:.1f} '
        f'(span {spread.max()-spread.min():.1f} pts)')

# ---------- 5b. 1994 initial stock gradient (inheritance check) ----------
hist = pd.read_csv(f'{PROJ}/data/raw/sf/sf_pci_history.csv', dtype={'cnn': str})
hist['year'] = pd.to_datetime(hist['pci_change_date'], errors='coerce').dt.year
stock94 = hist[hist['year'] == 1994].groupby('cnn')['pci_score'].max().reset_index()
s94 = stock94.merge(cur[['cnn', 'latitude', 'longitude']], on='cnn', how='left')
s94 = join_income(s94)
s94 = s94[s94.bg_income.notna()].copy()
s94['pct'] = midrank_pct(s94['pci_score'])
r94, p94, n94 = bg_level(s94, 'pct')
sp94 = decile_spread(s94, 'pct')
log(f'\n[1994 initial stock] n={len(s94)}; BGs={n94}; '
    f'BG rho={r94:+.3f} (p={p94:.4f}); decile span={sp94.max()-sp94.min():.1f} pts')

log('\n=== CLOSURE VERDICT ===')
log(f'  observed BG-level rho = {r_obs_bg:+.3f} (p = {p_obs_bg:.4f})')
for rule, (rb, rs, spread) in summary.items():
    log(f'  {rule:>9s} implied BG rho = {rb:+.3f}; decile span = '
        f'{spread.max()-spread.min():.1f} pts')
log(f'  1994 initial stock BG rho = {r94:+.3f}; decile span = {sp94.max()-sp94.min():.1f} pts')
log('  read: the observed gradient sits nearest the worst/current family and far')
log('  from best-first; the residual positive tilt vs the flat equilibria is')
log('  read against the inherited 1994 gradient — recorded in analysis/16.')

with open(OUT, 'w', encoding='utf-8') as fh:
    fh.write('\n'.join(lines) + '\n')
log(f'\nWROTE {OUT}')

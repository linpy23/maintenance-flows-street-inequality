# -*- coding: utf-8 -*-
"""
San Diego funded-rate caliber unification (2026-10-27).

Four calibers coexist in the submission (same quantity, different domains):
  A. v1 in-session (2026-10-17): deciles 3.7/6.5/13.8/2.4, overall 6.4%,
     funded/unfunded PCI 72.1/65.8 — NOT reproducible from current data.
  B. plan∩PCI domain (sd_la_policy.py): 31,460 plan rows with in-file
     pci_score_2023 -> terciles 3.33/7.23/8.13 (Fig.5c shows exactly these),
     deciles 3.30/6.45/13.81/2.42, overall 6.23%, PCI means 73.1/65.8.
  C. income domain (sandiego_income_v2.py): 31,434 segments -> 6.06%.
  D. snapshot domain (this file, first run): 32,492 x plan = 32,475 -> 6.05%.

PI decision 2026-10-27: canonical domain = B (plan∩PCI, 31,460) — it is the
only reproducible caliber matching the Fig.5c figure bars. This script
recomputes every SD number on that domain:
  1. condition deciles + terciles + overall + PCI means (verify B)
  2. worst-decile mean PCI
  3. income deciles + dPCI + Spearmans on plan∩PCI∩income
Output: data/processed/sandiego_unify_caliber_out.txt
"""
import sys
import numpy as np
import pandas as pd
import geopandas as gpd
from scipy.stats import spearmanr

PROJ = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))

OUT = f'{PROJ}/data/processed/sandiego_unify_caliber_out.txt'

lines = []
def log(s=''):
    print(s)
    lines.append(s)

log('=' * 78)
log('SAN DIEGO FUNDED-RATE CALIBER UNIFICATION v2')
log('canonical domain = plan rows with 2023 PCI (31,460; sd_la_policy caliber)')
log('=' * 78)

# ---- 1. plan (canonical source) ----
plan = pd.read_csv(f'{PROJ}/data/raw/sandiego/street_paving_plan_datasd.csv',
                   dtype={'segment_id': str})
plan.columns = [c.strip() for c in plan.columns]
plan['funded'] = (plan['status_of_funding'].astype(str).str.strip() == 'Funded').astype(int)
plan['pci23'] = pd.to_numeric(plan['pci_score_2023'], errors='coerce')
plan['pci16'] = pd.to_numeric(plan['pci_score_2016'], errors='coerce')
plan['dpci'] = plan['pci23'] - plan['pci16']

dom = plan[plan.pci23.notna()].copy()
log(f'plan rows: {len(plan)}; with 2023 PCI: {len(dom)}; funded: {int(dom.funded.sum())}')
log(f'overall funded rate (canonical domain): {dom.funded.mean()*100:.2f}%  (expect 6.23%)')
log(f'funded PCI mean {dom.loc[dom.funded==1, "pci23"].mean():.1f} vs '
    f'unfunded {dom.loc[dom.funded==0, "pci23"].mean():.1f}  (expect 73.1/65.8)')

# ---- 2. condition deciles + terciles ----
dom['pci23_dc'] = pd.qcut(dom['pci23'], 10, labels=False, duplicates='drop') + 1
dom['pci23_terc'] = pd.qcut(dom['pci23'], 3, labels=['poor', 'mid', 'good'], duplicates='drop')
g = dom.groupby('pci23_dc')
t = pd.DataFrame({'n': g.size(), 'funded_n': g.funded.sum(),
                  'rate_pct': (g.funded.mean() * 100).round(2),
                  'pci_mean': g.pci23.mean().round(1)})
log('\n--- condition deciles, canonical domain (1 = worst) ---')
log(t.to_string())
log(f'D1={t.loc[1, "rate_pct"]:.2f}%  D5={t.loc[5, "rate_pct"]:.2f}%  '
    f'D8={t.loc[8, "rate_pct"]:.2f}%  D10={t.loc[10, "rate_pct"]:.2f}%  '
    f'(expect 3.30/6.45/13.81/2.42)')
log(f'worst-decile mean PCI: {t.loc[1, "pci_mean"]}  (old v1 16.6)')
g3 = dom.groupby('pci23_terc', observed=True)
t3 = pd.DataFrame({'n': g3.size(), 'funded_n': g3.funded.sum(),
                   'rate_pct': (g3.funded.mean() * 100).round(2)})
log('\n--- condition terciles, canonical domain ---')
log(t3.to_string())
log('(expect poor 3.33 / mid 7.23 / good 8.13)')

# ---- 3. income join ----
geo = gpd.read_file(f'{PROJ}/data/raw/sandiego/sd_paving_segs_datasd.geojson')[['iamfloc', 'geometry']]
geo['iamfloc'] = geo['iamfloc'].astype(str)
acs = pd.read_csv(f'{PROJ}/data/raw/acs/acs_income_bg_sandiego.csv',
                  dtype={'GEO_ID': str, 'state': str, 'county': str, 'tract': str, 'block_group': str})
inc = acs[['GEO_ID', 'B19013_001E']].rename(columns={'GEO_ID': 'bg_geoid', 'B19013_001E': 'bg_income'})
inc['bg_income'] = pd.to_numeric(inc['bg_income'], errors='coerce')
bg = gpd.read_file(f'{PROJ}/data/raw/acs/tiger/tl_2022_06_bg.shp')
bg = bg[bg.GEOID.str.startswith('06073')].copy()
bgp = bg[['GEOID', 'geometry']].rename(columns={'GEOID': 'bg_geoid'}).to_crs(4326)

mm = dom.merge(geo, left_on='segment_id', right_on='iamfloc', how='left')
mm = gpd.GeoDataFrame(mm[mm.geometry.notna()].copy(), geometry='geometry', crs=geo.crs)
cent = mm.to_crs(2230).geometry.centroid.to_crs(4326)
pts = gpd.GeoDataFrame({'segment_id': mm['segment_id'].values, 'geometry': cent.values}, crs=4326)
sj = pts.sjoin(bgp, how='left', predicate='within')[['segment_id', 'bg_geoid']]
s = mm.merge(sj, on='segment_id', how='left').merge(inc, on='bg_geoid', how='left')
okinc = (s.bg_income.notna()) & (s.bg_income != -666666666)
d = s[okinc].copy().sort_values('bg_income').reset_index(drop=True)
n = len(d)
log(f'\ncanonical domain ∩ income: n = {n}')

# ---- 4. income deciles ----
d['income_rank'] = np.arange(1, n + 1)
d['decile'] = np.minimum((d['income_rank'] - 1) // (n // 10), 9).astype(int) + 1
gi = d.groupby('decile')
ti = pd.DataFrame({
    'n': gi.size(),
    'income_min': gi.bg_income.min(),
    'income_mean': gi.bg_income.mean().round(0),
    'income_max': gi.bg_income.max(),
    'pci23_mean': gi.pci23.mean().round(1),
    'funded_n': gi.funded.sum(),
    'rate_pct': (gi.funded.mean() * 100).round(2),
})
log('\n--- income deciles (1 = poorest), canonical∩income ---')
log(ti.to_string())
r_i, p_i = spearmanr(ti.index, ti.rate_pct)
log(f'decile Spearman funded_rate x income decile#: rho={r_i:+.3f}, p={p_i:.3g}')
lo, hi = ti.rate_pct.min(), ti.rate_pct.max()
log(f'income funding range: {lo:.1f}–{hi:.1f}%  (old 4.4–7.9)')

# ---- 5. dPCI ----
g2 = d.groupby('decile')
t2 = pd.DataFrame({'n': g2.size(), 'dpci_n': g2.dpci.count(),
                   'dpci_mean': g2.dpci.mean().round(2)})
log('\n--- dPCI 2016->2023 by income decile ---')
log(t2.to_string())
log(f'D1 dPCI = {t2.loc[1, "dpci_mean"]}  D10 dPCI = {t2.loc[10, "dpci_mean"]}  '
    f'(old -9.07 / -5.04)')
log(f'paired dPCI n = {int(d.dpci.count())}, mean = {d.dpci.mean():.2f}  (old -4.43, n=29,388)')
r_d, p_d = spearmanr(t2.index, t2.dpci_mean)
log(f'decile Spearman dPCI x income decile#: rho={r_d:+.3f}, p={p_d:.3g}  (old +0.709, p=0.022)')

# BG-level Spearmans
bgagg = d.groupby('bg_geoid').agg(
    bg_income=('bg_income', 'first'),
    n_seg=('segment_id', 'size'),
    funded_rate=('funded', 'mean'),
    dpci_mean=('dpci', 'mean'),
)
for minseg, tag in [(1, 'all BGs'), (10, 'BGs >=10 segs')]:
    sub = bgagg[bgagg.n_seg >= minseg]
    sub2 = sub[sub.dpci_mean.notna()]
    r1, p1 = spearmanr(sub.bg_income, sub.funded_rate)
    r2, p2 = spearmanr(sub2.bg_income, sub2.dpci_mean)
    log(f'BG Spearman [{tag}, n={len(sub)}] income x funded_rate: rho={r1:+.3f}, p={p1:.3g}')
    log(f'BG Spearman [{tag}, n={len(sub2)}] income x dPCI:      rho={r2:+.3f}, p={p2:.3g}')
    log(f'  (old funded: -0.086 p=0.009 / -0.102 p=0.004; old dPCI: +0.161 p=1.0e-6 n=917)')

with open(OUT, 'w', encoding='utf-8') as fh:
    fh.write('\n'.join(lines) + '\n')
log(f'\nWROTE {OUT}')

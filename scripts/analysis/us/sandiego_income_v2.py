# -*- coding: utf-8 -*-
"""
San Diego income stratification v2 (2026-10-19).

Joins the street paving plan (segment_id) to segment geometry (iamfloc) and to
2022 ACS block-group median household income (San Diego County 06/073), then:
  a. funded rate (and funded pavement length) by income decile (segment-weighted)
  b. PCI change 2016->2023 (paired per segment) by income decile
  c. Spearman: BG income x BG funded rate; BG income x BG mean dPCI
     (BG-level primary; segment-level as secondary)
Output: data/processed/sandiego_income_v2_out.txt
"""
import sys
import numpy as np
import pandas as pd
import geopandas as gpd
from scipy.stats import spearmanr

PROJ = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))

OUT = f'{PROJ}/data/processed/sandiego_income_v2_out.txt'
SDG = '06073'

lines = []
def log(s=''):
    print(s)
    lines.append(s)

log('=' * 78)
log('SAN DIEGO INCOME STRATIFICATION v2')
log('funding allocation and 2016->2023 PCI change by ACS 2022 block-group income decile')
log('=' * 78)

# ---------- 1. ACS income ----------
acs = pd.read_csv(f'{PROJ}/data/raw/acs/acs_income_bg_sandiego.csv', dtype={'GEO_ID': str, 'state': str, 'county': str, 'tract': str, 'block_group': str})
for c in ['B19013_001E', 'B02001_002E', 'B02001_003E', 'B02001_004E', 'B02001_005E', 'B03002_012E']:
    acs[c] = pd.to_numeric(acs[c], errors='coerce')
inc = acs[['GEO_ID', 'B19013_001E']].rename(columns={'GEO_ID': 'bg_geoid', 'B19013_001E': 'bg_income'})
n_sent = int((acs['B19013_001E'] == -666666666).sum())
log(f'ACS BG rows (San Diego County): {len(acs)}; income sentinel -666666666: {n_sent}; topcode 250001: {int((acs["B19013_001E"]==250001).sum())}')

# ---------- 2. paving plan ----------
plan = pd.read_csv(f'{PROJ}/data/raw/sandiego/street_paving_plan_datasd.csv', dtype={'segment_id': str})
plan.columns = [c.strip() for c in plan.columns]
log(f'\nplan rows: {len(plan)}; unique segment_id: {plan.segment_id.nunique()}; duplicated segment_ids: {int(plan.segment_id.duplicated().sum())}')
plan['funded'] = (plan['status_of_funding'].astype(str).str.strip() == 'Funded').astype(int)
plan['pci16'] = pd.to_numeric(plan['pci_score_2016'], errors='coerce')
plan['pci23'] = pd.to_numeric(plan['pci_score_2023'], errors='coerce')
plan['dpci'] = plan['pci23'] - plan['pci16']
log(f'funded rows: {int(plan.funded.sum())}; status values: {plan.status_of_funding.astype(str).str.strip().value_counts(dropna=False).to_dict()}')
log(f'pci16 present: {int(plan.pci16.notna().sum())}; pci23 present: {int(plan.pci23.notna().sum())}; paired: {int(plan.dpci.notna().sum())}')

# ---------- 3. geometry ----------
geo = gpd.read_file(f'{PROJ}/data/raw/sandiego/sd_paving_segs_datasd.geojson')[['iamfloc', 'pav_length', 'geometry']]
log(f'\ngeojson features: {len(geo)}; unique iamfloc: {geo.iamfloc.nunique()}')
geo['pav_length'] = pd.to_numeric(geo['pav_length'], errors='coerce')

m = plan.merge(geo, left_on='segment_id', right_on='iamfloc', how='left', validate='one_to_one')
n_geom_missing = int(m.geometry.isna().sum())
log(f'plan rows without geometry (unmatched iamfloc): {n_geom_missing}')
segs = gpd.GeoDataFrame(m[m.geometry.notna()].copy(), geometry='geometry', crs=geo.crs)
log(f'joined segments: {len(segs)}; crs: {segs.crs}')

# ---------- 4. spatial join to 2022 TIGER block groups (06073) ----------
bg = gpd.read_file(f'{PROJ}/data/raw/acs/tiger/tl_2022_06_bg.shp')
bg = bg[bg.GEOID.str.startswith(SDG)].copy()
bg['bg_geoid'] = bg['GEOID']
log(f'TIGER BGs in 06073: {len(bg)}; crs: {bg.crs}')
bgp = bg[['bg_geoid', 'geometry']].to_crs(4326)
segs4326 = segs.to_crs(4326)
cent = segs.to_crs(2230).geometry.centroid.to_crs(4326)  # projected centroid, then back to lon/lat
pts = gpd.GeoDataFrame({'segment_id': segs['segment_id'].values, 'geometry': cent.values}, crs=4326)
sj = pts.sjoin(bgp, how='left', predicate='within')[['segment_id', 'bg_geoid']]
n_nobg = int(sj.bg_geoid.isna().sum())
log(f'segments not assigned to a BG: {n_nobg}')
s = segs.merge(sj, on='segment_id', how='left')
s = s.merge(inc, on='bg_geoid', how='left')
n_with_inc = int(((s.bg_income.notna()) & (s.bg_income != -666666666)).sum())
log(f'segments with BG income (sentinel excluded): {n_with_inc}')

# ---------- 5. decile tables ----------
d = s[(s.bg_income.notna()) & (s.bg_income != -666666666)].copy()
d = d.sort_values('bg_income').reset_index(drop=True)
n = len(d)
d['income_rank'] = np.arange(1, n + 1)
d['decile'] = np.minimum((d['income_rank'] - 1) // (n // 10), 9).astype(int) + 1  # 1 = poorest
log(f'\nsegments in decile analysis: {n}')

def decile_table(rows):
    g = rows.groupby('decile')
    t = pd.DataFrame({
        'n_segments': g.size(),
        'income_min': g.bg_income.min(),
        'income_mean': g.bg_income.mean().round(0),
        'income_max': g.bg_income.max(),
        'funded_n': g.funded.sum(),
        'funded_rate_pct': (g.funded.mean() * 100).round(2),
        'funded_len_ft': g.apply(lambda x: x.loc[x.funded == 1, 'pav_length'].sum(), include_groups=False),
        'len_share_pct': (g.apply(lambda x: x.loc[x.funded == 1, 'pav_length'].sum(), include_groups=False) /
                          g.pav_length.sum() * 100).round(2),
        'pci16_mean': g.pci16.mean().round(2),
        'pci23_mean': g.pci23.mean().round(2),
        'dpci_n': g.dpci.count(),
        'dpci_mean': g.dpci.mean().round(2),
    })
    return t

t = decile_table(d)
log('\n--- Table A. Funding & PCI by income decile (1 = poorest) ---')
log(t.to_string())
log(f'\noverall funded rate (decile analysis set): {d.funded.mean()*100:.2f}%')
log(f'overall mean dPCI 2016->2023: {d.dpci.mean():.2f} (n={int(d.dpci.count())})')

# ---------- 6. Spearman ----------
# BG-level (primary): one row per BG with >=1 segment
bgagg = d.groupby('bg_geoid').agg(
    bg_income=('bg_income', 'first'),
    n_seg=('segment_id', 'size'),
    funded_rate=('funded', 'mean'),
    dpci_mean=('dpci', 'mean'),
)
log('\n--- Table B. BG-level aggregates ---')
log(f'BGs with >=1 segment: {len(bgagg)}; BGs with >=10 segments: {int((bgagg.n_seg>=10).sum())}')
for minseg, tag in [(1, 'all BGs'), (10, 'BGs >=10 segs')]:
    sub = bgagg[bgagg.n_seg >= minseg]
    r1, p1 = spearmanr(sub.bg_income, sub.funded_rate)
    sub2 = sub[sub.dpci_mean.notna()]
    r2, p2 = spearmanr(sub2.bg_income, sub2.dpci_mean)
    log(f'Spearman [{tag}, n={len(sub)}] income x funded_rate: rho={r1:+.3f}, p={p1:.3g}')
    log(f'Spearman [{tag}, n={len(sub2)}] income x mean dPCI:    rho={r2:+.3f}, p={p2:.3g}')

# segment-level (secondary)
r3, p3 = spearmanr(d.bg_income, d.funded)
d2 = d[d.dpci.notna()]
r4, p4 = spearmanr(d2.bg_income, d2.dpci)
log(f'\nSpearman [segment-level, n={len(d)}] income x funded:   rho={r3:+.3f}, p={p3:.3g}')
log(f'Spearman [segment-level, n={len(d2)}] income x dPCI:    rho={r4:+.3f}, p={p4:.3g}')

# decile-level Spearman (for the paper's decile tables)
r5, p5 = spearmanr(t.index, t.funded_rate_pct)
r6, p6 = spearmanr(t.index, t.dpci_mean)
log(f'Spearman [decile aggregates] decile# x funded_rate: rho={r5:+.3f}, p={p5:.3g}')
log(f'Spearman [decile aggregates] decile# x dpci_mean:   rho={r6:+.3f}, p={p6:.3g}')

# ---------- 7. context: income decile vs PCI decile cross ----------
d['pci23_dc'] = pd.qcut(d.pci23, 10, labels=False, duplicates='drop')  # informational
log('\n--- funded rate by income decile x PCI23 tercile (poor/mid/good) ---')
d['pci23_terc'] = pd.qcut(d.pci23, 3, labels=['poor', 'mid', 'good'], duplicates='drop')
piv = d.pivot_table(index='decile', columns='pci23_terc', values='funded', aggfunc='mean') * 100
log(piv.round(2).to_string())

with open(OUT, 'w', encoding='utf-8') as fh:
    fh.write('\n'.join(lines) + '\n')
log(f'\nWROTE {OUT}')

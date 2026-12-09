# -*- coding: utf-8 -*-
"""
SF 311 call incidence by income decile (2026-10-27, deepening item 4,
San Francisco half).

The paper measures response TIMING by income decile (no pro-affluent
bias) and concedes reporting propensity may differ by income [12,13].
This script measures the incidence side with own data: road-related 311
requests per mile of poor pavement (PCI <= 50, the paper's queue
threshold) by block-group income decile, to see whether the signal the
government responds to is itself income-biased.

Design: SF 311 sample (2022-23), road categories per the S5 taxonomy
(Street Defects incl. Pavement_Defect; Blocked; Streetlights excluded
as non-pavement), lat/long -> TIGER 06075 BG -> ACS income -> decile.
Exposure = miles of current-network pavement with PCI <= 50 per decile
(segment length from geometry; same centroid-linkage convention as
RQ1). Call rate = calls / poor-mile. Segment-weighted deciles.
Output: data/processed/sf_311_incidence_out.txt
"""
import numpy as np
import pandas as pd
import geopandas as gpd
from scipy.stats import spearmanr
from shapely import wkt
from shapely.geometry import LineString

PROJ = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))

OUT = f'{PROJ}/data/processed/sf_311_incidence_out.txt'

lines = []
def log(s=''):
    print(s)
    lines.append(s)

log('=' * 70)
log('SF 311 CALL INCIDENCE BY INCOME DECILE (per poor-pavement mile)')
log('=' * 70)

# ---------- 1. 311 requests ----------
s311 = pd.read_csv(f'{PROJ}/data/raw/sf/sf_311_sample.csv', low_memory=False)
road = s311[s311['service_name'].isin(['Street Defects', 'Blocked'])].copy()
road = road.dropna(subset=['lat', 'long'])
log(f'311 rows: {len(s311)}; road-related (Street Defects + Blocked): {len(road)}; '
    f'with coordinates: {len(road)}')

# ---------- 2. BG + income join ----------
acs = pd.read_csv(f'{PROJ}/data/raw/acs/acs_income_bg.csv', dtype={'GEO_ID': str})
inc = acs[['GEO_ID', 'B19013_001E']].rename(columns={'GEO_ID': 'bg_geoid',
                                                     'B19013_001E': 'bg_income'})
inc['bg_income'] = pd.to_numeric(inc['bg_income'], errors='coerce')
inc = inc[(inc.bg_income.notna()) & (inc.bg_income > 0)]
bg = gpd.read_file(f'{PROJ}/data/raw/acs/tiger/tl_2022_06_bg.shp')
bg = bg[bg.GEOID.str.startswith('06075')].copy()
bgp = bg[['GEOID', 'geometry']].rename(columns={'GEOID': 'bg_geoid'}).to_crs(4326)

pts = gpd.GeoDataFrame({'i': np.arange(len(road))},
                       geometry=gpd.points_from_xy(road['long'].values, road['lat'].values),
                       crs=4326)
sj = pts.sjoin(bgp, how='left', predicate='within')[['i', 'bg_geoid']]
road = road.copy()
road['i'] = np.arange(len(road))
road = road.merge(sj, on='i', how='left').drop(columns='i')
road = road.merge(inc, on='bg_geoid', how='left')
road = road[road.bg_income.notna()].copy()
log(f'road-related calls joined to BG income: {len(road)} '
    f'({len(road)/len(s311)*100:.1f}% of all rows)')

# ---------- 3. exposure: miles of PCI <= 50 pavement per decile ----------
cur = pd.read_csv(f'{PROJ}/data/raw/sf/sf_pci_current.csv', low_memory=False)
cur = cur[cur['line'].notna()].copy()
cur['pci_score'] = pd.to_numeric(cur['pci_score'], errors='coerce')
cur = cur[cur['pci_score'] > 0].copy()
cur['poor'] = (cur['pci_score'] <= 50).astype(int)
lens = {}
for _, r in cur.iterrows():
    try:
        g = wkt.loads(r['line'])
        if isinstance(g, LineString):
            lens[r['cnn']] = g.length * 111320 * 0.785  # deg -> m (lon deg * cos38)
    except Exception:
        pass
cur['len_m'] = cur['cnn'].map(lens)
cur = cur.dropna(subset=['len_m'])
pt2 = gpd.GeoDataFrame({'i': np.arange(len(cur))},
                       geometry=gpd.points_from_xy(cur['longitude'].values,
                                                   cur['latitude'].values), crs=4326)
sj2 = pt2.sjoin(bgp, how='left', predicate='within')[['i', 'bg_geoid']]
cur = cur.copy()
cur['i'] = np.arange(len(cur))
cur = cur.merge(sj2, on='i', how='left').drop(columns='i')
cur = cur.merge(inc, on='bg_geoid', how='left')
cur = cur[cur.bg_income.notna()].copy()
log(f'network segments with geometry+income: {len(cur)}; '
    f'poor (PCI<=50) miles: {cur[cur.poor==1]["len_m"].sum()/1609:.0f} '
    f'of {cur["len_m"].sum()/1609:.0f} total miles')

# ---------- 4. decile tables ----------
n = len(cur)
cur = cur.sort_values('bg_income').reset_index(drop=True)
cur['decile'] = np.minimum((np.arange(1, n + 1) - 1) // (n // 10), 9).astype(int) + 1
exp = cur.groupby('decile').apply(
    lambda g: pd.Series({'poor_miles': g.loc[g.poor == 1, 'len_m'].sum() / 1609,
                         'tot_miles': g.len_m.sum() / 1609}),
    include_groups=False)

# deciles defined on the NETWORK income distribution; calls binned by the
# same boundaries (not deciled on the call sample itself)
_, bins = pd.qcut(cur['bg_income'], 10, retbins=True, duplicates='drop')
road['decile'] = pd.cut(road['bg_income'], bins=bins, labels=False,
                        include_lowest=True) + 1
road = road[road['decile'].notna()].copy()
calls = road.groupby('decile').size().rename('calls')

tab = pd.concat([calls, exp], axis=1)
tab['calls_per_poor_mile'] = tab['calls'] / tab['poor_miles']
tab['poor_share'] = tab['poor_miles'] / tab['poor_miles'].sum() * 100
tab['call_share'] = tab['calls'] / tab['calls'].sum() * 100
log('\n--- by income decile (1 = poorest) ---')
log(tab.round(2).to_string())

r_rate, p_rate = spearmanr(tab.index, tab['calls_per_poor_mile'])
r_share, p_share = spearmanr(tab.index, tab['call_share'])
log(f'\ndecile Spearman: call rate per poor-mile x decile: rho={r_rate:+.3f} (p={p_rate:.3f})')
log(f'decile Spearman: call share x decile: rho={r_share:+.3f} (p={p_share:.3f})')
d1, d10 = tab.loc[1, 'calls_per_poor_mile'], tab.loc[10, 'calls_per_poor_mile']
log(f'D1 vs D10 calls per poor-mile: {d1:.1f} vs {d10:.1f} (ratio {d1/max(d10,1e-9):.2f}x)')
log('read: does the signal the government responds to come disproportionately')
log('from richer deciles? recorded in analysis/15 or 17.')

with open(OUT, 'w', encoding='utf-8') as fh:
    fh.write('\n'.join(lines) + '\n')
log(f'\nWROTE {OUT}')

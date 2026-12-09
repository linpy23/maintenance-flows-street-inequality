# -*- coding: utf-8 -*-
"""
NYC & PGH 311 call incidence by income decile (2026-10-27, deepening
item 4, remaining two cities).

Same design as sf_311_incidence.py: road-related 311 calls per mile of
poor pavement by network-defined block-group income deciles.

NYC: calls = the S5-filtered road set (nyc_311_decile.csv rows, 2022);
poor pavement = systemrating <= 5 (the strict failed tail; the
resurfacing trigger treats <= 7); exposure = miles of the latest-rated
segment table (oftcode-deduplicated) with rating <= 5, per decile.

PGH: calls = the S5-filtered road set (pgh_311_decile.csv rows,
2021-2023); poor pavement = PASER <= 5 (mid-scale or worse; PASER is
displayed x10 in the manuscript, so this is the analogue of PCI <= 50);
exposure = miles of pgh_pavementpublic rows with paser_score <= 5.

Decile boundaries come from each city's network income distribution
(qcut); calls are binned by the same boundaries (never deciled on the
call sample itself — SF lesson).
Output: data/processed/nyc_pgh_311_incidence_out.txt
"""
import numpy as np
import pandas as pd
import geopandas as gpd
from scipy.stats import spearmanr

PROJ = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))

OUT = f'{PROJ}/data/processed/nyc_pgh_311_incidence_out.txt'

lines = []
def log(s=''):
    print(s)
    lines.append(s)

acs = pd.read_csv(f'{PROJ}/data/raw/acs/acs_income_bg.csv', dtype={'GEO_ID': str})
inc = acs[['GEO_ID', 'B19013_001E']].rename(columns={'GEO_ID': 'GEOID',
                                                     'B19013_001E': 'bg_income'})
inc['bg_income'] = pd.to_numeric(inc['bg_income'], errors='coerce')
inc = inc[(inc.bg_income.notna()) & (inc.bg_income > 0)]

def decile_boundaries(net_inc):
    _, bins = pd.qcut(net_inc, 10, retbins=True, duplicates='drop')
    return bins

def bin_calls(calls_inc, bins):
    d = pd.cut(calls_inc, bins=bins, labels=False, include_lowest=True) + 1
    return d

def run_city(tag, call_csv, net, call_key):
    log('=' * 70)
    log(f'{tag}: 311 CALL INCIDENCE BY INCOME DECILE (per poor-mile)')
    log('=' * 70)
    calls = pd.read_csv(call_csv, low_memory=False)
    calls = calls[calls['GEOID'].notna()].copy()
    calls['GEOID'] = calls['GEOID'].astype(int).astype(str)
    calls = calls.merge(inc, on='GEOID', how='left')
    calls = calls[calls.bg_income.notna()].copy()
    log(f'calls with BG income: {len(calls)}')

    net = net.merge(inc, on='GEOID', how='left')
    net = net[net.bg_income.notna()].copy()
    log(f'network rows with income: {len(net)}; poor miles: '
        f'{net.loc[net.poor == 1, "len_m"].sum()/1609:.0f} of '
        f'{net.len_m.sum()/1609:.0f} total')

    bins = decile_boundaries(net['bg_income'])
    net['decile'] = bin_calls(net['bg_income'], bins)
    calls['decile'] = bin_calls(calls['bg_income'], bins)
    calls = calls[calls.decile.notna()]

    exp = net.groupby('decile').apply(
        lambda g: pd.Series({'poor_miles': g.loc[g.poor == 1, 'len_m'].sum() / 1609,
                             'tot_miles': g.len_m.sum() / 1609}),
        include_groups=False)
    cc = calls.groupby('decile').size().rename('calls')
    tab = pd.concat([cc, exp], axis=1)
    tab['calls_per_poor_mile'] = tab['calls'] / tab['poor_miles']
    tab['poor_share'] = tab['poor_miles'] / tab['poor_miles'].sum() * 100
    tab['call_share'] = tab['calls'] / tab['calls'].sum() * 100
    log(tab.round(2).to_string())
    r, p = spearmanr(tab.index, tab['calls_per_poor_mile'])
    log(f'decile Spearman: calls per poor-mile x decile: rho={r:+.3f} (p={p:.3f})')
    d1 = tab.loc[1, 'calls_per_poor_mile']; d10 = tab.loc[10, 'calls_per_poor_mile']
    log(f'D1 vs D10: {d1:.1f} vs {d10:.1f} (ratio {d1/max(d10,1e-9):.2f}x)')
    log('')

log('=' * 70)
log('NYC & PGH 311 INCIDENCE')
log('=' * 70)

# ---------------- NYC ----------------
rat = pd.read_csv(f'{PROJ}/data/raw/nyc/nyc_ratings.csv', low_memory=False)
rat['systemrating'] = pd.to_numeric(rat['systemrating'], errors='coerce')
rat = rat[(rat['systemrating'] > 0)]
rat = rat.sort_values('inspection').groupby('oftcode').tail(1).copy()
rat = rat.rename(columns={'oftcode': 'seg'})
rat['len_m'] = pd.to_numeric(rat['locationgeometry_stlength'], errors='coerce') * 0.3048
rat = rat.dropna(subset=['len_m'])
rat['poor'] = (rat['systemrating'] <= 5).astype(int)
bg36 = gpd.read_file(f'{PROJ}/data/raw/acs/tiger/tl_2022_36_bg.shp')
bg36 = bg36[bg36.GEOID.str.startswith(('36005', '36047', '36061', '36081', '36085'))].copy()
bgp36 = bg36[['GEOID', 'geometry']].to_crs(4326)
from shapely import wkt as swkt
from shapely.geometry import LineString, MultiLineString
cents = []
ok = []
for _, r in rat.iterrows():
    try:
        g = swkt.loads(r['the_geom'])
        if isinstance(g, (LineString, MultiLineString)) and g.length > 0:
            p = g.centroid
            ok.append((r['seg'], r['len_m'], r['poor'], p.x, p.y))
    except Exception:
        pass
net_nyc = pd.DataFrame(ok, columns=['seg', 'len_m', 'poor', 'lon', 'lat'])
pt = gpd.GeoDataFrame({'i': np.arange(len(net_nyc))},
                      geometry=gpd.points_from_xy(net_nyc['lon'].values,
                                                  net_nyc['lat'].values), crs=4326)
sj = pt.sjoin(bgp36, how='left', predicate='within')[['i', 'GEOID']]
net_nyc = net_nyc.copy()
net_nyc['i'] = np.arange(len(net_nyc))
net_nyc = net_nyc.merge(sj, on='i', how='left').drop(columns='i')
net_nyc = net_nyc[net_nyc['GEOID'].notna()]
net_nyc['GEOID'] = net_nyc['GEOID'].astype(int).astype(str)
run_city('NYC (2022; rating <= 5 poor)', f'{PROJ}/data/processed/nyc_311_decile.csv',
         net_nyc[['GEOID', 'len_m', 'poor']], 'seg')

# ---------------- PGH ----------------
pgh = pd.read_csv(f'{PROJ}/data/raw/pgh/pgh_pavementpublic.csv', low_memory=False)
pgh['paser_score'] = pd.to_numeric(pgh['paser_score'], errors='coerce')
pgh = pgh[(pgh['paser_score'] > 0)]
pgh['len_m'] = pd.to_numeric(pgh['Shape__Length'], errors='coerce') * 0.3048
pgh = pgh.dropna(subset=['len_m', 'geometry_wkt'])
pgh['poor'] = (pgh['paser_score'] <= 5).astype(int)
ok = []
for _, r in pgh.iterrows():
    try:
        g = swkt.loads(r['geometry_wkt'])
        if isinstance(g, (LineString, MultiLineString)) and g.length > 0:
            p = g.centroid
            ok.append((r['len_m'], r['poor'], p.x, p.y))
    except Exception:
        pass
net_pgh = pd.DataFrame(ok, columns=['len_m', 'poor', 'lon', 'lat'])
bg42 = gpd.read_file(f'{PROJ}/data/raw/acs/tiger/tl_2022_42_bg.shp')
bg42 = bg42[bg42.GEOID.str.startswith('42003')].copy()
bgp42 = bg42[['GEOID', 'geometry']].to_crs(4326)
pt = gpd.GeoDataFrame({'i': np.arange(len(net_pgh))},
                      geometry=gpd.points_from_xy(net_pgh['lon'].values,
                                                  net_pgh['lat'].values), crs=4326)
sj = pt.sjoin(bgp42, how='left', predicate='within')[['i', 'GEOID']]
net_pgh = net_pgh.copy()
net_pgh['i'] = np.arange(len(net_pgh))
net_pgh = net_pgh.merge(sj, on='i', how='left').drop(columns='i')
net_pgh = net_pgh[net_pgh['GEOID'].notna()]
net_pgh['GEOID'] = net_pgh['GEOID'].astype(int).astype(str)
run_city('PGH (2021-23; PASER <= 5 poor)', f'{PROJ}/data/processed/pgh_311_decile.csv',
         net_pgh[['GEOID', 'len_m', 'poor']], 'seg')

with open(OUT, 'w', encoding='utf-8') as fh:
    fh.write('\n'.join(lines) + '\n')
log(f'WROTE {OUT}')

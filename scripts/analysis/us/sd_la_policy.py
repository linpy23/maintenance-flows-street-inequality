# -*- coding: utf-8 -*-
"""
San Diego equity-policy (CP 800-14, 2022-12) vs Los Angeles (no equity policy)
control-city comparison — Priority B design.

Why B, not A (policy DID): LA has NO public second PCI snapshot and no numeric
PCI at all. The only public segment-level LA condition is the current StreetsLA
inventory PCI_STATUS (Good/Fair/Poor, 2026-06-01). The legacy numeric-PCI
Assessment service is dead and data.lacity.org d9rz-k88a requires login
(see data/raw/la/manifest.md). Therefore:

  B1. Allocation function: LA FY25-26 paving program (PPP) uptake by condition
      category vs SD FY2024-28 funded rate by 2023-PCI decile (inverted U,
      peak 8th decile 13.8%, worst decile 3.7% — analysis/09). Question: does a
      city with no equity factor allocate even more toward good-condition
      streets (extreme best-first)?
  B2. Income stratification: LA current condition (share Poor/Good) by ACS 2022
      BG income decile vs SD 2023 PCI level / dPCI by decile
      (data/processed/sandiego_income_v2_out.txt). Plus LA PPP rate by income
      decile vs SD flat 4.4-7.9%.

Caveats recorded in output (LA PCI_STATUS is post-treatment for completed
projects; scheduled subset n~50 is the pre-treatment view; AGE unaffected).

Inputs:
  data/raw/la/la_streets_inventory.geojson     (69,261 segments, WGS84)
  data/raw/la/la_ppp_fy2526_projects.csv       (2,179 projects, FY 25-26)
  data/raw/acs/acs_income_bg_losangeles.csv    (6,591 BG, LA County 06/037)
  data/raw/acs/tiger/tl_2022_06_bg.shp         (CA TIGER 2022 BG)
Output: data/processed/sd_la_policy_out.txt
"""
import csv
import json
import sys

import geopandas as gpd
import numpy as np
import pandas as pd
from scipy import stats

PROJ = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))

RAW_LA = f'{PROJ}/data/raw/la'
RAW_ACS = f'{PROJ}/data/raw/acs'
OUT = f'{PROJ}/data/processed/sd_la_policy_out.txt'

buf = []


def p(*args):
    line = ' '.join(str(a) for a in args)
    print(line)
    buf.append(line)


def hr(title=None):
    p('=' * 78)
    if title:
        p(title)
        p('=' * 78)


def spearman(x, y, label):
    rho, pv = stats.spearmanr(x, y, nan_policy='omit')
    p(f'Spearman {label}: rho={rho:+.4f}, p={pv:.3g}, n={len(x)}')
    return rho, pv


def main():
    # ---------------- load ----------------
    p('LA inventory geojson:', f'{RAW_LA}/la_streets_inventory.geojson')
    gdf = gpd.read_file(f'{RAW_LA}/la_streets_inventory.geojson')
    p('segments loaded:', len(gdf), '| crs:', gdf.crs)
    p('PCI_STATUS counts:'); p(gdf['PCI_STATUS'].value_counts(dropna=False).to_string())

    ppp = pd.read_csv(f'{RAW_LA}/la_ppp_fy2526_projects.csv')
    p('PPP rows:', len(ppp))

    acs = pd.read_csv(f'{RAW_ACS}/acs_income_bg_losangeles.csv', dtype={'GEO_ID': str})
    p('ACS LA County BG rows:', len(acs))

    # ---------------- B1: allocation by condition ----------------
    hr('B1. LA ALLOCATION FUNCTION: FY25-26 program uptake by condition')
    inv = gdf[['SECT_ID', 'PCI_STATUS', 'AGE', 'CL_MILES', 'ST_NAME']].copy()
    inv['sect'] = inv['SECT_ID'].astype(str).str.strip().str.zfill(7)
    ppp = ppp.copy()
    ppp['sect'] = ppp['SECT_ID'].astype(str).str.strip().str.zfill(7)

    ppp['is_completed'] = ppp['STATUS'].astype(str).str.upper().str.startswith('COMPLETED')
    p('PPP by status: completed={}, not-completed={}'.format(
        ppp['is_completed'].sum(), (~ppp['is_completed']).sum()))
    p('PPP WORKTYPE:', dict(ppp['WORKTYPE'].value_counts()))
    p('PPP FUNDING:', dict(ppp['FUNDING'].value_counts()))

    joined = ppp.merge(inv[['sect', 'PCI_STATUS', 'AGE', 'CL_MILES']], on='sect', how='left')
    n_match = joined['PCI_STATUS'].notna().sum()
    p(f'PPP rows joined to inventory on SECT_ID: {n_match}/{len(ppp)} '
      f'({n_match/len(ppp)*100:.1f}%); unmatched {len(ppp)-n_match}')
    p('unmatched SECT_IDs (sample):', list(ppp.loc[~ppp["sect"].isin(inv["sect"]), "sect"].head(10)))

    pop = inv['PCI_STATUS'].value_counts(dropna=True)
    p('\nPopulation condition shares (all 69,261 segments):')
    p((pop / pop.sum() * 100).round(2).to_string())

    for label, sub in [('ALL 2,179 PPP rows', joined),
                       ('COMPLETED only (post-treatment PCI_STATUS caveat)',
                        joined[joined['is_completed']]),
                       ('NOT-COMPLETED (scheduled; pre-treatment)',
                        joined[~joined['is_completed']])]:
        p(f'\n--- {label} ---')
        if len(sub) == 0:
            p('  (empty)')
            continue
        st = sub['PCI_STATUS'].value_counts(dropna=True)
        sh = st / st.sum() * 100
        rate = pd.Series({k: 100 * v / pop.get(k, np.nan) for k, v in st.items()})
        tbl = pd.DataFrame({'n': st, 'share_pct': sh.round(2),
                            'uptake_rate_pct': rate.round(2)})
        p(tbl.to_string())
        # chi2: distribution of treated vs population
        obs = np.array([st.get(k, 0) for k in ['Good', 'Fair', 'Poor']])
        exp = pop.reindex(['Good', 'Fair', 'Poor']).fillna(0).values
        exp = exp / exp.sum() * obs.sum()
        chi2res = stats.chisquare(obs, exp)
        p(f'chi2 (Good/Fair/Poor vs population, df=2): '
          f'chi2={chi2res.statistic:.1f}, p={chi2res.pvalue:.3g}')

    p('\nAGE (years since construction) PPP vs population:')
    for lab, sub in [('all segments', inv), ('PPP (matched)', joined[joined['PCI_STATUS'].notna()]),
                     ('PPP not-completed', joined[(~joined['is_completed']) & joined['PCI_STATUS'].notna()])]:
        p(f'  {lab:25s} n={sub["AGE"].notna().sum():6d} median={sub["AGE"].median():6.1f} '
          f'mean={sub["AGE"].mean():6.1f}')

    # ---------------- spatial join to TIGER BG + ACS income ----------------
    hr('SPATIAL JOIN: segments -> TIGER 2022 BG (LA County 037) -> ACS income')
    tiger = gpd.read_file(f'{RAW_ACS}/tiger/tl_2022_06_bg.shp')
    tiger = tiger[tiger['COUNTYFP'] == '037'].copy()
    p('TIGER BGs in 06037:', len(tiger))

    n_null_geom = gdf.geometry.isna().sum()
    p(f'segments with NULL geometry (dropped from spatial join): {n_null_geom}')
    gdf = gdf[gdf.geometry.notna()].copy()
    gdf_c = gdf.copy()
    gdf_c['geometry'] = gdf_c.geometry.centroid
    gj = gpd.sjoin(gdf_c.to_crs(4269), tiger[['GEOID', 'geometry']].to_crs(4269),
                   how='left', predicate='within')
    n_assigned = gj['GEOID'].notna().sum()
    p(f'segments assigned to a BG: {n_assigned}/{len(gdf)} '
      f'({n_assigned/len(gdf)*100:.2f}%)')

    acs_i = acs[['GEO_ID', 'B19013_001E']].rename(columns={'GEO_ID': 'GEOID'})
    gj = gj.merge(acs_i, on='GEOID', how='left')
    inc = pd.to_numeric(gj['B19013_001E'], errors='coerce')
    sentinel = inc == -666666666
    p(f'segments with income sentinel -666666666: {sentinel.sum()}; '
      f'topcode 250001 kept (n={(inc == 250001).sum()})')

    ok = inc.notna() & ~sentinel & gj['PCI_STATUS'].notna()
    seg = gj.loc[ok, ['PCI_STATUS', 'AGE', 'SECT_ID']].copy()
    seg['income'] = inc[ok].values
    seg['poor'] = (seg['PCI_STATUS'] == 'Poor').astype(int)
    seg['good'] = (seg['PCI_STATUS'] == 'Good').astype(int)
    p(f'segments for income analysis (income + PCI_STATUS): {len(seg)}')

    # PPP rate by income decile: merge PPP flag
    seg['in_ppp'] = seg['SECT_ID'].astype(str).str.strip().str.zfill(7).isin(
        set(ppp['sect'])).astype(int)

    # ---------------- B2a: condition by income decile ----------------
    hr('B2a. LA CONDITION X INCOME DECILE (1 = poorest, segment-count deciles)')
    seg['decile'] = pd.qcut(seg['income'], 10, labels=False, duplicates='drop') + 1
    g = seg.groupby('decile').agg(
        n_segments=('income', 'size'), income_min=('income', 'min'),
        income_mean=('income', 'mean'), income_max=('income', 'max'),
        pct_poor=('poor', 'mean'), pct_good=('good', 'mean'),
        pct_fair=('PCI_STATUS', lambda s: (s == 'Fair').mean()),
        age_median=('AGE', 'median'),
        ppp_rate=('in_ppp', 'mean'))
    p(g.round(4).to_string())
    dec = g.index.values
    rho, pv = stats.spearmanr(dec, g['pct_poor'])
    p(f'Spearman decile# x pct_poor: rho={rho:+.4f}, p={pv:.3g}')
    rho, pv = stats.spearmanr(dec, g['pct_good'])
    p(f'Spearman decile# x pct_good: rho={rho:+.4f}, p={pv:.3g}')
    rho, pv = stats.spearmanr(dec, g['ppp_rate'])
    p(f'Spearman decile# x PPP rate: rho={rho:+.4f}, p={pv:.3g}')
    rho, pv = stats.spearmanr(seg['income'], seg['poor'])
    p(f'Spearman segment-level income x poor(0/1): rho={rho:+.4f}, p={pv:.3g}, n={len(seg)}')
    rho, pv = stats.spearmanr(seg['income'], seg['in_ppp'])
    p(f'Spearman segment-level income x in_ppp(0/1): rho={rho:+.4f}, p={pv:.3g}, n={len(seg)}')

    # BG-level
    seg['GEOID'] = gj.loc[ok, 'GEOID'].values
    bga = seg.groupby('GEOID').agg(n=('income', 'size'), income=('income', 'mean'),
                                   pct_poor=('poor', 'mean'), pct_good=('good', 'mean'),
                                   ppp_rate=('in_ppp', 'mean'))
    p(f'\nBG-level: BGs with >=1 seg {len(bga)}; >=10 seg {(bga["n"] >= 10).sum()}')
    for label, sub in [('all BGs', bga), ('BGs >=10 segs', bga[bga['n'] >= 10])]:
        r1, p1 = stats.spearmanr(sub['income'], sub['pct_poor'])
        r2, p2 = stats.spearmanr(sub['income'], sub['pct_good'])
        r3, p3 = stats.spearmanr(sub['income'], sub['ppp_rate'])
        p(f'  {label:14s} n={len(sub):5d} income x pct_poor: rho={r1:+.4f} p={p1:.3g} | '
          f'income x pct_good: rho={r2:+.4f} p={p2:.3g} | income x ppp_rate: rho={r3:+.4f} p={p3:.3g}')

    # ---------------- B1x: PPP rate x condition x income (like SD tercile table) ----------------
    hr('B1x. LA PPP UPTAKE RATE BY PCI_STATUS X INCOME DECILE '
       '(analogue of SD funded rate x decile x PCI23 tercile)')
    piv = seg.pivot_table(index='decile', columns='PCI_STATUS', values='in_ppp',
                          aggfunc='mean') * 100
    piv['all'] = seg.groupby('decile')['in_ppp'].mean().values * 100
    p(piv.round(2).to_string())
    p(f'overall PPP uptake rate (income-analysis set): {seg["in_ppp"].mean()*100:.2f}%')

    # ---------------- SD-side parallel computed from raw SD plan ----------------
    hr('SD-SIDE PARALLEL (computed here from data/raw/sandiego/street_paving_plan_datasd.csv)')
    sdplan = pd.read_csv(f'{PROJ}/data/raw/sandiego/street_paving_plan_datasd.csv')
    sdplan['funded'] = (sdplan['status_of_funding'].astype(str).str.strip() == 'Funded')
    sd_ok = sdplan[sdplan['pci_score_2023'].notna()].copy()
    p(f'SD plan rows: {len(sdplan)}; with 2023 PCI: {len(sd_ok)}; funded (among PCI rows): {sd_ok["funded"].sum()}')
    sd_ok['terc'] = pd.qcut(sd_ok['pci_score_2023'], 3, labels=['poor', 'mid', 'good'])
    st_terc = sd_ok.groupby('terc', observed=True).agg(
        n=('funded', 'size'), funded_n=('funded', 'sum'),
        funded_rate_pct=('funded', lambda s: s.mean() * 100),
        pci_mean=('pci_score_2023', 'mean'))
    p(st_terc.round(2).to_string())
    p(f'SD overall funded rate (PCI rows): {sd_ok["funded"].mean()*100:.2f}%')
    p(f'SD funded PCI mean {sd_ok.loc[sd_ok["funded"], "pci_score_2023"].mean():.1f} '
      f'vs unfunded {sd_ok.loc[~sd_ok["funded"], "pci_score_2023"].mean():.1f}')
    # deciles for reference
    sd_ok['dec'] = pd.qcut(sd_ok['pci_score_2023'], 10, labels=False) + 1
    sd_dec = sd_ok.groupby('dec').agg(funded_rate_pct=('funded', lambda s: s.mean() * 100))
    p('SD funded rate by 2023-PCI decile:'); p(sd_dec.round(2).to_string())

    # ---------------- comparison table vs SD ----------------
    hr('REFERENCE: SAN DIEGO (from analysis/09 + sandiego_income_v2_out.txt)')
    p('SD funded rate x 2023-PCI decile (FY2024-28 plan): d1=3.7% d5=6.5% '
      'd8=13.8%(peak) d10=2.4%; overall 6.4%; funded PCI mean 72.1 vs unfunded 65.8')
    p('SD funded rate x income decile: 4.4-7.9%, peak d5 7.86%; decile Spearman '
      'rho=-0.103 p=0.78 (flat)')
    p('SD pci23_mean x income decile: 60.32 (d1) -> 75.07 (d10); '
      'dPCI16->23: -9.07 (d1) vs -5.04 (d10); decile x dPCI Spearman rho=+0.709 p=0.022')
    p('SD BG-level (n=917): income x mean dPCI rho=+0.161 p=1.0e-06')

    hr('DONE')
    with open(OUT, 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(buf) + '\n')
    print(f'WROTE {OUT}')


if __name__ == '__main__':
    main()

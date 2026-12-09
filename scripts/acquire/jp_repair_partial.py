# -*- coding: utf-8 -*-
"""
Japan repair-flow partial correlations (2026-10-27, deepening tier 1, item 3).

The published anti-need result (commencement x initial poor_share,
rho = -0.310, p = 0.034) is flagged as partly mechanical: the A count
(denominator) and the poor_share (III/IV count) share the same judged
facilities. This script:
  a. reproduces the simple Spearmans (commencement x income;
     commencement x poor_share)
  b. computes rank-based partial correlations (net of poor_share and
     net of income) to separate the mechanical component from any
     genuine anti-need / income component
  c. quantifies the mechanical channel: Spearman(A count, poor_share)
Output: data/processed/jp_repair_partial_out.txt
"""
import numpy as np
import pandas as pd
from scipy.stats import spearmanr, rankdata

PROJ = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))

OUT = f'{PROJ}/data/processed/jp_repair_partial_out.txt'

lines = []
def log(s=''):
    print(s)
    lines.append(s)

def partial_spearman(x, y, z):
    """Rank-based partial Spearman: corr(resid(rank x ~ rank z), resid(rank y ~ rank z))."""
    rx, ry, rz = rankdata(x), rankdata(y), rankdata(z)
    b1 = np.polyfit(rz, rx, 1)
    b2 = np.polyfit(rz, ry, 1)
    ex = rx - np.polyval(b1, rz)
    ey = ry - np.polyval(b2, rz)
    r, p = spearmanr(ex, ey)
    return r, p

rep = pd.read_csv(f'{PROJ}/data/processed/jp_ken_repair.csv')
inc = pd.read_csv(f'{PROJ}/data/processed/jp_income.csv')
agg = pd.read_csv(f'{PROJ}/data/processed/jp_agg_parsed.csv')

log('=' * 70)
log('JAPAN REPAIR-FLOW PARTIAL CORRELATIONS')
log('=' * 70)

# second-round commencement (BA = B/A) for bridges, r05 — the S16 caliber
r05 = rep[(rep['report'] == 'r05') & (rep['fac'] == '橋梁') &
          (rep['prefecture'] != '合計')].copy()
r05['comm'] = r05['2巡目_B'] / r05['2巡目_A']

# poor_share r05 from jp_agg_parsed (grp 'c' = local-public-body, c1-2 tables)
c = agg[(agg['grp'] == 'c') & (agg['fac'] == '橋梁') &
        (agg['prefecture'] != '合計')].copy()
c['poor_share'] = (c['III'] + c['IV']) / c['total']
ps = c[c['report'] == 'r05'][['prefecture', 'poor_share']]

inc23 = inc[inc['fy'] == 2023][['prefecture', 'income_pc']]

m = r05[['prefecture', 'comm']].merge(ps, on='prefecture').merge(
    inc23, on='prefecture')
m = m.dropna(subset=['comm', 'poor_share', 'income_pc'])
log(f'n = {len(m)} prefectures (expect 47)')

log('\n[a] simple Spearmans (reproduce published):')
r, p = spearmanr(m['comm'], m['income_pc'])
log(f'  comm(2巡目_BA) x income (r05): rho={r:+.3f}, p={p:.3f}  (published -0.144, p=0.334)')
r, p = spearmanr(m['comm'], m['poor_share'])
log(f'  comm(2巡目_BA) x poor_share (r05): rho={r:+.3f}, p={p:.3f}  (published -0.310, p=0.034)')

log('\n[b] partial Spearmans (rank-based):')
r, p = partial_spearman(m['comm'], m['income_pc'], m['poor_share'])
log(f'  comm x income | poor_share: partial rho={r:+.3f}, p={p:.3f}')
r, p = partial_spearman(m['comm'], m['poor_share'], m['income_pc'])
log(f'  comm x poor_share | income: partial rho={r:+.3f}, p={p:.3f}')

log('\n[c] mechanical channel:')
c5 = agg[(agg['grp'] == 'c') & (agg['fac'] == '橋梁') & (agg['report'] == 'r05') &
         (agg['prefecture'] != '合計')]
jud = c5[c5['total'].notna()][['prefecture', 'total']]
ins = c5[c5['inspected'].notna()][['prefecture', 'inspected']]
mm = m.merge(jud, on='prefecture').merge(ins, on='prefecture')
r, p = spearmanr(mm['inspected'], mm['poor_share'])
log(f'  Spearman(second-round inspected count, poor_share): rho={r:+.3f}, p={p:.3g}  '
    f'(inspection intensity vs need)')
r, p = spearmanr(mm['total'], mm['poor_share'])
log(f'  Spearman(judged total, poor_share): rho={r:+.3f}, p={p:.3g}  '
    f'(the mechanical denominator overlap)')

with open(OUT, 'w', encoding='utf-8') as fh:
    fh.write('\n'.join(lines) + '\n')
log(f'\nWROTE {OUT}')

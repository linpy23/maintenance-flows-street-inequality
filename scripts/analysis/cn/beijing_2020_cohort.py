# -*- coding: utf-8 -*-
"""
Beijing 2020 acceptance cohort quasi-experiment (2026-10-27, deepening
tier 2, item 6).

Question: the "administrative floor" claim is descriptive (threshold
mechanism + 2025 churn). The 2020 second-batch acceptance list (1,331
lanes remediated and accepted in 2020) is a pre-existing treatment
roster: if the 2020 remediation durably lifted condition, 2020-accepted
lanes should demote LESS in 2021-2025 than comparable never-accepted
lanes. Contrast: lanes ever listed (2020 acceptance ∪ 2021-2025
demotions) — treated = accepted 2020; control = never accepted, appeared
in a 2021-2025 demotion list. Outcome: any demotion 2021-2024 and in
2025; demotion counts; churn-panel membership.
Name key: district + lane name, normalized (churn script convention).
Output: data/processed/beijing_2020_cohort_out.txt
"""
import re
import pandas as pd

PROJ = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))

OUT = f'{PROJ}/data/processed/beijing_2020_cohort_out.txt'
RAW = f'{PROJ}/data/raw/cn/beijing_hutong'

lines = []
def log(s=''):
    print(s)
    lines.append(s)

def norm_name(s):
    s = str(s).strip().replace("\u3000", " ")
    s = s.replace("（", "(").replace("）", ")")
    s = re.sub(r"\s+", "", s)
    out = []
    for ch in s:
        o = ord(ch)
        if 0xFF01 <= o <= 0xFF5E:
            ch = chr(o - 0xFEE0)
        out.append(ch)
    return "".join(out)

def key(row, dist_col):
    return norm_name(row[dist_col]) + '|' + norm_name(row['街道名'])

log('=' * 70)
log('BEIJING 2020 ACCEPTANCE COHORT x 2021-2025 DEMOTIONS')
log('=' * 70)

acc = pd.read_csv(f'{RAW}/beijing_2020_batch2_acceptance.csv', encoding='utf-8-sig')
d24 = pd.read_csv(f'{RAW}/beijing_2021_2024_jiangdang.csv', encoding='utf-8-sig')
d25 = pd.read_csv(f'{RAW}/beijing_2025_q1_q2_q3_jiangdang.csv', encoding='utf-8-sig')

acc['key'] = acc.apply(key, axis=1, dist_col='所属区')
d24['key'] = d24.apply(key, axis=1, dist_col='区')
d25['key'] = d25.apply(key, axis=1, dist_col='区')
log(f'2020 acceptance lanes: {acc.key.nunique()} (rows {len(acc)})')
log(f'2021-2024 demotion events: {len(d24)}; unique lanes: {d24.key.nunique()}')
log(f'2025 demotion events: {len(d25)}; unique lanes: {d25.key.nunique()}')

acc_set = set(acc.key)
d24_set = set(d24.key)
d25_set = set(d25.key)
ever = acc_set | d24_set | d25_set
log(f'union universe (ever listed): {len(ever)}')

treated = acc_set
control = ever - acc_set          # never accepted in 2020, listed 2021-2025
log(f'treated (2020 accepted): {len(treated)}; control (listed, never accepted): {len(control)}')

def rate(set_a, set_b):
    if len(set_a) == 0:
        return float('nan')
    return len(set_a & set_b) / len(set_a)

log('\n--- demotion rates ---')
t_d24 = rate(treated, d24_set)
c_d24 = rate(control, d24_set)
t_d25 = rate(treated, d25_set)
c_d25 = rate(control, d25_set)
t_any = rate(treated, d24_set | d25_set)
c_any = rate(control, d24_set | d25_set)
log(f'2021-2024 demotion: treated {t_d24*100:.1f}% ({len(treated & d24_set)}/{len(treated)})  '
    f'vs control {c_d24*100:.1f}% ({len(control & d24_set)}/{len(control)})')
log(f'2025 demotion:     treated {t_d25*100:.1f}% ({len(treated & d25_set)}/{len(treated)})  '
    f'vs control {c_d25*100:.1f}% ({len(control & d25_set)}/{len(control)})')
log(f'any 2021-2025:     treated {t_any*100:.1f}%  vs control {c_any*100:.1f}%')

# Fisher-style exact comparison (hypergeometric)
from scipy.stats import fisher_exact
def fe(a, b, c, d):
    return fisher_exact([[a, b], [c, d]], alternative='less')

log('\n--- exact tests (one-sided: treated demotes less) ---')
for tag, a, b, c, d in [('2021-2024', len(treated & d24_set), len(treated - d24_set),
                         len(control & d24_set), len(control - d24_set)),
                        ('2025', len(treated & d25_set), len(treated - d25_set),
                         len(control & d25_set), len(control - d25_set)),
                        ('any', len(treated & (d24_set | d25_set)),
                         len(treated - (d24_set | d25_set)),
                         len(control & (d24_set | d25_set)),
                         len(control - (d24_set | d25_set)))]:
    odds, p = fe(a, b, c, d)
    log(f'  {tag}: treated {a}/{a+b}, control {c}/{c+d}; OR={odds:.2f}, p={p:.4f}')

# demotion counts per lane (2021-2025)
cnt = pd.concat([d24[['key']], d25[['key']]]).groupby('key').size()
t_counts = cnt[cnt.index.isin(treated)]
c_counts = cnt[cnt.index.isin(control)]
log(f'\n--- demotion counts per listed lane ---')
log(f'  treated: mean {t_counts.mean():.2f} (n={len(t_counts)}); '
    f'control: mean {c_counts.mean():.2f} (n={len(c_counts)})')

# 2025 score comparison among 2025-demoted lanes (did 2020 remediation
# leave treated lanes in better marginal condition?)
d25['score'] = pd.to_numeric(d25['检查得分(十无)'], errors='coerce')
t_s = d25[d25.key.isin(treated)]['score'].dropna()
c_s = d25[d25.key.isin(control)]['score'].dropna()
log(f'\n--- 2025 demotion scores: treated n={len(t_s)} mean={t_s.mean():.1f}  '
    f'vs control n={len(c_s)} mean={c_s.mean():.1f}')

with open(OUT, 'w', encoding='utf-8') as fh:
    fh.write('\n'.join(lines) + '\n')
log(f'\nWROTE {OUT}')

#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
counterfactual_sf.py — SF counterfactual machine (Paper 18 flagship upgrade, core task)

Four steps on data/raw/sf/sf_pci_history.csv:
  Step 1  Pre-treatment PCI event linkage (adversarial re-estimate of the "82-95th pct" claim)
  Step 2  PCI-band deterioration transition matrices (10-pt bands) from consecutive survey pairs
  Step 3  Allocation function: logit(treatment ~ pre-PCI percentile + C(functional_class))
  Step 4  Counterfactual simulation 1994-2025, four allocation rules, Gini trajectories,
          headline = Gini(current) - Gini(worst-first) at 2025 and its share of
          Gini(current) - Gini(random); validation vs observed Gini series.

Simulation transition: expected-value propagation with band-conditional gross loss.
Shape of the loss curve is estimated from the panel (trimmed mean of dPCI, modern pairs);
LEVEL is calibrated so the current-rule simulation reproduces the observed 1994->2025
change in citywide mean PCI (raw pair-based levels conflate decay with unlogged
maintenance and spurious-low records). Uncalibrated run reported as sensitivity.

Outputs:
  data/processed/counterfactual_out.txt          (all tables and trajectories)
  data/processed/sf_treatment_preevent.csv       (Step-1 event-level table)
"""
import os
import numpy as np
import pandas as pd
import statsmodels.api as sm

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(BASE, 'data', 'raw', 'sf', 'sf_pci_history.csv')
OUT_TXT = os.path.join(BASE, 'data', 'processed', 'counterfactual_out.txt')
EVENT_CSV = os.path.join(BASE, 'data', 'processed', 'sf_treatment_preevent.csv')
FINAL_CSV = os.path.join(BASE, 'data', 'processed', 'machine_final_pci_current.csv')
GINI_OBS = os.path.join(BASE, 'data', 'processed', 'sf_gini_series_definitive.csv')

BAND_EDGES = ['0-9', '10-19', '20-29', '30-39', '40-49', '50-59',
              '60-69', '70-79', '80-89', '90-100']
CLASSES = ['Residential', 'Arterial', 'Collector', 'Unknown']
RNG_SEEDS = [42, 7, 2025]
MIN_N_CLASS_BAND = 50          # fall back to pooled band estimate below this


def gini_coef(x):
    x = np.asarray(x, dtype=float)
    if len(x) < 2 or x.sum() <= 0:
        return np.nan
    xs = np.sort(x)
    n = len(xs)
    return (2.0 * np.dot(np.arange(1, n + 1), xs) - (n + 1) * xs.sum()) / (n * xs.sum())


def band_of(pci):
    return np.minimum(np.asarray(pci, dtype=int) // 10, 9)


def pct_vec(pci):
    srt = np.sort(pci)
    idx = np.searchsorted(srt, pci, side='left')
    return idx / len(pci) * 100.0


def pct_of(vals, x):
    return float((np.asarray(vals) < x).mean()) * 100.0


def load_data():
    df = pd.read_csv(RAW, low_memory=False)
    df['date'] = pd.to_datetime(df['pci_change_date'], errors='coerce')
    df = df.dropna(subset=['date'])
    df['year'] = df['date'].dt.year
    df['class'] = df['functional_class'].fillna('Unknown')
    sv = df[(df['treatment_or_survey'] == 'Survey') & (df['pci_score'] > 0)].copy()
    tr = df[df['treatment_or_survey'] == 'Treatment'].copy()
    return df, sv, tr


# ---------------------------------------------------------------- Step 1
def step1(sv, tr):
    svs = sv[['cnn', 'date', 'pci_score']].sort_values('date')
    trs = tr[['cnn', 'date', 'class']].sort_values('date')
    m = pd.merge_asof(trs,
                      svs.rename(columns={'date': 'sdate', 'pci_score': 'spci'}).sort_values('sdate'),
                      left_on='date', right_on='sdate', by='cnn',
                      direction='backward', allow_exact_matches=False)
    m['gap_days'] = (m['date'] - m['sdate']).dt.days
    m['year'] = m['date'].dt.year
    linked = m[m['spci'].notna()].copy()
    # wave-prior: latest survey at least 250 days before treatment (regular annual wave)
    trs2 = trs.copy()
    trs2['date_m250'] = trs2['date'] - pd.Timedelta(days=250)
    m2 = pd.merge_asof(trs2.sort_values('date_m250'),
                       svs.rename(columns={'date': 'sdate', 'pci_score': 'spci'}).sort_values('sdate'),
                       left_on='date_m250', right_on='sdate', by='cnn',
                       direction='backward', allow_exact_matches=True)
    wmap = m2.set_index(['cnn', 'date'])['spci'].to_dict()
    linked['wave_pci'] = [wmap.get((c, d), np.nan) for c, d in zip(linked['cnn'], linked['date'])]
    linked['wave_pci'] = linked['wave_pci'].fillna(linked['spci'])
    sv_by_year = {y: g['pci_score'].values for y, g in sv.groupby('year')}
    pre_pct, refn, pre_pct_svyear = [], [], []
    for y, sy, spci in zip(linked['year'], linked['sdate'].dt.year, linked['spci']):
        vals = sv_by_year.get(y)
        pre_pct.append(pct_of(vals, spci) if vals is not None and len(vals) else np.nan)
        refn.append(len(vals) if vals is not None else np.nan)
        vals2 = sv_by_year.get(sy)
        pre_pct_svyear.append(pct_of(vals2, spci) if vals2 is not None and len(vals2) else np.nan)
    linked['pre_pct'] = pre_pct
    linked['ref_n'] = refn
    linked['pre_pct_svyear'] = pre_pct_svyear
    return linked.dropna(subset=['pre_pct'])


# ---------------------------------------------------------------- Step 2
def make_pairs(sv, tr):
    sv2 = sv.sort_values(['cnn', 'date'])
    sv2['prev_date'] = sv2.groupby('cnn')['date'].shift(1)
    sv2['prev_pci'] = sv2.groupby('cnn')['pci_score'].shift(1)
    sv2['gap_days'] = (sv2['date'] - sv2['prev_date']).dt.days
    pairs = sv2[(sv2['gap_days'] >= 300) & (sv2['gap_days'] <= 430)].dropna(subset=['prev_pci']).copy()
    trs = tr[['cnn', 'date']].sort_values('date').rename(columns={'date': 'td'})
    mg = pd.merge_asof(pairs.sort_values('prev_date').rename(columns={'date': 'd2'}),
                       trs, left_on='prev_date', right_on='td', by='cnn',
                       direction='forward', allow_exact_matches=True)
    mg['between'] = (mg['td'] <= mg['d2']) & (mg['td'] > mg['prev_date'])
    clean = mg[~mg['between']].copy()
    clean['d'] = clean['pci_score'] - clean['prev_pci']
    clean['band'] = band_of(clean['prev_pci'])
    return clean


def band_matrix(pairs):
    M = np.zeros((10, 10))
    n = np.zeros(10)
    for b in range(10):
        g = pairs[pairs['band'] == b]
        n[b] = len(g)
        if len(g):
            vc = g['next_band'].value_counts(normalize=True)
            for j, p in vc.items():
                M[int(b), int(j)] = p
    return M, n


def implied_loss(M, band_centers):
    out = np.zeros(10)
    for b in range(10):
        out[b] = band_centers[b] - float(M[b] @ band_centers)
    return out


def main():
    df, sv, tr = load_data()
    out = []

    def P(*args):
        out.append(' '.join(str(a) for a in args))

    # ================= STEP 1 =================
    linked = step1(sv, tr)
    tr10 = tr[(tr['year'] >= 2010) & (tr['year'] <= 2025)].copy()
    sv_by_year = {y: g['pci_score'].values for y, g in sv.groupby('year')}
    tr10['pct_own'] = [pct_of(sv_by_year[y], v) if y in sv_by_year else np.nan
                       for y, v in zip(tr10['year'], tr10['pci_score'])]
    tr10 = tr10.dropna(subset=['pct_own'])
    linked10 = linked[(linked['year'] >= 2010) & (linked['year'] <= 2025)]

    P('=' * 72)
    P('STEP 1  PRE-TREATMENT PCI EVENT LINKAGE (adversarial re-estimate)')
    P('=' * 72)
    P(f'treatment rows (dates parsed): {len(tr)};  with prior survey on same cnn: '
      f'{len(linked)} ({len(linked)/len(tr)*100:.1f}%)')
    P(f'pre-survey -> treatment gap (days): median {linked["gap_days"].median():.0f}, '
      f'IQR [{linked["gap_days"].quantile(.25):.0f}, {linked["gap_days"].quantile(.75):.0f}], '
      f'share <=365d: {(linked["gap_days"]<=365).mean()*100:.1f}%')
    P('')
    P('OLD claim (treatment-row own PCI, 2010-2025): '
      f'mean pct {tr10["pct_own"].mean():.1f}, median {tr10["pct_own"].median():.1f}  (n={len(tr10)})')
    P('NEW estimate (most recent PRIOR survey PCI, 2010-2025): '
      f'mean pct {linked10["pre_pct"].mean():.1f}, median {linked10["pre_pct"].median():.1f}  (n={len(linked10)})')
    P(f'NEW pre-PCI value distribution (2010-2025): mean {linked10["spci"].mean():.1f}, '
      f'median {linked10["spci"].median():.1f}, IQR [{linked10["spci"].quantile(.25):.0f}, '
      f'{linked10["spci"].quantile(.75):.0f}]  (citywide survey mean PCI = {sv["pci_score"].mean():.1f})')
    P(f'robustness: percentile computed in the PRIOR SURVEY year distribution instead: '
      f'mean {linked10["pre_pct_svyear"].mean():.1f}, median {linked10["pre_pct_svyear"].median():.1f}')
    P('')
    P('NEW percentile by gap bucket (2010-2025): trigger/inspection vs regular-wave priors')
    for lo, hi in [(0, 90), (90, 250), (250, 430), (430, 10 ** 9)]:
        g = linked10[(linked10['gap_days'] >= lo) & (linked10['gap_days'] < hi)]
        lbl = f'{lo:>4d}-{hi if hi < 1e8 else "inf"}' + 'd'
        P(f'  gap {lbl:>10s}: n={len(g):>5d}  '
          f'pre_pct mean {g["pre_pct"].mean():.1f}  pre_pci mean {g["spci"].mean():.1f}')
    P('')
    P('NEW percentile by treatment year (2015-2025):')
    for y, g in linked10[linked10['year'] >= 2015].groupby('year'):
        P(f'  {int(y)}: mean {g["pre_pct"].mean():.1f}  median {g["pre_pct"].median():.1f}  (n={len(g)})')
    P('')
    P('OLD percentile by year (2015-2025) for comparison:')
    for y, g in tr10[tr10['year'] >= 2015].groupby('year'):
        P(f'  {int(y)}: mean {g["pct_own"].mean():.1f}  median {g["pct_own"].median():.1f}  (n={len(g)})')
    P('')
    P('NEW percentile by functional class (2010-2025):')
    for cl, g in linked10.groupby('class'):
        P(f'  {cl:>12s}: mean {g["pre_pct"].mean():.1f}  median {g["pre_pct"].median():.1f}  n={len(g)}')
    P('')

    ev = linked.merge(tr.drop_duplicates(['cnn', 'date'])[['cnn', 'date', 'functional_class', 'pci_score']]
                      .rename(columns={'pci_score': 'treat_row_pci'}),
                      on=['cnn', 'date'], how='left')
    ev = ev.rename(columns={'spci': 'pre_pci', 'sdate': 'pre_survey_date'})
    ev.to_csv(EVENT_CSV, index=False)
    P(f'event-level table saved: {os.path.basename(EVENT_CSV)} (n={len(ev)})')
    P('')

    # ================= STEP 2 =================
    pairs = make_pairs(sv, tr)
    pairs['next_band'] = band_of(pairs['pci_score'])
    centers = np.array([4.5, 14.5, 24.5, 34.5, 44.5, 54.5, 64.5, 74.5, 84.5, 95.0])

    P('=' * 72)
    P('STEP 2  DETERIORATION TRANSITION MATRICES (10-pt bands, annual pairs 300-430d,')
    P('        no Treatment row between surveys)')
    P('=' * 72)
    P(f'annual survey pairs: {len(pairs)}')
    P(f'mean net dPCI (all pairs): {pairs["d"].mean():+.3f} pts/yr  '
      f'(citywide observed net = 0.65-0.80 pts/yr for comparison)')
    P('')

    M_raw, n_raw = band_matrix(pairs)
    P('RAW annual transition matrix (pooled; rows=start band, cols=next band):')
    hdr = '       ' + ' '.join(f'{c:>7s}' for c in BAND_EDGES)
    P(hdr)
    for b in range(10):
        P(f'{BAND_EDGES[b]:>6s} | ' + ' '.join(f'{M_raw[b, j]:7.3f}' for j in range(10)) + f'   n={int(n_raw[b])}')
    loss_raw = implied_loss(M_raw, centers)
    w = n_raw / n_raw.sum()
    P('')
    P('raw-matrix implied mean loss/yr by start band: ' +
      ' '.join(f'{b}:{v:+.2f}' for b, v in enumerate(loss_raw)))
    P(f'raw-matrix implied citywide mean loss: {float(w @ loss_raw):+.3f} pts/yr '
      f'(vs observed net 0.65-0.80 -> contaminated by unlogged maintenance gains)')
    P('')

    det = pairs[(pairs['d2'].dt.year >= 2012) & (pairs['d'] <= 0)].copy()
    P(f'deterioration-matrix sample: modern pairs (>=2012) with dPCI<=0: n={len(det)}')
    P('n by class: ' + str(det['class'].value_counts().to_dict()))
    P('')

    matrices = {}
    for cl in ['All'] + CLASSES[:3]:
        sub = det if cl == 'All' else det[det['class'] == cl]
        if len(sub) < 500 and cl != 'All':
            P(f'  class {cl}: n={len(sub)} < 500 -> merged into pooled matrix')
            continue
        matrices[cl] = (band_matrix(sub) + (sub,))
    P('')
    P('DETERIORATION matrices (rows=start band, cols=next band; downward moves only):')
    for cl, (M, nb, sub) in matrices.items():
        P(f'-- class: {cl}  (n={len(sub)})')
        P(hdr)
        for b in range(10):
            P(f'{BAND_EDGES[b]:>6s} | ' + ' '.join(f'{M[b, j]:7.3f}' for j in range(10)) + f'   n={int(nb[b])}')
        P('')
    P('implied GROSS mean loss/yr by start band (deterioration matrix, matrix midpoints):')
    loss_mat = {}
    for cl, (M, nb, sub) in matrices.items():
        loss_mat[cl] = implied_loss(M, centers)
        P(f'  {cl:>12s}: ' + ' '.join(f'{b}:{v:+.2f}' for b, v in enumerate(loss_mat[cl])))
    P('')

    # robust gross deterioration SHAPE: trimmed mean of loss,
    # modern pairs, dPCI in [-15, 0] (purges spurious-low dives), per band/class
    trim = pairs[(pairs['d2'].dt.year >= 2012) & (pairs['d'] >= -15) & (pairs['d'] <= 0)].copy()
    trim['loss'] = trim['prev_pci'] - trim['pci_score']
    P(f'trimmed gross-deterioration sample (modern, dPCI in [-15,0]): n={len(trim)}')
    trim_loss, trim_se, trim_n = {}, {}, {}
    for cl in ['All'] + CLASSES[:3]:
        sub = trim if cl == 'All' else trim[trim['class'] == cl]
        dl, se, nn = np.zeros(10), np.zeros(10), np.zeros(10)
        for b in range(10):
            g = sub[sub['band'] == b]
            nn[b] = len(g)
            if len(g) > 1:
                dl[b] = g['loss'].mean()
                se[b] = g['loss'].std(ddof=1) / np.sqrt(len(g))
        trim_loss[cl], trim_se[cl], trim_n[cl] = dl, se, nn
    P('trimmed gross mean loss/yr by band (simulation SHAPE):')
    for cl in trim_loss:
        P(f'  {cl:>12s}: ' + ' '.join(f'{b}:{v:.2f}' for b, v in enumerate(trim_loss[cl])) +
          '   (n per band: ' + ' '.join(f'{b}:{int(v)}' for b, v in enumerate(trim_n[cl])) + ')')
    sim_shape = {}
    sim_shape_se = {}
    for cl in CLASSES:
        arr, arr_se = np.zeros(10), np.zeros(10)
        for b in range(10):
            use_cl = cl if (cl in trim_loss and trim_n[cl][b] >= MIN_N_CLASS_BAND) else 'All'
            arr[b] = trim_loss[use_cl][b]
            arr_se[b] = trim_se[use_cl][b]
        sim_shape[cl] = arr
        sim_shape_se[cl] = arr_se
    P('simulation shape (class-specific with pooled fallback, n<50):')
    for cl in CLASSES:
        P(f'  {cl:>12s}: ' + ' '.join(f'{b}:{v:.2f}' for b, v in enumerate(sim_shape[cl])))
    P(f'pooled trimmed mean loss (weighted by pair starts): '
      f'{float((trim_n["All"]/trim_n["All"].sum()) @ trim_loss["All"]):.2f} pts/yr')
    P('')

    # ================= STEP 3 =================
    P('=' * 72)
    P('STEP 3  ALLOCATION FUNCTION: logit(treatment ~ pre-PCI percentile + class)')
    P('=' * 72)
    treated_cnn_year = tr[(tr['year'] >= 2010) & (tr['year'] <= 2025)].groupby('year')['cnn'].apply(set)
    cls_map = df.drop_duplicates('cnn').set_index('cnn')['class']

    def build_pool(pci_source):
        rows, years_used = [], []
        for y in range(2010, 2026):
            pool_y = sv[sv['year'] == y]
            if len(pool_y) < 4000:
                continue
            years_used.append(y)
            ref_vals = pool_y['pci_score'].values
            pool = pool_y.groupby('cnn')['pci_score'].max().reset_index().rename(columns={'pci_score': 'pci'})
            ev_y = linked[linked['year'] == y][['cnn', pci_source]].rename(columns={pci_source: 'pci'})
            pool = pd.concat([pool, ev_y], ignore_index=True).drop_duplicates('cnn', keep='last')
            pool['treated'] = pool['cnn'].isin(treated_cnn_year.get(y, set())).astype(int)
            pool['pct'] = [pct_of(ref_vals, v) for v in pool['pci']]
            pool['class'] = pool['cnn'].map(cls_map).fillna('Unknown')
            pool['year'] = y
            rows.append(pool)
        return pd.concat(rows, ignore_index=True), years_used

    def fit_logit(data, tag):
        X = pd.get_dummies(data['class'], prefix='cls')
        for c in ['cls_Arterial', 'cls_Collector', 'cls_Residential', 'cls_Unknown']:
            if c not in X.columns:
                X[c] = 0
        X = X[['cls_Collector', 'cls_Residential', 'cls_Unknown']]      # reference = Arterial
        X = pd.concat([data['pct'].rename('pct'), X], axis=1)
        X = sm.add_constant(X).astype(float)
        m = sm.Logit(data['treated'], X).fit(disp=0, maxiter=200)
        P(f'  [{tag}] n={len(data)}, treated={data["treated"].sum()}, pseudo-R2={m.prsquared:.4f}')
        P(f'    percentile coef (per 1 pp): {m.params["pct"]:.5f} (se {m.bse["pct"]:.5f})  '
          f'OR per 10 pp = {np.exp(m.params["pct"]*10):.3f}')
        for c in ['cls_Collector', 'cls_Residential', 'cls_Unknown']:
            P(f'    {c} (vs Arterial): coef {m.params[c]:+.4f} (se {m.bse[c]:.4f})  OR = {np.exp(m.params[c]):.3f}')
        return m

    logit_data, years_used = build_pool('spci')
    P(f'logit sample: years {min(years_used)}-{max(years_used)} (excl. years with <4000 surveys)')
    P('PRIMARY (pre-PCI = most recent prior survey, any gap):')
    mod = fit_logit(logit_data, 'primary')
    logit_data_w, _ = build_pool('wave_pci')
    P('ROBUSTNESS (pre-PCI = latest survey >=250d before treatment, regular-wave priors):')
    mod_w = fit_logit(logit_data_w, 'wave-prior')
    P('')
    P('observed treatment propensity by percentile decile of pre-PCI (pool, pooled years):')
    logit_data['pdec'] = pd.cut(logit_data['pct'], 10, labels=False)
    P('  ' + str(logit_data.groupby('pdec')['treated'].mean().round(3).to_dict()))
    rate_by_pdec = logit_data.groupby('pdec')['treated'].mean()
    P('')
    P('2025 snapshot: repair rate by pre-PCI decile (replacement for the old circular table):')
    snap = logit_data[logit_data['year'] == 2025].copy()
    snap['pdec'] = pd.cut(snap['pct'], 10, labels=False)
    for d, g in snap.groupby('pdec'):
        P(f'  decile {int(d)+1:>2d} (worst=1): n={len(g):>4d}  treated={int(g["treated"].sum()):>4d}  '
          f'rate={g["treated"].mean()*100:5.1f}%  mean PCI={g["pci"].mean():.1f}')
    P('')

    # ================= STEP 4 =================
    P('=' * 72)
    P('STEP 4  COUNTERFACTUAL SIMULATION 1994-2025')
    P('=' * 72)
    stock94 = sv[sv['year'] == 1994].groupby('cnn')['pci_score'].max().reset_index()
    stock94['class'] = stock94['cnn'].map(cls_map).fillna('Unknown')
    init_pci = stock94['pci_score'].values.astype(float)
    init_class = stock94['class'].values
    P(f'initial stock (segments surveyed in 1994): n={len(stock94)}')
    P(f'stock class shares: {stock94["class"].value_counts(normalize=True).round(3).to_dict()}')
    P(f'stock Gini (1994, segment-level, from panel) = {gini_coef(init_pci):.4f}  '
      f'(definitive-series 1994 Gini = 0.1628)')
    P('')

    ntr_obs = tr[(tr['year'] >= 2005) & (tr['year'] <= 2025)].groupby('year').size()
    fill_primary = ntr_obs.mean()
    fill_alt = float(tr[(tr['year'] >= 2005) & (tr['year'] <= 2009)].groupby('year').size().mean())

    def make_Nt(fill):
        return {y: (ntr_obs.get(y, fill)) for y in range(1994, 2026)}
    Nt_primary = make_Nt(fill_primary)
    P(f'observed treatment counts/yr: 2005-2025 mean {fill_primary:.1f}; 2005-2009 mean {fill_alt:.1f}')
    P(f'PRIMARY fill for 1994-2004 = full-period mean {fill_primary:.1f}/yr '
      f'(sensitivity: 2005-2009 mean {fill_alt:.1f}/yr)')
    P('')

    obs_series = pd.read_csv(GINI_OBS)
    obs_map = dict(zip(obs_series['yr'], obs_series['gini']))
    obs_mean = sv[(sv['year'] >= 1994) & (sv['year'] <= 2025)].groupby('year')['pci_score'].mean()
    obs_mean_map = dict(zip(obs_mean.index.astype(int), obs_mean.values))

    def get_beta(m):
        return {'const': m.params['const'], 'pct': m.params['pct'],
                'cls_Collector': m.params['cls_Collector'],
                'cls_Residential': m.params['cls_Residential'],
                'cls_Unknown': m.params['cls_Unknown']}
    beta_primary = get_beta(mod)
    beta_wave = get_beta(mod_w)
    rate_arr = np.zeros(10)
    for d, v in rate_by_pdec.items():
        rate_arr[int(d)] = v

    def sim(rule, pci0, cls0, Nt, post_pci=100.0, seed=42, delta_dict=None, beta=None):
        if beta is None:
            beta = beta_primary
        rng = np.random.default_rng(seed)
        pci = pci0.copy()
        n = len(pci)
        traj = np.zeros(32)
        mean_traj = np.zeros(32)
        sel_pct_2025 = np.nan
        dd = sim_shape if delta_dict is None else delta_dict
        for t, y in enumerate(range(1994, 2026)):
            nt = min(int(round(Nt[y])), n)
            pctv = pct_vec(pci)
            if rule == 'worst':
                order = np.lexsort((rng.random(n), pci))          # lowest PCI first
                chosen = order[:nt]
            elif rule == 'best':
                order = np.lexsort((rng.random(n), -pci))         # highest PCI first
                chosen = order[:nt]
            elif rule == 'random':
                chosen = rng.choice(n, size=nt, replace=False)
            elif rule == 'empirical':  # observed decile propensities (nonparametric)
                dec = np.minimum((pctv // 10).astype(int), 9)
                p = rate_arr[dec].astype(float)
                p = p / p.sum()
                chosen = rng.choice(n, size=nt, replace=False, p=p)
            else:  # current rule: Step-3 logit
                cls_add = np.zeros(n)
                for c in CLASSES:
                    key = f'cls_{c}'
                    if key in beta and c != 'Arterial':
                        cls_add[cls0 == c] = beta[key]
                z = beta['const'] + beta['pct'] * pctv + cls_add
                p = 1.0 / (1.0 + np.exp(-z))
                p = p / p.sum()
                chosen = rng.choice(n, size=nt, replace=False, p=p)
            if y == 2025:
                sel_pct_2025 = pctv[chosen].mean()
            bands = np.minimum(pci.astype(int) // 10, 9)
            dec = np.zeros(n)
            for c in CLASSES:
                mm = cls0 == c
                dec[mm] = dd[c][bands[mm]]
            pci = np.maximum(0.0, pci - dec)
            pci[chosen] = post_pci
            traj[t] = gini_coef(pci)
            mean_traj[t] = pci.mean()
        return traj, mean_traj, sel_pct_2025

    def run_suite(Nt=Nt_primary, post_pci=100.0, delta_dict=None, beta=beta_primary):
        res, selstats = {}, {}
        for rule, rname in [('current', 'current(logit)'), ('empirical', 'empirical-decile'),
                            ('worst', 'worst-first'), ('best', 'best-first'), ('random', 'random')]:
            trajs, mtrajs, sels = [], [], []
            for sd in RNG_SEEDS:
                trj, mtrj, sl = sim(rule, init_pci, init_class, Nt, post_pci=post_pci,
                                    seed=sd, delta_dict=delta_dict, beta=beta)
                trajs.append(trj); mtrajs.append(mtrj); sels.append(sl)
            res[rname] = (np.mean(trajs, axis=0), np.mean(mtrajs, axis=0))
            selstats[rname] = (np.mean(sels), np.std(sels))
        return res, selstats

    # ---- calibration of the deterioration LEVEL ----
    # shape from data; scale c so the current-rule simulation reproduces the
    # observed 1994->2025 change in citywide mean PCI.
    target_change = obs_mean_map[2025] - obs_mean_map[1994]

    def current_change(c):
        dd = {cl: c * sim_shape[cl] for cl in CLASSES}
        ch = 0.0
        for sd in RNG_SEEDS:
            _, mtrj, _ = sim('current', init_pci, init_class, Nt_primary, post_pci=100.0,
                             seed=sd, delta_dict=dd)
            ch += (mtrj[-1] - mtrj[0]) / len(RNG_SEEDS)
        return ch
    lo, hi = 0.05, 1.80
    for _ in range(30):
        mid = (lo + hi) / 2
        if current_change(mid) < target_change:
            hi = mid
        else:
            lo = mid
    c_cal = (lo + hi) / 2
    delta_cal = {cl: c_cal * sim_shape[cl] for cl in CLASSES}
    P(f'CALIBRATION: scale c = {c_cal:.4f} on data-driven shape so the current-rule simulation')
    P(f'reproduces the observed mean-PCI change 1994->2025 '
      f'({obs_mean_map[1994]:.2f} -> {obs_mean_map[2025]:.2f}, d={target_change:+.2f}).')
    P(f'calibrated pooled weighted mean gross loss = '
      f'{c_cal * float((trim_n["All"]/trim_n["All"].sum()) @ trim_loss["All"]):.2f} pts/yr '
      f'(uncalibrated data-driven level = {float((trim_n["All"]/trim_n["All"].sum()) @ trim_loss["All"]):.2f}).')
    P('')

    res, selstats = run_suite(delta_dict=delta_cal)
    P('simulated Gini trajectories (mean over seeds 42/7/2025; PRIMARY = calibrated spec):')
    P(f'{"year":>5s} ' + ' '.join(f'{k:>14s}' for k in res) + '   obsGini')
    for t, y in enumerate(range(1994, 2026)):
        line = f'{y:>5d} ' + ' '.join(f'{res[k][0][t]:>14.4f}' for k in res)
        line += f'   {obs_map[y]:.4f}' if y in obs_map else '       -'
        P(line)
    P('')
    P('simulated mean PCI trajectories (obs = citywide survey mean in year):')
    P(f'{"year":>5s} ' + ' '.join(f'{k:>14s}' for k in res) + '      obsMean')
    for t, y in enumerate(range(1994, 2026)):
        line = f'{y:>5d} ' + ' '.join(f'{res[k][1][t]:>14.2f}' for k in res)
        line += f'   {obs_mean_map[y]:.2f}' if y in obs_mean_map else '       -'
        P(line)
    P('')

    gA = res['current(logit)'][0][-1]
    gE = res['empirical-decile'][0][-1]
    gB = res['worst-first'][0][-1]
    gC = res['best-first'][0][-1]
    gD = res['random'][0][-1]
    P('HEADLINE (2025, PRIMARY spec):')
    P(f'  Gini(current logit)     = {gA:.4f}')
    P(f'  Gini(empirical decile)  = {gE:.4f}  (observed allocation propensities, nonparametric)')
    P(f'  Gini(worst-first)       = {gB:.4f}')
    P(f'  Gini(best-first)        = {gC:.4f}')
    P(f'  Gini(random)            = {gD:.4f}')
    diff = gA - gB
    span = gA - gD
    P(f'  Gini(current) - Gini(worst-first) = {diff:+.4f}')
    if abs(span) > 1e-9:
        P(f'  task formula: share of Gini(current)-Gini(random) = {diff/span*100:.1f}%')
        P('    NOTE: denominator is small/negative because the fitted current rule is mildly')
        P('    pro-poor (Gini(current) ~ Gini(random)); the task formula is ill-conditioned here.')
    else:
        P('  task formula: share undefined (Gini(current) == Gini(random))')
    red_cur = gD - gA
    red_worst = gD - gB
    if red_worst > 1e-9:
        P(f'  alternative: current rule achieves {red_cur/red_worst*100:.1f}% of the inequality reduction '
          f'that worst-first achieves (vs random baseline)')
    red_emp = gD - gE
    if red_worst > 1e-9:
        P(f'  alternative: EMPIRICAL rule achieves {red_emp/red_worst*100:.1f}% of the inequality reduction '
          f'that worst-first achieves (vs random baseline)')
    P(f'  spread check: Gini(best-first) - Gini(current) = {gC-gA:+.4f} '
      f'(what a pro-rich rule would add)')
    P(f'  mean PCI at 2025: current={res["current(logit)"][1][-1]:.1f}  '
      f'empirical={res["empirical-decile"][1][-1]:.1f}  worst-first={res["worst-first"][1][-1]:.1f}  '
      f'best-first={res["best-first"][1][-1]:.1f}  random={res["random"][1][-1]:.1f}  '
      f'obs={obs_mean_map[2025]:.1f}')
    P('')
    P('selection check: mean percentile of selected segments in 2025 (mean+/-sd over seeds):')
    for rname in res:
        P(f'  {rname:>14s}: {selstats[rname][0]:.1f} +/- {selstats[rname][1]:.1f}')
    P('')

    # ---- 2026-10-27 addition: per-segment 2025 state dump (stock-gradient closure test) ----
    def sim_final(rule, pci0, cls0, Nt, post_pci=100.0, seed=42, delta_dict=None, beta=None):
        """sim() variant returning the final per-segment PCI vector."""
        if beta is None:
            beta = beta_primary
        rng = np.random.default_rng(seed)
        pci = pci0.copy()
        n = len(pci)
        dd = sim_shape if delta_dict is None else delta_dict
        for y in range(1994, 2026):
            nt = min(int(round(Nt[y])), n)
            pctv = pct_vec(pci)
            if rule == 'worst':
                order = np.lexsort((rng.random(n), pci))
                chosen = order[:nt]
            elif rule == 'best':
                order = np.lexsort((rng.random(n), -pci))
                chosen = order[:nt]
            elif rule == 'random':
                chosen = rng.choice(n, size=nt, replace=False)
            elif rule == 'empirical':
                dec = np.minimum((pctv // 10).astype(int), 9)
                p = rate_arr[dec].astype(float)
                p = p / p.sum()
                chosen = rng.choice(n, size=nt, replace=False, p=p)
            else:
                cls_add = np.zeros(n)
                for c in CLASSES:
                    key = f'cls_{c}'
                    if key in beta and c != 'Arterial':
                        cls_add[cls0 == c] = beta[key]
                z = beta['const'] + beta['pct'] * pctv + cls_add
                p = 1.0 / (1.0 + np.exp(-z))
                p = p / p.sum()
                chosen = rng.choice(n, size=nt, replace=False, p=p)
            bands = np.minimum(pci.astype(int) // 10, 9)
            dec = np.zeros(n)
            for c in CLASSES:
                mm = cls0 == c
                dec[mm] = dd[c][bands[mm]]
            pci = np.maximum(0.0, pci - dec)
            pci[chosen] = post_pci
        return pci

    dump_rows = []
    for rule in ['current', 'empirical', 'worst', 'best', 'random']:
        d = pd.DataFrame({'cnn': stock94['cnn'].values})
        d['rule'] = rule
        for sd in RNG_SEEDS:
            d[f'pci2025_s{sd}'] = sim_final(rule, init_pci, init_class, Nt_primary,
                                            post_pci=100.0, seed=sd, delta_dict=delta_cal)
        dump_rows.append(d)
    dump = pd.concat(dump_rows, ignore_index=True)
    dump.to_csv(FINAL_CSV, index=False)
    P(f'per-segment 2025 PCI dump (all five rules, seeds {RNG_SEEDS}): '
      f'{os.path.basename(FINAL_CSV)} (n={len(dump)})')

    P('VALIDATION: simulated current-rule Gini vs observed definitive series (calibrated spec)')
    def match_corr(lo, hi):
        ys = [y for y in sorted(obs_map) if lo <= y <= hi]
        simv = np.array([res['current(logit)'][0][y - 1994] for y in ys])
        obsv = np.array([obs_map[y] for y in ys])
        r = np.corrcoef(simv, obsv)[0, 1]
        mad = np.mean(np.abs(simv - obsv))
        return ys, r, mad, simv, obsv
    ys1, r1, mad1, s1, o1 = match_corr(1994, 2013)
    P(f'  1994-2013 (pre-bond window, n={len(ys1)}): Pearson r = {r1:.3f}, MAD = {mad1:.4f}')
    P(f'    sim : ' + ' '.join(f'{v:.3f}' for v in s1))
    P(f'    obs : ' + ' '.join(f'{v:.3f}' for v in o1))
    ys2, r2, mad2, s2, o2 = match_corr(1994, 2025)
    P(f'  1994-2025 (full window, n={len(ys2)}): Pearson r = {r2:.3f}, MAD = {mad2:.4f}')
    ys = [y for y in sorted(obs_mean_map) if 1994 <= y <= 2025]
    simm = np.array([res['current(logit)'][1][y - 1994] for y in ys])
    obsm = np.array([obs_mean_map[y] for y in ys])
    P(f'  mean-PCI validation (1994-2025, n={len(ys)}): r = {np.corrcoef(simm, obsm)[0,1]:.3f}, '
      f'MAD = {np.mean(np.abs(simm-obsm)):.2f} (level change matched by calibration)')
    P('')

    P('SENSITIVITY (headline at 2025, seed 42 unless noted; eff = share of worst-first')
    P('inequality reduction achieved by the rule; share = task formula):')
    def headline_of(res):
        a, b, d = res['current(logit)'][0][-1], res['worst-first'][0][-1], res['random'][0][-1]
        diff = a - b
        share = diff / (a - d) * 100 if abs(a - d) > 1e-9 else np.nan
        red = (d - a) / (d - b) * 100 if (d - b) > 1e-9 else np.nan
        return a, b, d, diff, share, red
    def report_sens(label, suite):
        resx = suite[0] if isinstance(suite, tuple) else suite
        a, b, d, diff, share, red = headline_of(resx)
        P(f'  {label:>36s}: Gini(cur)={a:.4f}  Gini(worst)={b:.4f}  Gini(rnd)={d:.4f}  '
          f'diff={diff:+.4f}  share={share:8.1f}%  eff={red:6.1f}%')
    a0, b0, d0, diff0, share0, red0 = headline_of(res)
    P(f'  {"PRIMARY (calibrated, 3 seeds)":>36s}: Gini(cur)={a0:.4f}  Gini(worst)={b0:.4f}  '
      f'Gini(rnd)={d0:.4f}  diff={diff0:+.4f}  share={share0:8.1f}%  eff={red0:6.1f}%')
    shape_plus = {cl: sim_shape[cl] + sim_shape_se[cl] for cl in CLASSES}
    shape_minus = {cl: np.maximum(0.0, sim_shape[cl] - sim_shape_se[cl]) for cl in CLASSES}
    dd_plus = {cl: c_cal * shape_plus[cl] for cl in CLASSES}
    dd_minus = {cl: c_cal * shape_minus[cl] for cl in CLASSES}
    scale_un = trim_loss['All'].mean() / loss_mat['All'].mean()
    dd_untrim = {cl: c_cal * scale_un * loss_mat['All'] for cl in CLASSES}
    dd_uncal = {cl: sim_shape[cl] for cl in CLASSES}
    report_sens('matrix shape -1sigma (slower decay)', run_suite(delta_dict=dd_minus))
    report_sens('matrix shape +1sigma (faster decay)', run_suite(delta_dict=dd_plus))
    report_sens('untrimmed dPCI<=0 shape (same level)', run_suite(delta_dict=dd_untrim))
    report_sens('UNcalibrated data-driven level', run_suite(delta_dict=dd_uncal))
    report_sens(f'fill={fill_alt:.0f}/yr for 1994-2004', run_suite(Nt=make_Nt(fill_alt), delta_dict=delta_cal))
    report_sens('post-treatment PCI=95', run_suite(post_pci=95.0, delta_dict=delta_cal))
    report_sens('wave-prior logit (beta variant)', run_suite(delta_dict=delta_cal, beta=beta_wave))
    P('')
    P('calibrated gross loss by band (pts/yr) and +/-1 sigma shape variants (pooled):')
    P('  base : ' + ' '.join(f'{b}:{v:.2f}' for b, v in enumerate(c_cal * trim_loss['All'])))
    P('  +1sd : ' + ' '.join(f'{b}:{v:.2f}' for b, v in enumerate(c_cal * (trim_loss['All'] + trim_se['All']))))
    P('  -1sd : ' + ' '.join(f'{b}:{v:.2f}' for b, v in enumerate(c_cal * np.maximum(0.0, trim_loss['All'] - trim_se['All']))))

    with open(OUT_TXT, 'w', encoding='utf-8') as f:
        f.write('\n'.join(out) + '\n')
    print('WROTE', OUT_TXT)


if __name__ == '__main__':
    main()

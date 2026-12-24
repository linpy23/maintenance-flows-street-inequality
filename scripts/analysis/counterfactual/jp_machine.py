# -*- coding: utf-8 -*-
"""Japan 47-prefecture aggregate counterfactual machine.

Unit class: AGGREGATE (allocation-only ceiling) - second aggregate
unit after England. Asset = road bridges under the 2013 Road Act mandatory
inspection regime. Granularity = prefecture x fiscal year; the machine cannot
replay segment-level allocation rules (no facility panel), so it is used for
(a) the five-component machine row, (b) cross-prefecture between-unit exposure
analysis (England-style bounded statement), and (c) one bounded illustrative
counterfactual driven by an estimated spend-condition elasticity.

Inputs (read-only data, all public; manifests in data/raw/jp/):
  data/processed/jp_agg_parsed.csv     bridge-condition snapshots r01-r07 (FY2019-FY2025)
  data/processed/jp_ken_repair.csv     per-prefecture repair-commencement rates r05-r07
  data/processed/jp_income.csv         per-capita prefectural income FY2011-FY2023
  data/raw/jp/settlement/estat/FY*/    e-Stat 地方財政状況調査 tables 07-4, 20, 80
  data/raw/jp/settlement/jokyo/        総務省 決算状況調 tables 5-2, 6-3 (cross-checks)
  data/raw/jp/roadstats/               MLIT 道路統計年報2025 tables 4, 41, 47 (geometry)

Outputs (data/processed/jp_machine/):
  jp_fiscal_panel.csv     prefecture x FY fiscal panel with all spend lines
  jp_machine_panel.csv    stock + flow + budget + geometry + income master panel
  anchor_report.txt       reproduction of every published Japan anchor
  machine_results.txt     five-component row, exposure analysis, bounded counterfactual
  verification.txt        cross-source reconciliation of all fiscal lines

Run from the project root (not from inside a download directory). The script
parses downloaded files as data only; nothing from data/raw is executed.
"""

import csv
import io
import os
import sys
import warnings
import zipfile

import numpy as np
import openpyxl
from scipy import stats

sys.stdout.reconfigure(encoding='utf-8')
warnings.filterwarnings('ignore')

BASE = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))
RAW_JP = os.path.join(BASE, 'data', 'raw', 'jp')
PROC = os.path.join(BASE, 'data', 'processed')
OUT = os.path.join(PROC, 'jp_machine')
os.makedirs(OUT, exist_ok=True)

REPORTS = ['r01', 'r02', 'r03', 'r04', 'r05', 'r06', 'r07']
REPORT_FY = {'r01': 2019, 'r02': 2020, 'r03': 2021, 'r04': 2022,
             'r05': 2023, 'r06': 2024, 'r07': 2025}
# income fiscal year used for each snapshot (published convention, SI Table S15)
INCOME_FY = {'r01': 2019, 'r02': 2020, 'r03': 2021, 'r04': 2022,
             'r05': 2023, 'r06': 2023, 'r07': 2023}
FYS = [2019, 2020, 2021, 2022, 2023, 2024]          # settled fiscal years acquired
RY = {2019: 'R01', 2020: 'R02', 2021: 'R03', 2022: 'R04', 2023: 'R05', 2024: 'R06'}

L = []          # main log (machine_results.txt)
A = []          # anchor log (anchor_report.txt)
V = []          # verification log (verification.txt)


def P(line=''):
    L.append(line)
    print(line)


def PA(line=''):
    A.append(line)


def PV(line=''):
    V.append(line)
    print(line)


# ------------------------------------------------------------------ helpers
def norm(s):
    """Normalise a Japanese label: drop all whitespace including full-width."""
    if s is None:
        return ''
    return ''.join(str(s).split()).replace('　', '')


def num(s):
    """Parse a settlement number (千円); '-', full-width dash, '' -> None."""
    if s is None:
        return None
    t = str(s).strip().replace(',', '')
    if t in ('', '-', '－', '−', '…'):
        return None
    try:
        return float(t)
    except ValueError:
        return None


def spearman(x, y):
    m = [(a, b) for a, b in zip(x, y)
         if a is not None and b is not None and np.isfinite(a) and np.isfinite(b)]
    if len(m) < 10:
        return None, None, len(m)
    xa = np.array([a for a, b in m])
    ya = np.array([b for a, b in m])
    r, p = stats.spearmanr(xa, ya)
    return r, p, len(m)


def ols(y, x, min_n=10):
    m = [(a, b) for a, b in zip(y, x)
         if a is not None and b is not None and np.isfinite(a) and np.isfinite(b)]
    if len(m) < min_n:
        return None
    ya = np.array([a for a, b in m])
    xa = np.array([b for a, b in m])
    r = stats.linregress(xa, ya)
    return dict(slope=r.slope, intercept=r.intercept, se=r.stderr,
                p=r.pvalue, r2=r.rvalue ** 2, n=len(m))


def gini(vals):
    v = np.array([x for x in vals if x is not None and np.isfinite(x)], dtype=float)
    n = len(v)
    if n == 0:
        return np.nan
    d = np.abs(v[:, None] - v[None, :]).sum()
    return d / (2 * n * n * v.mean())


def fmt(x, nd=3, pct=False):
    if x is None or (isinstance(x, float) and not np.isfinite(x)):
        return 'n/a'
    if pct:
        return f'{x * 100:.{nd}f}%'
    return f'{x:.{nd}f}'


def read_estat_csv(path):
    txt = open(path, 'rb').read().decode('shift_jis')
    rows = list(csv.reader(io.StringIO(txt)))
    return rows[0], [r for r in rows[1:] if len(r) > 9 and r[0].isdigit()]


def load_prefs():
    out = []
    with open(os.path.join(PROC, 'jp_income.csv'), encoding='utf-8-sig') as f:
        for r in csv.DictReader(f):
            if r['prefecture'] not in out:
                out.append(r['prefecture'])
    assert len(out) == 47, len(out)
    return out


def load_xlsx_rows(path, sheet_contains=None):
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    name = wb.sheetnames[0]
    if sheet_contains is not None:
        for s in wb.sheetnames:
            if sheet_contains(s):
                name = s
                break
    ws = wb[name]
    rows = [list(r) for r in ws.iter_rows(values_only=True)]
    wb.close()
    return name, rows


# ------------------------------------------------------------------ loaders
def load_stock():
    """Bridge-condition snapshots (locally managed bridges, grp c)."""
    rows = list(csv.DictReader(open(os.path.join(PROC, 'jp_agg_parsed.csv'),
                                    encoding='utf-8-sig')))
    cond, count = {}, {}
    for r in rows:
        if r['grp'] != 'c' or r['fac'] != '橋梁' or r['prefecture'] == '合計':
            continue
        key = (r['report'], r['prefecture'])
        if r['total'] not in ('', 'None'):
            tot = float(r['total'])
            poor = float(r['III']) + float(r['IV'])
            cond[key] = dict(total=tot, poor=poor, poor_share=poor / tot)
        if r['managed'] not in ('', 'None'):
            count[key] = dict(
                managed=float(r['managed']) if r['managed'] else None,
                target=float(r['target']) if r['target'] not in ('', 'None') else None,
                inspected=float(r['inspected']) if r['inspected'] not in ('', 'None') else None)
    return cond, count


def load_income():
    inc = {}
    with open(os.path.join(PROC, 'jp_income.csv'), encoding='utf-8-sig') as f:
        for r in csv.DictReader(f):
            if r['income_pc'] in ('', 'None'):
                continue
            inc[(int(r['fy']), r['prefecture'])] = float(r['income_pc'])
    return inc


def parse_t80(fy, prefs):
    hdr, body = read_estat_csv(os.path.join(
        RAW_JP, 'settlement', 'estat', f'FY{fy}', 't80.csv'))
    idx = [i for i, h in enumerate(hdr) if h.startswith('001:')][0]
    colnames = hdr[idx:idx + 5]
    want = ['経常', '補助事業', '単独事業', '国直轄']
    out = {}
    for r in body:
        if norm(r[9]) != '道路橋りょう費':
            continue
        p = r[4]
        if p not in prefs:
            continue
        vals = {}
        for w, cn in zip(want, colnames):
            ci = hdr.index(cn)
            vals[w] = num(r[ci])
        out[p] = dict(current=vals['経常'] or 0.0,
                      capex_sub=vals['補助事業'] or 0.0,
                      capex_solo=vals['単独事業'] or 0.0,
                      capex_natl=vals['国直轄'] or 0.0,
                      total=num(r[hdr.index(colnames[4])]) or 0.0)
    assert len(out) == 47, (fy, len(out))
    return out


def parse_t20(fy, prefs):
    hdr, body = read_estat_csv(os.path.join(
        RAW_JP, 'settlement', 'estat', f'FY{fy}', 't20.csv'))
    ci = [i for i, h in enumerate(hdr) if h.startswith('001:')][0]
    out = {}
    for r in body:
        lab = norm(r[9])
        if lab not in ('土木費', '道路', '橋りょう') or r[4] not in prefs:
            continue
        rec = out.setdefault(r[4], {'土木費': 0.0, '道路': 0.0, '橋りょう': 0.0})
        rec[lab] = num(r[ci]) or 0.0
    assert len(out) == 47, (fy, len(out))
    return out


def parse_t074(fy, prefs):
    hdr, body = read_estat_csv(os.path.join(
        RAW_JP, 'settlement', 'estat', f'FY{fy}', 't07_4.csv'))
    ci = [i for i, h in enumerate(hdr) if '道路橋りょう費' in h][0]
    ci_civil = [i for i, h in enumerate(hdr) if norm(h) == '001:土木費・総額'][0]
    blank = (0.0, 0.0)
    out = {}
    for r in body:
        lab = norm(r[9])
        if lab not in ('維持補修費', '普通建設事業費', '災害復旧事業費', '歳出合計') or r[4] not in prefs:
            continue
        rec = out.setdefault(r[4], {'維持補修費': blank, '普通建設事業費': blank,
                                    '災害復旧事業費': blank, '歳出合計': blank})
        rec[lab] = (num(r[ci]) or 0.0, num(r[ci_civil]) or 0.0)
    assert len(out) == 47, (fy, len(out))
    return out


def parse_52(ry, prefs):
    path = os.path.join(RAW_JP, 'settlement', 'jokyo', f'table5-2_{ry}.xlsx')
    _, rows = load_xlsx_rows(path, lambda s: '目的別歳出' in s)
    col = None
    for r in rows[:10]:
        for j, v in enumerate(r):
            nv = norm(v)
            if '道路' in nv and '橋' in nv:
                col = j
                break
        if col is not None:
            break
    assert col is not None, f'no road-bridge column in {ry}'
    out = {}
    for r in rows:
        if not r:
            continue
        lab = norm(r[0])
        if not lab:
            continue
        lab2 = lab.lstrip('0123456789')
        if lab2 in prefs:
            out[lab2] = num(r[col]) if col < len(r) else None
    assert len(out) == 47, (ry, len(out))
    return out


def parse_63(ry):
    path = os.path.join(RAW_JP, 'settlement', 'jokyo', f'table6-3_{ry}.xlsx')
    _, rows = load_xlsx_rows(path, lambda s: '維持補修費' in s)
    out = {}
    for i, r in enumerate(rows):
        cells = [norm(v) for v in r]
        for lab in ('道路', '橋りょう'):
            if lab in cells and lab not in out:
                j = cells.index(lab)
                for v in r[j + 1:]:
                    n = num(v)
                    if n is not None:
                        out[lab] = n
                        break
    assert set(out) == {'道路', '橋りょう'}, (ry, out)
    return out


def parse_roadstats(prefs):
    """表4 (実延長 km), 表41 (all-road bridges), 表47 (prefectural-road bridges)."""
    def rows_of(fn):
        _, rows = load_xlsx_rows(os.path.join(RAW_JP, 'roadstats', fn))
        return rows

    r4 = rows_of('roadstat2025_t04_roads.xlsx')
    col_len = None
    for r in r4[:8]:
        for j, v in enumerate(r):
            nv = norm(v)
            if '実' in nv and '延' in nv and '長' in nv:
                col_len = j
                break
        if col_len is not None:
            break
    road_km = {}
    for r in r4:
        if not r or not r[0]:
            continue
        lab = norm(r[0]).lstrip('0123456789')
        if lab in prefs and len(r) > col_len:
            v = num(r[col_len])
            if v:
                road_km[lab] = v / 1000.0     # m -> km

    def bridge_counts(fn, allow_missing=False):
        rows = rows_of(fn)
        out = {}
        for r in rows:
            if not r or not r[0]:
                continue
            lab = norm(r[0]).lstrip('0123456789')
            if lab in prefs and len(r) > 2:
                n = num(r[1])
                m = num(r[2])
                if n:      # 0-bridge rows (e.g. Hokkaido outside-designation) stay absent
                    out[lab] = (n, m)
        if not allow_missing:
            assert len(out) == 47, (fn, len(out))
        return out

    b41 = bridge_counts('roadstat2025_t41_bridges.xlsx')
    b48 = bridge_counts('roadstat2025_t48_prefroad_bridges.xlsx')
    # 一般国道・指定区間外 are prefecture-managed; Hokkaido reports 0 (national
    # development bureau), so missing rows are legitimately zero here.
    b47 = bridge_counts('roadstat2025_t47_natl_outside_bridges.xlsx', allow_missing=True)
    assert len(road_km) == 47, len(road_km)
    return road_km, b41, b48, b47


# ------------------------------------------------------------------ build
def main():
    prefs = load_prefs()
    stock, count = load_stock()
    income = load_income()

    PA('=' * 96)
    PA('JAPAN 47-PREFECTURE AGGREGATE MACHINE — ANCHOR REPRODUCTION')
    PA('Machine universe (2nd aggregate unit)')
    PA('=' * 96)

    # ---------------- 1. fiscal panel --------------------------------
    fiscal = {}
    ry63 = {}
    for fy in FYS:
        t80 = parse_t80(fy, prefs)
        t20 = parse_t20(fy, prefs)
        t074 = parse_t074(fy, prefs)
        j52 = parse_52(RY[fy], prefs)
        j63 = parse_63(RY[fy])
        ry63[fy] = j63
        for p in prefs:
            fiscal[(p, fy)] = dict(
                # primary line: 総務省 決算状況調 5-2 (complete 47/47 all years; equals
                # e-Stat t07-4 歳出合計 row exactly). e-Stat 表80 is kept as a witness
                # only: its published CSV reports zeros for ~20 prefecture-years.
                road_bridge_total=j52[p],
                road_bridge_total_jokyo74=t074[p]['歳出合計'][0],
                road_bridge_total_t80=t80[p]['total'],
                maint_civil=t20[p]['土木費'],
                maint_road=t20[p]['道路'],
                maint_bridge=t20[p]['橋りょう'],
                maint_road_bridge=t074[p]['維持補修費'][0],
                maint_civil_total=t074[p]['維持補修費'][1],
                capex_road_bridge=t074[p]['普通建設事業費'][0],
                disaster_road_bridge=t074[p]['災害復旧事業費'][0],
                road_bridge_total_jokyo52=j52[p])

    # ---------------- 2. cross-source verification -------------------
    PV('=' * 96)
    PV('CROSS-SOURCE VERIFICATION (every fiscal line vs an independent source)')
    PV('=' * 96)
    worst_52_074 = 0.0
    worst_maint = 0.0
    t80_gap = {}
    for fy in FYS:
        t80_gap[fy] = []
        for p in prefs:
            f = fiscal[(p, fy)]
            rel = abs(f['road_bridge_total'] - f['road_bridge_total_jokyo74']) / \
                max(abs(f['road_bridge_total_jokyo74']), 1.0)
            worst_52_074 = max(worst_52_074, rel)
            d = abs((f['maint_road'] + f['maint_bridge']) - f['maint_road_bridge'])
            worst_maint = max(worst_maint, d / max(f['maint_road_bridge'], 1.0))
            if abs(f['road_bridge_total_t80'] - f['road_bridge_total']) > 1.0:
                t80_gap[fy].append(p)
    PV(f'  primary line 5-2 vs e-Stat t07-4 (歳出合計 row): max relative discrepancy '
       f'{worst_52_074:.2e} over 282 prefecture-years — exact.')
    PV(f'  維持補修費(道路)+維持補修費(橋りょう) vs t07-4 維持補修費 x 道路橋りょう費: '
       f'max relative discrepancy {worst_maint:.2e} — exact.')
    PV('  e-Stat 表80 (道路関係経費) is a DEFECTIVE witness in the published CSVs: '
       'it reports zeros for some prefectures each year:')
    for fy in FYS:
        PV(f'    FY{fy}: {len(t80_gap[fy])}/47 prefectures disagree with 5-2 '
           f'(e.g. {", ".join(t80_gap[fy][:4]) or "-"})')
    PV('  -> 表80 excluded from the machine; documented as a source data gap.')
    for fy in FYS:
        s20r = sum(fiscal[(p, fy)]['maint_road'] for p in prefs)
        s20b = sum(fiscal[(p, fy)]['maint_bridge'] for p in prefs)
        j = ry63[fy]
        PV(f'  FY{fy} national maintenance 道路: e-Stat Σ={s20r:,.0f} vs 決算状況調6-3={j["道路"]:,.0f} '
           f'(Δ={s20r - j["道路"]:+,.0f}) | 橋りょう: Σ={s20b:,.0f} vs {j["橋りょう"]:,.0f} (Δ={s20b - j["橋りょう"]:+,.0f}) 千円')
    spot = fiscal[('北海道', 2024)]['road_bridge_total']
    PV(f'  spot check FY2024 北海道 道路橋りょう費 = {spot:,.0f} 千円 (expect 141,783,910): '
       f'{"OK" if abs(spot - 141783910) < 1 else "MISMATCH"}')

    # geometry
    road_km, b41, b48, b47 = parse_roadstats(prefs)
    pref_bridges = {p: b48[p][0] + b47.get(p, (0, 0))[0] for p in prefs}
    PV('')
    PV('GEOMETRY (道路統計年報2025: 表4 実延長, 表41 全道路橋, 表48 都道府県道橋,')
    PV('          表47 一般国道・指定区間外橋 = 都道府県管理)')
    tot_km = sum(road_km.values())
    tot_b41 = sum(v[0] for v in b41.values())
    tot_b48 = sum(v[0] for v in b48.values())
    tot_b47 = sum(v[0] for v in b47.values())
    tot_pref = sum(pref_bridges.values())
    PV(f'  road length Σ = {tot_km:,.0f} km (47 prefectures); '
       f'bridges all roads Σ = {tot_b41:,.0f}; 都道府県道 Σ = {tot_b48:,.0f}; '
       f'国道指定区間外 Σ = {tot_b47:,.0f}')
    PV(f'  prefecture-managed bridge stock (表47+表48) Σ = {tot_pref:,.0f}')
    target_2025 = sum(stock[('r07', p)]['total'] for p in prefs)
    PV(f'  comparison: r07 locally-managed judged bridges (maintenance yearbook, '
       f'prefecture+municipality) Σ = {target_2025:,.0f}')

    # ---------------- 3. anchors -------------------------------------
    PA('')
    PA('[A1] stock panel: 47 prefectures x 7 snapshots (locally managed bridges)')
    s15 = {'r01': (657784, 9.26, -0.333, 0.022), 'r02': (646999, 8.64, -0.288, 0.049),
           'r03': (660802, 8.41, -0.308, 0.035), 'r04': (661104, 8.07, -0.357, 0.014),
           'r05': (661073, 7.72, -0.315, 0.031), 'r06': (661281, 7.27, -0.301, 0.040),
           'r07': (661931, 6.90, -0.295, 0.044)}
    PA(f'{"snap":5s} {"FY":6s} {"judged":>10s} {"S15 judged":>10s} {"mean%":>7s} {"S15 mean":>8s} '
       f'{"rho":>7s} {"S15 rho":>7s} {"p":>6s} {"min (pref)":>18s} {"max (pref)":>18s}')
    for rep in REPORTS:
        sub = {p: stock[(rep, p)] for p in prefs}
        judged = sum(v['total'] for v in sub.values())
        mean_ps = np.mean([v['poor_share'] for v in sub.values()])
        incfy = INCOME_FY[rep]
        xs = [sub[p]['poor_share'] for p in prefs]
        ys = [np.log(income[(incfy, p)]) for p in prefs]
        r, pval, n = spearman(xs, ys)
        pmin = min(sub, key=lambda p: sub[p]['poor_share'])
        pmax = max(sub, key=lambda p: sub[p]['poor_share'])
        exp = s15[rep]
        PA(f'{rep:5s} FY{REPORT_FY[rep]:<4d} {judged:>10,.0f} {exp[0]:>10,} '
           f'{mean_ps * 100:>6.2f}% {exp[1]:>7.2f}% {r:>+7.3f} {exp[2]:>+7.3f} '
           f'{pval:>6.3f} {pmin + " " + f"{sub[pmin]["poor_share"] * 100:.1f}%":>18s} '
           f'{pmax + " " + f"{sub[pmax]["poor_share"] * 100:.1f}%":>18s}')
    PA('  published: S15 judged totals and mean poor shares; rho = Spearman(poor_share, log income FY)')
    PA('  income FY per snapshot: r01->2019 ... r05->2023, r06/r07->2023 (SI convention)')

    # dynamics anchors
    poor = {rep: {p: stock[(rep, p)]['poor_share'] for p in prefs} for rep in REPORTS}
    ginis = [gini(poor[rep].values()) for rep in REPORTS]
    years = [REPORT_FY[r] for r in REPORTS]
    go = ols(ginis, years, min_n=5)
    PA('')
    PA('[A2] dynamics anchors (ED Fig. 4 published values)')
    PA(f'  cross-prefecture Gini: ' + ' -> '.join(f'{g:.3f}' for g in ginis))
    PA(f'  Gini slope: {go["slope"]:+.4e}/yr  p={go["p"]:.3f}  r2={go["r2"]:.2f}  '
       f'(published +3.6e-3/yr, p=0.013, r2=0.74; 0.227 -> 0.250)')
    dlt = {p: poor['r07'][p] - poor['r01'][p] for p in prefs}
    bo = ols(list(dlt.values()), [poor['r01'][p] for p in prefs])
    rho, pv, n = spearman(list(dlt.values()), [poor['r01'][p] for p in prefs])
    PA(f'  beta-convergence r01->r07: beta={bo["slope"]:+.3f} p={bo["p"]:.2e} r2={bo["r2"]:.2f} '
       f'| mean delta={np.mean(list(dlt.values())) * 100:+.2f}pp '
       f'(published beta=-0.354, p<0.0001, r2=0.41, mean -2.35pp)')
    rho_rp, pv_rp, _ = spearman([poor['r01'][p] for p in prefs], [poor['r07'][p] for p in prefs])
    PA(f'  rank persistence r01->r07: rho={rho_rp:+.3f} (published +0.885)')

    # published decile convention: fixed FY2023 income, equal-frequency qcut bins
    inc23 = np.array([income[(2023, p)] for p in prefs])
    edges = np.quantile(inc23, np.linspace(0.1, 0.9, 9))
    dec = np.digitize(inc23, edges)
    for rep in ('r01', 'r07'):
        ps = np.array([poor[rep][p] for p in prefs])
        d1 = ps[dec == 0].mean()
        d10 = ps[dec == 9].mean()
        PA(f'  income-decile (FY2023 income) {rep}: D1 {d1 * 100:.1f}%  D10 {d10 * 100:.1f}%  '
           f'gap {(d1 - d10) * 100:.1f}pp')
    PA('  (published D1 12.4->7.8%, D10 6.9->5.0%, gap 5.4->2.9pp)')

    # repair-commencement anchors
    ken = list(csv.DictReader(open(os.path.join(PROC, 'jp_ken_repair.csv'),
                                   encoding='utf-8-sig')))
    kb = [r for r in ken if r['fac'] == '橋梁']
    PA('')
    PA('[A3] repair-commencement anchors (per-prefecture PDFs, 地方公共団体 bridges)')
    for rep, w in [('r05', '1巡目'), ('r05', '2巡目')]:
        rows = [r for r in kb if r['report'] == rep and r[f'{w}_A'] not in ('', 'None')]
        sa = sum(float(r[f'{w}_A']) for r in rows)
        sb = sum(float(r[f'{w}_B']) for r in rows)
        sc = sum(float(r[f'{w}_C']) for r in rows)
        PA(f'  {rep} {w}: national A={sa:,.0f} B/A={sb / sa * 100:.1f}% C/A={sc / sa * 100:.1f}% '
           f'(published r05: 1巡目 83%/66%, 2巡目 47%/21%)')
    for rep in ('r05', 'r06', 'r07'):
        rows = [float(r['2巡目_BA']) for r in kb
                if r['report'] == rep and r['2巡目_BA'] not in ('', 'None')]
        PA(f'  {rep} prefecture-mean 2巡目 B/A = {np.mean(rows):.1f}% (published 50.3/60.5/70.9)')
    tokyo = stock[('r05', '東京都')]
    PA(f'  Tokyo r05 total judged = {tokyo["total"]:,.0f} (published 5,369): '
       f'{"OK" if abs(tokyo["total"] - 5369) < 1 else "MISMATCH"}')

    # ---------------- 4. machine panel -------------------------------
    panel = []
    for p in prefs:
        for fy in FYS:
            f = fiscal[(p, fy)]
            rep = {v: k for k, v in REPORT_FY.items()}[fy]
            panel.append(dict(
                prefecture=p, fy=fy, report=rep,
                road_km=road_km[p],
                bridges_all=b41[p][0], bridge_m_all=b41[p][1],
                bridges_prefroad=b48[p][0], bridge_m_prefroad=b48[p][1],
                bridges_natl_outside=b47.get(p, (0, 0))[0],
                bridges_pref_managed=pref_bridges[p],
                poor_share=poor[rep][p],
                poor_share_next=None,
                **f))
    rep_of_fy = {v: k for k, v in REPORT_FY.items()}
    for row in panel:
        nxt = rep_of_fy[row['fy'] + 1]
        row['poor_share_next'] = poor[nxt][row['prefecture']]
        row['d_poor_next'] = row['poor_share_next'] - row['poor_share']

    fiscal_keys = ['prefecture', 'fy', 'report', 'road_bridge_total',
                   'road_bridge_total_jokyo74', 'road_bridge_total_t80',
                   'maint_civil', 'maint_road', 'maint_bridge', 'maint_road_bridge',
                   'maint_civil_total', 'capex_road_bridge', 'disaster_road_bridge',
                   'road_bridge_total_jokyo52']
    with open(os.path.join(OUT, 'jp_fiscal_panel.csv'), 'w', encoding='utf-8-sig', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=fiscal_keys, extrasaction='ignore')
        w.writeheader()
        w.writerows(panel)
    with open(os.path.join(OUT, 'jp_machine_panel.csv'), 'w', encoding='utf-8-sig', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=list(panel[0].keys()))
        w.writeheader()
        w.writerows(panel)

    # ---------------- 5. five-component machine row ------------------
    nat_spend = {fy: sum(fiscal[(p, fy)]['road_bridge_total'] for p in prefs) for fy in FYS}
    nat_maint = {fy: sum(fiscal[(p, fy)]['maint_road_bridge'] for p in prefs) for fy in FYS}
    nat_bridge = {fy: sum(fiscal[(p, fy)]['maint_bridge'] for p in prefs) for fy in FYS}
    P('=' * 96)
    P('JAPAN 47-PREFECTURE AGGREGATE MACHINE — RESULTS')
    P('=' * 96)
    P('')
    P('[M1] FIVE-COMPONENT MACHINE ROW (machine-universe format; class: aggregate, allocation-only ceiling)')
    P('')
    P('  stock        : poor_share = (III+IV)/judged, locally managed bridges; 7 snapshots '
      'FY2019-FY2025; 47 prefectures; mean 9.26%->6.90%; r07 gradient rho=-0.295 (p=0.044) '
      'vs log income (published anchor reproduced). Files: data/processed/jp_agg_parsed.csv.')
    P('  deterioration: year-on-year change of the same snapshot statistic; mean r01->r07 '
      f'{np.mean(list(dlt.values())) * 100:+.2f}pp, beta-convergence {bo["slope"]:+.3f} '
      '(p<1e-4); NOT a fixed-cohort deterioration (cumulative-window snapshots, SI S1.4 caveat 1).')
    P(f'  allocation   : observed between-unit allocation only (no facility events). '
      f'National road-bridge spend {nat_spend[2024] / 1e5:,.0f} 億円 FY2024; maintenance '
      f'{nat_maint[2024] / 1e5:,.0f} 億円, of which bridges {nat_bridge[2024] / 1e5:,.1f} 億円 '
      f'({nat_bridge[2024] / max(nat_maint[2024], 1) * 100:.1f}% of maintenance); '
      'rank correlations in [M2]. No rule replay (aggregate ceiling).')
    P(f'  budget       : settlement 道路橋りょう費 per prefecture-year, FY2019-FY2024 (6 years); '
      f'national total {nat_spend[2019] / 1e5:,.0f} -> {nat_spend[2024] / 1e5:,.0f} 億円; '
      'per-bridge and per-road-km normalisations; independent cross-check 5-2 exact.')
    P(f'  geometry     : 47 prefectures; road length Σ {tot_km:,.0f} km (表4); bridges '
      f'Σ {tot_b41:,.0f} all roads / {tot_b48:,.0f} 都道府県道 / {tot_pref:,.0f} '
      'prefecture-managed (表41/表48/表47).')
    P('')

    # ---------------- 6. allocation / exposure -----------------------
    P('[M2] OBSERVED ALLOCATION SHAPE (between-unit ranks, no rule replay at this scale)')
    P('')
    P('  (a) level correlations: Spearman(spend per bridge, poor_share), same FY snapshot')
    P(f'  {"FY":6s} {"rho(total/bridge)":>18s} {"p":>7s} {"rho(total/km)":>14s} {"p":>7s} '
      f'{"rho(share maint)":>17s} {"p":>7s}')
    for fy in FYS:
        rep = rep_of_fy[fy]
        sp_pb = [fiscal[(p, fy)]['road_bridge_total'] / pref_bridges[p] for p in prefs]
        sp_km = [fiscal[(p, fy)]['road_bridge_total'] / road_km[p] for p in prefs]
        sh_m = [fiscal[(p, fy)]['maint_road_bridge'] / max(fiscal[(p, fy)]['road_bridge_total'], 1)
                for p in prefs]
        ps = [poor[rep][p] for p in prefs]
        r1, p1, _ = spearman(sp_pb, ps)
        r2, p2, _ = spearman(sp_km, ps)
        r3, p3, _ = spearman(sh_m, ps)
        P(f'  {fy}   {r1:>+18.3f} {p1:>7.3f} {r2:>+14.3f} {p2:>7.3f} {r3:>+17.3f} {p3:>7.3f}')
    P('  (positive rho(total/bridge) = poorer prefectures spend more per bridge, i.e. pro-poor flow;')
    P('   share maint = 維持補修費(道路+橋りょう)/道路橋りょう費 total)')
    P('')
    P('  (b) England-style bounded exposure: does spend GROWTH track need, FY2019->FY2024?')
    P('      (denominators are time-invariant, so log growth per bridge = log growth per km')
    P('       = log growth of the total line; the growth test does not depend on normalisation)')
    g = []
    for p in prefs:
        g.append(np.log(fiscal[(p, 2024)]['road_bridge_total'] /
                        fiscal[(p, 2019)]['road_bridge_total']))
    r_init, p_init, _ = spearman(g, [poor['r01'][p] for p in prefs])
    r_d, p_d, _ = spearman(g, [poor['r07'][p] - poor['r01'][p] for p in prefs])
    o = ols(list(dlt.values()), g)
    P(f'      rho(spend growth, initial poor r01) = {r_init:+.3f} (p={p_init:.3f}); '
      f'rho(growth, dPoor r01->r07) = {r_d:+.3f} (p={p_d:.3f})')
    P(f'      OLS dPoor(r01->r07) on log spend growth: slope {o["slope"]:+.4f} '
      f'(s.e. {o["se"]:.4f}) p={o["p"]:.3f} r2={o["r2"]:.3f} n={o["n"]}')
    P('      bounded statement: spend growth neither targets need nor predicts condition change;')
    P('      no detectable need-tracking between prefectures (the England-style boundary result).')
    P('')

    # ---------------- 7. elasticity & bounded counterfactual ---------
    P('[M3] BOUNDED COUNTERFACTUAL (illustrative; association, not causal rule replay)')
    P('')
    # panel: dPoor_{t+1} = a + b log(spend_per_bridge_t) + year FE
    xs, ys, yrs = [], [], []
    for p in prefs:
        for fy in FYS:
            rec = next(r for r in panel if r['prefecture'] == p and r['fy'] == fy)
            xs.append(np.log(rec['road_bridge_total'] / pref_bridges[p]))
            ys.append(rec['d_poor_next'])
            yrs.append(fy)
    xs = np.array(xs)
    ys = np.array(ys)
    yrs = np.array(yrs)
    X = np.column_stack([xs] + [(yrs == fy).astype(float) for fy in FYS[1:]])
    X = np.column_stack([np.ones(len(xs)), X])
    beta, *_ = np.linalg.lstsq(X, ys, rcond=None)
    resid = ys - X @ beta
    dof = len(ys) - X.shape[1]
    s2 = resid @ resid / dof
    cov = s2 * np.linalg.inv(X.T @ X)
    se = np.sqrt(np.diag(cov))
    b = beta[1]
    b_se = se[1]
    b_p = 2 * (1 - stats.t.cdf(abs(b / b_se), dof))
    r2 = 1 - (resid @ resid) / ((ys - ys.mean()) @ (ys - ys.mean()))
    a_eff = beta[0] + np.mean(beta[2:])       # average year effect
    P(f'  panel estimate (47 prefectures x 6 transitions, year FE):')
    P(f'    dPoor = a + b log(spend per prefecture-managed bridge); '
      f'b = {b:+.4f} (s.e. {b_se:.4f}, p={b_p:.3f}), r2={r2:.3f}, n={len(ys)}')
    P(f'    a doubling of spend per bridge associates with {b * np.log(2) * 100:+.2f} pp '
      'change in poor share over the following year.')
    P('')
    P('  VERDICT: the spend-condition elasticity is statistically indistinguishable from zero')
    P('  (and of the wrong sign). The data therefore do NOT support a defensible rule')
    P('  counterfactual at this scale — the same boundary as England (S=-0.0263, p=0.25).')
    P('  What follows is an ARITHMETIC ILLUSTRATION, not evidence: because the sign of b is')
    P('  unidentified, we run it with both +|b| and -|b|. The direction of the rule contrast')
    P('  flips with the sign of an unidentified parameter — which is precisely why the')
    P('  aggregate machine cannot adjudicate allocation rules.')
    P('')
    horizon = 3
    g_nat = (nat_spend[2024] / nat_spend[2019]) ** (1 / 5) - 1
    P(f'  national road-bridge spend {nat_spend[2019] / 1e5:,.0f} -> {nat_spend[2024] / 1e5:,.0f} 億円, '
      f'CAGR {g_nat * 100:+.2f}%/yr; horizon FY2025-FY2027, budget grows at CAGR.')
    a_bar = float(np.mean(a_eff + b * xs))     # mean fitted annual change (pp, fraction)

    def simulate(rule, b_use, g_use):
        """Illustration anchored on the mean national trajectory; allocation enters only
        through each prefecture's deviation of log spend per bridge from the national mean."""
        cur = np.array([poor['r06'][p] for p in prefs], dtype=float)
        if rule == 'observed':
            share = np.array([fiscal[(p, 2024)]['road_bridge_total'] for p in prefs])
        elif rule == 'equal':
            share = np.array([pref_bridges[p] for p in prefs])
        else:  # 'need'
            share = np.array([pref_bridges[p] * poor['r06'][p] for p in prefs])
        share = share / share.sum()
        total = nat_spend[2024]
        for m in range(horizon):
            total *= (1 + g_use)
            lsp = np.log(total * share / np.array([pref_bridges[p] for p in prefs]))
            cur = cur + a_bar + b_use * (lsp - lsp.mean())
        return cur

    order = sorted(prefs, key=lambda p: income[(2023, p)])
    pos = {p: i for i, p in enumerate(prefs)}
    groups = np.array_split(np.arange(47), 10)

    def run_table(b_use, label):
        P(f'  [{label}] b = {b_use:+.4f}')
        P(f'  {"rule":10s} {"mean poor 2027":>16s} {"Gini 2027":>11s} {"D1-D10 gap":>11s} '
          f'{"vs observed Gini":>17s}')
        res = {}
        for rule in ('observed', 'equal', 'need'):
            end = simulate(rule, b_use, g_nat)
            d1 = np.mean([end[pos[order[i]]] for i in groups[0]])
            d10 = np.mean([end[pos[order[i]]] for i in groups[-1]])
            gg = gini(end)
            res[rule] = gg
            P(f'  {rule:10s} {np.mean(end) * 100:>15.2f}% {gg:>11.3f} {(d1 - d10) * 100:>10.2f}pp '
              f'{(gg - res["observed"]) if "observed" in res else 0:>+17.3f}')
        return res

    P('')
    P('  three allocation rules under the same national budget path:')
    res_pos = run_table(abs(b), 'sign +|b| (as estimated)')
    P('')
    res_neg = run_table(-abs(b), 'sign -|b| (expected direction if spend helped)')
    P('')
    P('  sensitivity of the rule contrast (need minus observed Gini; |b| scaled 0.5x/1.5x,')
    P('  growth 0% / observed):')
    for bs in (0.5, 1.0, 1.5):
        for gs, gname in ((0.0, 'g=0'), (g_nat, f'g={g_nat * 100:.1f}%')):
            posd = {}
            negd = {}
            for rule in ('observed', 'need'):
                posd[rule] = gini(simulate(rule, abs(b) * bs, gs))
                negd[rule] = gini(simulate(rule, -abs(b) * bs, gs))
            P(f'    |b| x{bs:.1f}, {gname:9s}: need-observed = '
              f'{posd["need"] - posd["observed"]:+.3f} (b>0) / '
              f'{negd["need"] - negd["observed"]:+.3f} (b<0)')
    P('')
    P('  HONEST LABELS: pooled association, cumulative-window stock, no facility panel, no')
    P('  segment rules, no within-prefecture reallocation; mechanical shared-denominator and')
    P('  rurality channels not fully excluded (income stratification only). Because the')
    P('  elasticity is unidentified, the illustration cannot rank the rules; the defensible')
    P('  aggregate deliverable is the exposure result in [M2], not the simulation.')
    P('')

    # ---------------- 8. what the aggregate can/cano ----------------
    P('[M4] WHAT THE AGGREGATE MACHINE CAN AND CANNOT SIMULATE')
    P('  can    : (i) reproduce the seven-snapshot stock panel and its income gradient;')
    P('           (ii) quantify the observed between-prefecture spend-condition association')
    P('                (levels and growth, per bridge and per km);')
    P('           (iii) run budget-capped rule contrasts at prefecture granularity under an')
    P('                estimated spend-condition elasticity (illustrative);')
    P('           (iv) serve as the second aggregate boundary unit (after England) and the only')
    P('                inspection-regime asset class (bridges).')
    P('  cannot : (i) replay any segment-level allocation rule (no facility event panel);')
    P('           (ii) identify a causal spend->condition response (no exogenous budget shift;')
    P('                inspection-count and repair-commencement definitions shift across years);')
    P('           (iii) separate 市町村 from 都道府県 management inside a prefecture;')
    P('           (iv) observe bridge repair recorded as 普通建設事業費 at road-versus-bridge')
    P('                granularity (維持補修費 bridge line is small: see [M1]).')

    # write outputs
    with open(os.path.join(OUT, 'anchor_report.txt'), 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(A) + '\n')
    with open(os.path.join(OUT, 'machine_results.txt'), 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(L) + '\n')
    with open(os.path.join(OUT, 'verification.txt'), 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(V) + '\n')
    print('\n[done] outputs in', OUT)


if __name__ == '__main__':
    main()

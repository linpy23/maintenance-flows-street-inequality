# -*- coding: utf-8 -*-
"""
JP road data free-layer precheck (Paper 18 extension scoping).
Sources: MLIT 道路メンテナンス年報 (R01-R07), 内閣府 県民経済計算 (FY2011-2023).
Outputs: parsed CSVs + data/processed/jp_precheck_out.txt
"""
import sys, os, re, subprocess, io, glob, warnings
warnings.filterwarnings('ignore')
import pandas as pd
import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))

RAW = os.path.join(ROOT, 'data', 'raw', 'jp')
PROC = os.path.join(ROOT, 'data', 'processed')

PREF_ORDER = ['北海道','青森県','岩手県','宮城県','秋田県','山形県','福島県','茨城県','栃木県','群馬県',
 '埼玉県','千葉県','東京都','神奈川県','新潟県','富山県','石川県','福井県','山梨県','長野県',
 '岐阜県','静岡県','愛知県','三重県','滋賀県','京都府','大阪府','兵庫県','奈良県','和歌山県',
 '鳥取県','島根県','岡山県','広島県','山口県','徳島県','香川県','愛媛県','高知県','福岡県',
 '佐賀県','長崎県','熊本県','大分県','宮崎県','鹿児島県','沖縄県']

# report year -> (fiscal year label, snapshot date, income FY to join)
REPORT_META = {
 'r01': ('FY2019','2020-03-31','2019'), 'r02': ('FY2020','2021-03-31','2020'),
 'r03': ('FY2021','2022-03-31','2021'), 'r04': ('FY2022','2023-03-31','2022'),
 'r05': ('FY2023','2024-03-31','2023'), 'r06': ('FY2024','2025-03-31','2023'),
 'r07': ('FY2025','2026-03-31','2023'),
}
# manager group letters: c=地方公共団体, k=国土交通省, n=高速道路会社, z=全道路管理者
FAC = {1:'橋梁', 2:'トンネル', 3:'附属物等'}

def pdftotext(path, layout=True):
    cmd = ['pdftotext', '-enc', 'UTF-8'] + (['-layout'] if layout else []) + [path, '-']
    r = subprocess.run(cmd, capture_output=True)
    return r.stdout.decode('utf-8', errors='replace')

def parse_counts_horizontal(txt, pref_list=PREF_ORDER):
    """horizontal z1-1: 管理施設数 <47 nums + 合計> ... 3 blocks. Used for R03/R04 where c/k/n absent."""
    out = {}
    for label in ['管理施設数','うち点検対象施設数','点検実施数']:
        idx = txt.find(label)
        if idx < 0: continue
        seg = txt[idx+len(label):]
        for nxt in ['うち点検対象施設数','点検実施数']:
            if nxt != label:
                j = seg.find(nxt)
                if j >= 0: seg = seg[:j]
        nums = [int(x.replace(',','')) for x in re.findall(r'\d[\d,]*', seg)]
        if len(nums) >= 48:
            vals = nums[:48]
            if vals[47] == sum(vals[:47]):
                out[label] = vals[:47]
    return out

def _words_row_parse(pdf_path, ncols, names=PREF_ORDER, min_nums=None):
    """Generic coordinate-based table parse: rows keyed by prefecture-name words;
    numbers in the same y-band sorted by x -> ncols values. Returns dict name->tuple."""
    import pdfplumber
    if min_nums is None: min_nums = ncols
    out = {}
    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            words = page.extract_words(use_text_flow=False, keep_blank_chars=False)
            name_words = [w for w in words if w['text'] in set(names) or w['text'] == '合計']
            num_words = [w for w in words if re.fullmatch(r'\d[\d,]*', w['text'])]
            if not name_words:
                continue
            ys = sorted((w['top']+w['bottom'])/2 for w in name_words)
            row_h = float(np.median(np.diff(ys))) if len(ys) > 1 else 11.0
            for nw in name_words:
                ny = (nw['top']+nw['bottom'])/2
                band = [w for w in num_words if abs((w['top']+w['bottom'])/2 - ny) <= 0.55*row_h]
                band.sort(key=lambda w: w['x0'])
                if len(band) < min_nums:
                    continue
                vals = [int(w['text'].replace(',','')) for w in band[:ncols]]
                out[nw['text']] = tuple(vals)
    return out

def parse_agg():
    """Parse all aggregate prefecture tables -> long CSV (pdfplumber coordinate-based)."""
    rows = []
    fails = []
    for y in ['r01','r02','r03','r04','r05','r06','r07']:
        d = os.path.join(RAW, f'menten_{y}', 'pdf_agg')
        for fac_code, facname in FAC.items():
            # -2 files: 判定区分内訳 (per prefecture: 合計 I II III IV; IV may be omitted when all zero)
            for grp in ['c','k','n','z']:
                f = os.path.join(d, f'{grp}{fac_code}-2.pdf')
                if not os.path.exists(f): continue
                parsed = _words_row_parse(f, 5, min_nums=4)
                ok = 0
                for name, vals in parsed.items():
                    if name == '合計': continue
                    if name not in PREF_ORDER: continue
                    tot, i, ii, iii = vals[0], vals[1], vals[2], vals[3]
                    iv = vals[4] if len(vals) >= 5 else 0
                    if abs(i+ii+iii+iv - tot) > 2:
                        # zero-omitted IV misalignment: try shifted assignment
                        alt = vals[1:]
                        if len(alt) >= 4 and abs(sum(alt) - tot) <= 2:
                            i, ii, iii, iv = alt[0], alt[1], alt[2], (alt[3] if len(alt) > 3 else 0)
                            fails.append(f'{y}/{grp}{fac_code}-2 {name}: IV-shift fixed')
                        else:
                            fails.append(f'{y}/{grp}{fac_code}-2 {name}: sum mismatch {vals}')
                            continue
                    rows.append(dict(report=y, fy=REPORT_META[y][0], snap=REPORT_META[y][1],
                                     grp=grp, fac=facname, prefecture=name, total=tot,
                                     I=i, II=ii, III=iii, IV=iv))
                    ok += 1
                if ok < 47:
                    fails.append(f'{y}/{grp}{fac_code}-2 rows={ok}/47')
            # -1 files: 管理/対象/実施数 (vertical, 3 numbers per row)
            for grp in ['c','k','n']:
                f = os.path.join(d, f'{grp}{fac_code}-1.pdf')
                if not os.path.exists(f): continue
                parsed = _words_row_parse(f, 3)
                if len([k for k in parsed if k in PREF_ORDER]) < 40:
                    txt = pdftotext(f)
                    ph = parse_counts_horizontal(txt)
                    if ph:
                        for label, vals in ph.items():
                            for name, v in zip(PREF_ORDER, vals):
                                rows.append(dict(report=y, fy=REPORT_META[y][0], snap=REPORT_META[y][1],
                                                 grp=grp, fac=facname, prefecture=name, **{label: v}))
                        continue
                    fails.append(f'{y}/{grp}{fac_code}-1 rows={len(parsed)}')
                for name, vals in parsed.items():
                    if name not in PREF_ORDER: continue
                    rows.append(dict(report=y, fy=REPORT_META[y][0], snap=REPORT_META[y][1],
                                     grp=grp, fac=facname, prefecture=name,
                                     managed=vals[0], target=vals[1], inspected=vals[2]))
    df = pd.DataFrame(rows)
    j = df[df['total'].notna()]
    bad = j[np.abs(j['I']+j['II']+j['III']+j['IV'] - j['total']) > 2]
    print(f'[parse_agg] rows={len(df)}, 判定区分 rows={len(j)}, sum-mismatch rows={len(bad)}')
    print(f'[parse_agg] fails ({len(fails)}): {fails[:12]}')
    out = os.path.join(PROC, 'jp_agg_parsed.csv')
    df.to_csv(out, index=False, encoding='utf-8-sig')
    return df

def parse_ken_repair(only_these=None):
    """Parse ken/ PDFs (R05-R07): repair commencement/completion rates.

    Page layout (landscape): 1巡目 table LEFT, 2巡目 table RIGHT, side by side.
    Each table: 県内 block (above 全国 label) and 全国 block (below).
    Numbers sorted by x within a block = [A, B, 着手増, C, 完了増].
    """
    import pdfplumber
    rows = []
    fails = []
    for y in ['r05','r06','r07']:
        d = os.path.join(RAW, f'menten_{y}', 'pdf_ken')
        for f in sorted(glob.glob(os.path.join(d, '*.pdf'))):
            base = os.path.basename(f)
            if only_these and base not in only_these: continue
            m = re.match(r'(\d+)-(\d+)\.pdf', base)
            if not m: continue
            pref = PREF_ORDER[int(m.group(1))-1]
            fac = FAC[int(m.group(2))]
            try:
                with pdfplumber.open(f) as pdf:
                    page = pdf.pages[0]
                    words = page.extract_words(use_text_flow=False, keep_blank_chars=False)
                    def y_of(snippet):
                        for w in words:
                            if snippet in w['text']:
                                return (w['top'] + w['bottom'])/2
                        return None
                    rec = dict(report=y, prefecture=pref, fac=fac)
                    h_sec = y_of('修繕等措置の状況')
                    if h_sec is None: h_sec = 0
                    num_words = [w for w in words
                                 if re.fullmatch(r'\d[\d,]*', w['text']) and w['top'] > h_sec]
                    if not num_words:
                        fails.append(f'{y}/{base}: no numbers')
                        continue
                    # boundary between prefecture/national blocks = largest y-gap among number rows
                    ys = sorted((w['top']+w['bottom'])/2 for w in num_words)
                    gaps = [(ys[i+1]-ys[i], (ys[i]+ys[i+1])/2) for i in range(len(ys)-1)]
                    zy = max(gaps, key=lambda g: g[0])[1] if gaps else None
                    zk = [w for w in words if w['text'] == '全国' and w['top'] > h_sec + 40]
                    if zk and (zy is None or max(g[0] for g in gaps) < 30):
                        zy = min((w['top'] for w in zk), default=zy) - 25
                    mid_x = (page.width)/2
                    # repair tables: one per inspection cycle, side by side; labels from ○N巡目 headers
                    hdrs = []
                    for w in words:
                        mm = re.search(r'([１２３４５６７８９])巡目の点検', w['text'])
                        if mm and w['top'] > h_sec - 30:
                            hdrs.append((w['x0'], mm.group(1)))
                    hdrs = sorted(set(hdrs))
                    parsed = {}
                    if not hdrs:
                        fails.append(f'{y}/{base}: no cycle headers')
                        continue
                    for hx, hlab in hdrs:
                        side = 'L' if hx < mid_x else 'R'
                        hlab = hlab.translate(str.maketrans('０１２３４５６７８９', '0123456789'))
                        which = hlab + '巡目'
                        sel = [w for w in num_words if (w['x0'] < mid_x) == (side == 'L')]
                        if not sel:
                            continue
                        pref_sel = [w for w in sel if w['top'] < zy]
                        if len(pref_sel) >= 3:
                            vals = [int(w['text'].replace(',','')) for w in sorted(pref_sel, key=lambda w: w['x0'])]
                            v = vals[-5:] if len(vals) > 5 else vals
                            # expected [A, B, 着手増, C, 完了増]; tolerate omissions
                            cands = []
                            if len(v) == 5:
                                cands = [(v[0], v[1], v[3])]
                            elif len(v) == 4:
                                cands = [(v[0], v[1], v[2]), (v[0], v[1], v[3])]
                            elif len(v) == 3:
                                cands = [(v[0], v[1], v[2])]
                            for A, B, C in cands:
                                if A > 0 and B <= A + 2 and C <= B + 2:
                                    parsed[which] = dict(A=A, B=B, C=C,
                                                         BA=round(100*B/A), CA=round(100*C/A))
                                    break
                            if which not in parsed and len(v) >= 3 and v[0] == 0:
                                parsed[which] = dict(A=0, B=0, C=0, BA=np.nan, CA=np.nan)
                    if not parsed:
                        fails.append(f'{y}/{base}: no block parsed')
                        continue
                    rec.update({f'{k}_{kk}': v for k, b in parsed.items() for kk, v in b.items()})
                    rows.append(rec)
            except Exception as e:
                fails.append(f'{y}/{base}: {type(e).__name__} {e}')
    df = pd.DataFrame(rows)
    print(f'[parse_ken] rows={len(df)}, fails={len(fails)}')
    if fails: print('  first fails:', fails[:8])
    out = os.path.join(PROC, 'jp_ken_repair.csv')
    df.to_csv(out, index=False, encoding='utf-8-sig')
    return df

def parse_micro():
    """Aggregate facility-level xlsx (inspected cohort of each FY) to prefecture level."""
    rows = []
    colmap = {}
    for y, snap in [('r05','2024-03-31'),('r06','2025-03-31'),('r07','2026-03-31')]:
        d = os.path.join(RAW, f'menten_{y}', 'xls')
        for f, fac, grp in [('01-1.xlsx','橋梁','国'), ('01-2.xlsx','橋梁','高速'), ('01-3.xlsx','橋梁','地方'),
                            ('02-1.xlsx','トンネル','国'), ('02-3.xlsx','トンネル','地方'),
                            ('05-1.xlsx','横断歩道橋','国'), ('05-3.xlsx','横断歩道橋','地方'),
                            ('06-1.xlsx','門型標識等','国'), ('06-3.xlsx','門型標識等','地方')]:
            p = os.path.join(d, f)
            if not os.path.exists(p): continue
            try:
                df = pd.read_excel(p, header=2)
                cols = list(df.columns)
                pref_col = [c for c in cols if '都道府県名' in str(c)]
                judge_col = [c for c in cols if '判定区分' in str(c)]
                if not pref_col or not judge_col:
                    print(f'  [micro skip] {y}/{f}: cols {cols[:6]}')
                    continue
                d2 = df[[pref_col[0], judge_col[0]]].dropna()
                d2.columns = ['pref','judge']
                # year column if exists (架設年度/完成年次)
                ycol = [c for c in cols if ('架設' in str(c) or '完成' in str(c))]
                g = d2.groupby('pref').agg(n=('judge','size'),
                                           poor=('judge', lambda s: s.isin(['Ⅲ','Ⅳ']).sum()))
                g['poor_share'] = g['poor']/g['n']
                for pref, r in g.iterrows():
                    rows.append(dict(report=y, snap=snap, fac=fac, grp=grp, prefecture=pref,
                                     n=int(r['n']), poor=int(r['poor']), poor_share=float(r['poor_share'])))
            except Exception as e:
                print(f'  [micro fail] {y}/{f}: {e}')
    df = pd.DataFrame(rows)
    print(f'[parse_micro] rows={len(df)}')
    out = os.path.join(PROC, 'jp_micro_pref.csv')
    df.to_csv(out, index=False, encoding='utf-8-sig')
    return df

def _read_soukatu(path, key):
    xl = pd.ExcelFile(path)
    df = xl.parse(xl.sheet_names[0], header=None)
    hdr = df.iloc[3]  # row containing 平成23年度...
    year_cols = [i for i, c in enumerate(hdr) if isinstance(c, str) and '年度' in c]
    data = df.iloc[5:, [0, 1] + year_cols].reset_index(drop=True)
    n = len(year_cols)
    data.columns = ['code', 'name'] + list(range(2011, 2011 + n))
    data = data[data['name'].isin(PREF_ORDER)].copy()
    long = data.melt(id_vars=['code', 'name'], var_name='fy', value_name=key)
    long['fy'] = long['fy'].astype(int)
    long[key] = pd.to_numeric(long[key].astype(str).str.replace(',', ''), errors='coerce')
    return long

def parse_income():
    """県民経済計算 soukatu tables (平成27年基準, 令和5年度推計=42県部分发布) -> long CSV.
    Units: 県民所得=百万円, 1人当たり県民所得=千円, 総人口=人, 県内総生産=百万円.
    5 prefectures (石川/奈良/徳島/香川/宮崎) missing -> filled from 令和4年度 file (same 2015 base);
    FY2023 for those 5 filled with their FY2022 value (source_note records it)."""
    frames = {}
    for key, f in [('income', 'soukatu5.xlsx'), ('income_pc', 'soukatu7.xlsx'),
                   ('pop', 'soukatu9.xlsx'), ('gdp', 'soukatu1.xlsx')]:
        base = _read_soukatu(os.path.join(RAW, 'kenmin', f), key)
        fall = _read_soukatu(os.path.join(RAW, 'kenmin', f'{f.replace(".xlsx", "")}_2022base.xlsx'), key)
        missing = base[key].isna()
        # fill by (name, fy) from the 2022file
        base = base.merge(fall[['name', 'fy', key]].rename(columns={key: key + '_f'}),
                          on=['name', 'fy'], how='left')
        base[key] = base[key].fillna(base[key + '_f'])
        base = base.drop(columns=[key + '_f'])
        # FY2023 for still-missing prefectures: use their FY2022
        m23 = base[(base['fy'] == 2023) & base[key].isna()].index
        for i in m23:
            nm = base.loc[i, 'name']
            v22 = base[(base['name'] == nm) & (base['fy'] == 2022)][key].values
            if len(v22) and not np.isnan(v22[0]):
                base.loc[i, key] = v22[0]
        base['source_note'] = '2023file'
        base.loc[missing, 'source_note'] = 'filled_2022file'
        print(f'  [income] {key}: filled {int(missing.sum())} cells from 2022file (+FY2023 proxy for {len(m23)} prefs)')
        frames[key] = base
    out = frames['income'].merge(frames['income_pc'][['code', 'name', 'fy', 'income_pc']], on=['code', 'name', 'fy']).merge(
          frames['pop'][['code', 'name', 'fy', 'pop']], on=['code', 'name', 'fy']).merge(
          frames['gdp'][['code', 'name', 'fy', 'gdp']], on=['code', 'name', 'fy'])
    out = out.rename(columns={'name': 'prefecture'})
    print(f'[parse_income] rows={len(out)}, prefectures={out.prefecture.nunique()}, fy {out.fy.min()}-{out.fy.max()}')
    p = os.path.join(PROC, 'jp_income.csv')
    out.to_csv(p, index=False, encoding='utf-8-sig')
    return out

# ---------------- analysis ----------------

def spearman(x, y):
    from scipy import stats
    m = pd.DataFrame({'x':x,'y':y}).dropna()
    if len(m) < 10: return np.nan, np.nan, len(m)
    r, p = stats.spearmanr(m['x'], m['y'])
    return r, p, len(m)

def ols(y, x):
    from scipy import stats as st
    m = pd.DataFrame({'y':y,'x':x}).dropna()
    if len(m) < 10: return None
    b, a, r, p, se = st.linregress(m['x'], m['y'])
    return dict(slope=b, r2=r**2, p=p, n=len(m))

OUT_LINES = []

def main():
    global OUT_LINES
    os.makedirs(PROC, exist_ok=True)
    agg = parse_agg()
    ken = parse_ken_repair()
    micro = parse_micro()
    inc = parse_income()

    def P(s=''):
        OUT_LINES.append(s)
        print(s)

    P('='*100)
    P('JAPAN ROAD DATA FREE-LAYER PRECHECK  (Paper 18 extension scoping)')
    P('='*100)

    # ---- build condition panel (long -> wide) ----
    j = agg[agg['total'].notna()].copy()
    j['poor'] = j['III'] + j['IV']
    j['poor_share'] = j['poor']/j['total']
    j['judged_share'] = j['total']  # placeholder
    # inspection rate from -1 tables
    c1 = agg[agg['managed'].notna()].copy()
    c1['insp_rate'] = c1['inspected']/c1['target']

    P('\n[1] PANEL SUMMARY')
    P(f'  agg rows={len(agg)} | condition rows={len(j)} | count rows={len(c1)}')
    for y in ['r01','r02','r03','r04','r05','r06','r07']:
        sub = j[(j['report']==y)&(j['grp']=='c')&(j['fac']=='橋梁')]
        P(f"  {y} {REPORT_META[y][0]} snap={REPORT_META[y][1]}: 地方橋梁 judged={sub['total'].sum():,}  pref-mean poor_share={sub['poor_share'].mean()*100:.2f}%  range=[{sub['poor_share'].min()*100:.1f}%,{sub['poor_share'].max()*100:.1f}%]")

    # ---- stock x income ----
    P('\n[2] STOCK x INCOME (cross-section, per snapshot)')
    P('  poor_share = (III+IV)/judged, local public bodies bridges (c1-2); income = 1人当たり県民所得, log')
    incmap = inc[['prefecture','fy','income_pc']].copy()
    incmap['fy'] = incmap['fy'].astype(int)
    for y in ['r01','r02','r03','r04','r05','r06','r07']:
        sub = j[(j['report']==y)&(j['grp']=='c')&(j['fac']=='橋梁')&(j['prefecture']!='合計')].copy()
        fy = int(REPORT_META[y][2])
        m = sub.merge(incmap[incmap['fy']==fy], on='prefecture', how='inner')
        r, p, n = spearman(m['poor_share'], np.log(m['income_pc']))
        r2, p2, n2 = spearman(m['poor_share'], m['income_pc'])
        P(f"  {y} ({fy}): n={n}  rho(log income)={r:+.3f} p={p:.3f} | rho(level)={r2:+.3f} p={p2:.3f} | min-share {m.poor_share.idxmin()} {m.loc[m.poor_share.idxmin(),'prefecture']} {m.poor_share.min()*100:.1f}%  max {m.loc[m.poor_share.idxmax(),'prefecture']} {m.poor_share.max()*100:.1f}%")

    P('\n  [2b] by manager group, latest snapshot r07 (income FY2023):')
    for grp, glabel in [('c','地方公共団体'),('z','全道路管理者'),('k','国土交通省'),('n','高速道路会社')]:
        for fac in ['橋梁','トンネル','附属物等']:
            sub = j[(j['report']=='r07')&(j['grp']==grp)&(j['fac']==fac)&(j['prefecture']!='合計')]
            if len(sub) < 47: continue
            m = sub.merge(incmap[incmap['fy']==2023], on='prefecture', how='inner')
            r, p, n = spearman(m['poor_share'], np.log(m['income_pc']))
            P(f"    {glabel:8s} {fac}: n={n} rho={r:+.3f} p={p:.3f}")

    # ---- inspection rate (flow) x income ----
    P('\n[2c] inspection rate (実施数/対象) x income, 地方 bridges:')
    for y in ['r01','r05','r07']:
        sub = c1[(c1['report']==y)&(c1['grp']=='c')&(c1['fac']=='橋梁')].copy()
        fy = int(REPORT_META[y][2])
        m = sub.merge(incmap[incmap['fy']==fy], on='prefecture', how='inner')
        r, p, n = spearman(m['insp_rate'], np.log(m['income_pc']))
        P(f"  {y}: n={n} rho={r:+.3f} p={p:.3f} | mean rate={m.insp_rate.mean()*100:.1f}%")

    # ---- dynamics: beta convergence ----
    P('\n[3] DYNAMICS (prefecture panel of poor_share, local bridges)')
    wide = j[(j['grp']=='c')&(j['fac']=='橋梁')&(j['prefecture']!='合計')].pivot_table(
        index='prefecture', columns='report', values='poor_share').reset_index()
    pairs = [('r01','r04'), ('r01','r05'), ('r01','r06'), ('r01','r07'), ('r05','r07'), ('r06','r07')]
    for a, b in pairs:
        d = wide[['prefecture', a, b]].dropna().copy()
        d['delta'] = d[b] - d[a]
        o = ols(d['delta'], d[a])
        rho, p, n = spearman(d['delta'], d[a])
        P(f"  d(poor) {a}->{b}: n={n} beta={o['slope']:+.4f} p={o['p']:.4f} r2={o['r2']:.3f} | spearman(delta,initial)={rho:+.3f} p={p:.3f} | mean delta={d.delta.mean()*100:+.2f}pp")
    # rank persistence
    for a, b in [('r01','r07')]:
        d = wide.dropna(subset=[a,b])
        rho, p, n = spearman(d[a], d[b])
        P(f"  rank persistence {a}->{b}: spearman={rho:+.3f} p={p:.3f} (n={n})")
    # increment mix: condition of newly judged stock
    P('\n  [3b] condition mix of the increment (newly judged stock, local bridges):')
    for a, b in [('r01','r07')]:
        ja = j[(j['report']==a)&(j['grp']=='c')&(j['fac']=='橋梁')&(j['prefecture']!='合計')][['prefecture','total','poor']]
        jb = j[(j['report']==b)&(j['grp']=='c')&(j['fac']=='橋梁')&(j['prefecture']!='合計')][['prefecture','total','poor']]
        d = ja.merge(jb, on='prefecture', suffixes=('_a','_b'))
        d['inc_poor_share'] = (d.poor_b - d.poor_a)/(d.total_b - d.total_a)
        d['d_poor_share'] = d.poor_b/d.total_b - d.poor_a/d.total_a
        m = d.merge(incmap[incmap['fy']==2023], on='prefecture')
        r, p, n = spearman(m['inc_poor_share'], np.log(m['income_pc']))
        P(f"    net dPoor/net dJudged (r01->r07) vs income: rho={r:+.3f} p={p:.3f} (n={n}); mean ratio={d.inc_poor_share.mean()*100:.1f}%; judged +{d.total_b.sum()-d.total_a.sum():,}")

    # ---- intensity: repair rates (ken PDFs) ----
    P('\n[4] INTENSITY (repair commencement/completion rates from per-prefecture PDFs)')
    if len(ken):
        kr = ken[(ken['fac']=='橋梁')].copy()
        P(f"  parsed ken bridge rows={len(kr)} of expected 47x3")
        for y in ['r05','r06','r07']:
            s = kr[kr['report']==y]
            for w in ['1巡目','2巡目']:
                col = f'{w}_BA'
                if col in s and s[col].notna().sum() >= 40:
                    P(f"  {y} {w} 着手率: n={s[col].notna().sum()} mean={s[col].mean():.1f}% median={s[col].median():.1f}% min={s[col].min():.0f}% max={s[col].max():.0f}%")
        # repair x income
        s = kr[(kr['report']=='r05')].merge(incmap[incmap['fy']==2023], on='prefecture')
        for w in ['1巡目','2巡目']:
            for col in [f'{w}_BA', f'{w}_CA']:
                r, p, n = spearman(s[col], np.log(s['income_pc']))
                P(f"  r05 {col} vs log income: rho={r:+.3f} p={p:.3f} n={n}")
        # repair intensity vs subsequent change in poor share
        dchg = wide[['prefecture','r05','r07']].dropna().copy()
        dchg['d_poor_05_07'] = dchg['r07'] - dchg['r05']
        m = s.merge(dchg[['prefecture','r05','d_poor_05_07']], on='prefecture')
        for w in ['1巡目','2巡目']:
            r, p, n = spearman(m[f'{w}_BA'], m['d_poor_05_07'])
            r2, p2, n2 = spearman(m[f'{w}_BA'], m['r05'])
            P(f"  r05 {w} 着手率 vs d(poor) r05->r07: rho={r:+.3f} p={p:.3f} n={n} | vs level r05: rho={r2:+.3f} p={p2:.3f}")

    # ---- microdata cohort checks ----
    P('\n[5] MICRODATA (FY inspection cohort) checks, r07:')
    if len(micro):
        for grp in ['国','地方','高速']:
            s = micro[(micro['report']=='r07')&(micro['fac']=='橋梁')&(micro['grp']==grp)]
            if not len(s): continue
            m = s.merge(incmap[incmap['fy']==2023], on='prefecture')
            r, p, n = spearman(m['poor_share'], np.log(m['income_pc']))
            P(f"  橋梁 cohort {grp}: n_pref={len(s)} total_n={s.n.sum():,} mean poor_share={s.poor.sum()/s.n.sum()*100:.2f}% rho(log inc)={r:+.3f} p={p:.3f}")
        # cohort poor share vs stock poor share (same year, local)
        st = j[(j['report']=='r07')&(j['grp']=='c')&(j['fac']=='橋梁')&(j['prefecture']!='合計')][['prefecture','poor_share']]
        co = micro[(micro['report']=='r07')&(micro['fac']=='橋梁')&(micro['grp']=='地方')][['prefecture','poor_share']]
        d = st.merge(co, on='prefecture', suffixes=('_stock','_cohort'))
        rho, p, n = spearman(d['poor_share_stock'], d['poor_share_cohort'])
        P(f"  stock vs cohort poor-share correlation (r07, local bridges): rho={rho:+.3f} p={p:.3f} n={n}")

    # ---- tunnel / appendage dynamics for completeness ----
    P('\n[6] tunnels/appendages stock x income at r07 (all managers z):')
    for fac in ['トンネル','附属物等']:
        sub = j[(j['report']=='r07')&(j['grp']=='z')&(j['fac']==fac)&(j['prefecture']!='合計')]
        m = sub.merge(incmap[incmap['fy']==2023], on='prefecture')
        r, p, n = spearman(m['poor_share'], np.log(m['income_pc']))
        P(f"  {fac}: n={n} rho={r:+.3f} p={p:.3f} | mean poor_share={m.poor_share.mean()*100:.2f}%")

    txt = '\n'.join(OUT_LINES)
    with open(os.path.join(PROC, 'jp_precheck_out.txt'), 'w', encoding='utf-8') as f:
        f.write(txt)
    print('\n[done] wrote', os.path.join(PROC, 'jp_precheck_out.txt'))

if __name__ == '__main__':
    import traceback
    try:
        main()
    except Exception:
        traceback.print_exc()
        with open(os.path.join(PROC, 'jp_precheck_out.txt'), 'w', encoding='utf-8') as f:
            f.write('\n'.join(OUT_LINES) + '\n\n[CRASH]\n' + traceback.format_exc())
        sys.exit(1)

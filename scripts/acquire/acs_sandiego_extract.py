# -*- coding: utf-8 -*-
"""
Extract ACS 2022 5yr block-group rows for San Diego County (06/073) from the
Table-based Summary File .dat files (pipe-delimited, header row, GEO_ID
'1500000US' + 12-digit GEOID), and write acs_income_bg_sandiego.csv with the
same schema as acs_income_bg.csv.

Source .dat files are the national files already cached in data/raw/acs/ from
the 2026-09-28 session (provenance in data/raw/acs/manifest.md: downloaded from
www2.census.gov via Internet Archive Wayback Machine; sizes verified identical
to the manifest records). Integrity of the cached files is validated here by
re-extracting San Francisco County (06/075) rows and comparing them value-by-value
against the known-good acs_income_bg.csv produced in that session.
"""
import csv
import sys

PROJ = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))

RAW = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', "data", "raw", "acs"))


COUNTIES = {('06', '075'): ('San Francisco County', 'California'),
            ('06', '073'): ('San Diego County', 'California')}
# column name mapping: .dat header -> output header
VAR_MAP = [('B19013_E001', 'B19013_001E'),
           ('B02001_E002', 'B02001_002E'),
           ('B02001_E003', 'B02001_003E'),
           ('B02001_E004', 'B02001_004E'),
           ('B02001_E005', 'B02001_005E'),
           ('B03002_E012', 'B03002_012E')]
TABLES = {'B19013_001E': 'acsdt5y2022-b19013.dat',
          'B02001_002E': 'acsdt5y2022-b02001.dat',
          'B02001_003E': 'acsdt5y2022-b02001.dat',
          'B02001_004E': 'acsdt5y2022-b02001.dat',
          'B02001_005E': 'acsdt5y2022-b02001.dat',
          'B03002_012E': 'acsdt5y2022-b03002.dat'}


def tract_basename(tract_code):
    """Census short tract name, same rule as build_acs_csv.py / TIGERweb BASENAME."""
    if tract_code[4:] == '00':
        return tract_code[:4].lstrip('0') or '0'
    return tract_code[:4].lstrip('0') + '.' + tract_code[4:]


def parse_dat(path, wanted_sc, colname):
    """Return {12-digit GEO_ID: raw value string} for rows of the wanted state+county."""
    out = {}
    with open(path, encoding='utf-8', errors='replace') as fh:
        header = fh.readline().strip().split('|')
        idx = {h: i for i, h in enumerate(header)}
        ci = idx[colname]
        for line in fh:
            parts = line.rstrip('\n').split('|')
            geo = parts[0]
            if not geo.startswith('1500000US'):
                continue
            sc = geo[9:14]
            if sc == wanted_sc:
                out[geo[9:21]] = parts[ci] if ci < len(parts) else ''
    return out


def extract_county(st, cty):
    wanted = st + cty
    cols = {}
    for dat_col, out_col in VAR_MAP:
        cols[out_col] = parse_dat(f'{RAW}/{TABLES[out_col]}', wanted, dat_col)
    geos = set()
    for v in cols.values():
        geos |= set(v)
    cname, sname = COUNTIES[(st, cty)]
    rows = []
    for g in sorted(geos):
        trt = g[5:11]
        rows.append({
            'GEO_ID': g,
            'NAME': f"Block Group {g[11]}, Census Tract {tract_basename(trt)}, {cname}, {sname}",
            'B19013_001E': cols['B19013_001E'].get(g, ''),
            'B02001_002E': cols['B02001_002E'].get(g, ''),
            'B02001_003E': cols['B02001_003E'].get(g, ''),
            'B02001_004E': cols['B02001_004E'].get(g, ''),
            'B02001_005E': cols['B02001_005E'].get(g, ''),
            'B03002_012E': cols['B03002_012E'].get(g, ''),
            'state': st, 'county': cty, 'tract': trt, 'block_group': g[11],
        })
    return rows


def write_csv(rows, path):
    flds = ['GEO_ID', 'NAME', 'B19013_001E', 'B02001_002E', 'B02001_003E',
            'B02001_004E', 'B02001_005E', 'B03002_012E',
            'state', 'county', 'tract', 'block_group']
    with open(path, 'w', newline='', encoding='utf-8') as fh:
        w = csv.DictWriter(fh, fieldnames=flds)
        w.writeheader()
        w.writerows(rows)


def main():
    # ---- validation: re-extract SF (06/075) and compare with known-good CSV ----
    sf_new = extract_county('06', '075')
    sf_old = {}
    with open(f'{PROJ}/data/raw/acs/acs_income_bg.csv', encoding='utf-8') as fh:
        for r in csv.DictReader(fh):
            if r['state'] == '06' and r['county'] == '075':
                sf_old[r['GEO_ID']] = r
    mism = 0
    for g, r in sf_old.items():
        n = sf_new_by_geo = {x['GEO_ID']: x for x in sf_new}.get(g)
        if n is None:
            mism += 1
            print('MISSING in re-extraction:', g)
            continue
        for k in r:
            if r[k] != n[k]:
                mism += 1
                print('VALUE MISMATCH', g, k, r[k], n[k])
    for g in {x['GEO_ID'] for x in sf_new} - set(sf_old):
        mism += 1
        print('EXTRA in re-extraction:', g)
    print(f'VALIDATION SF 06/075: {len(sf_old)} rows in known-good CSV, '
          f'{len(sf_new)} re-extracted, mismatches={mism}')
    if mism:
        print('VALIDATION FAILED - cached .dat files are NOT the verified originals; do not proceed.')
        sys.exit(1)
    print('VALIDATION OK - cached .dat files reproduce the known-good CSV exactly.')

    # ---- extract San Diego County ----
    sd = extract_county('06', '073')
    out = f'{PROJ}/data/raw/acs/acs_income_bg_sandiego.csv'
    write_csv(sd, out)
    print(f'WROTE {out}: {len(sd)} rows')
    miss = sum(1 for r in sd if '' in (r['B19013_001E'], r['B02001_002E'], r['B03002_012E']))
    print('rows missing any variable:', miss)
    print('water (Z) block groups:', sum(1 for r in sd if r['block_group'] == 'Z'))
    sent = [r['B19013_001E'] for r in sd if r['B19013_001E'] not in ('', '-555555555')]
    print('B19013_001E sentinel -666666666 count:', sum(1 for r in sd if r['B19013_001E'] == '-666666666'))
    print('B19013_001E topcode 250001 count:', sum(1 for r in sd if r['B19013_001E'] == '250001'))
    valid = [int(x) for x in sent if x != '-666666666' and x != '250001']
    print(f'B19013_001E usable: n={len(valid)} min={min(valid)} max={max(valid)}')


if __name__ == '__main__':
    main()

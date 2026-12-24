# -*- coding: utf-8 -*-
"""
Extract ACS 2022 5yr block-group rows for Los Angeles County (06/037) from the
same national Table-based Summary File .dat files cached in data/raw/acs/
(provenance in data/raw/acs/manifest.md). Reuses the parser of
scripts/acquire/acs_sandiego_extract.py; validates the cache by re-extracting SF 06/075
and comparing value-by-value with the known-good acs_income_bg.csv, exactly like
the San Diego run did.

Output: data/raw/acs/acs_income_bg_losangeles.csv (same schema as acs_income_bg.csv).
"""
import csv
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', "scripts")))

from acs_sandiego_extract import (COUNTIES, TABLES, VAR_MAP, extract_county,
                                  parse_dat, tract_basename, write_csv)

PROJ = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))

RAW = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', 'data', 'raw', 'acs'))


COUNTIES[('06', '037')] = ('Los Angeles County', 'California')


def main():
    # ---- validation: re-extract SF (06/075), compare with known-good CSV ----
    sf_new = {x['GEO_ID']: x for x in extract_county('06', '075')}
    sf_old = {}
    with open(f'{PROJ}/data/raw/acs/acs_income_bg.csv', encoding='utf-8') as fh:
        for r in csv.DictReader(fh):
            if r['state'] == '06' and r['county'] == '075':
                sf_old[r['GEO_ID']] = r
    mism = 0
    for g, r in sf_old.items():
        if g not in sf_new:
            mism += 1
            print('MISSING in re-extraction:', g)
            continue
        for k in r:
            if r[k] != sf_new[g][k]:
                mism += 1
                print('VALUE MISMATCH', g, k, r[k], sf_new[g][k])
    for g in set(sf_new) - set(sf_old):
        mism += 1
        print('EXTRA in re-extraction:', g)
    print(f'VALIDATION SF 06/075: {len(sf_old)} known-good, {len(sf_new)} re-extracted, mismatches={mism}')
    if mism:
        print('VALIDATION FAILED'); sys.exit(1)
    print('VALIDATION OK')

    # ---- extract Los Angeles County ----
    rows = extract_county('06', '037')
    out = f'{PROJ}/data/raw/acs/acs_income_bg_losangeles.csv'
    write_csv(rows, out)
    print(f'WROTE {out}: {len(rows)} rows')
    sent = [r['B19013_001E'] for r in rows if r['B19013_001E'] not in ('', '-555555555')]
    print('B19013_001E sentinel -666666666:', sum(1 for r in rows if r['B19013_001E'] == '-666666666'))
    print('B19013_001E topcode 250001:', sum(1 for r in rows if r['B19013_001E'] == '250001'))
    valid = [int(x) for x in sent if x not in ('-666666666', '250001')]
    print(f'B19013_001E usable: n={len(valid)} min={min(valid)} max={max(valid)}')
    print('water (Z) block groups:', sum(1 for r in rows if r['block_group'] == 'Z'))


if __name__ == '__main__':
    main()

# -*- coding: utf-8 -*-
"""
San Francisco treatment spatial clustering (2026-10-27, deepening tier 2,
item 5, observed half).

Question: real maintenance works in stretches — do SF treatment events
cluster spatially within a year beyond what random selection of the same
count implies? If yes, the machine's "random allocation is the in-model
optimum" rests on a point-surgical selection assumption that reality
violates: the missing constraint is spatial coherence (crew mobilization).

Design: segments with geometry (sf_pci_current 'line' column); treated
events from sf_treatment_preevent.csv (2010-2025, cnn + year). Two
segments are neighbours if their 10-m buffers intersect. For each year,
count treated segments with >=1 treated neighbour in the same year;
compare with 200 permutations of the same treated count over the
geometry-covered network. Report: observed clustering share vs random
baseline (mean + 95% band), by year and pooled.
Output: data/processed/sf_spatial_clustering_out.txt
"""
import numpy as np
import pandas as pd
from shapely import wkt
from shapely.geometry import LineString

PROJ = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))

OUT = f'{PROJ}/data/processed/sf_spatial_clustering_out.txt'

lines = []
def log(s=''):
    print(s)
    lines.append(s)

log('=' * 72)
log('SF TREATMENT SPATIAL CLUSTERING (observed vs random same-count)')
log('=' * 72)

# ---- 1. geometry ----
cur = pd.read_csv(f'{PROJ}/data/raw/sf/sf_pci_current.csv', dtype={'cnn': str})
cur = cur[cur['line'].notna()].copy()
geoms = {}
for _, r in cur.iterrows():
    try:
        g = wkt.loads(r['line'])
        if isinstance(g, LineString) and g.length > 0:
            geoms[r['cnn']] = g
    except Exception:
        pass
log(f'segments with parseable geometry: {len(geoms)}')

# ---- 2. adjacency via buffered intersection (shapely prepared) ----
from shapely import prepared
buf = {c: g.buffer(0.00009) for c, g in geoms.items()}   # ~10 m at SF latitude
prep = {c: prepared.prep(b) for c, b in buf.items()}
ids = list(buf.keys())
n = len(ids)
log(f'building adjacency over {n} segments ...')
adj = {}
for i, c in enumerate(ids):
    cand = []
    for j in range(i + 1, n):
        if prep[c].intersects(buf[ids[j]]):
            cand.append(ids[j])
    adj[c] = cand
    for d in cand:
        adj.setdefault(d, []).append(c)
deg = np.mean([len(v) for v in adj.values()])
log(f'adjacency built; mean degree = {deg:.2f}')

# ---- 3. treated events by year ----
ev = pd.read_csv(f'{PROJ}/data/processed/sf_treatment_preevent.csv',
                 dtype={'cnn': str})
ev = ev[(ev['year'] >= 2010) & (ev['year'] <= 2025)].copy()
ev = ev[ev['cnn'].isin(ids)]
log(f'treated events 2010-2025 with geometry: {len(ev)}')

def cluster_share(treated_set):
    if len(treated_set) == 0:
        return np.nan
    hit = sum(1 for c in treated_set
              if any(d in treated_set for d in adj.get(c, [])))
    return hit / len(treated_set)

rng = np.random.default_rng(2025)
log('\n--- by year: observed vs 200 same-count permutations ---')
rows = []
for y in range(2010, 2026):
    ty = set(ev[ev['year'] == y]['cnn'])
    if len(ty) < 10:
        continue
    obs = cluster_share(ty)
    sims = []
    for _ in range(200):
        samp = set(rng.choice(ids, size=len(ty), replace=False))
        sims.append(cluster_share(samp))
    sims = np.array([s for s in sims if not np.isnan(s)])
    rows.append((y, len(ty), obs, sims.mean(), np.percentile(sims, 97.5)))
    log(f'  {y}: n={len(ty):4d}  observed={obs:.3f}  random mean={sims.mean():.3f} '
        f'  p97.5={np.percentile(sims, 97.5):.3f}')

log('\n--- pooled 2010-2025 ---')
t_all = set(ev['cnn'])
obs_all = cluster_share(t_all)
sims_all = []
for _ in range(200):
    samp = set(rng.choice(ids, size=len(t_all), replace=False))
    sims_all.append(cluster_share(samp))
sims_all = np.array(sims_all)
log(f'  n={len(t_all)}  observed={obs_all:.3f}  random mean={sims_all.mean():.3f} '
    f'(sd {sims_all.std():.3f})  p97.5={np.percentile(sims_all, 97.5):.3f}')
log(f'  ratio observed/random = {obs_all/sims_all.mean():.2f}x')
log('  read: clustering in excess of random = the spatial-coherence signature')
log("  that the machine's random rule (point-surgical) does not price.")

with open(OUT, 'w', encoding='utf-8') as fh:
    fh.write('\n'.join(lines) + '\n')
log(f'\nWROTE {OUT}')

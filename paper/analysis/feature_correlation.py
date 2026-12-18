"""Reviewer 2: pairwise correlation among the predictors; clusters of near-duplicate features.

Features joined by |r| >= 0.9, directly or through a chain of such pairs, form one cluster.
Input : PA_PARQUET; PA_MAIN (Temporal: the 63 features, Spatial: the 33)
Output: <PA_OUT>/feature_pairs_r_ge_0.9.csv, feature_correlation_matrix.csv, feature_clusters_r_ge_0.9.json
Usage : PA_PARQUET=... PA_OUT=... [PA_MAIN=Spatial] python3 paper/analysis/feature_correlation.py
"""
import json, os, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.environ.get('PA_OUT') or os.path.join(HERE, '..', 'results')
MAIN = os.environ.get('PA_MAIN', 'Temporal')
F = json.load(open(os.path.join(HERE, os.environ.get('PA_FEATURE_SETS', 'feature_sets.json'))))[MAIN.upper() + '_FEATURES']
df = pd.read_parquet(os.environ['PA_PARQUET'], columns=F)
C = df.corr(method='pearson')
pairs = [(a, b, C.loc[a, b]) for i, a in enumerate(F) for b in F[i + 1:] if abs(C.loc[a, b]) >= 0.9]
pairs.sort(key=lambda x: -abs(x[2]))
pd.DataFrame(pairs, columns=['feature_a', 'feature_b', 'r']).to_csv(os.path.join(OUT, 'feature_pairs_r_ge_0.9.csv'), index=False)
C.to_csv(os.path.join(OUT, 'feature_correlation_matrix.csv'))
parent = {f: f for f in F}
def find(x):
    while parent[x] != x: parent[x] = parent[parent[x]]; x = parent[x]
    return x
for a, b, r in pairs: parent[find(a)] = find(b)
groups = {}
for f in F: groups.setdefault(find(f), []).append(f)
clusters = sorted([g for g in groups.values() if len(g) > 1], key=len, reverse=True)
json.dump(clusters, open(os.path.join(OUT, 'feature_clusters_r_ge_0.9.json'), 'w'), indent=1)
print(f'{len(pairs)} pairs with |r|>=0.9 among {len(F)} features; {len(clusters)} clusters covering {sum(map(len, clusters))} features; {len(F) - sum(map(len, clusters)) + len(clusters)} effectively distinct groups')
for g in clusters: print('  ', len(g), g)

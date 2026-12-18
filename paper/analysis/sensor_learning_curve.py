"""How does the error on unseen sensors change with the number of sensors the model is trained on?

The pairing found 92 sensors, but a later check (results/pairing_recheck) suggests that
several hundred more PurpleAir sensors meet the same pairing criteria. Adding them would cost far more
PurpleAir points than are available, so this asks the question that matters for the paper with the data
we have: would more training sensors lower the error for a sensor the model has never seen?

Setup: the paper's leave-sensors-out test of the main model (Spatial-National, XGBoost, target station
temperature, the 26 Spatial features, the tuned hyperparameters, sample weights, GroupKFold(5) by sensor).
In each fold the model is trained on a random subset of K of the ~74 training sensors and scored on the
~18 held-out sensors, which are the same for every K. Each K < all is repeated with different random
subsets. Predictions of the five folds are pooled into one MAE per (K, repeat), as in grouped_cv.json.
At K = all this is the paper's leave-sensors-out fit and must reproduce its MAE (1.493 C).

Input : PA_PARQUET, <PA_OUT>/models/Spatial-National__station_temp__National.json, PA_FEATURE_SETS
Output: <PA_OUT>/sensor_learning_curve.json (rewritten after every fit, so a stopped run keeps its results)
Usage : PA_PARQUET=paper/analysis/train.parquet PA_OUT=paper/results \
        PA_FEATURE_SETS=feature_sets_26.json [PA_DEVICE=cuda] [PA_N_TREES=...] \
        python3 paper/analysis/sensor_learning_curve.py [--sizes 10,20,30,45,60] [--repeats 3]
PA_N_TREES overrides n_estimators (with the learning rate scaled to keep n_estimators x learning_rate);
use it only for a quick look, never for numbers in the paper.
"""
import argparse, json, os, time
import numpy as np, pandas as pd, xgboost as xgb
from sklearn.model_selection import GroupKFold

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.environ.get('PA_OUT') or os.path.join(HERE, '..', 'results')
PARQUET = os.environ.get('PA_PARQUET') or os.path.join(HERE, 'train.parquet')
DEV = {'device': os.environ['PA_DEVICE']} if os.environ.get('PA_DEVICE') else {}
FEATS = json.load(open(os.path.join(HERE, os.environ.get('PA_FEATURE_SETS', 'feature_sets_26.json'))))['SPATIAL_FEATURES']
TARGET, SEED, N_JOBS = 'station temperature', 42, int(os.environ.get('PA_N_JOBS', os.cpu_count() or 8))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--sizes', default='10,20,30,45,60')
    ap.add_argument('--repeats', type=int, default=3)
    ap.add_argument('--only-full', action='store_true', help='fit K = all only (reproduction check)')
    args = ap.parse_args()
    best = dict(json.load(open(os.path.join(OUT, 'models', 'Spatial-National__station_temp__National.json')))['best_params'])
    if os.environ.get('PA_N_TREES'):
        n = int(os.environ['PA_N_TREES'])
        best['learning_rate'] *= best['n_estimators'] / n
        best['n_estimators'] = n
    df = pd.read_parquet(PARQUET, columns=list(dict.fromkeys(FEATS + [TARGET, 'Wsample', 'sensor_id'])))
    y = df[TARGET].values
    folds = list(GroupKFold(n_splits=5).split(df, groups=df['sensor_id']))
    sensors = df['sensor_id'].values
    out_f = os.path.join(OUT, 'sensor_learning_curve.json')
    res = json.load(open(out_f)) if os.path.exists(out_f) else {}
    if res.get('params') not in (None, best) or res.get('device') not in (None, DEV.get('device', 'cpu')):
        res = {}                                    # different settings: start again
    res.update(params=best, device=DEV.get('device', 'cpu'), features=len(FEATS), runs=res.get('runs', {}))

    pools = [np.unique(sensors[a]) for a, _ in folds]
    # the full fit first (reproduction check), then one pass over all sizes per repeat, so that a
    # stopped run already holds a complete curve
    plan = [('all', 0)] + ([] if args.only_full else
                           [(str(k), r) for r in range(args.repeats) for k in map(int, args.sizes.split(','))])
    for k, r in plan:
        key = f'{k}/{r}'
        if key in res['runs']:
            continue
        t0, pred = time.time(), np.full(len(df), np.nan)
        for f, (a, b) in enumerate(folds):
            pool = pools[f]
            if k == 'all':
                keep = a
            else:
                rng = np.random.default_rng(1000 * f + 10 * int(k) + r + SEED)
                pick = rng.choice(pool, size=int(k), replace=False)
                keep = a[np.isin(sensors[a], pick)]
            m = xgb.XGBRegressor(**best, objective='reg:squarederror', tree_method='hist', random_state=SEED,
                                 n_jobs=N_JOBS, **DEV)
            m.fit(df.iloc[keep][FEATS], y[keep], sample_weight=df.iloc[keep]['Wsample'], verbose=False)
            pred[b] = m.predict(df.iloc[b][FEATS])
        e = np.abs(pred - y)
        fold_mae = [round(float(e[b].mean()), 4) for _, b in folds]
        res['runs'][key] = {'K': k, 'repeat': r, 'MAE': round(float(e.mean()), 4), 'fold_MAE': fold_mae,
                            'train_sensors_per_fold': [int(len(pools[f])) if k == 'all' else int(k) for f in range(5)],
                            'seconds': round(time.time() - t0)}
        summary = {}
        for v in res['runs'].values():
            summary.setdefault(v['K'], []).append(v['MAE'])
        res['summary'] = {kk: {'n_repeats': len(vv), 'MAE_mean': round(float(np.mean(vv)), 4),
                               'MAE_min': min(vv), 'MAE_max': max(vv)} for kk, vv in summary.items()}
        json.dump(res, open(out_f, 'w'), indent=1)
        print(f'K={k} repeat={r}: MAE {res["runs"][key]["MAE"]}  folds {fold_mae}  ({res["runs"][key]["seconds"]}s)', flush=True)
    print(json.dumps(res['summary'], indent=1))


if __name__ == '__main__':
    main()

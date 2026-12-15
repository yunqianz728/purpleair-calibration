"""Does the PurpleAir device model help the calibration? (follow-up to SI Section S11)

The raw warm bias differs by device model (newer PA-II-FLEX and PA-II-ZEN read warmer than PA-II and
PA-II-SD; bias_between_sensors.py), and a user knows the model of a new sensor. This adds the model to
the main model as four indicator columns, with the design of rssi_test.py and impervious_test.py: the
same five sensor-grouped folds and the same random partition, the tuned hyperparameters of the main
model, so the feature set is the only change. The baseline is refitted here (the identical fit to the
baseline of rssi_test.json, which it should reproduce), so that this test needs only the main model.

The model is constant per sensor, so a gain on the random partition with none on unseen sensors would be
site recognition rather than a transferable effect (SI Section S7); hence both partitions are reported.

Input : PA_PARQUET, paper/analysis/device_models.csv (sensor_id, model; from the PurpleAir API, rssi/verify_model.csv),
        <PA_OUT>/models/<MAIN>-National__station_temp__National.json
Output: <PA_OUT>/device_model_test.json
Usage : PA_PARQUET=paper/analysis/train.parquet PA_OUT=paper/results PA_MAIN=Spatial \
        PA_FEATURE_SETS=feature_sets_26.json [PA_DEVICE=cuda] python3 paper/analysis/device_model_test.py
"""
import json, os, time
import numpy as np, pandas as pd, xgboost as xgb
from sklearn.model_selection import GroupKFold, train_test_split

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.environ.get('PA_OUT') or os.path.join(HERE, '..', 'results')
PARQUET = os.environ['PA_PARQUET']
MAIN = os.environ.get('PA_MAIN', 'Temporal')      # feature set of the main model (Temporal or Spatial)
DEV = {'device': os.environ['PA_DEVICE']} if os.environ.get('PA_DEVICE') else {}
FEATS = json.load(open(os.path.join(HERE, os.environ.get('PA_FEATURE_SETS', 'feature_sets.json'))))[MAIN.upper() + '_FEATURES']
TARGET, SEED, N_JOBS = 'station temperature', 42, int(os.environ.get('PA_N_JOBS', 8))
MODELS = ['PA-II', 'PA-II-SD', 'PA-II-FLEX', 'PA-II-ZEN']
N_FOLDS = int(os.environ.get('PA_DM_FOLDS', 5))    # PA_DM_FOLDS / PA_N_TREES: a quick local check only


def metrics(y, p):
    e = np.asarray(p) - np.asarray(y)
    return {'MAE': round(float(np.mean(np.abs(e))), 4), 'RMSE': round(float(np.sqrt(np.mean(e ** 2))), 4),
            'n': int(len(e))}


def main():
    df = pd.read_parquet(PARQUET)
    dm = pd.read_csv(os.path.join(HERE, 'device_models.csv'))
    n0 = len(df)
    df = df.merge(dm, on='sensor_id', how='left')
    assert len(df) == n0 and df['model'].notna().all(), 'a sensor without a device model'
    assert set(df['model']) <= set(MODELS), set(df['model']) - set(MODELS)
    dcols = []
    for m in MODELS:
        c = 'model_' + m.replace('-', '_')
        df[c] = (df['model'] == m).astype('int8'); dcols.append(c)
    per = df.groupby('sensor_id')['model'].first().value_counts()
    out = {'sensors_per_model': {m: int(per.get(m, 0)) for m in MODELS}, 'columns': dcols}
    print(json.dumps(out), flush=True)

    best = dict(json.load(open(os.path.join(OUT, 'models', f'{MAIN}-National__station_temp__National.json')))['best_params'])
    if os.environ.get('PA_N_TREES'):
        n = int(os.environ['PA_N_TREES'])
        best['learning_rate'] = min(0.3, best['learning_rate'] * best['n_estimators'] / n)
        best['n_estimators'] = n
        out['quick_check_n_trees'] = n
    variants = {'baseline': FEATS, '+device_model': FEATS + dcols}
    y = df[TARGET].values
    path = os.path.join(OUT, 'device_model_test.json')

    def fit(feats, a):
        m = xgb.XGBRegressor(**best, objective='reg:squarederror', tree_method='hist', random_state=SEED, n_jobs=N_JOBS, **DEV)
        m.fit(df.iloc[a][feats], df.iloc[a][TARGET], sample_weight=df.iloc[a]['Wsample'], verbose=False)
        return m

    folds = list(GroupKFold(n_splits=N_FOLDS).split(df, groups=df['sensor_id']))
    out['leave_sensors_out'] = {}
    for name, feats in variants.items():
        t0 = time.time(); pred = np.full(len(df), np.nan)
        for a, b in folds:
            pred[b] = fit(feats, a).predict(df.iloc[b][feats])
        r = metrics(y, pred)
        # per model of the withheld sensors: where the gain (if any) comes from
        r['MAE_by_model'] = {m: round(float(np.mean(np.abs(pred - y)[df['model'].values == m])), 4) for m in MODELS}
        out['leave_sensors_out'][name] = r
        print(f'leave-sensors-out {name}: {r} ({time.time() - t0:.0f}s)', flush=True)
        json.dump(out, open(path, 'w'), indent=1)

    tr, te = train_test_split(df.index.values, test_size=0.2, random_state=SEED)
    a, b = df.index.get_indexer(tr), df.index.get_indexer(te)
    out['random_split'] = {}
    for name, feats in variants.items():
        out['random_split'][name] = metrics(y[b], fit(feats, a).predict(df.iloc[b][feats]))
        print(f'random split {name}: {out["random_split"][name]}', flush=True)
        json.dump(out, open(path, 'w'), indent=1)
    lso, rnd = out['leave_sensors_out'], out['random_split']
    out['change_%'] = {'leave_sensors_out': round(100 * (lso['+device_model']['MAE'] / lso['baseline']['MAE'] - 1), 1),
                       'random_split': round(100 * (rnd['+device_model']['MAE'] / rnd['baseline']['MAE'] - 1), 1)}
    rp = os.path.join(OUT, 'rssi_test.json')
    if os.path.exists(rp):        # the refitted baseline should equal the rssi test's baseline
        ref = json.load(open(rp))
        out['baseline_check_vs_rssi_test'] = {'leave_sensors_out': ref['leave_sensors_out']['baseline'],
                                              'random_split': ref['random_split']['baseline']}
    json.dump(out, open(path, 'w'), indent=1)
    print(json.dumps(out, indent=1))


if __name__ == '__main__':
    main()

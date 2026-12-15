"""Simple baselines on the paper's test split, for Sections 4.1 and 5.3 of the manuscript and SI Section S7.

Two evaluations, both as in rerun_models.py:
  * random rows: the same 20% test split as the models in Table 2 (train_test_split,
    test_size=0.2, random_state=42);
  * sensors withheld from training: 5-fold GroupKFold by sensor_id (SI Section S7, Table S10);
    every row is predicted once, by the fold that withholds its sensor, and the metrics are
    computed over all rows (pooled), like the leave-sensors-out row of Table S10.
In each, the station temperature is estimated by
  * the raw sensor temperature (no calibration),
  * the sensor temperature plus the mean station-minus-sensor difference of the training rows,
  * a linear regression on sensor temperature and relative humidity,
  * a linear regression on the 26 inputs of the Spatial-National model.
The last one has the same inputs as the paper's main model, so its gap to that model
(0.50 °C) shows the effect of the method alone. No sample weights are used.

Input : PA_PARQUET (paired dataset), PA_FEATURE_SETS (default feature_sets_26.json)
Output: <PA_OUT>/simple_baselines.json
Usage : PA_PARQUET=paper/analysis/train.parquet PA_OUT=paper/results \
        python3 -I paper/analysis/simple_baselines.py
"""
import json, os
import numpy as np, pandas as pd
from sklearn.linear_model import LinearRegression
from sklearn.model_selection import GroupKFold, train_test_split

HERE = os.path.dirname(os.path.abspath(__file__))
PARQUET = os.environ['PA_PARQUET']
OUT = os.environ.get('PA_OUT') or os.path.join(HERE, '..', 'results')
FEATS = json.load(open(os.path.join(HERE, os.environ.get('PA_FEATURE_SETS', 'feature_sets_26.json'))))
SPATIAL = FEATS['SPATIAL_FEATURES']
TARGET, SENSOR, RH = 'station temperature', 'sensor temperature', 'humidity'
SEED = 42


def metrics(y, p):
    e = np.asarray(p) - np.asarray(y)
    return {'MAE': round(float(np.mean(np.abs(e))), 4), 'RMSE': round(float(np.sqrt(np.mean(e ** 2))), 4),
            'bias': round(float(np.mean(e)), 4), 'n': int(len(e))}


LINEAR = [('linear_temperature_humidity', [SENSOR, RH]), ('linear_spatial_26', SPATIAL)]


def fit_predict(a, b):
    """Fit every baseline on rows a, predict rows b; returns {name: predictions}."""
    out = {'uncalibrated': b[SENSOR].values,
           'constant_offset': b[SENSOR].values + float((a[TARGET] - a[SENSOR]).mean())}
    for name, cols in LINEAR:
        out[name] = LinearRegression().fit(a[cols].values, a[TARGET].values).predict(b[cols].values)
    return out


def main():
    df = pd.read_parquet(PARQUET).reset_index(drop=True)
    res = {'_setup': {'data': os.path.basename(PARQUET), 'rows': int(len(df)), 'sensors': int(df['sensor_id'].nunique()),
                      'random_split': 'train_test_split(test_size=0.2, random_state=42)',
                      'sensor_split': 'GroupKFold(n_splits=5) by sensor_id, pooled over folds',
                      'inputs': {name: len(cols) for name, cols in LINEAR}}}
    # random rows
    tr, te = train_test_split(df.index.values, test_size=0.2, random_state=SEED)
    y = df.loc[te, TARGET].values
    res['random_rows'] = {k: metrics(y, p) for k, p in fit_predict(df.loc[tr], df.loc[te]).items()}
    res['random_rows']['_n_train'] = int(len(tr))
    # sensors withheld from training
    pred = {}
    for a, b in GroupKFold(n_splits=5).split(df, groups=df['sensor_id']):
        for k, p in fit_predict(df.iloc[a], df.iloc[b]).items():
            pred.setdefault(k, np.empty(len(df)))[b] = p
    res['withheld_sensors'] = {k: metrics(df[TARGET].values, p) for k, p in pred.items()}
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, 'simple_baselines.json')
    json.dump(res, open(path, 'w'), indent=1)
    for part in ('random_rows', 'withheld_sensors'):
        for k, v in res[part].items():
            if not k.startswith('_'):
                print(f'{part:17s} {k:28s} MAE {v["MAE"]:.3f}  RMSE {v["RMSE"]:.3f}  n {v["n"]}')
    print('->', path)


if __name__ == '__main__':
    main()

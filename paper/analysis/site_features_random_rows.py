"""Held-out-hours error of Spatial-National without the site-identifying features (SI Section S7).

The leave-sensors-out experiments (generalization_experiments.py, grouped_sensitivity.json) show that
removing the seven site-identifying and deployment-time features lowers the error for withheld
sensors. This script measures the other side of that trade-off: the error on random held-out hours
of the sensors in the training data, with the same split as Table 2 (train_test_split,
test_size=0.2, random_state=42), the tuned hyperparameters of the main run and sample weights,
fitted on the 80% training rows (CPU).

Input : PA_PARQUET, PA_OUT (reads <PA_OUT>/models/Spatial-National__station_temp__National.json),
        PA_FEATURE_SETS (default feature_sets_26.json), PA_N_JOBS (default 8)
Output: <PA_OUT>/site_features_random_rows.json
Usage : PA_PARQUET=paper/analysis/train.parquet PA_OUT=paper/results \
        python3 -I paper/analysis/site_features_random_rows.py
"""
import json, os, time
import numpy as np, pandas as pd, xgboost as xgb
from sklearn.model_selection import train_test_split

HERE = os.path.dirname(os.path.abspath(__file__))
PARQUET = os.environ['PA_PARQUET']
OUT = os.environ['PA_OUT']
FEATS = json.load(open(os.path.join(HERE, os.environ.get('PA_FEATURE_SETS', 'feature_sets_26.json'))))['SPATIAL_FEATURES']
DROP = ['sensor_lat', 'sensor_lon', 'elevation_sensor', 'sensor_tcc', 'life', 'year', 'temp_life_interaction_sensor']
TARGET, SEED = 'station temperature', 42
N_JOBS = int(os.environ.get('PA_N_JOBS', '8'))


def main():
    assert all(f in FEATS for f in DROP), [f for f in DROP if f not in FEATS]
    reduced = [f for f in FEATS if f not in DROP]
    best = dict(json.load(open(os.path.join(OUT, 'models', 'Spatial-National__station_temp__National.json')))['best_params'])
    df = pd.read_parquet(PARQUET, columns=list(dict.fromkeys(FEATS + [TARGET, 'Wsample'])))
    tr, te = train_test_split(df.index.values, test_size=0.2, random_state=SEED)
    t = time.time()
    m = xgb.XGBRegressor(**best, objective='reg:squarederror', tree_method='hist', random_state=SEED, n_jobs=N_JOBS)
    m.fit(df.loc[tr, reduced], df.loc[tr, TARGET], sample_weight=df.loc[tr, 'Wsample'], verbose=False)
    e = m.predict(df.loc[te, reduced]) - df.loc[te, TARGET].values
    res = {'data': os.path.basename(PARQUET), 'dropped': DROP, 'n_features': len(reduced), 'n_train': int(len(tr)),
           'n_test': int(len(te)), 'hyperparameters': 'main run (Spatial-National, not re-tuned)',
           'MAE': float(np.mean(np.abs(e))), 'RMSE': float(np.sqrt(np.mean(e ** 2))), 'seconds': round(time.time() - t)}
    path = os.path.join(OUT, 'site_features_random_rows.json')
    json.dump(res, open(path, 'w'), indent=1)
    print(f"held-out hours without {len(DROP)} site features: MAE {res['MAE']:.3f}  RMSE {res['RMSE']:.3f}  -> {path}")


if __name__ == '__main__':
    main()

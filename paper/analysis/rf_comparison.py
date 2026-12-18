"""RandomForest for the algorithm comparison (SI Table S5), on the same footing as the other three.

The same 64/16/20 partition and sample weights as the main results; the search space of SI Table S4
(50-200 trees, depth 10-20, 10 trials of the seeded TPE sampler); the final model is refitted on the
80 % training rows and scored on the test rows. One run per configuration x target (4 in all);
PA_ONLY=<name> selects one.

Output: <PA_OUT>/algo_comparison/<Spatial|Temporal>-National__<target>__RandomForest.json
Usage : PA_PARQUET=... PA_OUT=... PA_ONLY=Spatial-National__station_temp__RandomForest python3 rf_comparison.py
"""
import json, os, sys, time
import numpy as np, optuna
from sklearn.ensemble import RandomForestRegressor
from rerun_models import load, metrics, splits, FEATURES, OUT, SEED, N_JOBS, log

TARGETS = {'station_temp': 'station temperature', 'temp_error': 'temp_error'}
N_TRIALS = 10
NAMES = [f'{fs}-National__{tk}__RandomForest' for fs in ['Spatial', 'Temporal'] for tk in TARGETS]
D = os.path.join(OUT, 'algo_comparison'); os.makedirs(D, exist_ok=True)
optuna.logging.set_verbosity(optuna.logging.WARNING)


def run(name, df):
    fs, tk = name.split('__')[0].split('-')[0], name.split('__')[1]
    feats, target = FEATURES[fs], TARGETS[tk]
    tr, tr2, va, te = splits(df)
    X, y, w = df[feats], df[target], df['Wsample']
    trials, t0 = [], time.time()

    def make(p):
        return RandomForestRegressor(**p, random_state=SEED, n_jobs=N_JOBS)

    def objective(trial):
        p = dict(n_estimators=trial.suggest_int('n_estimators', 50, 200),
                 max_depth=trial.suggest_int('max_depth', 10, 20),
                 min_samples_split=trial.suggest_int('min_samples_split', 2, 10),
                 min_samples_leaf=trial.suggest_int('min_samples_leaf', 1, 8),
                 max_features=trial.suggest_float('max_features', 0.3, 0.8))
        m = make(p).fit(X.loc[tr2], y.loc[tr2], sample_weight=w.loc[tr2])
        v = float(np.mean(np.abs(m.predict(X.loc[va]) - y.loc[va].values)))   # unweighted, as for the other algorithms
        trials.append({'trial': trial.number, 'val_MAE': v, **p})
        log(f'{name} trial {trial.number + 1}/{N_TRIALS}: val {v:.4f} ({time.time() - t0:.0f}s)')
        return v

    st = optuna.create_study(direction='minimize', sampler=optuna.samplers.TPESampler(seed=SEED))
    st.optimize(objective, n_trials=N_TRIALS)
    best = dict(st.best_params)
    m = make(best).fit(X.loc[tr], y.loc[tr], sample_weight=w.loc[tr])
    res = {'name': name, 'algorithm': 'RandomForest', 'features': fs, 'target': tk, 'n_features': len(feats),
           'test': metrics(y.loc[te].values, m.predict(X.loc[te])), 'best_params': best, 'trials': trials,
           'seconds': round(time.time() - t0)}
    json.dump(res, open(os.path.join(D, name + '.json'), 'w'), indent=1)
    log(f"{name}: test MAE {res['test']['MAE']:.4f} RMSE {res['test']['RMSE']:.4f}")


def main():
    if '--list' in sys.argv:
        print('\n'.join(NAMES)); return
    only = [x for x in os.environ.get('PA_ONLY', '').split(',') if x] or NAMES
    df = load()
    for name in only:
        if not os.path.exists(os.path.join(D, name + '.json')):
            run(name, df)


if __name__ == '__main__':
    main()

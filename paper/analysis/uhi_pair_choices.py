"""Within-station UHI test with one pair per station, over every way of choosing that pair.

uhi_preservation.py keeps, at each station, the pair whose two sensors differ most in
imperviousness. This script reads its pair table (uhi_within_station_pairs.csv in PA_OUT) and
repeats the slope fit for every possible choice of one pair per station, so the SI can state
how much the result depends on which pair is kept (SI Section S10).
Usage: PA_OUT=paper/results python3 paper/analysis/uhi_pair_choices.py
"""
import itertools, json, os
import numpy as np, pandas as pd
from scipy import stats

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.environ.get('PA_OUT') or os.path.join(HERE, '..', 'results')


def fit(x, y):
    x = np.asarray(x, float); y = np.asarray(y, float); n = len(x)
    b, a = np.polyfit(x, y, 1)
    se = np.sqrt(np.sum((y - a - b * x) ** 2) / (n - 2) / np.sum((x - x.mean()) ** 2))
    return 10 * b, 2 * stats.t.sf(abs(b / se), n - 2)        # slope per 10 points, two-sided p


def main():
    w = pd.read_csv(os.path.join(OUT, 'uhi_within_station_pairs.csv'))
    groups = [d.index.tolist() for _, d in w.groupby('station')]
    r = []
    for pick in itertools.product(*groups):
        s = w.loc[list(pick)]
        r.append(fit(s.d_imp, s.raw_diff) + fit(s.d_imp, s.cal_diff))
    r = np.array(r)       # columns: raw slope, raw p, calibrated slope, calibrated p
    res = {'n_stations': len(groups), 'n_stations_with_several_pairs': sum(len(g) > 1 for g in groups),
           'n_choices': len(r)}
    for k, (cs, cp) in {'raw': (0, 1), 'calibrated': (2, 3)}.items():
        res[k] = {'slope_C_per_10pct_min': round(float(r[:, cs].min()), 3),
                  'slope_C_per_10pct_median': round(float(np.median(r[:, cs])), 3),
                  'slope_C_per_10pct_max': round(float(r[:, cs].max()), 3),
                  'share_positive_%': round(100 * float((r[:, cs] > 0).mean()), 1),
                  'share_p_below_0.05_%': round(100 * float((r[:, cp] < 0.05).mean()), 1)}
    res['share_calibrated_slope_not_smaller_%'] = round(100 * float((r[:, 2] >= r[:, 0]).mean()), 1)
    json.dump(res, open(os.path.join(OUT, 'uhi_pair_choices.json'), 'w'), indent=1)
    print(json.dumps(res, indent=1))


if __name__ == '__main__':
    main()

"""How much does the raw warm bias differ between sensors, and what explains it? (Reviewer 1.5, SI S11)

The co-located studies cited for 2.6-3.8 C used the same device, so heat from the electronics alone
cannot explain why the mean bias here (5.2 C) is larger. This script asks whether the difference
lies with the reference station or with the sensor:
  - the spread of the mean bias across single sensors, and the share of the variance of the hourly
    bias that lies between sensors;
  - at stations paired with two or more sensors, how far the sensors' mean biases differ (the
    station is the same, so the difference must come from the sensor side);
  - a regression of each sensor's mean bias on the site variables we have (distance, the sensor-
    minus-station differences in imperviousness, elevation and canopy cover, and climate zone);
  - if paper/analysis/rssi/verify_model.csv exists (fetch_rssi.py --verify-model), the bias by device
    model and by temperature chip, and how much adding the model to the regression explains.

Input : PA_PARQUET, <PA_OUT>/nlcd_points.csv (falls back to the default results directory),
        optional paper/analysis/rssi/verify_model.csv
Output: <PA_OUT>/bias_between_sensors.json, <PA_OUT>/bias_per_sensor.csv
Usage : PA_PARQUET=paper/analysis/train.parquet PA_OUT=paper/results \
        python3 paper/analysis/bias_between_sensors.py
"""
import itertools, json, os, re
import numpy as np, pandas as pd
import statsmodels.formula.api as smf
from scipy.stats import kruskal

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.environ.get('PA_OUT') or os.path.join(HERE, '..', 'results')
PARQUET = os.environ['PA_PARQUET']
MODELS = os.path.join(HERE, 'rssi', 'verify_model.csv')
OLD = ['PA-II', 'PA-II-SD']      # the models of the two co-located studies (Couzo 2024; Tse and Liang 2025)


def chip(hw):
    """Temperature chips named in PurpleAir's hardware string, e.g. '2.0+BME280+PMSX003-B+PMSX003-A'.

    Older boards carry a BME280, newer ones a BME680/BME688 (written BME68X); a few list both, and a
    few list none (the chip no longer reports, so the API leaves it out of the string)."""
    hw = str(hw)
    new, old = bool(re.search(r'BME68', hw)), 'BME280' in hw
    return 'BME280+BME68x' if new and old else 'BME68x' if new else 'BME280' if old else 'none listed'


def fit(t, formula):
    m = smf.ols(formula, data=t).fit()
    return {'n': int(m.nobs), 'r2': round(float(m.rsquared), 3), 'adj_r2': round(float(m.rsquared_adj), 3),
            'f_p': round(float(m.f_pvalue), 3)}, m


def main():
    d = pd.read_parquet(PARQUET, columns=['sensor_id', 'hadisd_station_id', 'sensor temperature',
                                          'station temperature', 'distance', 'delta_elev', 'delta_tcc',
                                          'MainGroup', 'year'])
    d['bias'] = d['sensor temperature'] - d['station temperature']
    d['sid'] = d.sensor_id.astype(str)

    nlcd = os.path.join(BASE, 'nlcd_points.csv')
    if not os.path.exists(nlcd):
        nlcd = os.path.join(HERE, '..', 'results', 'nlcd_points.csv')
    nl = pd.read_csv(nlcd, dtype={'id': str})
    nl = nl[nl.impervious_pct.between(0, 100)]          # drop the layer's NoData sentinels
    sen = nl[nl.kind == 'sensor'].set_index('id')['impervious_pct']
    sta = nl[nl.kind == 'station'].set_index('id')['impervious_pct']

    s = d.groupby('sid').agg(bias=('bias', 'mean'), n=('bias', 'size'), station=('hadisd_station_id', 'first'),
                             distance=('distance', 'first'), delev=('delta_elev', 'first'),
                             dtcc=('delta_tcc', 'first'), zone=('MainGroup', 'first'))
    s['gap'] = s.index.map(sen) - s.station.map(sta)

    between = d.groupby('sid').bias.transform('mean')
    out = {'n_sensors': int(len(s)),
           'mean_bias_C': round(float(d.bias.mean()), 2),
           'sensor_mean_bias_C': {f'p{int(q * 100)}': round(float(s.bias.quantile(q)), 2)
                                  for q in (0.1, 0.25, 0.5, 0.75, 0.9)},
           'share_variance_between_sensors_%': round(100 * float(between.var() / d.bias.var()), 1)}
    for lim in (3.8, 2.6):
        out[f'share_sensors_below_{lim}_%'] = round(100 * float((s.bias < lim).mean()), 1)

    st = s.groupby('station').bias.agg(['size', 'min', 'max'])
    st = st[st['size'] >= 2]
    rng = st['max'] - st['min']
    out['same_station'] = {'n_stations_with_2plus_sensors': int(len(st)),
                           'range_of_sensor_bias_median_C': round(float(rng.median()), 2),
                           'range_of_sensor_bias_max_C': round(float(rng.max()), 2)}

    t = s.dropna(subset=['gap', 'delev', 'dtcc', 'distance'])
    out['site_regression'], _ = fit(t, 'bias ~ distance + gap + delev + dtcc + C(zone)')

    if os.path.exists(MODELS):
        m = pd.read_csv(MODELS, dtype={'sensor': str})
        m = m[m.status == 200].set_index('sensor')
        s['model'] = m.model
        s['chip'] = m.hardware.map(chip)
        s['firmware'] = m.firmware_version
        res = {}
        for col in ('model', 'chip'):
            g = s.dropna(subset=[col]).groupby(col).bias
            res[col] = {str(k): {'n': int(len(v)), 'median_C': round(float(v.median()), 2),
                                 'p25_C': round(float(v.quantile(.25)), 2), 'p75_C': round(float(v.quantile(.75)), 2)}
                        for k, v in g}
            groups = [v.values for _, v in g if len(v) >= 3]
            res[col + '_kruskal_p'] = round(float(kruskal(*groups).pvalue), 3) if len(groups) >= 2 else None
        tm = t.join(s[['model']]).dropna(subset=['model'])
        if tm.model.nunique() >= 2:
            res['site_regression_same_sensors'], _ = fit(tm, 'bias ~ distance + gap + delev + dtcc + C(zone)')
            res['site_plus_model_regression'], _ = fit(tm, 'bias ~ distance + gap + delev + dtcc + C(zone) + C(model)')
            res['model_only_regression'], _ = fit(tm, 'bias ~ C(model)')

        # mean over all hourly records, as for the 5.2 C of the whole dataset
        d['model'] = d.sid.map(m.model)
        old = d.model.isin(OLD)
        res['hourly_mean_bias_by_model_C'] = d.groupby('model').bias.mean().round(2).to_dict()
        res['older_models'] = {'models': OLD, 'n_sensors': int(d[old].sid.nunique()),
                               'mean_bias_C': round(float(d[old].bias.mean()), 2)}
        res['newer_models'] = {'n_sensors': int(d[~old & d.model.notna()].sid.nunique()),
                               'mean_bias_C': round(float(d[~old & d.model.notna()].bias.mean()), 2)}

        # the same station, different models: the station is shared, so a difference is the device's
        rank = {k: i for i, k in enumerate(['PA-II-SD', 'PA-II', 'PA-II-FLEX', 'PA-II-ZEN'])}
        pairs = []
        for stn, g in s.dropna(subset=['model']).groupby('station'):
            for a, b in itertools.combinations(g.index, 2):
                if g.at[a, 'model'] != g.at[b, 'model'] and g.at[a, 'model'] in rank and g.at[b, 'model'] in rank:
                    lo, hi = (a, b) if rank[g.at[a, 'model']] < rank[g.at[b, 'model']] else (b, a)
                    pairs.append({'station': stn, 'older': g.at[lo, 'model'], 'newer': g.at[hi, 'model'],
                                  'newer_minus_older_C': round(float(g.at[hi, 'bias'] - g.at[lo, 'bias']), 2)})
        dif = [p['newer_minus_older_C'] for p in pairs]
        res['same_station_different_models'] = {
            'n_pairs': len(pairs), 'n_stations': len({p['station'] for p in pairs}),
            'n_newer_warmer': int(sum(x > 0 for x in dif)),
            'min_C': min(dif) if dif else None, 'max_C': max(dif) if dif else None, 'pairs': pairs}

        # model with climate zone and the first year a sensor is in the data held fixed
        s['first_year'] = d.groupby('sid').year.min() if 'year' in d else np.nan
        _, mz = fit(s.dropna(subset=['model']), 'bias ~ C(model, Treatment("PA-II")) + C(zone) + C(first_year)')
        res['model_given_zone_and_year'] = {
            k.split('T.')[-1].rstrip(']'): {'vs_PA-II_C': round(float(v), 2), 'p': round(float(mz.pvalues[k]), 4)}
            for k, v in mz.params.items() if 'model' in k}
        _, mo = fit(s.dropna(subset=['model']), 'bias ~ C(model)')
        res['sd_within_model_C'] = round(float(np.sqrt(mo.mse_resid)), 2)
        out['device'] = res

    s.round(3).to_csv(os.path.join(BASE, 'bias_per_sensor.csv'))
    json.dump(out, open(os.path.join(BASE, 'bias_between_sensors.json'), 'w'), indent=1)
    print(json.dumps(out, indent=1))


if __name__ == '__main__':
    main()

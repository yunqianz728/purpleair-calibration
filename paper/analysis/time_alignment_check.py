"""Are the sensor, station and ERA5 times of the paired data aligned for every sensor and season?

Background: the submitted version matched the HadISD station temperature at local clock time
(5-9 h too early); rematch_station_utc.py re-matched it at time_utc. The paired data store every
time at a FIXED standard-time offset per zone (utc_offset: AK -9, P -8, M -7, C -6, E -5 all year,
no daylight saving time). This script checks, for each of the 92 sensors and separately for summer
(April-October, daylight saving time in force where it is used) and winter (December-February):

  1. sensor vs station: correlation between hour-to-hour changes of the sensor temperature at
     time_utc T and of the HadISD temperature at T + L hours (L = -3..3), read from the full HadISD
     file, so a shifted hour is a real observation and not another paired row. The peak position is
     refined to a fraction of an hour with a parabola through the best L and its two neighbours.
     A time-zone or daylight-saving error would show up as a peak near -k hours (k = 5-9) or as a
     one-hour difference between summer and winter.
  2. ERA5 vs sun: ERA5 surface solar radiation (ssrd, accumulated over the hour ending at its
     timestamp) at T + L against the cosine of the solar zenith angle at the middle of the hour
     ending at T, computed from time_utc and the sensor's coordinates. The peak should be at 0.
  3. Local-time features: hour, day of year, month, year must equal time_utc + utc_offset, and
     utc_offset must be the standard offset of the sensor's zone.

Input : PA_PARQUET (default paper/analysis/train.parquet), paper/analysis/hadisd_v341_2024f/
Output: <PA_OUT>/time_alignment_check.csv (one row per sensor and season) and .json (summary)
Usage : python3 -I paper/analysis/time_alignment_check.py
"""
import json, os, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from rematch_station_utc import hadisd_series            # noqa: E402

PARQUET = os.environ.get('PA_PARQUET') or os.path.join(HERE, 'train.parquet')
OUT = os.environ.get('PA_OUT') or os.path.join(HERE, '..', 'results')
LAGS = range(-3, 4)
SEASONS = {'summer (Apr-Oct)': [4, 5, 6, 7, 8, 9, 10], 'winter (Dec-Feb)': [12, 1, 2]}


def peak(lags, r):
    """Lag of the correlation peak, refined with a parabola through the best lag and its neighbours."""
    r = np.asarray(r, float); i = int(np.nanargmax(r))
    if 0 < i < len(r) - 1 and np.all(np.isfinite(r[i - 1:i + 2])):
        a, b, c = r[i - 1], r[i], r[i + 1]
        den = a - 2 * b + c
        return lags[i] + (0.5 * (a - c) / den if den != 0 else 0.0), lags[i]
    return float(lags[i]), lags[i]


def cos_zenith(t_utc, lat, lon):
    """Cosine of the solar zenith angle (NOAA approximation), t_utc naive UTC DatetimeIndex."""
    doy = t_utc.dayofyear.values; hr = t_utc.hour.values + t_utc.minute.values / 60
    g = 2 * np.pi / 365 * (doy - 1 + (hr - 12) / 24)
    eot = 229.18 * (0.000075 + 0.001868 * np.cos(g) - 0.032077 * np.sin(g) - 0.014615 * np.cos(2 * g) - 0.040849 * np.sin(2 * g))
    dec = (0.006918 - 0.399912 * np.cos(g) + 0.070257 * np.sin(g) - 0.006758 * np.cos(2 * g) + 0.000907 * np.sin(2 * g)
           - 0.002697 * np.cos(3 * g) + 0.00148 * np.sin(3 * g))
    ha = np.radians((hr * 60 + eot + 4 * lon) / 4 - 180)
    la = np.radians(lat)
    return np.sin(la) * np.sin(dec) + np.cos(la) * np.cos(dec) * np.cos(ha)


def corr(a, b):
    m = np.isfinite(a) & np.isfinite(b)
    return float(np.corrcoef(a[m], b[m])[0, 1]) if m.sum() > 100 else np.nan


def main():
    cols = ['sensor_id', 'hadisd_station_id', 'state', 'timezone', 'utc_offset', 'sensor_lat', 'sensor_lon', 'time_utc',
            'sensor temperature', 'station temperature', 'ssrd', 'hour', 'day', 'month', 'year', 'day_of_month']
    df = pd.read_parquet(PARQUET, columns=cols)
    df['T'] = pd.to_datetime(df['time_utc'], utc=True).dt.tz_localize(None)
    out = {}

    # 3. local-time features
    loc = df['T'] + pd.to_timedelta(df['utc_offset'], unit='h')
    out['local_features_equal_time_utc_plus_offset'] = {
        'hour': bool((loc.dt.hour == df['hour']).all()), 'day_of_year': bool((loc.dt.dayofyear == df['day']).all()),
        'day_of_month': bool((loc.dt.day == df['day_of_month']).all()), 'month': bool((loc.dt.month == df['month']).all()),
        'year': bool((loc.dt.year == df['year']).all())}
    out['utc_offset_by_zone'] = {z: sorted(map(int, g.unique())) for z, g in df.groupby('timezone')['utc_offset']}

    rows, hcache = [], {}
    for sid, g in df.groupby('sensor_id'):
        g = g.sort_values('T').drop_duplicates('T').set_index('T')
        st = g['hadisd_station_id'].iloc[0]
        if st not in hcache:
            hcache[st] = hadisd_series(st)
        h = hcache[st]
        lat, lon = g['sensor_lat'].iloc[0], g['sensor_lon'].iloc[0]
        s = g['sensor temperature']
        ds = (s - s.reindex(s.index - pd.Timedelta(hours=1)).values).values
        mz = cos_zenith(g.index - pd.Timedelta(minutes=30), lat, lon).clip(min=0)
        for season, months in SEASONS.items():
            sel = np.isin(g.index.month, months)
            if sel.sum() < 500:
                continue
            idx = g.index[sel]
            r_st, r_era = [], []
            for L in LAGS:
                t = idx + pd.Timedelta(hours=L)
                dh = h.reindex(t).values - h.reindex(t - pd.Timedelta(hours=1)).values
                r_st.append(corr(ds[sel], dh))
                r_era.append(corr(g['ssrd'].reindex(t).values, mz[sel]))
            p_st, b_st = peak(list(LAGS), r_st)
            p_era, b_era = peak(list(LAGS), r_era)
            rows.append({'sensor_id': sid, 'station': st, 'state': g['state'].iloc[0], 'zone': g['timezone'].iloc[0],
                         'season': season, 'rows': int(sel.sum()),
                         'station_best_lag_h': b_st, 'station_peak_h': round(p_st, 2),
                         'station_r_at_0': round(r_st[3], 3), 'station_r_best': round(max(r_st), 3),
                         'era5_best_lag_h': b_era, 'era5_peak_h': round(p_era, 2), 'era5_r_at_0': round(r_era[3], 3),
                         **{f'station_r_L{L:+d}': round(v, 3) for L, v in zip(LAGS, r_st)}})
    res = pd.DataFrame(rows)
    res.to_csv(os.path.join(OUT, 'time_alignment_check.csv'), index=False)

    summ = {}
    for season, g in res.groupby('season'):
        summ[season] = {'sensors': int(len(g)),
                        'station_best_lag_counts': {int(k): int(v) for k, v in g.station_best_lag_h.value_counts().sort_index().items()},
                        'station_peak_h_quantiles_10_50_90': [round(float(x), 2) for x in g.station_peak_h.quantile([.1, .5, .9])],
                        'era5_best_lag_counts': {int(k): int(v) for k, v in g.era5_best_lag_h.value_counts().sort_index().items()},
                        'era5_peak_h_quantiles_10_50_90': [round(float(x), 2) for x in g.era5_peak_h.quantile([.1, .5, .9])]}
    out['by_season'] = summ
    out['station_peak_h_median_by_zone_and_season'] = {f'{z} | {s}': round(float(v), 2) for (z, s), v in
                                                         res.groupby(['zone', 'season']).station_peak_h.median().items()}
    w = res.pivot_table(index='sensor_id', columns='season', values='station_peak_h')
    if w.shape[1] == 2:
        d = (w.iloc[:, 0] - w.iloc[:, 1]).dropna()
        out['summer_minus_winter_station_peak_h'] = {'sensors': int(len(d)), 'median': round(float(d.median()), 2),
                                                     'max_abs': round(float(d.abs().max()), 2),
                                                     'sensors_over_0.5h': int((d.abs() > 0.5).sum())}
    json.dump(out, open(os.path.join(OUT, 'time_alignment_check.json'), 'w'), indent=1)
    print(json.dumps(out, indent=1))


if __name__ == '__main__':
    main()

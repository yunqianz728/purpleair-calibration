"""Re-match the HadISD station temperature to the paired data at the correct time.

Problem (found 28 Nov 2026): in the paired data the station temperature on a row is the HadISD
observation whose UTC clock time equals the row's LOCAL clock time, i.e. the observation from
5-9 hours earlier (the hours the site is behind UTC). The sensor reading and the ERA5 fields are
at the correct time.

This script reads the dataset as first released (release v2.1.1 of this repository, converted with
make_parquet.py into train_submitted.parquet; PA_SUBMITTED_PARQUET overrides), leaves it untouched
and writes train_utc.parquet, in which
  * 'station temperature' is the HadISD observation at the row's UTC time (time_utc),
  * 'station temperature (as submitted)' keeps the old value,
  * 'temp_error' is recomputed with the same sign as before (station minus sensor),
  * rows with no valid HadISD observation at that hour are dropped (as the original pipeline did).
Nothing else is changed: same sensors, same hours, same sensor and ERA5 features.

It also writes rematch_check.csv: for every station, how the old values compare with HadISD at the
correct hour and at the hour shifted by the UTC offset.

HadISD files: version 3.4.1.2024f (the version used originally), one file per station, from
https://www.metoffice.gov.uk/hadobs/hadisd/v341_2024f/station_download.html

  python3 paper/analysis/rematch_station_utc.py
"""
import gzip, os, shutil
import numpy as np, pandas as pd, xarray as xr

HERE = os.path.dirname(os.path.abspath(__file__))
HAD = os.path.join(HERE, 'hadisd_v341_2024f')
SRC = os.environ.get('PA_SUBMITTED_PARQUET') or os.path.join(HERE, 'train_submitted.parquet')
OUT = os.path.join(HERE, 'train_utc.parquet')


def hadisd_series(station_id):
    gz = os.path.join(HAD, f'hadisd.3.4.1.2024f_19310101-20250101_{station_id}.nc.gz')
    nc = gz[:-3]
    if not os.path.exists(nc):
        with gzip.open(gz, 'rb') as a, open(nc, 'wb') as b:
            shutil.copyfileobj(a, b)
    with xr.open_dataset(nc) as ds:
        s = pd.Series(ds['temperatures'].values, index=pd.to_datetime(ds['time'].values))
    s = s[(s > -1e20) & s.notna()]          # missing and flagged observations are large negative numbers
    return s[~s.index.duplicated()]['2022-01-01':]


def main():
    df = pd.read_parquet(SRC)
    df['_t'] = pd.to_datetime(df['time_utc']).dt.tz_localize(None)     # UTC, naive
    old = df['station temperature'].values.copy()
    new = np.full(len(df), np.nan)
    rows = []
    for sid, g in df.groupby('hadisd_station_id'):
        h = hadisd_series(sid)
        k = int(g['utc_offset'].iloc[0])                                # e.g. -8
        at_utc = h.reindex(g['_t']).values                              # correct hour
        at_shift = h.reindex(g['_t'] + pd.Timedelta(hours=k)).values    # what the old matching picked
        new[df.index.get_indexer(g.index)] = at_utc
        o = old[df.index.get_indexer(g.index)]
        ok1, ok2 = ~np.isnan(at_utc), ~np.isnan(at_shift)
        rows.append({'station': sid, 'name': g['station_name'].iloc[0], 'hours_behind_utc': -k, 'rows': len(g),
                     'old_equals_hadisd_at_correct_hour_%': round(100 * np.isclose(o[ok1], at_utc[ok1], atol=0.05).mean(), 1),
                     'old_equals_hadisd_at_shifted_hour_%': round(100 * np.isclose(o[ok2], at_shift[ok2], atol=0.05).mean(), 1),
                     'rows_without_hadisd_at_correct_hour': int((~ok1).sum())})
    chk = pd.DataFrame(rows)
    chk.to_csv(os.path.join(HERE, 'rematch_check.csv'), index=False)
    print(chk.drop(columns='name').describe().round(1).to_string())
    df['station temperature (as submitted)'] = old
    df['station temperature'] = new
    df['temp_error'] = df['station temperature'] - df['sensor temperature']
    n0 = len(df)
    df = df[df['station temperature'].notna()].drop(columns='_t').reset_index(drop=True)
    df.to_parquet(OUT)
    print(f'rows {n0} -> {len(df)} ({n0 - len(df)} without a valid HadISD observation at the correct hour); '
          f'sensors {df.sensor_id.nunique()}, stations {df.hadisd_station_id.nunique()}')
    print('wrote', OUT)


if __name__ == '__main__':
    main()

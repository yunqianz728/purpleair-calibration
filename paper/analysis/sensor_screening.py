"""Screen every sensor for whether it measures outdoor air (SI section on excluded sensors).

Reads the paired data matched at the same UTC hour (train_utc.parquet, all 98 sensors) and computes two numbers per sensor:
  * range ratio      - median daily temperature range of the sensor divided by that of its station
                       (days with at least 18 paired hours; range = daily maximum minus minimum);
  * night difference - median of sensor minus station over 01:00-04:00 local standard time.
A sensor is excluded when range ratio < 0.7 AND night difference > 10 degC.

Writes results/sensor_screening.csv and figures/figureS_sensor_screening.png.
  python3 paper/analysis/sensor_screening.py
Rerun without the 16-115 degF cut (the six excluded sensors are not in the 92-sensor file; they had no
reading outside 16-115 degF, so their rows are taken unchanged from train_utc.parquet):
  PA_PARQUET=paper/analysis/train.parquet PA_SCREEN_EXTRA=paper/analysis/train_utc.parquet \
  PA_OUT=paper/results PA_FIG_DIR=paper/results/figures python3 paper/analysis/sensor_screening.py
"""
import os
import numpy as np, pandas as pd, matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.environ.get('PA_OUT') or os.path.join(HERE, '..', 'results'); os.makedirs(OUT, exist_ok=True)
FIG = os.environ.get('PA_FIG_DIR') or os.path.join(HERE, '..', 'figures'); os.makedirs(FIG, exist_ok=True)
PARQUET = os.environ.get('PA_PARQUET') or os.path.join(HERE, 'train_utc.parquet')
EXTRA = os.environ.get('PA_SCREEN_EXTRA')    # adds the sensors that PA_PARQUET does not hold
RATIO_MAX, NIGHT_MIN = 0.7, 10.0
PLACE = {190223: 'Roseburg, Oregon', 208491: 'Los Angeles, California', 242869: 'Gadsden, Alabama',
         154883: 'Reno, Nevada', 210111: 'San Jose, California', 199781: 'Ukiah, California'}
REFERENCE = 143214      # a typical sensor (Minneapolis, Minnesota), shown for comparison


def load():
    c = ['sensor_id', 'time_utc', 'utc_offset', 'hour', 'state', 'humidity', 'hadisd_station_id',
         'sensor temperature', 'station temperature']
    df = pd.read_parquet(PARQUET, columns=c)
    if EXTRA:
        x = pd.read_parquet(EXTRA, columns=c)
        df = pd.concat([df, x[~x.sensor_id.isin(set(df.sensor_id))]], ignore_index=True)
    df['local'] = pd.to_datetime(df['time_utc']).dt.tz_localize(None) + pd.to_timedelta(df['utc_offset'], unit='h')
    df['date'] = df['local'].dt.floor('D')
    return df.rename(columns={'sensor temperature': 's', 'station temperature': 'y'})


def daily(df):
    d = df.groupby(['sensor_id', 'date']).agg(n=('s', 'size'), s0=('s', 'min'), s1=('s', 'max'), y0=('y', 'min'),
                                              y1=('y', 'max'), sm=('s', 'mean'), ym=('y', 'mean'),
                                              h0=('humidity', 'min'), h1=('humidity', 'max')).reset_index()
    return d[d.n >= 18]


def screen(df, d):
    rows = []
    night = df[df.hour.isin([1, 2, 3, 4])]
    nd = (night.s - night.y).groupby(night.sensor_id).median()
    for sid, g in d.groupby('sensor_id'):
        a = df[df.sensor_id == sid]
        rows.append({'sensor': sid, 'state': a.state.iloc[0], 'station': a.hadisd_station_id.iloc[0],
                     'first_day': str(a.local.min().date()), 'last_day': str(a.local.max().date()), 'hours': len(a),
                     'days_used': len(g),
                     'range_ratio': (g.s1 - g.s0).median() / (g.y1 - g.y0).median(),
                     'night_difference': nd.get(sid, np.nan),
                     'daily_mean_correlation': np.corrcoef(g.sm, g.ym)[0, 1] if len(g) > 2 else np.nan,
                     'humidity_daily_range': (g.h1 - g.h0).median(),
                     'lowest_sensor_reading': a.s.min(), 'lowest_station_temperature': a.y.min()})
    r = pd.DataFrame(rows)
    r['excluded'] = (r.range_ratio < RATIO_MAX) & (r.night_difference > NIGHT_MIN)
    return r.sort_values(['excluded', 'night_difference'], ascending=False)


def figure(d, r):
    red, blue, grey = '#c0392b', '#2c7fb8', '#7f8c8d'
    fig, axs = plt.subplots(4, 2, figsize=(11, 12.5))
    ax = axs[0, 0]
    keep, drop = r[~r.excluded], r[r.excluded]
    ax.scatter(keep.range_ratio, keep.night_difference, s=22, color=grey, alpha=.75, label=f'kept ({len(keep)})')
    ax.scatter(drop.range_ratio, drop.night_difference, s=34, color=red, label=f'excluded ({len(drop)})')
    for _, x in drop.iterrows():
        ax.annotate(str(int(x.sensor)), (x.range_ratio, x.night_difference), textcoords='offset points', xytext=(5, 3), fontsize=7.5)
    ax.axvline(RATIO_MAX, color='k', lw=.8, ls='--'); ax.axhline(NIGHT_MIN, color='k', lw=.8, ls='--')
    ax.set_xlabel('Daily temperature range, sensor / station'); ax.set_ylabel('Night-time difference,\nsensor − station (°C)')
    ax.set_title(f'(a) The {len(r)} sensors screened', fontsize=10, loc='left'); ax.legend(frameon=False, fontsize=8, loc='upper right')
    panels = [(REFERENCE, 'Minneapolis, Minnesota (typical sensor, kept)')] + [(s, PLACE[s]) for s in PLACE]
    for ax, (sid, name), letter in zip(axs.ravel()[1:], panels, 'bcdefgh'):
        q = d[d.sensor_id == sid]
        if len(q) > 400:                                    # long records: show one year
            q = q[(q.date >= '2023-07-01') & (q.date < '2024-07-01')]
        w = max(0.6, 220 / max(len(q), 1))
        ax.vlines(q.date, q.y0, q.y1, color=blue, lw=w, alpha=.6, label='station, daily minimum to maximum')
        ax.vlines(q.date + pd.Timedelta(hours=10), q.s0, q.s1, color=red, lw=w, alpha=.85, label='sensor, daily minimum to maximum')
        ax.set_title(f'({letter}) {sid}, {name}', fontsize=10, loc='left'); ax.set_ylabel('Temperature (°C)')
        ax.tick_params(axis='x', labelrotation=25, labelsize=8); ax.grid(alpha=.25)
    axs[1, 0].legend(frameon=False, fontsize=8, loc='upper right')
    fig.tight_layout()
    fig.savefig(os.path.join(FIG, 'figureS_sensor_screening.png'), dpi=200); plt.close(fig)


if __name__ == '__main__':
    df = load(); d = daily(df); r = screen(df, d)
    r.to_csv(os.path.join(OUT, 'sensor_screening.csv'), index=False)
    pd.set_option('display.width', 220)
    print(r[r.excluded].round(2).to_string(index=False))
    k = r[~r.excluded]
    print('kept: range ratio min %.2f median %.2f | night difference median %.2f max %.2f' %
          (k.range_ratio.min(), k.range_ratio.median(), k.night_difference.median(), k.night_difference.max()))
    print('all 98: median range ratio %.2f, median night difference %.2f' % (r.range_ratio.median(), r.night_difference.median()))
    print('sensors with ratio < %.1f: %d; with night difference > %.0f: %d; both: %d' %
          (RATIO_MAX, (r.range_ratio < RATIO_MAX).sum(), NIGHT_MIN, (r.night_difference > NIGHT_MIN).sum(), r.excluded.sum()))
    print('hours of excluded sensors: %d of %d (%.1f%%)' % (r[r.excluded].hours.sum(), r.hours.sum(), 100 * r[r.excluded].hours.sum() / r.hours.sum()))
    figure(d, r)

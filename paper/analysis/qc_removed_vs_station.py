"""Were the records removed by PA quality control sensor errors or real weather?

Follow-up to qc_removed_time_of_day.py (reviewer question on the removed outliers, Section 2.1).
The removed records are rebuilt in the same way (readings within 16-115 degF, then the three rules of the
original processing, applied to the raw PurpleAir hourly files of the 98 paired sensors) and each record is compared with the HadISD
station it was paired with, at the same UTC hour (paired time = raw PA hour + 1 h):
  - jumps (> 10 degC in one hour): did the station change too?
  - beyond 3 SD: is the sensor-minus-station difference normal for that sensor?  "Normal" = within
    two standard deviations of the sensor's own difference over the records that were kept.
  - runs of identical values (> 5 h): how much did the station temperature vary during the run?
It also gives, by station temperature, the share of hours outside 16-115 degF (none of which are in the
paired data) and the share removed by the three rules.

Usage:
  PA_RAW=<folder of raw PurpleAir hourly files> PA_PAIRED=<dataset of release v2.1.1> PA_RANGE_CUT=0 \
  PA_OUT=paper/results python3 paper/analysis/qc_removed_vs_station.py
"""
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rematch_station_utc import hadisd_series  # noqa: E402

RAW = os.path.expanduser(os.environ['PA_RAW'])
OUT = os.environ.get('PA_OUT') or os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'results')
PAIRED = os.environ.get('PA_PAIRED', 'data/training_data_v2.1.1.csv.gz')   # the 98 sensors as first released
CUT = os.environ.get('PA_RANGE_CUT', '1') == '1'   # 0: the rerun without the 16-115 degF cut: the rules see every reading

d = pd.read_csv(PAIRED, usecols=['source_file', 'time_stamp', 'hadisd_station_id'])
d['sid'] = d.source_file.str.extract(r'sensor_(\d+)_')[0]
d['t'] = pd.to_datetime(d.time_stamp, utc=True) - pd.Timedelta(hours=1)
stn = d.drop_duplicates('sid').set_index('sid').hadisd_station_id

# rebuild the removed records (as in qc_removed_time_of_day.py)
rows = []
for sid, g in d.groupby('sid'):
    r = pd.read_csv(f'{RAW}/sensor_{sid}_full_history.csv', encoding='utf-8-sig')
    r['t'] = pd.to_datetime(r.time_stamp, utc=True)
    r = r.dropna(subset=['temperature'])
    r = r[(r.t >= g.t.min()) & (r.t <= g.t.max())].drop_duplicates('t')
    r['sid'] = sid
    rows.append(r[['sid', 't', 'temperature']])
x = pd.concat(rows, ignore_index=True).sort_values(['sid', 't']).reset_index(drop=True)
x['outside'] = ~x.temperature.between(16, 115)
allx = x
if CUT:
    x = x[~x.outside].reset_index(drop=True)
x['temp_c'] = (x.temperature - 32) * 5 / 9
spike = x.groupby('sid')['temp_c'].diff().abs() > 10
s2 = x[~spike].copy()
st = s2.groupby('sid')['temp_c'].agg(['mean', 'std'])
s2 = s2.join(st, on='sid')
z = ((s2.temp_c - s2['mean']) / s2['std']).abs() > 3
same = s2.groupby('sid')['temp_c'].diff() == 0
gid = (~same).groupby(s2.sid).cumsum()
stuck = same.groupby([s2.sid, gid]).cumsum() > 5
x['rule'] = 'kept'
x.loc[spike[spike].index, 'rule'] = 'spike'
x.loc[s2.index[z.values], 'rule'] = '3sd'
x.loc[s2.index[(stuck & ~z).values], 'rule'] = 'stuck'
x['run'] = np.nan
x.loc[s2.index, 'run'] = gid.values
x['high'] = x.temp_c > x.sid.map(st['mean'])

# station temperature at the same hour
if CUT:
    x = pd.concat([x, allx[allx.outside].assign(rule='outside 16-115F', temp_c=lambda o: (o.temperature - 32) * 5 / 9)],
                  ignore_index=True).sort_values(['sid', 't']).reset_index(drop=True)
x['T'] = (x.t + pd.Timedelta(hours=1)).dt.tz_localize(None)
x['stat'] = np.nan
cache = {}
for sid, idx in x.groupby('sid').groups.items():
    s = stn[sid]
    if s not in cache:
        cache[s] = hadisd_series(s)
    x.loc[idx, 'stat'] = cache[s].reindex(x.loc[idx, 'T']).values
x['diff'] = x.temp_c - x.stat
ds = x[x.rule == 'kept'].groupby('sid')['diff'].agg(['mean', 'std'])
x = x.join(ds.add_prefix('d_'), on='sid')
x['dz'] = (x['diff'] - x.d_mean) / x.d_std
inr = x.rule != 'outside 16-115F'
x.loc[inr, 'dstat'] = x[inr].groupby('sid').stat.diff()
x.loc[inr, 'dsens'] = x[inr].groupby('sid').temp_c.diff()


def pct(a, b):
    return round(100 * a / b, 1)


res = {'records_with_station_value_pct': x.groupby('rule').stat.apply(lambda v: round(100 * v.notna().mean(), 1)).to_dict()}

sp = x[(x.rule == 'spike') & x.dstat.notna()]
res['jumps'] = {'n': len(sp), 'sensor_abs_change_median_C': round(sp.dsens.abs().median(), 1),
                'station_abs_change_median_C': round(sp.dstat.abs().median(), 1),
                'station_change_below_3C_pct': pct((sp.dstat.abs() < 3).sum(), len(sp)),
                'station_change_above_5C_pct': pct((sp.dstat.abs() > 5).sum(), len(sp))}

s3 = x[(x.rule == '3sd') & x.dz.notna()].copy()
s3['high'] = s3.high.astype(bool)
for lab, g in [('3sd_high', s3[s3.high]), ('3sd_low', s3[~s3.high])]:
    res[lab] = {'n': len(g), 'sensor_C_median': round(g.temp_c.median(), 1), 'station_C_median': round(g.stat.median(), 1),
                'difference_normal_pct': pct((g.dz.abs() < 2).sum(), len(g)), 'difference_normal_n': int((g.dz.abs() < 2).sum()),
                'difference_over_3sd_pct': pct((g.dz.abs() > 3).sum(), len(g)), 'difference_over_3sd_n': int((g.dz.abs() > 3).sum())}
lo = s3[~s3.high]
cold = lo.t.dt.date.astype(str).between('2024-01-12', '2024-01-17')
res['3sd_low']['in_12_17_January_2024_pct'] = pct(cold.sum(), len(lo))
res['3sd_low']['sensors'] = int(lo.sid.nunique())
kk = x[(x.rule == 'kept') & x.dz.notna()]
res['kept_reference_difference_normal_pct'] = pct((kk.dz.abs() < 2).sum(), len(kk))

rr = x[x.run.notna()].copy()
rr['key'] = rr.sid + '_' + rr.run.astype(int).astype(str)
runs = rr[rr.key.isin(set(rr.loc[rr.rule == 'stuck', 'key']))].groupby('key').agg(
    n=('t', 'size'), stat_range=('stat', lambda v: v.max() - v.min()), stat_n=('stat', lambda v: v.notna().sum()),
    removed=('rule', lambda v: (v == 'stuck').sum()))
runs = runs[runs.stat_n >= 4]
w = runs.removed
res['identical_runs'] = {'runs': len(runs), 'removed_records': int(w.sum()), 'run_length_h_median': float(runs.n.median()),
                         'station_range_C_median': round(runs.stat_range.median(), 1),
                         'in_runs_longer_than_24h_pct': pct(w[runs.n > 24].sum(), w.sum()),
                         'station_range_above_3C_pct': pct(w[runs.stat_range > 3].sum(), w.sum()),
                         'station_range_2C_or_less_pct': pct(w[runs.stat_range <= 2].sum(), w.sum())}

y = x[x.stat.notna()]
bins = {'below -20': y.stat < -20, '-20 to -10': (y.stat >= -20) & (y.stat < -10), '-10 to 30': (y.stat >= -10) & (y.stat <= 30),
        '30 to 40': (y.stat > 30) & (y.stat <= 40), 'above 40': y.stat > 40}
res['by_station_temperature'] = {k: {'hours': int(m.sum()),
                                     'outside_16_115F_pct': pct(y.outside[m].sum(), m.sum()),
                                     'removed_by_three_rules_pct': pct(y.rule[m].isin(['spike', '3sd', 'stuck']).sum(), m.sum()),
                                     'removed_by_3sd_pct': pct((y.rule[m] == '3sd').sum(), m.sum())}
                                 for k, m in bins.items()}
o = y[y.outside.astype(bool)]
res['outside_16_115F'] = {'hours_with_station_value': len(o),
                          'below_16F_station_C_median': round(o[o.temp_c < 0].stat.median(), 1),
                          'above_115F_station_C_median': round(o[o.temp_c > 0].stat.median(), 1),
                          'below_16F_difference_normal_pct': pct((o[o.temp_c < 0].dz.abs() < 2).sum(), (o.temp_c < 0).sum()),
                          'above_115F_difference_normal_pct': pct((o[o.temp_c > 0].dz.abs() < 2).sum(), (o.temp_c > 0).sum())}
if not CUT:
    oa = x[x.outside.astype(bool)]
    res['outside_16_115F']['all_hours'] = len(oa)
    res['outside_16_115F']['removed_by_rule'] = oa.rule.value_counts().to_dict()
res['range_cut_applied_before_qc'] = CUT
fine = pd.cut(y.stat, [-60, -10, 0, 10, 20, 30, 60])
res['removed_by_three_rules_pct_by_10C_band'] = {str(k): round(100 * v, 2) for k, v in
    y.groupby(fine, observed=True).rule.apply(lambda s: s.isin(['spike', '3sd', 'stuck']).mean()).items()}
res['3sd_share_of_in_range_records_pct'] = round(100 * (x.rule == '3sd').sum() / inr.sum(), 2)
res['note'] = ('Station = the HadISD station each sensor was paired with in the original data; the station is up to 3 km '
               'away, so agreement with it is an approximate test.')
res = json.loads(json.dumps(res, default=lambda o: int(o) if isinstance(o, np.integer) else float(o)))
os.makedirs(OUT, exist_ok=True)
with open(f'{OUT}/qc_removed_vs_station.json', 'w') as f:
    json.dump(res, f, indent=1)
print(json.dumps(res, indent=1))

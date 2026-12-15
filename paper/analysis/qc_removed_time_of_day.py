"""Time of day of the records removed by PA quality control (reviewer question, Section 2.1).

The original processing did not keep the removed records.
This script rebuilds them: for each of the 98 sensors in the paired dataset it reads the raw
PurpleAir hourly file, keeps the hours between the sensor's first and last paired record,
keeps only readings between 16 and 115 degF (the paired data hold no reading outside this range,
and with this range applied first the rebuilt counts match the original ones: 1,221 vs 1,224
beyond 3 SD, 5,621 vs 5,616 identical values), and applies the same three rules in the same order:
  1. hour-to-hour change of the sensor temperature > 10 degC
  2. beyond three standard deviations of the sensor's own mean (after rule 1)
  3. run of identical values longer than five hours (after rule 1)
Paired timestamps are the raw PA hour + 1 h (data/README.md), so 1 h is subtracted first.

Usage:
  PA_RAW=<folder of raw PurpleAir hourly files> PA_PAIRED=<dataset of release v2.1.1> PA_RANGE_CUT=0 \
  PA_OUT=paper/results python3 paper/analysis/qc_removed_time_of_day.py
"""
import json
import os

import numpy as np
import pandas as pd

RAW = os.path.expanduser(os.environ['PA_RAW'])
OUT = os.environ.get('PA_OUT') or os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'results')
PAIRED = os.environ.get('PA_PAIRED', 'data/training_data_v2.1.1.csv.gz')   # the 98 sensors as first released: gives each sensor's first and last paired hour
CUT = os.environ.get('PA_RANGE_CUT', '1') == '1'   # 0: the rerun without the 16-115 degF cut (PA_PAIRED=paper/analysis/train.parquet)
IANA = {'AKST/AKDT': 'America/Anchorage', 'CST/CDT': 'America/Chicago', 'EST/EDT': 'America/New_York',
        'MST/MDT': 'America/Denver', 'PST/PDT': 'America/Los_Angeles'}

d = (pd.read_parquet(PAIRED, columns=['source_file', 'time_stamp', 'sensor_lon']) if PAIRED.endswith('.parquet')
     else pd.read_csv(PAIRED, usecols=['source_file', 'time_stamp', 'sensor_lon']))
d['sid'] = d.source_file.str.extract(r'sensor_(\d+)_')[0]
d['t'] = pd.to_datetime(d.time_stamp, utc=True) - pd.Timedelta(hours=1)
lon = d.groupby('sid').sensor_lon.first()

rows = []
for sid, g in d.groupby('sid'):
    r = pd.read_csv(f'{RAW}/sensor_{sid}_full_history.csv', encoding='utf-8-sig')
    r['t'] = pd.to_datetime(r.time_stamp, utc=True)
    r = r.dropna(subset=['temperature'])
    r = r[(r.t >= g.t.min()) & (r.t <= g.t.max())].drop_duplicates('t')
    r['in_paired'] = r.t.isin(set(g.t))
    r['sid'] = sid
    rows.append(r[['sid', 't', 'temperature', 'in_paired']])
x = pd.concat(rows, ignore_index=True).sort_values(['sid', 't']).reset_index(drop=True)
outside = x[~x.temperature.between(16, 115)].copy()          # not in the paired data (16-115 degF range)
if CUT:
    x = x[x.temperature.between(16, 115)].reset_index(drop=True)
x['temp_c'] = (x.temperature - 32) * 5 / 9

# the three rules of the original processing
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
x['high'] = x.temp_c > x.sid.map(st['mean'])

# local clock hour (DST-aware); sensors without a time zone in the R1 data use round(lon/15)
u = pd.read_parquet('paper/analysis/train.parquet', columns=['sensor_id', 'timezone']).drop_duplicates('sensor_id')
tz = dict(zip(u.sensor_id.astype(str), u.timezone.map(IANA)))
x['hour'] = -1
for sid, idx in x.groupby('sid').groups.items():
    t = x.loc[idx, 't']
    if isinstance(tz.get(sid), str):
        x.loc[idx, 'hour'] = t.dt.tz_convert(tz[sid]).dt.hour.values
    else:
        x.loc[idx, 'hour'] = ((t.dt.hour + round(lon[sid] / 15)) % 24).values
x['period'] = pd.cut(x.hour, [-1, 5, 11, 17, 23], labels=['00-06', '06-12', '12-18', '18-24']).astype(str)

tab = pd.crosstab(x.period, x.rule)
removed = x[x.rule != 'kept']
res = {
    'sensors': int(x.sid.nunique()),
    'outside_16_115F': {'records': int(len(outside)), 'below_16F': int((outside.temperature < 16).sum()),
                        'above_115F': int((outside.temperature > 115).sum()), 'sensors': int(outside.sid.nunique()),
                        'in_paired_data': int(outside.in_paired.sum()),
                        'share_of_records_in_span_pct': round(100 * len(outside) / (len(outside) + len(x)), 2),
                        'below_16F_by_month': outside[outside.temperature < 16].t.dt.month.value_counts().sort_index().to_dict(),
                        'above_115F_by_month': outside[outside.temperature > 115].t.dt.month.value_counts().sort_index().to_dict(),
                        'below_16F_degC_beyond_median_p90': [round(float(v), 1) for v in ((16 - outside.temperature[outside.temperature < 16]) * 5 / 9).quantile([.5, .9])],
                        'above_115F_degC_beyond_median_p90': [round(float(v), 1) for v in ((outside.temperature[outside.temperature > 115] - 115) * 5 / 9).quantile([.5, .9])]},
    'records_in_span_within_16_115F': int(x.temperature.between(16, 115).sum()),
    'records_in_span': int(len(x)) if not CUT else int(len(x) + len(outside)),
    'original_counts_PA2_cell34': {'spike': 510, '3sd': 1224, 'stuck': 5616, 'total': 7350, 'of': 827446},
    'rebuilt_counts': {k: int(v) for k, v in x.rule.value_counts().items() if k != 'kept'},
    'rebuilt_total': int(len(removed)),
    'rebuilt_absent_from_paired_data': {r: int((~g.in_paired).sum()) for r, g in removed.groupby('rule')},
    'share_by_period_pct': {r: (g.period.value_counts(normalize=True).sort_index() * 100).round(1).to_dict()
                            for r, g in removed.groupby('rule')},
    'all_removed_share_by_period_pct': (removed.period.value_counts(normalize=True).sort_index() * 100).round(1).to_dict(),
    'removal_rate_by_period_pct': (100 * (tab.drop(columns='kept').sum(axis=1) / tab.sum(axis=1))).round(2).to_dict(),
    'removal_rate_by_hour_pct': (100 * x.groupby('hour').rule.apply(lambda s: (s != 'kept').mean())).round(2).to_dict(),
    '3sd_high_low': {'high': int(removed[(removed.rule == '3sd')].high.sum()),
                     'low': int((~removed[(removed.rule == '3sd')].high).sum())},
    '3sd_high_12_18': int(((removed.rule == '3sd') & removed.high & (removed.period == '12-18')).sum()),
    '3sd_high_by_month': removed[(removed.rule == '3sd') & removed.high].t.dt.month.value_counts().sort_index().to_dict(),
    '3sd_low_by_month': removed[(removed.rule == '3sd') & ~removed.high].t.dt.month.value_counts().sort_index().to_dict(),
    'sensors_with_removals': {r: int(g.sid.nunique()) for r, g in removed.groupby('rule')},
    'range_cut_applied_before_qc': CUT,
    'outside_kept_by_qc': None if CUT else int((x[~x.temperature.between(16, 115)].rule == 'kept').sum()),
    'note': 'Hours are local clock time. Sensors without a time zone in the R1 data get UTC + round(longitude/15). '
            + ('The three rules are applied to readings within 16-115 degF.' if CUT else 'The three rules are applied to all readings (no 16-115 degF cut).'),
}
res = json.loads(json.dumps(res, default=lambda o: int(o) if isinstance(o, np.integer) else str(o)))
os.makedirs(OUT, exist_ok=True)
with open(f'{OUT}/qc_removed_time_of_day.json', 'w') as f:
    json.dump(res, f, indent=1, ensure_ascii=False)
print(json.dumps(res, indent=1, ensure_ascii=False))

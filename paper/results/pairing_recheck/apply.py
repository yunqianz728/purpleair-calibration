import json, os, sys
import numpy as np, pandas as pd
out = sys.argv[1]
cache = json.load(open(os.path.join(out, 'env_cache.json')))
k = lambda la, lo: f'{la:.6f},{lo:.6f}'
get = lambda la, lo, f: cache.get(k(round(la, 6), round(lo, 6)), {}).get(f)
# validation on the 92 used pairs
u = pd.read_parquet('paper/analysis/train.parquet', columns=['sensor_id', 'sensor_lat', 'sensor_lon', 'station_lat', 'station_lon',
    'elevation_sensor', 'elevation_station', 'sensor_tcc', 'station_tcc', 'delta_elev', 'delta_tcc']).groupby('sensor_id').first().reset_index()
for side, la, lo in [('sensor', 'sensor_lat', 'sensor_lon'), ('station', 'station_lat', 'station_lon')]:
    u[f'srtm_{side}'] = [get(a, b, 'elev') for a, b in zip(u[la], u[lo])]
    u[f'gfc_{side}'] = [get(a, b, 'tcc') for a, b in zip(u[la], u[lo])]
for side in ('sensor', 'station'):
    e = (u[f'srtm_{side}'].astype(float) - u[f'elevation_{side}']).abs()
    t = (u[f'gfc_{side}'].astype(float) - u[f'{side}_tcc']).abs()
    print(f'{side}: |SRTM - stored elev| median {e.median():.1f} m, within 2 m {int((e <= 2).sum())}/{int(e.notna().sum())};'
          f' |GFC - stored tcc| exact {int((t == 0).sum())}/{int(t.notna().sum())}, within 5 {int((t <= 5).sum())}')
de = (u.srtm_sensor.astype(float) - u.srtm_station.astype(float)).abs(); dt = (u.gfc_sensor.astype(float) - u.gfc_station.astype(float)).abs()
print('used 92 re-derived: |delev|<=20:', int((de <= 20).sum()), ' |dtcc|<=20:', int((dt <= 20).sum()), ' both:', int(((de <= 20) & (dt <= 20)).sum()), 'of', int((de.notna() & dt.notna()).sum()))

# candidates
c = pd.read_csv(os.path.join(out, 'candidate_pairs.csv'))
c['s_elev'] = [get(a, b, 'elev') for a, b in zip(c.s_lat, c.s_lon)]; c['t_elev'] = [get(a, b, 'elev') for a, b in zip(c.t_lat, c.t_lon)]
c['s_tcc'] = [get(a, b, 'tcc') for a, b in zip(c.s_lat, c.s_lon)]; c['t_tcc'] = [get(a, b, 'tcc') for a, b in zip(c.t_lat, c.t_lon)]
c['delev'] = (c.s_elev.astype(float) - c.t_elev.astype(float)).abs(); c['dtcc'] = (c.s_tcc.astype(float) - c.t_tcc.astype(float)).abs()
c['ok_e'] = c.delev <= 20; c['ok_t'] = c.dtcc <= 20; c['ok'] = c.ok_e & c.ok_t
s = c.groupby('sensor_index').agg(ok=('ok', 'any'), ok_e=('ok_e', 'any'), ok_t=('ok_t', 'any'), noelev=('delev', lambda x: x.isna().all()),
                                  last_seen=('last_seen', 'first'), date_created=('date_created', 'first'), dist=('dist_m', 'min')).reset_index()
print('\ncandidate sensors (unpaired, within 3 km):', len(s), ' no SRTM (north of 60N):', int(s.noelev.sum()))
print('  pass elevation:', int(s.ok_e.sum()), ' pass canopy:', int(s.ok_t.sum()), ' pass both (with one station):', int(s.ok.sum()))
ok = s[s.ok].copy()
ls = pd.to_datetime(ok.last_seen, unit='s')
cut = pd.Timestamp('2025-05-01')
print('  of those passing all three criteria:')
print('    stopped reporting before May 2025 (not returned by a query that keeps only sensors seen in the last 7 days):', int((ls < cut).sum()))
print('    still reporting in May 2025 or later:', int((ls >= cut).sum()))
print('    stopped before 2023-06 (little overlap with the period):', int((ls < '2023-06-01').sum()))
dc = pd.to_datetime(ok.date_created, unit='s'); ov_start = dc.clip(lower=pd.Timestamp('2022-06-03')); ov_end = ls.clip(upper=pd.Timestamp('2024-12-31'))
ok['overlap_days'] = (ov_end - ov_start).dt.days
print('    days on PurpleAir within the study period, quartiles:', ok.overlap_days.quantile([.25, .5, .75]).round().tolist())
print('    with >= 90 days in the period:', int((ok.overlap_days >= 90).sum()), '; still reporting May 2025+ and >= 90 days:', int(((ok.overlap_days >= 90) & (ls >= cut)).sum()))
ok['stations'] = ok.sensor_index.map(c[c.ok].groupby('sensor_index').station.apply(lambda x: ','.join(sorted(set(x)))))
print('    at stations:', c[c.ok].station.nunique())
ok.to_csv(os.path.join(out, 'candidates_pass_all.csv'), index=False)

"""Distance-only rescreen: outdoor PA sensors on today's list (in the study period, in the study area)
within 3 km of a HadISD station that has a record in the study period. Uses files already on disk."""
import os, sys
sys.path.insert(0, 'paper/analysis')
os.environ['PA_OUT'] = 'paper/results'
import numpy as np, pandas as pd
import selected_vs_unselected_stations as svs
from sklearn.neighbors import BallTree

inv = svs.inventory()
area = inv[svs.in_study_area(inv)]
st = area[(area['first'] <= '2024-12-31') & (area['last'] >= '2022-06-03')].reset_index(drop=True)
pa = pd.read_csv('paper/results/unselected_sensors/full_list_rows.csv').drop_duplicates('sensor_index')
pa = pa[pa.in_us & pa.in_period].reset_index(drop=True)
paired98 = set(int(s) for s in pd.read_parquet('paper/analysis/train_utc.parquet', columns=['sensor_id']).sensor_id.unique())
used = pd.read_parquet('paper/analysis/train.parquet', columns=['sensor_id', 'hadisd_station_id', 'elevation_sensor'])
used92 = set(int(s) for s in used.sensor_id.unique())

tree = BallTree(np.radians(st[['lat', 'lon']].values), metric='haversine')
d, i = tree.query(np.radians(pa[['lat', 'lon']].values), k=1)
pa['near_km'] = d[:, 0] * 6371.0
pa['near_station'] = st.id.values[i[:, 0]]
pa['near_station_elev'] = st.elev.values[i[:, 0]]
c = pa[pa.near_km <= 3.0]
print('HadISD stations in area with a record in the period:', len(st))
print('PA sensors on today\'s list, in area and period:', len(pa))
print('within 3 km of such a station:', len(c), ' of which paired (98):', c.sensor_index.isin(paired98).sum(),
      ' used (92):', c.sensor_index.isin(used92).sum())
nc = c[~c.sensor_index.isin(paired98)]
print('not paired but within 3 km:', len(nc), ' at', nc.near_station.nunique(), 'stations')
ls = pd.to_datetime(nc.last_seen, unit='s'); dc = pd.to_datetime(nc.date_created, unit='s')
print('  last report before 2023-06:', (ls < '2023-06-01').sum(), '; created after 2024-06:', (dc > '2024-06-30').sum())
print('  distance quantiles km:', nc.near_km.quantile([.25, .5, .75]).round(2).tolist())
print('  within 1 km:', (nc.near_km <= 1).sum(), ' within 2 km:', (nc.near_km <= 2).sum())
nc.to_csv(os.path.join(sys.argv[1], 'unpaired_within_3km.csv'), index=False)
miss = paired98 - set(pa.sensor_index)
print('paired sensors not in today\'s in-period list:', sorted(miss))

"""All (sensor, station) pairs within 3 km: unpaired candidates on today's list, plus the 92 used pairs for validation."""
import os, sys
sys.path.insert(0, 'paper/analysis'); os.environ['PA_OUT'] = 'paper/results'
import numpy as np, pandas as pd
import selected_vs_unselected_stations as svs
from sklearn.neighbors import BallTree
out = sys.argv[1]
inv = svs.inventory(); area = inv[svs.in_study_area(inv)]
st = area[(area['first'] <= '2024-12-31') & (area['last'] >= '2022-06-03')].reset_index(drop=True)
pa = pd.read_csv('paper/results/unselected_sensors/full_list_rows.csv').drop_duplicates('sensor_index')
pa = pa[pa.in_us & pa.in_period].reset_index(drop=True)
paired98 = set(int(s) for s in pd.read_parquet('paper/analysis/train_utc.parquet', columns=['sensor_id']).sensor_id.unique())
tree = BallTree(np.radians(st[['lat', 'lon']].values), metric='haversine')
ind, dist = tree.query_radius(np.radians(pa[['lat', 'lon']].values), r=3.0 / 6371.0, return_distance=True)
rows = []
for k, (ii, dd) in enumerate(zip(ind, dist)):
    for j, d in zip(ii, dd):
        rows.append((int(pa.sensor_index[k]), pa.lat[k], pa.lon[k], pa.date_created[k], pa.last_seen[k],
                     st.id[j], st.lat[j], st.lon[j], st.elev[j], d * 6371000.0))
p = pd.DataFrame(rows, columns=['sensor_index', 's_lat', 's_lon', 'date_created', 'last_seen', 'station', 't_lat', 't_lon', 't_elev_hadisd', 'dist_m'])
p = p[~p.sensor_index.isin(paired98)]
print('candidate pairs within 3 km:', len(p), 'sensors', p.sensor_index.nunique(), 'stations', p.station.nunique())
p.to_csv(os.path.join(out, 'candidate_pairs.csv'), index=False)

"""SRTM 30 m elevation (OpenTopoData) and Hansen GFC 2024 canopy cover (treecover2000, 0 where loss
2001-2024) at every candidate sensor and station and at the 92 used pairs. Cached per point."""
import json, math, os, sys, time, urllib.request
import numpy as np, pandas as pd, rasterio
from rasterio.windows import Window
out = sys.argv[1]
cand = pd.read_csv(os.path.join(out, 'candidate_pairs.csv'))
used = pd.read_parquet('paper/analysis/train.parquet', columns=['sensor_id', 'sensor_lat', 'sensor_lon', 'station_lat', 'station_lon',
                       'elevation_sensor', 'elevation_station', 'sensor_tcc', 'station_tcc']).groupby('sensor_id').first().reset_index()
pts = pd.concat([cand[['s_lat', 's_lon']].set_axis(['lat', 'lon'], axis=1), cand[['t_lat', 't_lon']].set_axis(['lat', 'lon'], axis=1),
                 used[['sensor_lat', 'sensor_lon']].set_axis(['lat', 'lon'], axis=1), used[['station_lat', 'station_lon']].set_axis(['lat', 'lon'], axis=1)])
pts = pts.round(6).drop_duplicates().reset_index(drop=True)
print('points', len(pts), flush=True)
cache_f = os.path.join(out, 'env_cache.json')
cache = json.load(open(cache_f)) if os.path.exists(cache_f) else {}
key = lambda la, lo: f'{la:.6f},{lo:.6f}'

# elevation
todo = [(la, lo) for la, lo in zip(pts.lat, pts.lon) if 'elev' not in cache.get(key(la, lo), {})]
for k in range(0, len(todo), 100):
    chunk = todo[k:k + 100]
    url = 'https://api.opentopodata.org/v1/srtm30m?locations=' + '|'.join(f'{la:.6f},{lo:.6f}' for la, lo in chunk)
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'research-analysis'})
            res = json.load(urllib.request.urlopen(req, timeout=60))['results']
            break
        except Exception as e:
            print('elev retry', e, flush=True); time.sleep(5)
    for (la, lo), r in zip(chunk, res):
        cache.setdefault(key(la, lo), {})['elev'] = r.get('elevation')
    json.dump(cache, open(cache_f, 'w')); time.sleep(1.2)
print('elevation done', flush=True)

# canopy
os.environ.update(GDAL_DISABLE_READDIR_ON_OPEN='EMPTY_DIR', CPL_VSIL_CURL_ALLOWED_EXTENSIONS='.tif', VSI_CACHE='TRUE')
BASE = 'https://storage.googleapis.com/earthenginepartners-hansen/GFC-2024-v1.12/Hansen_GFC-2024-v1.12_{}_{}_{}.tif'
def tile(la, lo):
    tla, tlo = int(math.ceil(la / 10.0) * 10), int(math.floor(lo / 10.0) * 10)
    return f'{tla:02d}N', (f'{abs(tlo):03d}W' if tlo < 0 else f'{tlo:03d}E')
todo = [(la, lo) for la, lo in zip(pts.lat, pts.lon) if 'tcc' not in cache.get(key(la, lo), {})]
groups = {}
for la, lo in todo:
    groups.setdefault(tile(la, lo), []).append((la, lo))
n = 0
for (tla, tlo), plist in sorted(groups.items()):
    try:
        tc = rasterio.open('/vsicurl/' + BASE.format('treecover2000', tla, tlo))
        ly = rasterio.open('/vsicurl/' + BASE.format('lossyear', tla, tlo))
    except Exception as e:
        print('tile fail', tla, tlo, e, flush=True); continue
    for la, lo in plist:
        r, c = tc.index(lo, la)
        v = int(tc.read(1, window=Window(c, r, 1, 1))[0, 0]); l = int(ly.read(1, window=Window(c, r, 1, 1))[0, 0])
        cache.setdefault(key(la, lo), {}).update(tcc2000=v, lossyear=l, tcc=0 if l > 0 else v)
        n += 1
        if n % 200 == 0:
            json.dump(cache, open(cache_f, 'w')); print('tcc', n, '/', len(todo), flush=True)
json.dump(cache, open(cache_f, 'w'))
print('canopy done', n, flush=True)

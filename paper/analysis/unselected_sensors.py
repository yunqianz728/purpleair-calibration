"""Reviewer 1.2: the PurpleAir sensors that did not enter the study, compared with the ones that did.

The reviewer asked for the urban characteristics of "the selected sites as well as the non-selected
sites". selected_vs_unselected_stations.py answers this for the reference stations. This does the
same for the sensors: it draws a random sample of the outdoor PurpleAir sensors in the United States
that were not paired, reads the same site measures at them (LCZ and NLCD imperviousness here;
building height, population and canopy by the method of urban_form_points.py), and compares them with the
92 sensors used.

Sampling. PurpleAir numbers its sensors with one running index. The script shuffles the indices
1..MAX_INDEX with a fixed seed and asks the API about them in that order, 500 at a time
(show_only), restricted to sensors registered as outdoor inside a box around the contiguous United
States and Alaska. The API answers only for indices that exist and are public, so the sensors that
come back are a simple random sample of them. A sensor is eligible when it
  * lies inside the contiguous United States or Alaska (state polygons),
  * was created before the end of the study period and last reported after its start, and
  * is not one of the 98 sensors of the paired data.
The first N_TARGET eligible sensors in the shuffled order are the sample. The size of the whole
eligible population is estimated from the share of indices that came back eligible.

Points. Only returned rows are billed. The balance is read from the free /organization endpoint
before and after every request, the real cost is printed, and the script stops as soon as the
projected total would exceed --budget.

Steps : python3 paper/analysis/unselected_sensors.py --sample     needs PURPLEAIR_API_KEY (resumes)
        python3 paper/analysis/unselected_sensors.py --sites      LCZ and imperviousness, no key (resumes)
        python3 paper/analysis/unselected_sensors.py --form --ghsl-cache <folder>   building height, population, canopy
        python3 paper/analysis/unselected_sensors.py --summary
        python3 paper/analysis/unselected_sensors.py --count --budget 150000   exact number of eligible
                                                  sensors from the whole list; needs PURPLEAIR_API_KEY (resumes)
Output: results/unselected_sensors/  api_rows.csv, sample_state.json, lcz_points.csv,
        site_points.csv, summary.json, full_list_rows.csv, full_list_count.json
"""
import argparse, json, os, sys, time
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, '..', 'results', 'unselected_sensors')
PAIRED = os.path.join(HERE, 'train_utc.parquet')            # all 98 paired sensors
USED = os.path.join(HERE, 'train.parquet')          # the 92 sensors used
GEO = os.path.join(HERE, '..', 'figures', 'source', 'figure1_geodata.gpkg')
MAX_INDEX, CHUNK, SEED, N_TARGET = 265_000, 500, 42, 500
BOX = {'nwlng': -180, 'nwlat': 72, 'selng': -66, 'selat': 24}
FIELDS = 'latitude,longitude,date_created,last_seen'
ROWS, STATE = os.path.join(OUT, 'api_rows.csv'), os.path.join(OUT, 'sample_state.json')
COUNT_ROWS, COUNT_STATE = os.path.join(OUT, 'full_list_rows.csv'), os.path.join(OUT, 'full_list_count.json')
# --count: the box of --sample cut into longitude strips (1 degree wide on the west coast, where the
# sensors are densest), plus the Aleutian islands west of 180, which the state polygon also covers
STRIPS = ([(-180, -130)] + [(w, w + 1) for w in range(-130, -114)] +
          [(-114, -108), (-108, -100), (-100, -95), (-95, -90), (-90, -86), (-86, -83), (-83, -80),
           (-80, -77), (-77, -75), (-75, -73), (-73, -70), (-70, -66), (172, 180)])
STRIP_PAD = 0.001      # strips overlap by this much so that no sensor on an edge is missed


def us_polygon():
    import geopandas as gpd
    from shapely.geometry import box
    parts = [gpd.read_file(GEO, layer=l).to_crs('EPSG:4326') for l in ('states_conus', 'states_ak')]
    # the state layer has no District of Columbia; a box around it adds only land already in MD or VA
    return pd.concat(parts).geometry.union_all().union(box(-77.12, 38.79, -76.91, 39.00))


def sample(budget):
    import fetch_rssi as F
    from shapely.geometry import Point
    from shapely.prepared import prep
    os.makedirs(OUT, exist_ok=True)
    d = pd.read_parquet(PAIRED, columns=['sensor_id', 'time_utc'])
    paired = set(int(s) for s in d.sensor_id.unique())
    tt = pd.to_datetime(d.time_utc, utc=True)
    start, end = int(tt.min().timestamp()), int(tt.max().timestamp())
    us = prep(us_polygon())
    order = np.random.default_rng(SEED).permutation(np.arange(1, MAX_INDEX + 1))
    rank = {int(v): i for i, v in enumerate(order)}

    st = json.load(open(STATE)) if os.path.exists(STATE) else {'chunks': 0, 'points': 0}
    rows = pd.read_csv(ROWS).to_dict('records') if os.path.exists(ROWS) else []
    n_ok = sum(bool(r['eligible']) for r in rows)
    print(f'study period {time.strftime("%Y-%m-%d", time.gmtime(start))} to {time.strftime("%Y-%m-%d", time.gmtime(end))}; '
          f'budget {budget:,} points; resuming at chunk {st["chunks"] + 1} with {n_ok} eligible sensors', flush=True)

    while n_ok < N_TARGET:
        if st['chunks'] and n_ok:
            projected = st['points'] * N_TARGET / n_ok
            if projected > budget:
                sys.exit(f'stopped: {st["points"]:,} points spent for {n_ok} eligible sensors, projected total '
                         f'{projected:,.0f} exceeds the budget of {budget:,}. Nothing more was requested.')
        elif st['chunks'] >= 3:
            sys.exit('stopped: three requests returned no eligible sensor; check the query.')
        ids = order[st['chunks'] * CHUNK:(st['chunks'] + 1) * CHUNK]
        if not len(ids):
            break
        before = F.remaining_points()
        s, j = F.get('/sensors', {'fields': FIELDS, 'location_type': 0, 'max_age': 0,
                                  'show_only': ','.join(str(int(i)) for i in ids), **BOX})
        if s != 200:
            sys.exit(f'/sensors returned {s}: {j.get("description") or j}')
        spent = before - F.remaining_points()
        f = j['fields']
        for row in j.get('data', []):
            r = dict(zip(f, row))
            idx = int(r['sensor_index'])
            in_us = bool(us.contains(Point(r['longitude'], r['latitude']))) if r.get('latitude') is not None else False
            in_period = (r.get('date_created') or 0) <= end and (r.get('last_seen') or 0) >= start
            rows.append({'sensor_index': idx, 'order': rank[idx], 'lat': r.get('latitude'), 'lon': r.get('longitude'),
                         'date_created': r.get('date_created'), 'last_seen': r.get('last_seen'),
                         'in_us': in_us, 'in_period': in_period, 'paired': idx in paired,
                         'eligible': in_us and in_period and idx not in paired})
        st['chunks'] += 1; st['points'] += spent
        n_ok = sum(bool(r['eligible']) for r in rows)
        pd.DataFrame(rows).to_csv(ROWS, index=False)
        json.dump(st, open(STATE, 'w'))
        print(f'request {st["chunks"]}: {len(j.get("data", []))} sensors returned, {spent} points | '
              f'{n_ok} eligible so far, {st["points"]:,} points in all', flush=True)
        time.sleep(1.0)

    df = pd.DataFrame(rows)
    tried = st['chunks'] * CHUNK
    n_el = int(df.eligible.sum())
    p = n_el / tried
    se = (p * (1 - p) / tried) ** 0.5
    st.update({'indices_tried': tried, 'returned': int(len(df)), 'eligible': n_el,
               'returned_in_us': int(df.in_us.sum()), 'paired_among_returned': int(df.paired.sum()),
               'population_estimate': round(p * MAX_INDEX),
               'population_95ci': [round((p - 1.96 * se) * MAX_INDEX), round((p + 1.96 * se) * MAX_INDEX)],
               'study_start': start, 'study_end': end, 'max_index': MAX_INDEX, 'seed': SEED})
    json.dump(st, open(STATE, 'w'), indent=1)
    print(json.dumps(st, indent=1))
    print(f'points left: {F.remaining_points():,}')


def the_sample():
    df = pd.read_csv(ROWS)
    return df[df.eligible].sort_values('order').head(N_TARGET)


def count(budget):
    """The exact number of eligible sensors: every outdoor sensor PurpleAir lists in the box.

    --sample only estimates the number from the share of indices that came back eligible. This asks
    for the whole list, in longitude strips so that the balance is checked between requests, applies
    the same three conditions, and counts. It also checks that the sampled sensors are in the list.
    """
    import fetch_rssi as F
    from shapely.geometry import Point
    from shapely.prepared import prep
    d = pd.read_parquet(PAIRED, columns=['sensor_id', 'time_utc'])
    paired = set(int(s) for s in d.sensor_id.unique())
    tt = pd.to_datetime(d.time_utc, utc=True)
    start, end = int(tt.min().timestamp()), int(tt.max().timestamp())
    us = prep(us_polygon())

    st = json.load(open(COUNT_STATE)) if os.path.exists(COUNT_STATE) else {'done': [], 'requests': []}
    rows = pd.read_csv(COUNT_ROWS).to_dict('records') if os.path.exists(COUNT_ROWS) else []
    if 'balance_start' not in st:
        st['balance_start'] = F.remaining_points()
    print(f'budget {budget:,} points; balance at the start {st["balance_start"]:,}; '
          f'{len(st["done"])} of {len(STRIPS)} strips done', flush=True)

    for w, e in STRIPS:
        tag = f'{w}:{e}'
        if tag in st['done']:
            continue
        # the balance reading lags, so the larger of the reading and rows x 3.3 guards the budget
        spent = max(st['balance_start'] - F.remaining_points(), round(len(rows) * 3.3))
        if spent > budget:
            sys.exit(f'stopped before strip {tag}: about {spent:,} points spent, over the budget of {budget:,}.')
        s, j = F.get('/sensors', {'fields': FIELDS, 'location_type': 0, 'max_age': 0,
                                  'nwlng': w, 'nwlat': BOX['nwlat'], 'selng': min(e + STRIP_PAD, 180),
                                  'selat': BOX['selat']})
        if s != 200:
            sys.exit(f'/sensors returned {s} for strip {tag}: {j.get("description") or j}')
        f = j['fields']
        for row in j.get('data', []):
            r = dict(zip(f, row))
            idx = int(r['sensor_index'])
            in_us = bool(us.contains(Point(r['longitude'], r['latitude']))) if r.get('latitude') is not None else False
            in_period = (r.get('date_created') or 0) <= end and (r.get('last_seen') or 0) >= start
            rows.append({'sensor_index': idx, 'strip': tag, 'lat': r.get('latitude'), 'lon': r.get('longitude'),
                         'date_created': r.get('date_created'), 'last_seen': r.get('last_seen'),
                         'in_us': in_us, 'in_period': in_period, 'paired': idx in paired,
                         'eligible': in_us and in_period and idx not in paired})
        st['done'].append(tag)
        st['requests'].append({'strip': tag, 'rows': len(j.get('data', [])), 'time_utc': int(time.time())})
        pd.DataFrame(rows).to_csv(COUNT_ROWS, index=False)
        json.dump(st, open(COUNT_STATE, 'w'))
        print(f'strip {tag}: {len(j.get("data", []))} sensors | {len(rows):,} rows so far', flush=True)
        time.sleep(1.0)

    df = pd.DataFrame(rows).drop_duplicates('sensor_index')       # the strips overlap by STRIP_PAD
    el = df[df.eligible]
    smp, drawn = the_sample(), pd.read_csv(ROWS)
    time.sleep(15)                                                # let the balance catch up
    st.update({'points': st['balance_start'] - F.remaining_points(),
               'queried_utc': [time.strftime('%Y-%m-%d %H:%M', time.gmtime(min(q['time_utc'] for q in st['requests']))),
                               time.strftime('%Y-%m-%d %H:%M', time.gmtime(max(q['time_utc'] for q in st['requests'])))],
               'rows_returned': int(len(rows)), 'sensors_listed_outdoor_in_box': int(len(df)),
               'in_us': int(df.in_us.sum()), 'in_us_and_in_period': int((df.in_us & df.in_period).sum()),
               'paired_in_list': int(df.paired.sum()),
               'eligible': int(len(el)),
               'eligible_west_of_180': int((el.lon > 0).sum()),
               'eligible_index_above_max_index': int((el.sensor_index > MAX_INDEX).sum()),
               'sample_in_list_and_eligible': int(smp.sensor_index.isin(el.sensor_index).sum()),
               'sample_size': int(len(smp)),
               'drawn_eligible_in_list_and_eligible': int(drawn[drawn.eligible].sensor_index.isin(el.sensor_index).sum()),
               'drawn_eligible': int(drawn.eligible.sum()),
               'study_start': start, 'study_end': end})
    json.dump(st, open(COUNT_STATE, 'w'), indent=1)
    print(json.dumps({k: v for k, v in st.items() if k not in ('done', 'requests')}, indent=1))


def sites():
    """LCZ at the sampled sensors and NLCD imperviousness at the sampled and the used sensors."""
    import rasterio
    from lcz_points import URL, LCZ, BUILT
    from selected_vs_unselected_stations import impervious
    os.environ.setdefault('GDAL_DISABLE_READDIR_ON_OPEN', 'EMPTY_DIR')
    os.environ.setdefault('CPL_VSIL_CURL_ALLOWED_EXTENSIONS', '.tif')
    os.environ.setdefault('GDAL_HTTP_USERAGENT', 'research-analysis')   # Zenodo answers 403 to GDAL's default
    s = the_sample()
    u = pd.read_parquet(USED, columns=['sensor_id', 'sensor_lat', 'sensor_lon']).groupby('sensor_id').first().reset_index()
    pts = [('sensor not used', str(int(r.sensor_index)), r.lat, r.lon) for r in s.itertuples()] + \
          [('sensor', str(int(r.sensor_id)), r.sensor_lat, r.sensor_lon) for r in u.itertuples()]
    out_csv = os.path.join(OUT, 'site_points.csv')
    done = {}
    if os.path.exists(out_csv):
        done = {(r['kind'], str(r['id'])): r for r in pd.read_csv(out_csv, dtype={'id': str}).to_dict('records')}
    old = pd.read_csv(os.path.join(HERE, '..', 'results', 'lcz_points.csv'), dtype={'id': str})
    old = {r.id: r.lcz_code for r in old[old.kind == 'sensor'].itertuples()}
    rows, t0 = [], time.time()
    for attempt in range(6):                 # Zenodo also refuses when requests come too fast
        try:
            src = rasterio.open(URL); break
        except Exception as e:
            print('  LCZ map not opened, waiting:', str(e)[:80], flush=True); time.sleep(20 * (attempt + 1))
    else:
        sys.exit('the LCZ map could not be opened')
    with src:
        for n, (kind, pid, lat, lon) in enumerate(pts, 1):
            r = done.get((kind, pid))
            if r is None or pd.isna(r.get('lcz_code')) or pd.isna(r.get('impervious_raw')):
                code = old.get(pid) if kind == 'sensor' else None      # the 92 were read for Section S11
                for attempt in range(4):
                    if code is not None and not pd.isna(code):
                        break
                    try:
                        code = int(next(src.sample([(lon, lat)]))[0])
                    except Exception:
                        time.sleep(1.5 * (attempt + 1))
                r = {'kind': kind, 'id': pid, 'lat': lat, 'lon': lon,
                     'lcz_code': code, 'impervious_raw': impervious(lat, lon)}
            rows.append(r)
            if n % 25 == 0 or n == len(pts):
                pd.DataFrame(rows).to_csv(out_csv, index=False)
                print(f'  {n}/{len(pts)}  ({time.time() - t0:.0f}s)', flush=True)
    d = pd.DataFrame(rows)
    d.to_csv(out_csv, index=False)
    # the points in the layout urban_form_points.py reads
    d[d.kind == 'sensor not used'][['kind', 'id', 'lat', 'lon']].to_csv(os.path.join(OUT, 'lcz_points.csv'), index=False)
    print('missing LCZ:', int(d.lcz_code.isna().sum()), '| missing imperviousness:', int(d.impervious_raw.isna().sum()))


def form(cache):
    """Building height, population and canopy at the sampled sensors, by the method of urban_form_points.py.

    urban_form_points.py reads the GHSL tiles inside their zip archives over HTTP, which takes hours
    for 500 scattered points. Here the tiles are read from local copies of the same archives
    (--ghsl-cache; download them with curl first). The numbers are computed the same way: the mean
    of the 3 x 3 cells around the point, negative (NoData) cells counted as zero, population as
    persons per km2; canopy cover and height within 100 m from the 1 m canopy height map.
    """
    import math, rasterio, pyproj
    from rasterio.windows import Window, from_bounds
    import urban_form_points as UF
    os.environ.setdefault('GDAL_DISABLE_READDIR_ON_OPEN', 'EMPTY_DIR')
    os.environ.setdefault('CPL_VSIL_CURL_ALLOWED_EXTENSIONS', '.tif')
    to_mw = pyproj.Transformer.from_crs('EPSG:4326', 'ESRI:54009', always_xy=True)
    to_wm = pyproj.Transformer.from_crs('EPSG:4326', 'EPSG:3857', always_xy=True)
    pts = pd.read_csv(os.path.join(OUT, 'lcz_points.csv'))
    out_csv = os.path.join(OUT, 'urban_form_points.csv')
    done = {}
    if os.path.exists(out_csv):
        done = {str(r['id']): r for r in pd.read_csv(out_csv, dtype={'id': str}).to_dict('records')}
    opened = {}

    def ghsl_mean3(template, x, y):
        r, c = UF.ghsl_tile(x, y)
        name = os.path.basename(template.format(r=r, c=c))
        p = f'/vsizip/{os.path.join(cache, name)}.zip/{name}.tif'
        if p not in opened:
            opened[p] = rasterio.open(p)
        d = opened[p]
        row, col = d.index(x, y)
        a = d.read(1, window=Window(col - 1, row - 1, 3, 3), boundless=True, fill_value=0).astype(float)
        a[a < 0] = 0
        return float(a.mean())

    def canopy(lon, lat):
        u = '/vsicurl/' + UF.CHM.format(q=UF.quadkey(lon, lat))
        with rasterio.open(u) as d:
            x, y = to_wm.transform(lon, lat)
            r = UF.RADIUS / math.cos(math.radians(lat))
            a = d.read(1, window=from_bounds(x - r, y - r, x + r, y + r, d.transform), boundless=True,
                       fill_value=0).astype(float)
        cover = a >= UF.CANOPY_MIN
        return float(cover.mean()), (float(a[cover].mean()) if cover.any() else 0.0)

    rows, t0 = [], time.time()
    cols = ['building_height_m', 'population_per_km2', 'canopy_cover_share', 'canopy_height_m']
    for n, p in enumerate(pts.itertuples(), 1):
        rec = done.get(str(p.id))
        if rec is None or any(pd.isna(rec.get(c)) for c in cols):
            rec = {'kind': p.kind, 'id': p.id, 'lat': p.lat, 'lon': p.lon}
            x, y = to_mw.transform(p.lon, p.lat)
            for key, fn in [('building_height_m', lambda: ghsl_mean3(UF.BUILT_H, x, y)),
                            ('population_per_km2', lambda: 100 * ghsl_mean3(UF.POP, x, y)),
                            ('canopy', lambda: canopy(p.lon, p.lat))]:
                for attempt in range(4):
                    try:
                        v = fn()
                        if key == 'canopy':
                            rec['canopy_cover_share'], rec['canopy_height_m'] = v
                        else:
                            rec[key] = v
                        break
                    except Exception as e:
                        if attempt == 3:
                            rec[f'{key}_error'] = str(e)[:120]
                        time.sleep(3 * (attempt + 1))
        rows.append(rec)
        if n % 25 == 0 or n == len(pts):
            pd.DataFrame(rows).to_csv(out_csv, index=False)
            print(f'  {n}/{len(pts)}  ({time.time() - t0:.0f}s)', flush=True)
    d = pd.DataFrame(rows)
    print('missing:', {c: int(d[c].isna().sum()) if c in d else len(d) for c in cols})


def summary():
    from scipy.stats import mannwhitneyu
    from lcz_points import LCZ, BUILT
    d = pd.read_csv(os.path.join(OUT, 'site_points.csv'), dtype={'id': str})
    d['lcz'] = d.lcz_code.map(LCZ)
    d['built'] = d.lcz_code.map(lambda c: c in BUILT if c in LCZ else None)
    # 127 and 255 are the layer's NoData values (outside the lower 48 states), not percentages
    d['impervious_pct'] = d.impervious_raw.where(d.impervious_raw.between(0, 100))
    form = pd.read_csv(os.path.join(HERE, '..', 'results', 'urban_form_points.csv'), dtype={'id': str})
    form = form[form.kind == 'sensor']
    f2 = os.path.join(OUT, 'urban_form_points.csv')
    if os.path.exists(f2):
        form = pd.concat([form, pd.read_csv(f2, dtype={'id': str})])
    cols = ['building_height_m', 'population_per_km2', 'canopy_cover_share', 'canopy_height_m']
    d = d.merge(form[['kind', 'id'] + cols], on=['kind', 'id'], how='left')
    out = {'sampling': json.load(open(STATE)), 'groups': {}, 'used_vs_not_used_p': {}}
    for kind, g in d.groupby('kind'):
        ok = g[g.lcz.notna()]
        o = {'n': int(len(g)), 'lcz_classified': int(len(ok)),
             'pct_built': round(100 * float(ok.built.astype(float).mean()), 1),
             'lcz_top': ok.lcz.value_counts().head(6).to_dict()}
        for c in ['impervious_pct'] + cols:
            v = g[c].dropna()
            o[c] = {'n': int(len(v)), 'median': round(float(v.median()), 3),
                    'q25': round(float(v.quantile(.25)), 3), 'q75': round(float(v.quantile(.75)), 3)} if len(v) else None
        out['groups'][kind] = o
    a, b = d[d.kind == 'sensor'], d[d.kind == 'sensor not used']
    for c in ['impervious_pct'] + cols:
        if a[c].notna().any() and b[c].notna().any():
            out['used_vs_not_used_p'][c] = float(f'{mannwhitneyu(a[c].dropna(), b[c].dropna()).pvalue:.3g}')
    from scipy.stats import fisher_exact
    ta, tb = a[a.lcz.notna()], b[b.lcz.notna()]
    out['used_vs_not_used_p']['built'] = float(f'''{fisher_exact([[int(ta.built.sum()), int((~ta.built.astype(bool)).sum())],
                                                                 [int(tb.built.sum()), int((~tb.built.astype(bool)).sum())]])[1]:.3g}''')
    json.dump(out, open(os.path.join(OUT, 'summary.json'), 'w'), indent=1)
    print(json.dumps(out, indent=1))


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--sample', action='store_true')
    ap.add_argument('--sites', action='store_true')
    ap.add_argument('--form', action='store_true')
    ap.add_argument('--ghsl-cache', default='', help='folder holding the GHSL tile archives, for --form')
    ap.add_argument('--summary', action='store_true')
    ap.add_argument('--count', action='store_true', help='download the whole list and count the eligible sensors')
    ap.add_argument('--budget', type=int, default=5000, help='most points --sample or --count may spend in all')
    a = ap.parse_args()
    sys.path.insert(0, HERE)
    os.environ.setdefault('PA_PARQUET', USED)        # lcz_points reads it when imported
    if a.sample:
        sample(a.budget)
    if a.count:
        count(a.budget)
    if a.sites:
        sites()
    if a.form:
        form(a.ghsl_cache)
    if a.summary:
        summary()

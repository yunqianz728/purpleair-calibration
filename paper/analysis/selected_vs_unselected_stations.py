"""Reviewer 1.2: how do the reference stations we used compare with the ones we did not?

The pairing kept a HadISD station only if a PurpleAir sensor sat within 3 km of it and matched it
on elevation and canopy cover. That selection could have favoured a particular kind of site, which
would limit how far the calibration generalises. This compares the 69 stations that entered the
study against a random sample of the US HadISD stations that did not, on the same NLCD 2021
percent-developed-imperviousness measure used elsewhere in the paper.

The candidate workbook from the original pairing step no longer exists, so the comparison pool is
rebuilt from the published HadISD station inventory rather than from that file. The pool is the
HadISD stations in the study area (the contiguous United States and Alaska) that have a record
within the study period and were not paired with any sensor. It is slightly broader than "stations
that were considered and rejected": it also contains stations with no PurpleAir sensor anywhere
near them. That makes it the more demanding comparison, not the weaker one.

Which country and state a station is in comes from NOAA's ISD station list (HadISD uses the same
station numbers). A latitude-longitude box is not enough: a box around the United States and Alaska
also holds several hundred Canadian and Mexican stations.

Inputs : the HadISD station inventory (downloaded if absent) and PA_PARQUET for the 69 used stations
Output : <PA_OUT>/selected_vs_unselected_stations.json and .csv
Usage  : PA_PARQUET=... PA_OUT=paper/results python3 paper/analysis/selected_vs_unselected_stations.py
"""
import json, os, re, subprocess, sys, time
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.environ.get('PA_OUT') or os.path.join(HERE, '..', 'results')
PARQUET = os.environ.get('PA_PARQUET', '')
INV = os.path.join(BASE, 'hadisd_station_fullinfo.txt')
URL = 'https://www.metoffice.gov.uk/hadobs/hadisd/v343_2025f/files/hadisd_station_fullinfo_v343_2025f.txt'
ISD = os.path.join(BASE, 'station_pool', 'isd-history.csv')
ISD_URL = 'https://www.ncei.noaa.gov/pub/data/noaa/isd-history.csv'
GEO = os.path.join(HERE, '..', 'figures', 'source', 'figure1_geodata.gpkg')
OUTSIDE_AREA = {'HI', 'PR', 'VI', 'GU', 'AS', 'MP', 'UM'}     # US states and territories outside the study area
N_SAMPLE, SEED = 500, 42
# PA_PAIRED_PARQUET: the paired data before the sensor screening. Its stations are kept out of the
# comparison pool too, so a station whose only sensors were screened out is neither "selected" nor
# "not selected", and the sample of 500 stays the one drawn before the screening.
# PA_REUSE_CSV: a selected_vs_unselected_stations.csv from an earlier run; imperviousness already
# read for a station is taken from it instead of being requested again.
PAIRED, REUSE = os.environ.get('PA_PAIRED_PARQUET', ''), os.environ.get('PA_REUSE_CSV', '')
LAYER = 'mrlc_display:NLCD_2021_Impervious_L48'


def inventory():
    if not os.path.exists(INV):
        subprocess.run(['curl', '-s', '-m', '120', '-o', INV, URL], check=True)
    rows = []
    for line in open(INV):
        m = re.match(r'(\S+)\s+(.{1,40}?)\s+(-?\d+\.\d+)\s+(-?\d+\.\d+)\s+(-?\d+\.\d+)'
                     r'\s+(\d{4}-\d\d-\d\d)\s+(\d{4}-\d\d-\d\d)', line)
        if m:
            rows.append((m.group(1), m.group(2).strip(), float(m.group(3)), float(m.group(4)),
                         float(m.group(5)), m.group(6), m.group(7)))
    return pd.DataFrame(rows, columns=['id', 'name', 'lat', 'lon', 'elev', 'first', 'last'])


def in_study_area(inv):
    """True for stations in the contiguous United States or Alaska.

    NOAA's list gives the country of every station and the state of most. A US station whose state
    is blank is kept if its coordinates fall inside the state boundaries, which leaves out buoys
    and platforms at sea.
    """
    import geopandas as gpd
    from shapely.geometry import Point, box
    from shapely.prepared import prep
    if not os.path.exists(ISD):
        os.makedirs(os.path.dirname(ISD), exist_ok=True)
        subprocess.run(['curl', '-s', '-m', '120', '-A', 'research-analysis', '-o', ISD, ISD_URL], check=True)
    h = pd.read_csv(ISD, dtype=str, keep_default_na=False)
    h['id'] = h['USAF'] + '-' + h['WBAN']
    m = inv.merge(h[['id', 'CTRY', 'STATE']], on='id', how='left')
    parts = [gpd.read_file(GEO, layer=l).to_crs('EPSG:4326') for l in ('states_conus', 'states_ak')]
    land = prep(pd.concat(parts).geometry.union_all().union(box(-77.12, 38.79, -76.91, 39.00)))
    us = (m['CTRY'] == 'US').to_numpy()
    state = m['STATE'].fillna('').to_numpy()
    inside = [bool(u) and (s not in OUTSIDE_AREA) and (s != '' or land.contains(Point(x, y)))
              for u, s, x, y in zip(us, state, m['lon'], m['lat'])]
    return pd.Series(inside, index=inv.index)


def impervious(lat, lon):
    """Percent developed imperviousness at a point, from the MRLC public WMS. None on failure."""
    d = 0.0005
    url = ('https://www.mrlc.gov/geoserver/mrlc_display/wms?SERVICE=WMS&VERSION=1.1.1'
           f'&REQUEST=GetFeatureInfo&LAYERS={LAYER}&QUERY_LAYERS={LAYER}&STYLES=&SRS=EPSG:4326'
           f'&BBOX={lon-d},{lat-d},{lon+d},{lat+d}&WIDTH=3&HEIGHT=3&X=1&Y=1&INFO_FORMAT=application/json')
    for _ in range(3):
        try:
            out = subprocess.run(['curl', '-s', '-m', '60', '-A', 'research-analysis', url],
                                 capture_output=True, text=True).stdout
            return json.loads(out)['features'][0]['properties']['PALETTE_INDEX']
        except Exception:
            time.sleep(2)
    return None


def main():
    inv = inventory()
    used = pd.read_parquet(PARQUET, columns=['hadisd_station_id', 'station_lat', 'station_lon', 'time_utc'])
    tt = pd.to_datetime(used['time_utc'], utc=True)
    start, end = tt.min().strftime('%Y-%m-%d'), tt.max().strftime('%Y-%m-%d')
    used_ids = set(used['hadisd_station_id'])

    area = inv[in_study_area(inv)]
    conus = area[(area['first'] <= end) & (area['last'] >= start)].copy()     # a record within the study period
    conus['selected'] = conus['id'].isin(used_ids)
    paired_ids = set(used_ids)
    if PAIRED:
        paired_ids |= set(pd.read_parquet(PAIRED, columns=['hadisd_station_id'])['hadisd_station_id'])
    pool = conus[~conus['id'].isin(paired_ids)]
    known = {}
    if REUSE and os.path.exists(REUSE):
        k = pd.read_csv(REUSE)
        known = {i: v for i, v in zip(k['id'], k['impervious_pct']) if pd.notna(v)}
    sample = pool.sort_values('id').sample(n=min(N_SAMPLE, len(pool)), random_state=SEED)
    print(f'{len(area)} HadISD stations in the contiguous United States and Alaska, {len(conus)} with a record '
          f'in {start} to {end}; {int(conus.selected.sum())} of ours matched by id, '
          f'{int(conus["id"].isin(paired_ids).sum())} paired with a sensor; '
          f'sampling {len(sample)} of the {len(pool)} others', flush=True)

    rows = []
    for grp, frame in [('selected', conus[conus.selected]), ('not selected', sample)]:
        for i, (_, r) in enumerate(frame.iterrows(), 1):
            rows.append({'group': grp, 'id': r['id'], 'name': r['name'], 'lat': r['lat'],
                         'lon': r['lon'], 'elev': r['elev'],
                         'impervious_pct': known[r['id']] if r['id'] in known else impervious(r['lat'], r['lon'])})
            if i % 50 == 0:
                print(f'  {grp}: {i}/{len(frame)}', flush=True)
    d = pd.DataFrame(rows)
    d.to_csv(os.path.join(BASE, 'selected_vs_unselected_stations.csv'), index=False)

    out = {'n_us_hadisd': int(len(conus)), 'n_in_area_any_period': int(len(area)),
           'study_period': [start, end], 'n_selected_matched': int(conus.selected.sum()),
           'n_paired': int(conus['id'].isin(paired_ids).sum()), 'n_pool_not_paired': int(len(pool)),
           'n_sampled_unselected': int(len(sample)), 'layer': LAYER}
    # The MRLC impervious layer returns palette sentinels outside its coverage (127, 255), which
    # are NoData, not percentages. The L48 layer does not cover Alaska, so the Alaskan stations in
    # both groups come back as sentinels and must be dropped rather than read as 127% impervious.
    d['impervious_pct'] = d['impervious_pct'].where(d['impervious_pct'].between(0, 100))
    out_nodata = {g: int(d.loc[d.group == g, 'impervious_pct'].isna().sum()) for g in d.group.unique()}
    for grp in ['selected', 'not selected']:
        v = d.loc[(d.group == grp) & d.impervious_pct.notna(), 'impervious_pct']
        out[grp] = {'n': int(len(v)), 'median': round(float(v.median()), 1),
                    'mean': round(float(v.mean()), 1),
                    'q1': round(float(v.quantile(.25)), 1), 'q3': round(float(v.quantile(.75)), 1),
                    'pct_above_20': round(100 * float((v > 20).mean()), 1),
                    'pct_below_5': round(100 * float((v < 5).mean()), 1)}
    from scipy.stats import mannwhitneyu
    va = d.loc[(d.group == 'selected') & d.impervious_pct.notna(), 'impervious_pct']
    vb = d.loc[(d.group == 'not selected') & d.impervious_pct.notna(), 'impervious_pct']
    out['no_data_dropped'] = out_nodata
    out['mannwhitney_p'] = round(float(mannwhitneyu(va, vb, alternative='two-sided').pvalue), 3)
    json.dump(out, open(os.path.join(BASE, 'selected_vs_unselected_stations.json'), 'w'), indent=1)
    print(json.dumps(out, indent=1))


if __name__ == '__main__':
    main()

"""Figure 1: study area, paired observation counts and summaries of the dataset.

The submitted Figure 1 was assembled by hand in ArcGIS Pro from the dataset as submitted (98 sensors,
69 stations, station temperature matched at the wrong hour). This script redraws it from the corrected
dataset (92 sensors, 67 stations, station temperature matched in UTC) with the same layout, colours and
panel definitions. The definitions were checked against the submitted figure with the submitted data
(paper/analysis/train.parquet): every mean, monthly count and z-score printed in that figure is reproduced.

    map        one point per reference station, coloured by the number of paired hourly records
    a, c, e, i paired records per calendar month (blue) and distinct station-hours per month (orange)
    b, d, f, j histograms of sensor and station temperature (2 degC bins), dashed lines at the means
    g          mean and standard deviation, by climate zone, of the national z-score of sensor
               temperature, relative humidity and sensor elevation
    h          paired records per month (bars, left axis) and monthly mean sensor temperature (lines,
               right axis) by climate zone, as the caption describes

Input : paper/analysis/train.parquet  (PA_PARQUET overrides)
        paper/figures/source/figure1_geodata.gpkg  climate zones and state outlines; built once from the
        Koppen and Census files named below if it does not exist
Output: paper/figures/figure1.png  (PA_FIG1_OUT overrides)
Usage : python3 paper/figures/generate_figure1.py
"""
import os
import numpy as np
import pandas as pd
import geopandas as gpd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Rectangle, Polygon
from matplotlib.lines import Line2D
from matplotlib.ticker import FuncFormatter, FixedLocator

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
PARQUET = os.environ.get('PA_PARQUET', os.path.join(ROOT, 'paper', 'analysis', 'train.parquet'))
OUT = os.environ.get('PA_FIG1_OUT', os.path.join(ROOT, 'paper', 'figures', 'figure1.png'))
GEO = os.path.join(ROOT, 'paper', 'figures', 'source', 'figure1_geodata.gpkg')
KOPPEN_SRC = os.environ.get('PA_KOPPEN_SHP', '')      # Koppen-Geiger climate zones (Peel et al., 2007), as polygons
STATES_SRC = os.environ.get('PA_STATES_SHP', '')      # US Census cartographic boundaries, cb_2024_us_state_500k.shp

W, H = 2000, 1465                      # layout units: the submitted figure scaled to 2000 px wide
ZONES = ['B_Arid', 'C_Temperate', 'D_Continental']
ZNAME = {'B_Arid': 'Arid', 'C_Temperate': 'Temperate', 'D_Continental': 'Continental'}
ZCOL = {'A_Tropical': '#c7eab4', 'B_Arid': '#80cdbb', 'C_Temperate': '#41b7c5',
        'D_Continental': '#235fa8', 'E_Polar': '#edf9b1'}
BLUE, ORANGE = '#3478b6', '#f8a000'
HIST_SENSOR, HIST_STATION = '#7d93b5', '#fbc45f'
CLASS_EDGES = [0, 2000, 6000, 10000, 15000, 10 ** 9]
CLASS_COL = ['#ffffcd', '#ffd976', '#fd8c3c', '#e21a1c', '#810026']
GRID = '#e6e6e6'
FS = 12.5                              # tick-label size; titles and legends are scaled from it

plt.rcParams.update({'font.family': 'Arial', 'font.size': FS, 'axes.unicode_minus': False})


# ----------------------------------------------------------------------------------------------- data
def load():
    cols = ['sensor_id', 'hadisd_station_id', 'MainGroup', 'month', 'sensor temperature',
            'station temperature', 'humidity', 'elevation_sensor', 'time_utc', 'station_lat', 'station_lon']
    return pd.read_parquet(PARQUET, columns=cols)


def geodata():
    """Climate zones clipped to the states, in Albers equal-area (contiguous states and Alaska)."""
    layers = ['states_conus', 'states_ak', 'koppen_conus', 'koppen_ak']
    if not os.path.exists(GEO):
        st = gpd.read_file(STATES_SRC)
        st = st[~st.STUSPS.isin(['PR', 'VI', 'GU', 'MP', 'AS', 'HI', 'DC'])][['STUSPS', 'geometry']]
        k = gpd.read_file(KOPPEN_SRC)[['MainGroup', 'geometry']]
        parts = {'conus': (st[st.STUSPS != 'AK'], 5070), 'ak': (st[st.STUSPS == 'AK'], 3338)}
        for name, (s, epsg) in parts.items():
            s = s.to_crs(epsg)
            kk = k.to_crs(epsg)
            kk['geometry'] = kk.geometry.buffer(0)
            kk = gpd.clip(kk, s.union_all()).dissolve('MainGroup').reset_index()
            kk['geometry'] = kk.geometry.simplify(800)
            s = s.copy(); s['geometry'] = s.geometry.simplify(800)
            s.to_file(GEO, layer=f'states_{name}', driver='GPKG')
            kk.to_file(GEO, layer=f'koppen_{name}', driver='GPKG')
    return {l: gpd.read_file(GEO, layer=l) for l in layers}


# --------------------------------------------------------------------------------------------- layout
fig = plt.figure(figsize=(4568 / 300, 3345 / 300), dpi=300)


def rect(x0, y0, x1, y1):
    """Axes rectangle from layout units (origin top left)."""
    return [x0 / W, 1 - y1 / H, (x1 - x0) / W, (y1 - y0) / H]


def kfmt(v, _):
    return '0' if abs(v) < 1e-9 else f'{v / 1000:.0f}K'


def style(ax, grid_axis='both'):
    for s in ax.spines.values():
        s.set_visible(False)
    ax.tick_params(length=0, pad=4)
    ax.set_axisbelow(True)
    ax.grid(True, axis=grid_axis, color=GRID, lw=0.8)
    ax.set_facecolor('none')


def nice_ticks(lo, hi, n=4):
    """About n round tick values inside [lo, hi]."""
    span = hi - lo
    step = 10 ** np.floor(np.log10(span / n))
    for m in (1, 2, 2.5, 5, 10):
        if span / (step * m) <= n + 0.5:
            step *= m
            break
    t = np.arange(np.ceil(lo / step) * step, hi + step * 1e-6, step)
    return t


def monthly_lines(ax, d):
    rec = d.groupby('month').size().reindex(range(1, 13), fill_value=0)
    stn = d.drop_duplicates(['hadisd_station_id', 'time_utc']).groupby('month').size().reindex(range(1, 13), fill_value=0)
    ax.plot(rec.index, rec.values, color=BLUE, lw=2.2, marker='o', ms=3.2)
    ax.plot(stn.index, stn.values, color=ORANGE, lw=2.2, marker='o', ms=3.2)
    lo, hi = min(stn.min(), rec.min()), max(stn.max(), rec.max())
    pad = 0.06 * (hi - lo)
    ax.set_ylim(lo - pad, hi + pad)
    ax.set_xlim(0.7, 12.3)
    ax.set_xticks([1, 4, 7, 10]); ax.set_xticklabels(['Jan', 'Apr', 'Jul', 'Oct'])
    ax.xaxis.set_minor_locator(FixedLocator(range(1, 13)))
    ax.yaxis.set_major_locator(FixedLocator(nice_ticks(lo, hi)))
    ax.yaxis.set_major_formatter(FuncFormatter(kfmt))
    style(ax)
    ax.grid(True, which='minor', axis='x', color=GRID, lw=0.5)


def histogram(ax, d, xticks):
    s, t = d['sensor temperature'].values, d['station temperature'].values
    lo = 2 * np.floor(min(s.min(), t.min()) / 2); hi = 2 * np.ceil(max(s.max(), t.max()) / 2)
    bins = np.arange(lo, hi + 2, 2)
    hs, _ = np.histogram(s, bins); ht, _ = np.histogram(t, bins)
    ax.bar(bins[:-1], hs, width=2, align='edge', color=HIST_SENSOR, alpha=0.8, lw=0)
    ax.bar(bins[:-1], ht, width=2, align='edge', color=HIST_STATION, alpha=0.72, lw=0)
    top = max(hs.max(), ht.max())
    ax.set_ylim(0, top * 1.08)
    ax.set_xlim(lo - 0.07 * (hi - lo), hi)
    ms, mt = s.mean(), t.mean()
    ax.plot([mt, mt], [0, top * 1.10], color=ORANGE, lw=1.6, ls=(0, (3, 2)), clip_on=False)
    ax.plot([ms, ms], [0, top * 1.10], color='#1f4e79', lw=1.6, ls=(0, (3, 2)), clip_on=False)
    kw = dict(transform=ax.get_xaxis_transform(), fontsize=FS, fontweight='bold', va='bottom')
    ax.text(mt + 0.4, 1.035, f'{mt:.2f}', color=ORANGE, ha='right', **kw)
    ax.text(ms - 0.4, 1.035, f'{ms:.2f}°C', color=BLUE, ha='left', **kw)
    ax.set_xticks(xticks); ax.set_xticklabels([f'{v}°C' for v in xticks])
    ax.yaxis.set_major_locator(FixedLocator(nice_ticks(0, top)))
    ax.yaxis.set_major_formatter(FuncFormatter(kfmt))
    style(ax)
    return mt, ms


def main():
    df = load()
    g = geodata()
    print(f'{len(df):,} rows, {df.sensor_id.nunique()} sensors, {df.hadisd_station_id.nunique()} stations')

    # ---- overlay for frames, titles and legends, in layout units
    ov = fig.add_axes([0, 0, 1, 1]); ov.set_xlim(0, W); ov.set_ylim(H, 0); ov.axis('off'); ov.set_zorder(5)

    def frame(x0, y0, x1, y1, color, ls):
        ov.add_patch(FancyBboxPatch((x0, y0), x1 - x0, y1 - y0, boxstyle='round,pad=0,rounding_size=7',
                                    fc='none', ec=color, lw=2.4, ls=ls))
    dotted, dashed = (0, (1, 1.3)), (0, (2.2, 1.4))
    frame(25, 33, 990, 348, '#78c8b8', dashed)
    frame(1003, 33, 1970, 352, '#40b0c0', dotted)
    frame(1492, 385, 1970, 1068, '#2058a8', dotted)
    ov.add_patch(Polygon([(28, 803), (437, 803), (437, 1110), (1975, 1110), (1975, 1440), (28, 1440)],
                         closed=True, fc='none', ec='#888888', lw=2.4, ls=dotted, joinstyle='round'))
    T = dict(fontsize=FS + 2.5, fontweight='bold', va='center')
    ov.text(37, 50, 'Arid:', **T); ov.text(1013, 50, 'Temperate:', **T)
    ov.text(1501, 405, 'Continental:', **T); ov.text(22, 787, 'National:', **T)
    for lab, x, y in [('(a)', 293, 55), ('(b)', 765, 52), ('(c)', 1257, 52), ('(d)', 1748, 52), ('(e)', 1739, 408),
                      ('(f)', 1742, 760), ('(g)', 243, 822), ('(h)', 696, 1128), ('(i)', 1237, 1128), ('(j)', 1742, 1128)]:
        ov.text(x, y, lab, fontsize=FS + 4, fontweight='bold', ha='center', va='center')

    # ---- zone panels
    zone_axes = {'B_Arid': ((95, 110, 505, 315), (565, 95, 965, 312), [-20, 0, 20, 40]),
                 'C_Temperate': ((1065, 110, 1465, 312), (1530, 95, 1945, 310), [0, 20, 40]),   # every 10 degC collided once the
                 # data reached 57.8 degC (no 16-115 degF cut, 2026-12-14)
                 'D_Continental': ((1555, 455, 1950, 650), (1548, 810, 1945, 1028), [-25, 0, 25])}
    for z, (r1, r2, xt) in zone_axes.items():
        d = df[df.MainGroup == z]
        monthly_lines(fig.add_axes(rect(*r1)), d)
        mt, ms = histogram(fig.add_axes(rect(*r2)), d, xt)
        print(f'  {ZNAME[z]:12s} {len(d):7,} rows; station mean {mt:.2f}, sensor mean {ms:.2f}')

    # ---- (g) z-scores
    ax = fig.add_axes(rect(180, 875, 375, 1430))
    y = 0; ypos = {}
    for var in ['sensor temperature', 'humidity', 'elevation_sensor']:
        zs = (df[var] - df[var].mean()) / df[var].std()
        st = zs.groupby(df.MainGroup).agg(['mean', 'std'])
        for z in ZONES:
            ax.barh(y, st.loc[z, 'mean'], height=0.72, color=ZCOL[z], lw=0)
            ax.errorbar(st.loc[z, 'mean'], y, xerr=st.loc[z, 'std'], color='#222222', lw=1.1, capsize=4, capthick=1.1)
            ypos.setdefault(var, []).append(y); y += 1
        y += 0.75
    ax.set_ylim(y - 0.4, -0.9); ax.set_xlim(-1.5, 3.4)
    ax.xaxis.tick_top(); ax.set_xticks([-1, 0, 1, 2, 3]); ax.set_yticks([])
    style(ax, 'x')
    ax.xaxis.set_minor_locator(FixedLocator(np.arange(-1.5, 3.5, 0.5))); ax.grid(True, which='minor', axis='x', color=GRID, lw=0.5)
    ov.text(138, 850, 'Z-Score', fontsize=FS, ha='center', va='center')
    for var, lab in [('sensor temperature', 'Temperature'), ('humidity', 'Humidity'), ('elevation_sensor', 'Elevation')]:
        yy = ax.transData.transform((0, np.mean(ypos[var])))[1] / fig.bbox.height
        ov.text(170, (1 - yy) * H, lab, fontsize=FS, ha='right', va='center')

    # ---- (h) monthly records (bars) and monthly mean sensor temperature (lines)
    ax = fig.add_axes(rect(495, 1205, 893, 1393)); ax2 = ax.twinx()
    cnt = df.pivot_table(index='month', columns='MainGroup', values='humidity', aggfunc='size').reindex(range(1, 13))
    tmp = df.pivot_table(index='month', columns='MainGroup', values='sensor temperature', aggfunc='mean').reindex(range(1, 13))
    for i, z in enumerate(ZONES):
        ax.bar(cnt.index + (i - 1) * 0.27, cnt[z], width=0.27, color=ZCOL[z], alpha=0.55, lw=0)
        ax2.plot(tmp.index, tmp[z], color=ZCOL[z], lw=2.2, marker='o', ms=3.2)
    ax.set_xlim(0.4, 12.6); ax.set_ylim(0, cnt.max().max() * 1.08)
    ax.set_xticks([1, 4, 7, 10]); ax.set_xticklabels(['Jan', 'Apr', 'Jul', 'Oct'])
    ax.yaxis.set_major_locator(FixedLocator(nice_ticks(0, cnt.max().max()))); ax.yaxis.set_major_formatter(FuncFormatter(kfmt))
    style(ax); ax.grid(False, axis='x')
    ax2.set_ylim(0, 33); ax2.set_yticks([10, 20, 30]); ax2.set_yticklabels(['10°C', '20°C', '30°C'])
    for s in ax2.spines.values():
        s.set_visible(False)
    ax2.tick_params(length=0, pad=4)
    ov.text(914, 1185, 'Temp.', fontsize=FS - 2, ha='center', va='center')
    for z, x in zip(ZONES, [452, 560, 722]):
        ov.add_patch(Rectangle((x, 1152), 30, 16, fc=ZCOL[z], alpha=0.55, lw=0))
        ov.add_line(Line2D([x, x + 30], [1160, 1160], color=ZCOL[z], lw=2.0, marker='o', ms=3.2))
        ov.text(x + 40, 1161, ZNAME[z], fontsize=FS, va='center')

    # ---- (i) national monthly counts, (j) national histogram
    monthly_lines(fig.add_axes(rect(1055, 1205, 1455, 1393)), df)
    for (x, col, lab) in [(1008, BLUE, 'Observation records'), (1272, ORANGE, 'Station counts')]:
        ov.add_line(Line2D([x, x + 26], [1161, 1161], color=col, lw=2.0, marker='o', ms=3.2))
        ov.text(x + 36, 1161, lab, fontsize=FS, va='center')
    mt, ms = histogram(fig.add_axes(rect(1545, 1215, 1935, 1393)), df, [-20, 0, 20, 40])
    print(f'  National     {len(df):7,} rows; station mean {mt:.2f}, sensor mean {ms:.2f}')
    for (x, col, lab) in [(1530, HIST_SENSOR, 'Sensor Temp.'), (1772, HIST_STATION, 'Station Temp.')]:
        ov.add_line(Line2D([x, x + 24], [1161, 1161], color=col, lw=2.0))
        ov.text(x + 34, 1161, lab, fontsize=FS, va='center')

    # ---- map
    per = df.groupby('hadisd_station_id').agg(n=('month', 'size'), lat=('station_lat', 'first'), lon=('station_lon', 'first')).reset_index()
    per['cls'] = np.digitize(per.n, CLASS_EDGES[1:-1], right=True)
    pts = gpd.GeoDataFrame(per, geometry=gpd.points_from_xy(per.lon, per.lat), crs=4326)
    print('  stations per class', np.bincount(per.cls, minlength=5).tolist(), '; records per station', per.n.min(), '-', per.n.max())

    axm = fig.add_axes(rect(455, 352, 1447, 972)); axm.set_aspect('equal'); axm.axis('off')
    g['koppen_conus'].plot(ax=axm, color=g['koppen_conus'].MainGroup.map(ZCOL), lw=0)
    g['states_conus'].boundary.plot(ax=axm, color='white', lw=0.9)
    small = {'RI', 'CT', 'DE', 'NJ', 'MD', 'MA', 'NH', 'VT'}
    for _, r in g['states_conus'].iterrows():
        geom = max(r.geometry.geoms, key=lambda q: q.area) if r.geometry.geom_type == 'MultiPolygon' else r.geometry
        p = geom.representative_point()
        axm.text(p.x, p.y, r.STUSPS, color='white', fontsize=FS - (4.5 if r.STUSPS in small else 3), ha='center', va='center', alpha=0.9)
    pc = pts.to_crs(5070); in_ak = pts.lat > 50
    for c in range(5):
        s = pc[(pc.cls == c) & ~in_ak]
        axm.scatter(s.geometry.x, s.geometry.y, s=62, color=CLASS_COL[c], lw=0, zorder=10 + c)
    b = g['states_conus'].total_bounds
    axm.set_xlim(b[0] - 3e4, b[2] + 3e4); axm.set_ylim(b[1] - 3e4, b[3] + 3e4)

    axk = fig.add_axes(rect(27, 393, 353, 621)); axk.set_aspect('equal'); axk.set_xticks([]); axk.set_yticks([])
    for s in axk.spines.values():
        s.set_linestyle((0, (6, 4))); s.set_linewidth(1.0)
    g['koppen_ak'].plot(ax=axk, color=g['koppen_ak'].MainGroup.map(ZCOL), lw=0)
    pk = pts.to_crs(3338)
    for c in range(5):
        s = pk[(pk.cls == c) & in_ak]
        axk.scatter(s.geometry.x, s.geometry.y, s=28, color=CLASS_COL[c], lw=0, zorder=10 + c)
    bk = g['states_ak'].total_bounds
    axk.set_xlim(-1.35e6, bk[2] + 5e4); axk.set_ylim(bk[1] - 1.0e5, bk[3] + 1.0e5)
    pa = g['states_ak'].geometry.iloc[0].representative_point(); axk.text(pa.x, pa.y, 'AK', color='white', fontsize=FS - 3, ha='center', va='center')

    # scale bar of the main map (800 km) and north arrow
    fig.canvas.draw()
    x0m, x1m = axm.get_xlim(); bb = axm.get_window_extent()
    px_per_m = bb.width / (x1m - x0m)
    unit = W / fig.bbox.width                       # layout units per pixel
    L = 8e5 * px_per_m * unit
    sx, sy = 27, 715
    ov.plot([sx, sx + L], [sy, sy], color='black', lw=1.2)
    for f, lab in [(0, '0'), (0.5, '400'), (1, '800KM')]:
        ov.plot([sx + f * L] * 2, [sy - 7, sy], color='black', lw=1.2)
        ov.text(sx + f * L, sy - 10, lab, fontsize=FS - 2.5, ha='center', va='bottom')
    nx, ny = sx + L + 150, 725
    ov.add_patch(Polygon([(nx, ny - 22), (nx - 11, ny + 18), (nx, ny + 9)], closed=True, fc='white', ec='black', lw=1.0))
    ov.add_patch(Polygon([(nx, ny - 22), (nx + 11, ny + 18), (nx, ny + 9)], closed=True, fc='black', ec='black', lw=1.0))
    ov.text(nx, ny - 27, 'N', fontsize=FS - 3, ha='center', va='bottom')

    # legends
    ov.text(460, 875, 'Climate zones:', fontsize=FS + 2.5, fontweight='bold', va='center')
    for (code, lab), yy in zip([('A_Tropical', 'Tropical'), ('B_Arid', 'Arid'), ('C_Temperate', 'Temperate'),
                                ('D_Continental', 'Continental'), ('E_Polar', 'Polar')], [922, 960, 997, 1038, 1078]):
        ov.add_patch(Rectangle((462, yy - 9), 43, 18, fc=ZCOL[code], lw=0))
        ov.text(531, yy + 1, lab, fontsize=FS + 1.6, va='center')
    ov.text(837, 980, 'Paired observation counts:', fontsize=FS + 2.5, fontweight='bold', va='center')
    lo = int(per.n.min()); hi = int(np.ceil(per.n.max() / 1000) * 1000)
    labels = [f'{lo} - 2000', '2001 - 6000', '6001 - 10000', '10001 - 15000', f'15001 - {hi}']
    for c, (x, yy) in enumerate([(850, 1023), (850, 1072), (1052, 1023), (1052, 1072), (1266, 1023)]):
        ov.scatter([x], [yy], s=62, color=CLASS_COL[c], lw=0)
        ov.text(x + 26, yy + 1, labels[c], fontsize=FS + 1.6, va='center')

    fig.savefig(OUT, dpi=300, facecolor='white')
    print('wrote', OUT)


if __name__ == '__main__':
    main()

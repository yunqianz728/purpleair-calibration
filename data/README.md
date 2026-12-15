# Data

The paired dataset behind the paper: every PurpleAir reading matched to a HadISD reference
observation of the same hour, with the reanalysis fields and the engineered features already
joined on.

| File | What it is | Rows | Columns |
|---|---|---|---|
| `training_data_with_classification.csv.gz` | the paired hourly dataset | 770,252 | 100 |

**Where it is.** The file is 159 MB (166,773,058 bytes), too large to live in the repository
itself, so it is attached to release `v3.0.0` instead of being committed. Download it and put it
here:

```bash
gh release download v3.0.0 --pattern 'training_data_with_classification.csv.gz' --dir data
shasum -a 256 data/training_data_with_classification.csv.gz
# 3f68e834b077c2d28d781e6327ba5d1177982b0cb0e9881d94f309d52424d3e3
```

`pandas.read_csv("data/training_data_with_classification.csv.gz")` reads it compressed. The
evaluation code in [`../paper/`](../paper/README.md) expects it at exactly this path.

Releases `v2.1.0` and `v2.1.1` carry a file of the same name with 797,744 rows
(SHA-256 `b6ff674d…5c28`). That is the dataset of the submitted manuscript. It is superseded:
its station temperatures are matched at the wrong hour (see below).

## How it was built

92 PurpleAir sensors (models PA-II, PA-II-SD, PA-II-FLEX and PA-II-ZEN) in 30 states, paired with
67 HadISD reference stations on three criteria: within 3,000 m, elevation difference within 20 m,
canopy-cover difference within 20%. The records run from June 2022 to December 2024. Section 2.1
of the manuscript and SI Section S1 give every step; in short:

- Quality control removed 1.0% of the matched hourly records under three rules: an hour-to-hour
  change of more than 10 °C, a value beyond three standard deviations of the sensor's own
  distribution, and a run of identical values lasting more than five hours.
- PurpleAir timestamps are shifted forward one hour, so that an hourly sensor average lines up
  with the end-of-period convention of the ERA5 accumulations.
- Each sensor record is matched to the HadISD observation of the same UTC hour.
- Six sensors that did not measure outdoor air were excluded (SI Section S13).

Mean raw bias, sensor minus station, is **5.22 °C** over the whole dataset (standard deviation
2.79 °C). Sensor readings range from −21.7 to 57.8 °C.

## Known issue

One pair does not meet the elevation criterion. Sensor 151686 in Seward, Alaska (60.1°N) lies
north of the SRTM coverage, and its elevation is recorded as 0 m (`elevation_sensor` = 0,
`delta_elev` = −4.1). The USGS Elevation Point Query Service gives about 39 m at this site, about
35 m above the paired station (702770-26438, `elevation_station` = 4.1 m) and beyond the 20 m
criterion. The sensor contributes 18,563 rows (2.4%). The file keeps the values used in the paper.

## What changed from the dataset of releases 2.1.0 and 2.1.1

- **Reference times.** In the earlier file the station temperature on a row was the HadISD
  observation from 5 to 9 hours before the sensor reading (the hours the site is behind UTC). It
  is now the observation of the same UTC hour. The earlier value is kept in the column
  `station temperature (as submitted)`; it should not be used for analysis.
- **Sensors.** 92 instead of 98, 67 stations instead of 69, 30 states instead of 31.
- **Reading range.** The earlier file held no sensor reading below 16 °F (−8.9 °C) or above
  115 °F (46.1 °C), because readings outside the 1st and 99th percentiles had been removed. That
  step was dropped. This file holds 5,365 such records (4,491 below, 874 above).
- **Rows.** 770,252 instead of 797,744.

The rows restored by dropping the range cut were rebuilt from the raw PurpleAir hourly files, the
HadISD station files and the ERA5-Land and ERA5 archives. The raw PurpleAir files are not
redistributed here.

## Columns

All 100 columns, in file order:

```text
source_file, date_created, day, elevation_sensor, elevation_station, hadisd_station_id, hour,
humidity, life, month, sensor_lat, sensor_lon, sensor_tcc, state, station_lat, station_lon,
station_name, station_tcc, sensor temperature, time_stamp, year, sshf, ssrd, strd, tp, sensor_id,
MainGroup, Wsample, utc_offset, timezone, time_stamp_original, station temperature, temp_error,
delta_elev, delta_tcc, distance, humidity_squared, temp_squared_sensor,
temp_humidity_product_sensor, temp_life_interaction_sensor, dewpoint_sensor,
dewpoint_depression_sensor, vapor_pressure_deficit_sensor, hour_sin, hour_cos, month_sin,
month_cos, diurnal_radiation, polar_day_night, day_of_month, humidity_original,
dewpoint_original, datetime, month_day, year_month, sensor_temp_1h_ago, sensor_temp_2h_ago,
sensor_temp_3h_ago, sensor_temp_4h_ago, sensor_temp_5h_ago, sensor_temp_6h_ago, humidity_1h_ago,
humidity_2h_ago, humidity_3h_ago, ssrd_1h_ago, ssrd_2h_ago, temp_change_1h, temp_change_2h,
temp_change_3h, temp_acceleration, temp_ma_3h, temp_ma_6h, temp_ma_12h, temp_std_3h, temp_std_6h,
temp_std_12h, temp_range_3h, temp_range_6h, temp_trend_3h, temp_trend_6h, ssrd_sum_3h,
ssrd_sum_6h, ssrd_change, is_hot, is_cold, hot_streak, cold_streak, time_utc, time_utc_naive,
time_utc_str, u10, v10, wind_speed, wind_direction, matched_lon, matched_lat, lon_diff, lat_diff,
Temperature class, station temperature (as submitted)
```

| Column | Meaning |
|---|---|
| `sensor temperature` / `station temperature` | PurpleAir and HadISD temperature (°C), at the same UTC hour |
| `temp_error` | station − sensor (°C) |
| `station temperature (as submitted)` | the station value of the earlier matching, 5–9 hours too early; kept for checking only |
| `time_utc` | the hour in UTC, after the one-hour shift described above |
| `hour`, `day`, `month`, `year`, `day_of_month`, `datetime` | the same hour in local standard time (`utc_offset`, fixed all year, no daylight saving time); `day` is the day of the year |
| `MainGroup` | Köppen group: `B_Arid`, `C_Temperate`, `D_Continental` |
| `Temperature class` | `Cold` / `Normal` / `Hot`, from zone-specific 25th and 75th percentiles |
| `is_hot`, `is_cold` | indicators of the hot and cold classes |
| `life` | sensor age in days since deployment (5–1072) |
| `distance`, `delta_elev`, `delta_tcc` | sensor–station distance (m, ≤3000), elevation and canopy-cover differences |
| `Wsample` | sample weight (0.64–0.98) |
| `ssrd`, `strd`, `sshf`, `tp` | ERA5-Land (0.1°) accumulations converted to hourly values |
| `u10`, `v10`, `wind_speed`, `wind_direction` | ERA5 single levels (0.25°), and the speed and direction derived from them |
| `station_name`, `hadisd_station_id` | reference station (57 of the 67 are airport stations) |

**Which columns the models use.** The 26 spatial features and the 30 temporal features (56 in
all) are listed in [`../paper/analysis/feature_sets_26.json`](../paper/analysis/feature_sets_26.json)
and in Table 1 of the paper. Seven further engineered columns are in the file but are not used
by the models: `dewpoint_sensor`, `dewpoint_depression_sensor`, `vapor_pressure_deficit_sensor`,
`temp_squared_sensor`, `humidity_squared` and `diurnal_radiation`, which are closely correlated
with features that are used, and `polar_day_night`, which is zero in every row.

## Reanalysis provenance

Two products, at two resolutions, which is worth stating plainly because a single "ERA5" label
would be wrong:

- **ERA5-Land, 0.1°**: `ssrd`, `strd`, `sshf`, `tp`
- **ERA5 single levels, 0.25°**: `u10`, `v10`

Both are free from the Copernicus Climate Data Store. [`../paper/data/download_era5.py`](../paper/data/download_era5.py)
requests exactly what was used, for anyone rebuilding these columns from the gridded archives or
extending the dataset. Reproducing the paper's models needs none of that: the sampled values are
already columns here.

## Source data

- PurpleAir: <https://www2.purpleair.com/> (API)
- HadISD: <https://www.metoffice.gov.uk/hadobs/hadisd/>
- ERA5 and ERA5-Land: <https://cds.climate.copernicus.eu/>

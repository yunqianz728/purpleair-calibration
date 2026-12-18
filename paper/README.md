# Evaluation code for the paper

This directory holds the analysis behind *Nationwide Evaluation and Calibration of PurpleAir
Temperature Sensors for Urban Thermal Environment Research*, as revised: the scripts that fit and
score every model configuration, the supplementary analyses, the figure code, and the results they
produced. Running them reproduces the numbers in the manuscript and the supplementary information
(SI).

This is separate from the web app in `app/`, which still serves the models of release 2.0.0 (see
the top-level [`README.md`](../README.md)).

## What you need first

One file: the paired PurpleAir–HadISD dataset, 770,252 hourly observations in 100 columns. See
[`../data/README.md`](../data/README.md) for where to get it; it belongs at
`data/training_data_with_classification.csv.gz`.

Convert it once, because every script reads the same table and Parquet loads in a second where
gzipped CSV takes a minute. Then load the settings of the run the manuscript reports:

```bash
pip install pandas numpy scikit-learn xgboost pyarrow scipy optuna
python3 paper/analysis/make_parquet.py      # writes paper/analysis/train.parquet
source paper/analysis/env.sh                # run from the repository root
```

`env.sh` sets six variables. They are needed: without them the scripts fall back to the settings
of the first submission (the 33- and 63-feature sets, the Temporal model as main model, 20 trials).

| Variable | Value | Meaning |
|---|---|---|
| `PA_PARQUET` | `paper/analysis/train.parquet` | the dataset |
| `PA_OUT` | `paper/results` | where results are written and read |
| `PA_MAIN` | `Spatial` | the main model is Spatial-National |
| `PA_FEATURE_SETS` | `feature_sets_26.json` | 26 Spatial features, 56 Temporal features (26 plus 30 from preceding hours) |
| `PA_SEARCH` | `wide` | tree depth up to 14, up to 20,000 boosting rounds, early stopping after 100 |
| `PA_N_TRIALS` | `50` | Optuna trials per model |

`feature_sets.json` holds the 33 and 63 candidate predictors from which the 26 and 56 were chosen
(one predictor kept from each group of predictors correlated at |r| ≥ 0.9; SI Section S6).

## Running it

Some steps need only the dataset and take minutes on a laptop:

```bash
python3 paper/analysis/simple_baselines.py       # constant offset and linear regressions (Sections 4.1, 5.3)
python3 paper/analysis/bias_between_sensors.py   # raw bias by sensor and by device model (SI Section S11)
python3 paper/analysis/time_alignment_check.py   # sensor, station and ERA5 times for every sensor
python3 paper/analysis/make_table2.py            # Table 2, from the model records in paper/results/models
```

The model fits take much longer. `rerun_models.py` fits the 28 XGBoost models (two feature sets,
the national and the two stratified designs, two targets) and writes one record per model:

```bash
python3 paper/analysis/rerun_models.py main      # several days on a laptop
PA_ONLY=Spatial-National__station_temp__National python3 paper/analysis/rerun_models.py main   # the main model only
```

The manuscript's run was split into 83 tasks on a SLURM cluster.
[`analysis/cluster/nocut_tasks.txt`](analysis/cluster/nocut_tasks.txt) lists every task with its
command and the tasks it depends on, and is the complete record of what was run;
`cluster/nocut_worker.sbatch` and `cluster/nocut_submit.sh` are the jobs that worked through the
list. The partition and account names in them belong to the cluster used and need replacing.

After the fits, `bash paper/analysis/finish.sh` runs the steps that read their output (Table 2, the
error patterns, the scenario table, the summaries and the figures). It skips a step whose inputs
are missing and can be run again as fits finish.

## What each script produces

Models and evaluation protocols:

| Script | Produces |
|---|---|
| `rerun_models.py` | every configuration in Table 2 and SI Table S5, one JSON per model with metrics, hyperparameters and trial history; with `grouped` and `grouped_strat`, the same models with whole sensors withheld |
| `make_table2.py` | Table 2 |
| `simple_baselines.py` | the constant offset and the linear regressions quoted in Sections 4.1 and 5.3 |
| `algo_comparison.py`, `rf_comparison.py` | LightGBM, CatBoost and RandomForest on the same partition as XGBoost (SI Section S4, Table S5) |
| `split_protocols.py` | the protocols that withhold whole weeks and split each record chronologically (SI Section S7, Table S10) |
| `scenario_ladder.py` | the four evaluation protocols in one table: 0.50, 0.77, 0.91 and 1.48 °C (SI Table S10) |
| `generalization_experiments.py`, `grouped_sensitivity.py` | error on withheld sensors with and without the site-identifying features, and with tuning inside each fold (SI Section S7) |
| `site_features_random_rows.py` | error on held-out hours of the model without the site-identifying features (SI Section S7) |
| `no_reanalysis_test.py` | the model without the eight reanalysis-derived predictors (SI Section S7) |
| `warmup_experiment.py` | how much of a new sensor's error a week, a month or a season of its own paired record recovers (SI Section S8, Table S11) |
| `sensor_learning_curve.py` | error on withheld sensors against the number of sensors trained on (SI Section S7; see "One result from the earlier dataset") |
| `seed_robustness.py` | the national and stratified fits under five random partitions and seeds (SI Section S3) |
| `capacity_curves.py`, `make_figure_capacity.py` | validation error against the number of boosting rounds (SI Section S3, Figure S2) |
| `longer_ensemble_test.py` | whether more than 20,000 boosting rounds would help (SI Section S3) |

Features:

| Script | Produces |
|---|---|
| `feature_correlation.py` | the pairwise correlations among the candidate predictors and the groups linked at \|r\| ≥ 0.9 (SI Section S6, Table S9) |
| `shap_export.py`, `make_si_shap_tables.py` | SI Tables S6–S8 |
| `rssi_test.py`, `pressure_test.py`, `impervious_test.py`, `device_model_test.py` | whether Wi-Fi signal strength, barometric pressure, imperviousness or the device model lowers the error on withheld sensors (SI Section S12, Table S14) |

Data checks:

| Script | Produces |
|---|---|
| `rematch_station_utc.py` | the station temperatures matched at the same UTC hour, from the dataset of release v2.1.1 and the HadISD station files |
| `time_alignment_check.py` | for every sensor, in summer and in winter, the lag at which sensor, station and ERA5 agree best |
| `sensor_screening.py` | the two screening measures for every sensor, and the six sensors excluded (SI Section S13, Table S15) |
| `qc_removed_time_of_day.py`, `qc_removed_vs_station.py` | the records removed by quality control: their time of day, and whether the station saw the same change (SI Section S1) |

Error patterns and site characteristics:

| Script | Produces |
|---|---|
| `error_timing.py`, `make_figure3.py` | the diurnal and seasonal error patterns of Figure 3 |
| `per_sensor_mae.py` | per-sensor error by climate zone, Figure 4(b) |
| `humidity_regimes.py`, `iecc_check.py` | the Temperate zone split by summer dewpoint, and that split against the IECC moisture regimes (SI Section S9, Table S12) |
| `uhi_preservation.py`, `uhi_pair_choices.py` | whether calibrated values keep the temperature differences between nearby sensors (SI Section S10) |
| `bias_between_sensors.py`, `bias_vs_impervious_gap.py` | how the raw bias differs between sensors and device models, and whether it grows with the difference in imperviousness between sensor and station (SI Section S11) |
| `nlcd_points.py`, `lcz_points.py`, `urban_form_points.py` | imperviousness, Local Climate Zone, building height, tree height and population at every sensor and station |
| `selected_vs_unselected_stations.py`, `lcz_station_test.py`, `unselected_sensors.py` | the stations and sensors used against random samples of those not used (SI Section S11, Table S13) |
| `make_figure_s1.py`, `figures/generate_figure1.py`, `figures/generate_figure4.py`, `figures/generate_figure5.py` | SI Figure S1 and Figures 1, 4 and 5 |

## The results folder

[`results/`](results) holds what the manuscript's run wrote, in summary form:

- `models/`: one JSON per XGBoost model (28) with test metrics, row counts, tuned hyperparameters
  and the full trial history. `table2_comparison.md` is Table 2 built from them.
- `algo_comparison/`, `generalization/`, `split_protocols/`, `warmup/`: the records of those experiments.
- one JSON or CSV per supplementary analysis, named after its script.
- `fs33/`: the two national models fitted with all 33 and 63 candidate predictors (SI Section S6).
  `fs33_98/`: the 33-predictor model with the six excluded sensors kept (SI Section S13).
- `figures/`: the numbers quoted in figure captions and the SHAP group shares.
- `pairing_recheck/`: a later recount of the PurpleAir sensors that meet the pairing criteria,
  with its scripts and summary. Its input (the PurpleAir sensor list) and its per-sensor output are
  PurpleAir data and are not included.
- `earlier_dataset/`: see below.

The records are kept as they were written, so a few carry the working names of the run:
`train_utc_no6_nocut.parquet` is the released dataset, and `analysis_R1/results_nocut_f26` is this
`results/` folder.

### One result from the earlier dataset

`results/earlier_dataset/sensor_learning_curve.json` was computed on 764,664 records: the same 92
sensors with the station temperatures matched at the same UTC hour, before the readings outside 16–115 °F were restored.
It was not recomputed on the released dataset, and SI Section S7 says so where it is quoted.

Everything else in `results/` was computed on the released dataset. Three files also cover the six
excluded sensors, because their purpose requires it: `sensor_screening.csv`, `fs33_98/` and
`nlcd_points.csv` (the site table of all 98 sensors and 69 stations first paired).

### About the comments in the scripts

The scripts are the ones that were run. Their header comments were written when each analysis was
first made and some still quote numbers from the first submission (797,744 rows, 63 features,
98 sensors, errors of 0.60, 1.08 and 1.90 °C) or call the Temporal model the main model. The
numbers the code produces on the released dataset are those in `results/`; where a comment and
`results/` disagree, `results/` is right.

## Reanalysis inputs

The dataset already contains the sampled ERA5 values at every observation, so nothing needs
downloading to reproduce the models. `data/download_era5.py` is for rebuilding those columns from
the gridded archives, or extending the dataset: it requests exactly what the paper used, which is
two different products, ERA5-Land at 0.1° for radiation, sensible heat flux and precipitation, and
ERA5 single levels at 0.25° for the 10 m wind components.

## Wi-Fi signal strength and pressure

`fetch_rssi.py` downloads hourly Wi-Fi signal strength (`rssi`), or with `--field pressure` the
barometric pressure, for the study sensors from the PurpleAir history API. It needs your own
PurpleAir **READ** key in `PURPLEAIR_API_KEY`; the key is sent only to `api.purpleair.com` and is
never printed or stored. The script checks the point balance before every sensor and stops before
running it out.

Run its checks before the download:

```bash
python3 paper/analysis/fetch_rssi.py --check             # key type, balance, cost
python3 paper/analysis/fetch_rssi.py --verify-location   # each sensor's API position vs the paired one
python3 paper/analysis/fetch_rssi.py --verify-time       # timestamp alignment in every time zone
python3 paper/analysis/fetch_rssi.py                     # the download, resumable
python3 paper/analysis/rssi_test.py
```

`rssi/verify_time.json`, `rssi/verify_location.csv` and `rssi/verify_model.csv` are the outputs of
those checks as run for the paper. In all five time zones the API's hourly temperature matches the
paired sensor temperature to 0.0 °F at zero lag, so the API's UTC timestamp is the paired
`time_utc` minus one hour, the shift the paired dataset applies to meet ERA5's end-of-period
convention. `rssi_test.py` refuses to join the two unless that check reports zero lag.
`device_models.csv` is the device model of each sensor as the API reports it. The downloaded
values themselves are PurpleAir data and are not redistributed here; `results/rssi_test.json` and
`results/pressure_test.json` hold the results.

## What is not here

- **The fitted model files and the row-level predictions.** The boosters (`.ubj`) and prediction
  files come to several gigabytes. The JSON record beside each model carries its metrics, its
  hyperparameters and its trial history, which is what the paper reports; `rerun_models.py` refits
  the models from the same seed. Steps that read predictions (`per_sensor_mae.py`,
  `error_timing.py`, `humidity_regimes.py`, `uhi_preservation.py`, Figures 3 to 5) need the fits
  rerun first.
- **Raw PurpleAir files.** `qc_removed_time_of_day.py` and `qc_removed_vs_station.py` read the raw
  hourly PurpleAir files (`PA_RAW`), which are PurpleAir data and are not redistributed. The steps
  that rebuilt the dataset rows outside 16–115 °F from those files are not included for the same
  reason; [`../data/README.md`](../data/README.md) describes what they did.
- **The rows of the six excluded sensors.** `sensor_screening.py` and the `fs33_98` model need
  them. They can be rebuilt: download the dataset of release `v2.1.1`, convert it with
  `PA_CSV=<that file> PA_PARQUET=paper/analysis/train_submitted.parquet python3
  paper/analysis/make_parquet.py`, download the HadISD station files, and run
  `rematch_station_utc.py`. It writes `train_utc.parquet`, which holds all 98 sensors with the
  station temperatures matched at the same UTC hour. The file `train_utc_nocut98.parquet` named in the task list is the
  released dataset plus the rows of the six sensors from `train_utc.parquet`.
- **Map layers.** Figures 1 and 4 need public shapefiles (state boundaries, the Köppen–Geiger
  zones, rivers and lakes); the figure scripts name the environment variables that point to them.
- **The script that checks the manuscript against these outputs.** It reads the LaTeX source, which
  is not part of this repository.

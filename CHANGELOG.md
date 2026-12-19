# Changelog

All notable user-facing changes are recorded here.

## [Unreleased]

### Changed: the web app

- The app now uses two models trained on the dataset of release 3.0.0: the paper's national model
  (26 features, needs hourly ERA5 values) and the same model without the eight ERA5 features (18
  features, SI Section S7). Their mean absolute errors are 0.50 and 0.57 °C for the study sensors
  and 1.48 and 1.65 °C for sensors not used in training (the second computed for the app with the
  paper's 5-group method). The three models of release 2.0.0 are removed.
- The model files are attached to release v3.0.0; `app/download_models.py` downloads and checks
  them. `app/train_model_without_era5.py` retrains the second model.
- The app builds the model inputs as in the training data (`app/test_calibration.py` reproduces
  six of the paper's predictions). It needs elevation, tree canopy cover and sensor age, and asks
  whether the times are UTC, local clock time or local standard time.
- The Hugging Face Space builds from this commit and downloads the two models.

## [3.0.0] - 2026-12-14

This release accompanies the first revision of the manuscript. The dataset changed and the results
were recomputed on it (one test was not; see below), so the numbers of releases 2.1.1 and earlier
no longer hold. The web application was updated later (see Unreleased).

### Changed: the dataset

- **Reference observations matched at the same UTC hour.** Each sensor record is matched to the
  HadISD station observation of the same UTC hour (`paper/analysis/rematch_station_utc.py`;
  `time_alignment_check.py` tests the alignment for every sensor, in summer and in winter). The
  sensor readings and the reanalysis fields are unchanged.
- **Six sensors removed.** Six of the 98 sensors did not measure outdoor air: their daily
  temperature range was less than 70% of the range at their station, and at night they read more
  than 10 °C above it (`paper/analysis/sensor_screening.py`, SI Section S13). 92 sensors, 67
  reference stations and 30 states remain.
- **Reading-range cut dropped.** The earlier dataset held no sensor reading below 16 °F (−8.9 °C)
  or above 115 °F (46.1 °C): readings below the 1st or above the 99th percentile of all readings
  had been removed before quality control. This step is no longer applied. The three
  quality-control rules are unchanged. The dataset now holds 5,365 hourly records outside that
  range.
- The released file has 770,252 rows (797,744 before) and 100 columns (99 before). The added
  column, `station temperature (as submitted)`, keeps the station temperature of the dataset of
  releases 2.1.0 and 2.1.1, for comparison. `data/README.md` gives the new checksum.

### Changed: models and results

- All models were refitted and all analyses were recomputed on this dataset, with one exception:
  the test of how the error for unseen sensors falls with the number of training sensors
  (`paper/results/earlier_dataset/sensor_learning_curve.json`) was run on the 764,664 records
  available before the reading-range cut was dropped, as SI Section S7 states.
- **Feature sets.** 26 spatial features and 30 temporal features, 56 in all (33 and 30, 63 in all,
  before). Six candidate predictors that are closely correlated with retained ones (dewpoint,
  dewpoint depression, vapor pressure deficit, the squares of temperature and humidity, and solar
  radiation adjusted for solar angle) and one indicator that is zero in every record (polar day
  and night) are no longer used. Their columns remain in the dataset.
  `paper/analysis/feature_sets_26.json` lists the features.
- **Main model.** The model the manuscript recommends is now Spatial-National: one national
  XGBoost model with the 26 features of the current hour. Its test MAE is 0.50 °C (RMSE 0.70 °C,
  R² 0.995). The 56-feature Temporal-National model, the main model of earlier releases, reaches
  0.51 °C, so features describing the preceding hours no longer lower the error.
- **Raw bias.** Uncalibrated sensors read 5.2 °C too warm on average (5.4 °C before), and between
  4.7 and 5.8 °C at every hour of the day. The midday peak of about 13.5 °C reported earlier does
  not appear in this dataset.
- **Stricter evaluations of the main model:** 0.77 °C when whole weeks are withheld, 0.91 °C when
  each sensor's record is split chronologically, and 1.48 °C for sensors withheld from training.
- `paper/results/` now holds the results the manuscript reports, in one folder. The analyses
  added to `main` after release 2.1.1 (widened XGBoost search, capacity curves, sensitivity to the
  random partition, LightGBM and CatBoost under the main protocol, pressure, imperviousness, the
  model without reanalysis inputs, the 40,000-round check, urban form, IECC regimes) are part of
  this release with their recomputed results.

### Added

- `paper/analysis/rematch_station_utc.py`, `time_alignment_check.py`, `sensor_screening.py`: the
  matching, its check and the sensor screening above.
- `paper/analysis/simple_baselines.py`: a constant offset and two linear regressions on the same
  test rows. A linear regression with the 26 inputs of the main model leaves 1.70 °C.
- `paper/analysis/rf_comparison.py`: RandomForest under the same partition as the other three
  algorithms. Test MAE for the main configuration: XGBoost 0.500, LightGBM 0.508, CatBoost 0.533,
  RandomForest 0.794 °C.
- `paper/analysis/bias_between_sensors.py` and `device_model_test.py`: the raw bias by device
  model (PA-II 4.4, PA-II-SD 3.6, PA-II-FLEX 5.7, PA-II-ZEN 7.6 °C), and the device model as an
  additional predictor (error for unseen sensors 1.468 to 1.407 °C, −4%).
- `paper/analysis/site_features_random_rows.py`: the main model without the seven features that
  identify a site (test MAE 0.83 °C against 0.50 °C).
- `paper/analysis/qc_removed_time_of_day.py` and `qc_removed_vs_station.py`: the records removed
  by quality control, rebuilt from the raw PurpleAir files, by time of day and against the
  station.
- `paper/analysis/uhi_pair_choices.py`, `unselected_sensors.py`, `sensor_learning_curve.py`.
- `paper/analysis/env.sh` (the settings of the reported run), `finish.sh` (the steps after the
  model fits) and `cluster/nocut_tasks.txt` (every fit with its command).
- `paper/figures/generate_figure1.py`.
- Tests: the dataset size, the headline accuracy and the checksum given in the documentation are
  checked against `paper/results/`.

### Removed

- `paper/results_wide/`, `paper/results_50trials/` and `paper/results_20trials/`. They were
  computed on the earlier dataset. They remain in the history of this repository
  and under the tags `v2.1.0` and `v2.1.1`.
- `paper/analysis/compare_budgets.py`, `correlated_features.py`, `search_space_summary.py` and
  `run_queue.sh`, the cluster jobs of the earlier runs, and
  `paper/figures/fix_figure2_annotations.py`: they served analyses the manuscript no longer
  reports.

### Fixed

- `paper/analysis/make_parquet.py` and five other scripts looked for the dataset in `paper/data/`.
  They now read `data/training_data_with_classification.csv.gz`, where `data/README.md` says to
  put it.

### Not updated in this release

- The web application in `app/` and the Hugging Face Space still serve the three models of
  release 2.0.0. These were trained on the earlier dataset, and their published accuracy
  (0.78, 0.813 and 1.149 °C) does not apply to the dataset of this release. They have not been
  retrained. `app/README.md`, `docs/USAGE.md` and `docs/FAQ.md` carry a notice
  to that effect; the app itself and its text are unchanged.

## [2.1.1] - 2026-11-14

### Added

- `paper/analysis/fetch_rssi.py` and `rssi_test.py`: Wi-Fi signal strength for
  the 98 study sensors from the PurpleAir history API, and a test of whether it
  improves calibration of sensors the model has not seen. It does not
  (1.900 -> 1.903 C), and a per-sensor mean makes unseen sensors worse
  (1.921 C). The checks that the API's sensors, positions and timestamps match
  the paired data are included with their outputs; the downloaded values are
  PurpleAir's and are not redistributed.

### Changed

- The manuscript now reports its newer analyses in the supplementary
  information. `paper/README.md` and the script docstrings point to Sections
  4.2-4.3 and SI Sections S7-S12 accordingly.
- The paired dataset is attached to this release as well, unchanged
  (same SHA-256), so that "download from the latest release" keeps working.

## [2.1.0] - 2026-11-14

### Added

- `paper/`: the evaluation behind the manuscript — model fitting across every
  configuration, the four deployment protocols, the reviewer analyses, and the
  figure code — with the outputs it produced under both tuning budgets. Each
  model record carries its metrics, its chosen hyperparameters and its full
  trial history.
- The paired training dataset, 797,744 hourly observations with all 63
  engineered features, attached to this release and documented in
  `data/README.md` with a checksum.
- `paper/data/download_era5.py`, which requests the two reanalysis products the
  features are built from exactly as the study used them.

### Changed

- Reported accuracy for the archived paper-configuration model is 0.78 °C MAE
  (RMSE 1.089, R² 0.9874), measured on the held-out 20% of the 797,744
  observations. The figure previously shown, 0.64 °C, came from an evaluation
  whose test rows were not held out from fitting throughout. The two models the
  application actually serves are unaffected and their published metrics were
  already correct.
- `data/` and the documentation now state that the reanalysis inputs are two
  products at two resolutions: ERA5-Land at 0.1° for radiation, sensible heat
  flux and precipitation, ERA5 single levels at 0.25° for the wind components.

### Fixed

- Analysis scripts no longer carry one machine's home directory in their
  defaults.

## [2.0.0] - 2026-08-31

### Added

- Public Streamlit calibration application with CSV mapping and validation.
- Exact 63-feature Temporal-National paper model.
- Separately validated sensor-only temporal and warm-up deployment models.
- Sensor-isolated lag and rolling feature engineering.
- Per-row model provenance and history status.
- Working example, interactive diagnostics, CSV export, and method report.
- Docker deployment for the public Hugging Face Space.
- GitHub Actions integration and Streamlit smoke tests.

### Changed

- Aligned all maintained documentation with the final national-model result.
- Separated pre-final temperature-stratified prototypes and historical project
  notes into labeled archival directories.
- Clarified workflow-specific validation metrics in the application.
- Changed sidebar behavior to Streamlit's responsive automatic mode.

### Fixed

- Prevented temporal features from crossing sensor or discontinuous-segment
  boundaries.
- Rejected incomplete ERA5 input in paper mode.
- Pinned the scikit-learn version used to load the XGBoost 2.1.4 models.

## [1.0.2] - 2026-02-05

- Historical pre-final deployment prototype.

[3.0.0]: https://github.com/yunqianz728/purpleair-calibration/releases/tag/v3.0.0
[2.1.1]: https://github.com/yunqianz728/purpleair-calibration/releases/tag/v2.1.1
[2.1.0]: https://github.com/yunqianz728/purpleair-calibration/releases/tag/v2.1.0
[2.0.0]: https://github.com/yunqianz728/purpleair-calibration/releases/tag/v2.0.0
[1.0.2]: https://github.com/yunqianz728/purpleair-calibration/releases/tag/v1.0.2

# PurpleAir temperature calibration

[![Live app](https://img.shields.io/badge/Live_app-open-1769aa)](https://huggingface.co/spaces/yunqianz/purpleair-calibration)
[![Tests](https://github.com/yunqianz728/purpleair-calibration/actions/workflows/test.yml/badge.svg)](https://github.com/yunqianz728/purpleair-calibration/actions/workflows/test.yml)
[![Version](https://img.shields.io/badge/version-3.0.0-15548a.svg)](CHANGELOG.md)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.18463819.svg)](https://doi.org/10.5281/zenodo.18463819)
[![License: MIT](https://img.shields.io/badge/License-MIT-167c8b.svg)](LICENSE)

Data, code and results for calibrating hourly PurpleAir temperature readings against reference
weather stations. The repository accompanies:

> Zhang, Y., Rong, Y., & Liang, L. *Nationwide Evaluation and Calibration of
> PurpleAir Temperature Sensors for Urban Thermal Environment Research*.

The study pairs 770,252 hourly observations from 92 PurpleAir sensors with 67 HadISD reference
stations in 30 U.S. states, from June 2022 to December 2024.

## Study result

Uncalibrated PurpleAir sensors read 5.2°C too warm on average (standard deviation 2.8°C), and
between 4.7 and 5.8°C at every hour of the day.

The recommended model is a single national XGBoost model that uses 26 features of the current
hour: the sensor's temperature and humidity, its location, elevation, age and tree canopy cover,
six ERA5 and ERA5-Land variables, and calendar terms. On the held-out test set it achieves a mean
absolute error (MAE) of 0.50°C, a root mean squared error (RMSE) of 0.70°C and R² = 0.995.

| Evaluation | MAE |
|---|---:|
| Uncalibrated readings | 5.26°C |
| Linear regression with the same 26 inputs | 1.70°C |
| National model, held-out hours of sensors that also supplied training data | 0.50°C |
| National model, whole weeks withheld | 0.77°C |
| National model, each sensor's record split chronologically (forward use) | 0.91°C |
| National model, sensors withheld from training entirely | 1.48°C |

Adding 30 features that describe the sensor's readings in the preceding hours did not lower the
error (0.51°C), and separate models by temperature regime or climate zone improved on the national
model at most marginally.

## Version 3.0.0

This version accompanies the first revision of the manuscript. Three things changed in the data,
and the results were recomputed on the revised dataset:

- Each sensor reading is matched to the HadISD reference observation of the same UTC hour.
- Six sensors that did not measure outdoor air were removed (92 remain).
- A cut that had removed sensor readings below 16°F and above 115°F was dropped.

Numbers quoted from releases 2.1.1 and earlier (797,744 observations, 98 sensors, a 63-feature
model, a midday bias of about 13.5°C) no longer hold. [`CHANGELOG.md`](CHANGELOG.md) gives the
details, and names the one test that was not recomputed.

## Reproduce the paper

The evaluation behind the manuscript is in [`paper/`](paper/README.md): the model fits for every
configuration, the four evaluation protocols, the supplementary analyses and the figure code,
together with the results they produced ([`paper/results/`](paper/results)). It needs the paired
dataset described in [`data/`](data/README.md), which is attached to release `v3.0.0`.

```bash
gh release download v3.0.0 --pattern 'training_data_with_classification.csv.gz' --dir data
python3 paper/analysis/make_parquet.py
source paper/analysis/env.sh
python3 paper/analysis/make_table2.py          # Table 2, from the model records in paper/results
python3 paper/analysis/simple_baselines.py     # the linear baselines, from the dataset
```

## Web app

The [web app](https://huggingface.co/spaces/yunqianz/purpleair-calibration) calibrates hourly
PurpleAir readings with two models trained on the dataset of this release:

| Model | Error, study sensors | Error, sensors not used in training |
|---|---|---|
| With ERA5 weather data (the paper's national model) | 0.50 °C | 1.48 °C |
| Without weather data | 0.57 °C | 1.65 °C |

Upload a CSV with time, temperature, humidity, latitude, longitude, elevation, tree canopy cover
and sensor age (the paper's model also needs hourly ERA5 values), and download calibrated
temperatures. [`app/README.md`](app/README.md) lists the columns and explains how to run the app
yourself; the [usage guide](docs/USAGE.md) and the [FAQ](docs/FAQ.md) explain the rest.

## Repository map

```text
data/                             The paired dataset (see data/README.md)
paper/
  analysis/                       Model fitting, evaluation protocols, supplementary analyses
  analysis/env.sh                 Settings of the run the manuscript reports
  analysis/cluster/               The task list and SLURM jobs of that run
  figures/                        Figure code
  data/download_era5.py           Retrieval of the two ERA5 products from the CDS
  results/                        The results the manuscript reports
app/
  app.py                          Streamlit interface
  download_models.py              Downloads the two models from release v3.0.0
  train_model_without_era5.py     Retrains the model without weather data
  test_calibration.py             Checks, including six of the paper's predictions
  sample_data.csv                 Example upload
  models/model_metadata.json      Errors of the two models
  utils/                          Model inputs, upload checks, model loading
docs/                             Usage guide and FAQ for the app
legacy/                           Superseded prototypes and release utilities
```

## Scope

- Sensors: 92 PurpleAir sensors of four models (PA-II, PA-II-SD, PA-II-FLEX and PA-II-ZEN) in the
  Arid, Temperate and Continental climate zones of the United States.
- Study period: June 2022 through December 2024.
- The accuracy on held-out hours (0.50°C) applies to sensors that have paired reference data. For
  a sensor with no paired data the error is about 1.5°C; the manuscript's Section 4.1 and SI
  Section S7 describe each case.
- The model's reanalysis inputs are released about five days behind real time.
- Calibrated values support research and screening. Operational heat warning systems should
  retain reference-grade measurements and established safety protocols.

## Data and software

- Paired dataset: attached to [release v3.0.0](https://github.com/yunqianz728/purpleair-calibration/releases); see [`data/README.md`](data/README.md)
- Code archive: [10.5281/zenodo.18463819](https://doi.org/10.5281/zenodo.18463819) (concept DOI, always the current version)
- Gridded reanalysis archive: [10.5281/zenodo.18485026](https://doi.org/10.5281/zenodo.18485026):
  hourly `ssrd`, `strd`, `sshf` and `tp` from **ERA5-Land at 0.1°**, June 2022 to December 2024.
  The 10 m wind components are not in that archive; fetch them with
  [`paper/data/download_era5.py`](paper/data/download_era5.py), or take the sampled values from the
  paired dataset, which already carries them.
- PurpleAir data: <https://www2.purpleair.com/>
- HadISD reference data: <https://www.metoffice.gov.uk/hadobs/hadisd/>
- ERA5 source: <https://cds.climate.copernicus.eu/>

## Documentation and support

- [Evaluation code and results](paper/README.md)
- [Dataset](data/README.md)
- [Changelog](CHANGELOG.md)
- [Contributing](CONTRIBUTING.md)
- [Report a problem](https://github.com/yunqianz728/purpleair-calibration/issues)

Historical pre-final prototypes and deployment notes are retained under
[`legacy/`](legacy/README.md) and [`docs/archive/`](docs/archive/README.md) for
provenance. They are clearly separated from the maintained final workflow.

## Citation

GitHub can generate citation text from [`CITATION.cff`](CITATION.cff). For a
versioned software citation, use the archived code DOI
[10.5281/zenodo.18463819](https://doi.org/10.5281/zenodo.18463819).

## Authors and license

Yunqian Zhang, Yan Rong, and Lu Liang. Correspondence: lianglu@berkeley.edu.

Released under the [MIT License](LICENSE).

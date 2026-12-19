# Web app

The app calibrates hourly PurpleAir temperature readings. It runs online at
<https://huggingface.co/spaces/yunqianz/purpleair-calibration>.

## Models

| Model | Features | Error, study sensors | Error, sensors not used in training |
|---|---|---|---|
| With ERA5 weather data (the paper's national model) | 26 | 0.50 °C | 1.48 °C |
| Without weather data | 18 | 0.57 °C | 1.65 °C |

Error is the mean absolute error against station temperature. "Study sensors": hours of the 92
sensors that were left out of training (20%). "Sensors not used in training": each sensor left out
in turn, in 5 groups. For your own sensor, expect the second number. Uncalibrated sensors read
5.2 °C too warm on average.

The model without weather data is the paper's model without its eight ERA5 features (SI Section
S7). Its error for sensors not used in training was computed for this app with the same 5-group
method; it is not in the paper.

The model files are too large for the repository. `python download_models.py` downloads them from
[release v3.0.0](https://github.com/yunqianz728/purpleair-calibration/releases/tag/v3.0.0) into
`models/` and checks them:

- `model_with_era5.ubj` (1.6 GB): the paper's national model (Spatial-National).
- `model_without_era5.ubj` (1.9 GB): `train_model_without_era5.py` retrains it from the dataset.

Both need XGBoost 3.2.

## Input file

One row per sensor and hour.

| Column | Unit |
|---|---|
| time | UTC, local clock time or local standard time (chosen in the app) |
| temperature | °F or °C (chosen in the app) |
| humidity | % |
| latitude, longitude | degrees |
| elevation | m |
| tree canopy cover | % at the sensor (Global Forest Change) |
| sensor age, or deployment date | days |
| sensor ID | optional |
| `ssrd`, `strd`, `sshf`, `tp`, `u10`, `v10` | ERA5 model only: hourly values (J/m², m, m/s) |

The app takes the climate zone (arid, temperate or continental) from the nearest study sensor
unless you choose it. `sample_data.csv` is an example.

## Run it

```bash
python -m pip install -r requirements.txt
python download_models.py
streamlit run app.py
python test_calibration.py     # checks, including six of the paper's predictions
```

The Hugging Face Space builds this folder at a fixed commit with `Dockerfile.huggingface` and
downloads the two models.

"""Checks for the calibration app. Run from the app folder: python test_calibration.py"""

from pathlib import Path

import numpy as np
import pandas as pd

from utils.feature_engineering import build_features
from utils.model_predictor import calibrate, load_model
from utils.pipeline import NOT_GIVEN, TIME_KINDS, prepare, to_local_standard


APP_DIR = Path(__file__).resolve().parent
ERA5 = ("sshf", "ssrd", "strd", "tp", "u10", "v10")


def settings(**changes):
    base = {"mode": "no_era5", "unit": "°F", "time_kind": TIME_KINDS[2], "time_zone": "Pacific (UTC−8)", "zone": "Auto"}
    return {**base, **changes}


def mapping_for(frame, names):
    return {name: name if name in frame else NOT_GIVEN for name in names}


NAMES = ("timestamp", "temperature", "humidity", "latitude", "longitude", "elevation",
         "tree_canopy_cover", "life", "date_created", "sensor_id")


def test_reproduces_paper_predictions():
    """Six rows of the training data: the app gives the paper model's predictions."""
    ref = pd.read_csv(APP_DIR / "test_reference_rows.csv")
    predicted = calibrate(load_model("era5"), build_features(ref))
    assert np.max(np.abs(predicted - ref["paper_prediction_c"])) < 1e-4


def test_example_file():
    sample = pd.read_csv(APP_DIR / "sample_data.csv")
    data, errors, _ = prepare(sample, mapping_for(sample, NAMES), settings())
    assert not errors and len(data) == len(sample)
    assert set(data["zone"]) == {"Temperate"}
    result = calibrate(load_model("no_era5"), build_features(data))
    assert np.isfinite(result).all()


def test_time_conversion():
    utc = pd.Series(pd.to_datetime(["2024-07-01 12:00", "2024-01-15 12:00"]))
    local, back = to_local_standard(utc, "UTC", "Pacific (UTC−8)")
    assert list(local.dt.hour) == [4, 4] and back.equals(utc)
    clock = pd.Series(pd.to_datetime(["2024-07-01 05:00", "2024-01-15 04:00"]))  # PDT, PST
    local, back = to_local_standard(clock, TIME_KINDS[1], "Pacific (UTC−8)")
    assert list(local.dt.hour) == [4, 4] and list(back.dt.hour) == [12, 12]


def test_sensor_age_from_deployment_date():
    sample = pd.read_csv(APP_DIR / "sample_data.csv").drop(columns="life")
    sample["date_created"] = "2023-01-15"
    data, errors, _ = prepare(sample, mapping_for(sample, NAMES), settings(time_kind="UTC"))
    assert not errors and (data["life"] == 365).all()


def test_era5_model_needs_era5_columns():
    sample = pd.read_csv(APP_DIR / "sample_data.csv")
    _, errors, _ = prepare(sample, mapping_for(sample, NAMES), settings(mode="era5"))
    assert errors
    for name, value in zip(ERA5, (-50_000, 900_000, 1_100_000, 0.0, 1.5, -0.5)):
        sample[name] = value
    data, errors, _ = prepare(sample, mapping_for(sample, NAMES + ERA5), settings(mode="era5"))
    assert not errors
    assert np.isfinite(calibrate(load_model("era5"), build_features(data))).all()


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok ", name)

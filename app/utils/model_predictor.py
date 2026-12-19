"""Load the two models and calibrate."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import xgboost as xgb


MODEL_DIR = Path(__file__).resolve().parent.parent / "models"
MODEL_FILES = {
    "era5": "model_with_era5.ubj",
    "no_era5": "model_without_era5.ubj",
}


def model_info() -> dict:
    return json.loads((MODEL_DIR / "model_metadata.json").read_text())


def load_model(mode: str) -> xgb.Booster:
    path = MODEL_DIR / MODEL_FILES[mode]
    if not path.exists():
        raise FileNotFoundError(
            f"Model file {path.name} is missing. Download it from release v3.0.0 "
            "(see app/README.md) into app/models/."
        )
    booster = xgb.Booster()
    booster.load_model(path)
    return booster


def calibrate(booster: xgb.Booster, features: pd.DataFrame) -> np.ndarray:
    """Calibrated temperature (degrees C) for each row of ``features``."""
    columns = booster.feature_names
    matrix = xgb.DMatrix(features[columns].to_numpy(dtype=np.float32), feature_names=columns)
    return booster.predict(matrix)

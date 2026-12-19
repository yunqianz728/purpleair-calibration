"""Retrain the model without weather data (models/model_without_era5.ubj).

It is the paper's national model without the eight ERA5 features (SI Section S7), with the same
settings, rows and sample weights. Needs the dataset of release v3.0.0 in ../data/ (see
../data/README.md), scikit-learn, and about 10 to 20 minutes on 8 CPU cores.
"""

import json
from pathlib import Path

import numpy as np
import pandas as pd
import xgboost as xgb
from sklearn.model_selection import train_test_split


ROOT = Path(__file__).resolve().parents[1]
RECORD = json.loads((ROOT / "paper/results/models/Spatial-National__station_temp__National.json").read_text())
PAPER_FEATURES = json.loads((ROOT / "paper/analysis/feature_sets_26.json").read_text())["SPATIAL_FEATURES"]
ERA5_FEATURES = ["ssrd", "strd", "sshf", "tp", "u10", "v10", "wind_speed", "wind_direction"]
TARGET = "station temperature"


def main():
    features = [name for name in PAPER_FEATURES if name not in ERA5_FEATURES]
    assert len(features) == 18, features
    data = pd.read_csv(ROOT / "data/training_data_with_classification.csv.gz",
                       usecols=features + [TARGET, "Wsample"])
    train, test = train_test_split(data.index.values, test_size=0.2, random_state=42)
    model = xgb.XGBRegressor(**RECORD["best_params"], objective="reg:squarederror", tree_method="hist",
                             random_state=42, n_jobs=-1)
    model.fit(data.loc[train, features], data.loc[train, TARGET], sample_weight=data.loc[train, "Wsample"])
    error = model.predict(data.loc[test, features]) - data.loc[test, TARGET]
    print(f"mean absolute error on the held-out 20%: {np.mean(np.abs(error)):.3f} °C (SI: 0.57)")
    model.save_model(Path(__file__).resolve().parent / "models/model_without_era5.ubj")


if __name__ == "__main__":
    main()

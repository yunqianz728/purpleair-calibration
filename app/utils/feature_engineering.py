"""Build the model inputs from an uploaded table.

The definitions follow the training data of release 3.0.0 (SI Table S3):
time features use local standard time, ERA5 values are hourly, and the
hot and cold indicators use the climate-zone thresholds of SI Table S2.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd


ERA5_COLUMNS = ("sshf", "ssrd", "strd", "tp", "u10", "v10")

# SI Table S2. The thresholds are whole degrees Fahrenheit (the sensors report
# whole degrees), so they are written here in Fahrenheit and converted exactly.
def _f_to_c(fahrenheit: float) -> float:
    return (fahrenheit - 32) * 5 / 9


# The training data stores temperatures rounded to 6 decimals, hence the
# tolerance TOL (readings 1 degree F apart differ by 0.56 degrees C).
TOL = 1e-4
ZONE_THRESHOLDS = {
    # zone: (cold rule, hot threshold in degrees C)
    "Arid": (lambda t: t < _f_to_c(52) - TOL, _f_to_c(76)),
    "Temperate": (lambda t: t <= _f_to_c(59) + TOL, _f_to_c(79)),
    "Continental": (lambda t: t <= _f_to_c(46) + TOL, _f_to_c(77)),
}
ZONES = tuple(ZONE_THRESHOLDS)

# Limits applied to the ERA5-Land inputs in the training data (SI Section S1):
# negative radiation and precipitation set to 0, SSHF limited to its 1st and
# 99th percentiles (about -395.4 and 150.0 W/m2; the exact values in J/m2).
SSHF_LIMITS = (-1423344.0, 540051.87875)

HERE = Path(__file__).resolve().parent
STUDY_SENSORS = pd.read_csv(HERE / "study_sensor_zones.csv")

# The training data stores the sine and cosine of the hour and month in a few
# slightly different roundings, and the model splits between some of them.
# Each hour and month therefore takes the value most common in the training
# data (test error 0.500 degrees C; exact sine and cosine give 0.507).
TIME_VALUES = json.loads((HERE / "time_feature_values.json").read_text())


def nearest_study_zone(latitude, longitude):
    """Climate zone and distance (km) of the nearest of the 92 study sensors."""
    lat1 = np.radians(np.asarray(latitude, dtype=float))[:, None]
    lon1 = np.radians(np.asarray(longitude, dtype=float))[:, None]
    lat2 = np.radians(STUDY_SENSORS["latitude"].to_numpy())[None, :]
    lon2 = np.radians(STUDY_SENSORS["longitude"].to_numpy())[None, :]
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    distance = 2 * 6371.0 * np.arcsin(np.sqrt(a))
    nearest = distance.argmin(axis=1)
    return STUDY_SENSORS["zone"].to_numpy()[nearest], distance[np.arange(len(nearest)), nearest]


def build_features(df: pd.DataFrame) -> pd.DataFrame:
    """Return the model inputs for each row of ``df``.

    ``df`` needs: ``time_local`` (local standard time, no daylight saving),
    ``temperature`` (degrees C), ``humidity`` (%), ``latitude``, ``longitude``,
    ``elevation`` (m), ``tree_canopy_cover`` (%), ``life`` (days since the
    sensor was deployed) and ``zone`` (Arid, Temperate or Continental).
    The ERA5 columns are used when present.
    """
    time = pd.to_datetime(df["time_local"])
    temp = df["temperature"].astype(float)
    out = pd.DataFrame(index=df.index)
    out["year"] = time.dt.year
    out["day"] = time.dt.dayofyear
    out["day_of_month"] = time.dt.day
    for name in ("hour_sin", "hour_cos", "month_sin", "month_cos"):
        key = (time.dt.hour if name.startswith("hour") else time.dt.month).astype(str)
        out[name] = key.map(TIME_VALUES[name]).astype(float)
    out["sensor temperature"] = temp
    out["humidity"] = df["humidity"].astype(float)
    out["sensor_lat"] = df["latitude"].astype(float)
    out["sensor_lon"] = df["longitude"].astype(float)
    out["elevation_sensor"] = df["elevation"].astype(float)
    out["sensor_tcc"] = df["tree_canopy_cover"].astype(float)
    out["life"] = df["life"].astype(float)
    out["temp_humidity_product_sensor"] = temp * out["humidity"]
    out["temp_life_interaction_sensor"] = temp * out["life"]

    is_hot = np.zeros(len(df), dtype=int)
    is_cold = np.zeros(len(df), dtype=int)
    zone = df["zone"].to_numpy()
    for name, (cold_rule, hot_threshold) in ZONE_THRESHOLDS.items():
        rows = zone == name
        is_hot[rows] = (temp[rows] >= hot_threshold - TOL).astype(int)
        is_cold[rows] = cold_rule(temp[rows]).astype(int)
    out["is_hot"] = is_hot
    out["is_cold"] = is_cold

    if all(name in df for name in ERA5_COLUMNS):
        out["ssrd"] = df["ssrd"].astype(float).clip(lower=0)
        out["tp"] = df["tp"].astype(float).clip(lower=0)
        out["strd"] = df["strd"].astype(float)
        out["sshf"] = df["sshf"].astype(float).clip(*SSHF_LIMITS)
        out["u10"] = df["u10"].astype(float)
        out["v10"] = df["v10"].astype(float)
        out["wind_speed"] = np.sqrt(out["u10"] ** 2 + out["v10"] ** 2)
        out["wind_direction"] = (np.degrees(np.arctan2(out["v10"], out["u10"])) + 360) % 360
    return out

"""Check an uploaded table and turn it into model inputs (no Streamlit code here)."""

from __future__ import annotations

import pandas as pd

from utils.feature_engineering import ERA5_COLUMNS, nearest_study_zone


MAX_ROWS = 50_000
NOT_GIVEN = "— not in file —"

FIELDS = {
    # name: (label, aliases)
    "timestamp": ("Time", ("timestamp", "time_stamp", "datetime", "date_time", "time")),
    "temperature": ("Temperature", ("temperature", "sensor temperature", "temp_f", "temp_c", "current_temp_f")),
    "humidity": ("Humidity (%)", ("humidity", "relative_humidity", "rh", "current_humidity")),
    "latitude": ("Latitude", ("latitude", "lat", "sensor_lat")),
    "longitude": ("Longitude", ("longitude", "lon", "lng", "sensor_lon")),
    "elevation": ("Elevation (m)", ("elevation", "elevation_sensor", "elevation_m")),
    "tree_canopy_cover": ("Tree canopy cover (%)", ("tree_canopy_cover", "sensor_tcc", "tcc")),
    "life": ("Sensor age (days)", ("life", "sensor_age", "age_days")),
    "date_created": ("Deployment date", ("date_created", "deployment_date", "deployed")),
    "sensor_id": ("Sensor ID", ("sensor_id", "sensor_index", "sensor index")),
    **{name: (name, (name,)) for name in ERA5_COLUMNS},
}
REQUIRED = ("timestamp", "temperature", "humidity", "latitude", "longitude", "elevation", "tree_canopy_cover")

TIME_ZONES = {
    "Eastern (UTC−5)": ("America/New_York", -5),
    "Central (UTC−6)": ("America/Chicago", -6),
    "Mountain (UTC−7)": ("America/Denver", -7),
    "Arizona (UTC−7, no daylight saving)": ("America/Phoenix", -7),
    "Pacific (UTC−8)": ("America/Los_Angeles", -8),
    "Alaska (UTC−9)": ("America/Anchorage", -9),
    "Hawaii (UTC−10)": ("Pacific/Honolulu", -10),
}
TIME_KINDS = ("UTC", "Local clock time (with daylight saving)", "Local standard time (no daylight saving)")
MODES = {
    "no_era5": "Without weather data",
    "era5": "With ERA5 weather data (paper model)",
}

# Ranges of the training data, used for warnings.
TRAINING_RANGES = {
    "temperature": (-22, 58, "°C"),
    "elevation": (0, 2353, "m"),
    "tree_canopy_cover": (0, 24, "%"),
    "life": (5, 1072, "days"),
}


def guess_column(columns, name):
    lower = {str(c).strip().lower(): c for c in columns}
    for alias in FIELDS[name][1]:
        if alias in lower:
            return lower[alias]
    return None


def to_local_standard(times, kind, zone_label):
    """Return (local standard time, UTC), both without time zone."""
    iana, offset = TIME_ZONES[zone_label]
    shift = pd.Timedelta(hours=offset)
    if getattr(times.dt, "tz", None) is not None:
        utc = times.dt.tz_convert("UTC").dt.tz_localize(None)
    elif kind == "UTC":
        utc = times
    elif kind.startswith("Local clock"):
        local = times.dt.tz_localize(iana, ambiguous=False, nonexistent="shift_forward")
        utc = local.dt.tz_convert("UTC").dt.tz_localize(None)
    else:
        utc = times - shift
    return utc + shift, utc


def prepare(df, mapping, settings):
    """Check the upload and return (table for the model, errors, warnings)."""
    errors, warnings = [], []
    if len(df) == 0:
        return None, ["The file has no rows."], []
    if len(df) > MAX_ROWS:
        return None, [f"The app takes up to {MAX_ROWS:,} rows per run. Split the file and run each part."], []

    used = {name: column for name, column in mapping.items() if column != NOT_GIVEN}
    if len(set(used.values())) != len(used):
        errors.append("Each field must use a different column.")
    data = pd.DataFrame({name: df[column] for name, column in used.items()})

    times = pd.to_datetime(data["timestamp"], errors="coerce")
    for name in data:
        if name not in ("timestamp", "sensor_id", "date_created"):
            data[name] = pd.to_numeric(data[name], errors="coerce")

    if "life" not in data:
        if "date_created" not in data:
            errors.append("Give the sensor age in days or the deployment date.")
        else:
            created = data["date_created"]
            numeric = pd.to_numeric(created, errors="coerce")
            created = pd.to_datetime(numeric, unit="s") if numeric.notna().all() else pd.to_datetime(created, errors="coerce")
            data["date_created"] = created.dt.tz_localize(None) if getattr(created.dt, "tz", None) else created
    if settings["mode"] == "era5":
        missing = [name for name in ERA5_COLUMNS if name not in data]
        if missing:
            errors.append("The ERA5 model needs these columns: " + ", ".join(missing) + ".")
    if errors:
        return None, errors, warnings

    if settings["unit"] == "°F":
        data["temperature"] = (data["temperature"] - 32) * 5 / 9
    data["time_local"], data["time_utc"] = to_local_standard(times, settings["time_kind"], settings["time_zone"])
    if "life" not in data:
        data["life"] = (data["time_utc"].dt.normalize() - data["date_created"].dt.normalize()).dt.days

    needed = [n for n in ("time_local", "temperature", "humidity", "latitude", "longitude",
                          "elevation", "tree_canopy_cover", "life") if n in data]
    if settings["mode"] == "era5":
        needed += list(ERA5_COLUMNS)
    bad = data[needed].isna().any(axis=1)
    if bad.all():
        return None, ["No row has all the required values. Check the column choices."], warnings
    if bad.any():
        warnings.append(f"{int(bad.sum()):,} rows have missing or unreadable values and were left out.")
        data = data.loc[~bad]
    if not data["humidity"].between(0, 100).all():
        errors.append("Humidity must be between 0 and 100%.")
    if not data["latitude"].between(-90, 90).all() or not data["longitude"].between(-180, 180).all():
        errors.append("Latitude or longitude is out of range.")
    if (data["life"] < 0).any():
        errors.append("Some readings are earlier than the deployment date.")
    if errors:
        return None, errors, warnings

    key = ["sensor_id", "time_local"] if "sensor_id" in data else ["latitude", "longitude", "time_local"]
    duplicated = data.duplicated(key)
    if duplicated.any():
        warnings.append(f"{int(duplicated.sum()):,} repeated sensor-hour rows were left out.")
        data = data.loc[~duplicated]

    for name, (low, high, unit) in TRAINING_RANGES.items():
        outside = ~data[name].between(low, high)
        if outside.any():
            warnings.append(
                f"{int(outside.sum()):,} rows have {FIELDS[name][0].split(' (')[0].lower()} outside the range of the "
                f"training data ({low} to {high} {unit}). Results for them are less reliable."
            )

    zone, distance = nearest_study_zone(data["latitude"], data["longitude"])
    data["zone"] = zone if settings["zone"] == "Auto" else settings["zone"]
    if settings["zone"] == "Auto" and (distance > 300).any():
        warnings.append(
            "Some sensors are more than 300 km from the nearest study sensor, so the climate zone taken from it "
            "may be wrong. Choose the zone yourself if you know it."
        )
    return data, errors, warnings

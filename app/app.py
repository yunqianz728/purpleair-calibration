"""Web app for calibrating PurpleAir temperature readings."""

from __future__ import annotations

import io
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from utils.feature_engineering import ERA5_COLUMNS, ZONES, build_features
from utils.model_predictor import calibrate, load_model, model_info
from utils.pipeline import (
    FIELDS, MAX_ROWS, MODES, NOT_GIVEN, REQUIRED, TIME_KINDS, TIME_ZONES, guess_column, prepare,
)


APP_DIR = Path(__file__).resolve().parent
GITHUB_URL = "https://github.com/yunqianz728/purpleair-calibration"


st.set_page_config(page_title="PurpleAir Temperature Calibration", page_icon="🌡️", layout="wide")
st.markdown(
    """
    <style>
    .block-container { max-width: 1100px; padding-top: 2rem; padding-bottom: 4rem; }
    .hero { padding: 1.8rem 2rem; border: 1px solid #dce8f3; border-radius: 18px;
            background: linear-gradient(135deg, #ffffff, #eff7ff); }
    .hero h1 { font-size: clamp(2rem, 4vw, 3rem); line-height: 1.1; margin: .2rem 0 .7rem; color: #10233d; }
    .hero p { max-width: 760px; font-size: 1.05rem; line-height: 1.6; color: #4e6176; margin: 0; }
    [data-testid="stMetric"] { padding: .8rem 1rem; border: 1px solid #e1eaf2; border-radius: 12px; background: #fff; }
    footer { visibility: hidden; }
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_resource(show_spinner="Loading the model (first use takes about a minute)…")
def get_model(mode):
    return load_model(mode)


@st.cache_data
def get_info():
    return model_info()


def read_csv(uploaded) -> pd.DataFrame:
    raw = uploaded.getvalue()
    for encoding in ("utf-8-sig", "latin-1"):
        try:
            return pd.read_csv(io.BytesIO(raw), encoding=encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError("The file could not be read. Save it as a UTF-8 CSV and try again.")


def pick_column(name, columns, required):
    options = list(columns) if required else [NOT_GIVEN, *columns]
    guess = guess_column(columns, name)
    index = options.index(guess) if guess in options else 0
    return st.selectbox(FIELDS[name][0], options, index=index, key=f"map_{name}")


def run(data, mode):
    features = build_features(data)
    result = data.copy()
    result["calibrated_c"] = calibrate(get_model(mode), features)
    result["correction_c"] = result["temperature"] - result["calibrated_c"]
    return result


def output_table(original, result, unit):
    out = original.loc[result.index].copy()
    factor, offset = (9 / 5, 32) if unit == "°F" else (1, 0)
    out["temperature_calibrated"] = result["calibrated_c"] * factor + offset
    out["correction"] = result["correction_c"] * factor
    out["climate_zone"] = result["zone"]
    return out.reset_index(drop=True)


def report(out, mode, unit, info):
    model = info[mode]
    return "\n".join([
        "# PurpleAir temperature calibration",
        "",
        f"Date: {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC",
        f"Model: {model['label']} ({model['features']} features)",
        f"Readings: {len(out):,}",
        f"Mean correction: {out['correction'].mean():.2f} {unit} (sensor minus calibrated)",
        "",
        "Typical error of this model (mean absolute error):",
        f"- sensors of the study, hours not used in training: {model['mae_study_sensors_c']} °C",
        f"- sensors not used in training: {model['mae_other_sensors_c']} °C",
        "",
        "The correction is the model's estimate, not a measured error.",
        f"Source code and data: {GITHUB_URL}",
        "",
    ])


def show_results(out, mode, unit, time_col, temp_col, info, key):
    cols = st.columns(2)
    cols[0].metric("Readings calibrated", f"{len(out):,}")
    cols[1].metric("Mean correction (sensor minus calibrated)", f"{out['correction'].mean():.2f} {unit}")
    st.caption("Climate zone used: " + ", ".join(sorted(out["climate_zone"].unique())))

    plot = out if len(out) <= 3000 else out.iloc[np.linspace(0, len(out) - 1, 3000, dtype=int)]
    x = pd.to_datetime(plot[time_col], errors="coerce")
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=x, y=plot[temp_col], name="Sensor",
                             mode="lines", line=dict(color="#e07a3f", width=1.6)))
    fig.add_trace(go.Scatter(x=x, y=plot["temperature_calibrated"], name="Calibrated",
                             mode="lines", line=dict(color="#1769aa", width=2)))
    fig.update_layout(height=380, margin=dict(l=20, r=20, t=30, b=20), template="plotly_white",
                      yaxis_title=f"Temperature ({unit})", hovermode="x unified", legend=dict(orientation="h", y=1.1))
    st.plotly_chart(fig, width="stretch")
    st.dataframe(out.head(30), width="stretch", hide_index=True)

    left, right = st.columns(2)
    left.download_button("Download calibrated CSV", out.to_csv(index=False).encode("utf-8-sig"),
                         file_name=f"purpleair_calibrated_{datetime.now():%Y%m%d_%H%M}.csv",
                         mime="text/csv", width="stretch", key=f"{key}_csv")
    right.download_button("Download summary", report(out, mode, unit, info),
                          file_name=f"purpleair_calibration_{datetime.now():%Y%m%d_%H%M}.md",
                          mime="text/markdown", width="stretch", key=f"{key}_md")


info = get_info()

with st.sidebar:
    st.markdown("### PurpleAir calibration")
    st.caption("Version 3.0")
    st.metric("Error for sensors not used in training", f"{info['era5']['mae_other_sensors_c']} °C")
    st.caption("Paper model, with ERA5 weather data")
    st.markdown(f"[Code and data on GitHub]({GITHUB_URL})")
    st.caption("Yunqian Zhang · Yan Rong · Lu Liang")
    st.caption("MIT License")

st.markdown(
    f"""
    <div class="hero">
      <h1>Calibrate PurpleAir temperature readings</h1>
      <p>PurpleAir sensors read too warm: by {info['uncalibrated_bias_c']} °C on average in our study of
      {info['data']['sensors']} sensors in {info['data']['states']} U.S. states. Upload hourly readings and download
      calibrated temperatures.</p>
    </div>
    """,
    unsafe_allow_html=True,
)
st.write("")
calibrate_tab, example_tab, method_tab = st.tabs(["Calibrate", "Example", "Method and limits"])

with calibrate_tab:
    mode = st.radio("Model", list(MODES), format_func=MODES.get, horizontal=True)
    m = info[mode]
    st.info(
        f"Typical error: {m['mae_other_sensors_c']} °C for sensors not used in training "
        f"({m['mae_study_sensors_c']} °C for the {info['data']['sensors']} study sensors). "
        + ("Needs hourly ERA5 values in the file." if mode == "era5" else "Needs no weather data.")
    )
    uploaded = st.file_uploader("CSV file with hourly readings", type="csv", help=f"Up to {MAX_ROWS:,} rows")
    st.download_button("Download an example file", (APP_DIR / "sample_data.csv").read_bytes(),
                       file_name="purpleair_example.csv", mime="text/csv")

    if uploaded is not None:
        try:
            raw = read_csv(uploaded)
        except Exception as exc:
            st.error(str(exc))
            st.stop()
        with st.expander(f"Columns ({len(raw):,} rows read)", expanded=True):
            st.dataframe(raw.head(5), width="stretch", hide_index=True)
            mapping = {}
            cols = st.columns(4)
            for i, name in enumerate(REQUIRED):
                with cols[i % 4]:
                    mapping[name] = pick_column(name, raw.columns, required=True)
            cols = st.columns(4)
            for i, name in enumerate(("life", "date_created", "sensor_id")):
                with cols[i]:
                    mapping[name] = pick_column(name, raw.columns, required=False)
            st.caption("Give the sensor age in days, or the deployment date (PurpleAir's date_created).")
            if mode == "era5":
                cols = st.columns(6)
                for i, name in enumerate(ERA5_COLUMNS):
                    with cols[i]:
                        mapping[name] = pick_column(name, raw.columns, required=True)

            cols = st.columns(4)
            settings = {
                "mode": mode,
                "unit": cols[0].radio("Temperature unit", ["°F", "°C"], horizontal=True),
                "time_kind": cols[1].selectbox("Times are in", TIME_KINDS),
                "time_zone": cols[2].selectbox("Time zone of the sensors", list(TIME_ZONES), index=4),
                "zone": cols[3].selectbox("Climate zone", ["Auto", *ZONES],
                                          help="Auto takes the zone of the nearest study sensor."),
            }

        if st.button("Calibrate", type="primary", width="stretch"):
            data, errors, warnings = prepare(raw, mapping, settings)
            for text in warnings:
                st.warning(text)
            for text in errors:
                st.error(text)
            if data is not None and not errors:
                with st.spinner("Calibrating…"):
                    result = run(data, mode)
                st.session_state["upload"] = (output_table(raw, result, settings["unit"]), mode, settings["unit"],
                                              mapping["timestamp"], mapping["temperature"])

        if "upload" in st.session_state:
            show_results(*st.session_state["upload"], info, key="upload")

with example_tab:
    st.write("One day of readings from one sensor (in the example file), calibrated without weather data. "
             "Times are local standard time.")
    if st.button("Run the example"):
        sample = pd.read_csv(APP_DIR / "sample_data.csv")
        settings = {"mode": "no_era5", "unit": "°F", "time_kind": TIME_KINDS[2],
                    "time_zone": "Pacific (UTC−8)", "zone": "Auto"}
        mapping = {name: name if name in sample else NOT_GIVEN for name in FIELDS if name not in ERA5_COLUMNS}
        data, errors, warnings = prepare(sample, mapping, settings)
        st.session_state["example"] = (output_table(sample, run(data, "no_era5"), "°F"), "no_era5", "°F",
                                       "timestamp", "temperature")
    if "example" in st.session_state:
        show_results(*st.session_state["example"], info, key="example")

with method_tab:
    st.markdown("### The two models")
    st.write(
        f"Both are XGBoost models trained on {info['data']['records']:,} hourly readings of "
        f"{info['data']['sensors']} PurpleAir sensors paired with nearby weather stations "
        f"({info['data']['period']}). The model with ERA5 is the national model of the paper. "
        "The model without weather data leaves out the eight ERA5 features and is otherwise the same."
    )
    st.dataframe(pd.DataFrame([
        {"Model": info[k]["label"], "Features": info[k]["features"],
         "Error, study sensors (°C)": info[k]["mae_study_sensors_c"],
         "Error, sensors not used in training (°C)": info[k]["mae_other_sensors_c"]}
        for k in MODES
    ]), width="stretch", hide_index=True)
    st.caption(
        "Error is the mean absolute error against station temperature. Study sensors: hours left out of training "
        "(20% of the data). Sensors not used in training: each sensor left out in turn (5 groups)."
    )
    st.markdown("### Inputs")
    st.markdown(
        """
        - **Time**: hourly. Choose whether the times are UTC, local clock time or local standard time.
        - **Temperature and humidity**: as reported by the sensor.
        - **Latitude, longitude, elevation (m)**.
        - **Tree canopy cover (%)** at the sensor, from Global Forest Change (Hansen et al.); 0 in a treeless spot.
        - **Sensor age**: days since the sensor was deployed, or the deployment date.
        - **Climate zone**: arid, temperate or continental. Used to mark hot and cold readings.
        - **ERA5** (paper model only): hourly values for the same hour as the reading. From ERA5-Land:
          `ssrd`, `strd`, `sshf` (J/m² per hour) and `tp` (m per hour). From ERA5: `u10`, `v10` (m/s).
        """
    )
    st.markdown("### Limits")
    st.markdown(
        f"""
        - For a sensor that was not in the study, expect an error of about {info['era5']['mae_other_sensors_c']} °C
          with ERA5 and {info['no_era5']['mae_other_sensors_c']} °C without.
        - The study covers PA-II, PA-II-SD, PA-II-FLEX and PA-II-ZEN sensors in arid, temperate and continental
          climates of the United States, {info['data']['period']}. Other places and periods may differ.
        - How and where a sensor is installed (sun, shade, walls) changes its bias.
        - ERA5 comes out about five days after real time.
        - Use the results for research and screening, not for official heat warnings.
        """
    )
    st.markdown("### Citation")
    st.code(
        "Zhang, Y., Rong, Y., & Liang, L. Nationwide Evaluation and Calibration of "
        "PurpleAir Temperature Sensors for Urban Thermal Environment Research.",
        language=None,
    )

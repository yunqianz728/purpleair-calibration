---
title: PurpleAir Temperature Calibration
emoji: 🌡️
colorFrom: blue
colorTo: green
sdk: docker
app_port: 7860
pinned: true
license: mit
tags:
  - temperature
  - calibration
  - xgboost
  - sensors
---

# PurpleAir Temperature Calibration

Upload hourly PurpleAir temperature readings and download calibrated temperatures. The models come
from 770,252 hourly readings of 92 PurpleAir sensors in 30 U.S. states, paired with nearby weather
stations.

- With ERA5 weather data (the paper's model): error 1.48 °C for sensors not used in training.
- Without weather data: error 1.65 °C for sensors not used in training.

Code, data and details: <https://github.com/yunqianz728/purpleair-calibration>

# Usage guide

1. Open the [web app](https://huggingface.co/spaces/yunqianz/purpleair-calibration).
2. Choose a model. Without weather data you need only the sensor's own records and a few facts
   about its site. The paper's model also needs hourly ERA5 values and is a little more accurate.
3. Upload a CSV with one row per sensor and hour (up to 50,000 rows). The columns are listed in
   [`app/README.md`](../app/README.md#input-file); the app's example file shows the format.
4. Check the column choices, the temperature unit, whether the times are UTC, local clock time or
   local standard time, the time zone, and the climate zone.
5. Press **Calibrate** and download the result. The CSV keeps your columns and adds
   `temperature_calibrated`, `correction` (sensor minus calibrated) and `climate_zone`.

The app warns when values lie outside the range of the training data, for example a tree canopy
cover above 24% or an elevation above 2,353 m. Results for such rows are less reliable.

To run the app on your own computer, see [`app/README.md`](../app/README.md#run-it).

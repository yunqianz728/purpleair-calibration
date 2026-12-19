# Frequently asked questions

## How accurate is the calibration?

For a sensor that was not in the study, expect a mean absolute error of about 1.48 °C with the
paper's model (with ERA5) and 1.65 °C without weather data. For the 92 study sensors the
errors are 0.50 and 0.57 °C. Uncalibrated sensors read 5.2 °C too warm on average.

## Which model should I use?

The paper's model if you have hourly ERA5 values for your sensor's location; otherwise the model
without weather data. ERA5 comes out about five days after real time.

## Why does the app need elevation, tree canopy cover and sensor age?

The models were trained with them. Elevation is in metres. Tree canopy cover is the percentage at
the sensor from Global Forest Change (Hansen et al.); in the study it ranged from 0 to 24%. Sensor
age is the number of days since the sensor was deployed; the app can compute it from PurpleAir's
`date_created`.

## What is the climate zone for?

The models mark a reading as hot or cold with thresholds that depend on the climate zone (SI Table
S2). The app takes the zone of the nearest study sensor unless you choose one.

## Which times should I give?

Any of UTC, local clock time or local standard time; tell the app which. The models use local
standard time.

## Does the model apply outside the study?

The study covers PA-II, PA-II-SD, PA-II-FLEX and PA-II-ZEN sensors in arid, temperate and
continental climates of the United States, June 2022 to December 2024. Elsewhere, check the
results against a nearby reference station.

## Can I use the output for heat warnings?

Use it for research and screening. Official heat warnings should rely on reference stations.

## Are uploaded files kept?

No. The app processes the file in your session and does not store it.

## How should I cite the software?

Use `CITATION.cff` and the code archive DOI
[10.5281/zenodo.18463819](https://doi.org/10.5281/zenodo.18463819).

## Where can I get help?

Open an issue at <https://github.com/yunqianz728/purpleair-calibration/issues> with a small,
de-identified example.

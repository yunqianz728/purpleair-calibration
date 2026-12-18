# Pairing recheck (2026-12-13)

Question: would the stated pairing criteria (distance <= 3 km, |elevation difference| <= 20 m,
|canopy cover difference| <= 20 percentage points) find more sensor-station pairs than the 102 of the
original pairing?

Inputs, all on disk, no PurpleAir points spent:
- PurpleAir sensor list of 13 December 2026 (`../unselected_sensors/full_list_rows.csv`, outdoor,
  in the study area, on PurpleAir during June 2022 - December 2024)
- HadISD stations in the contiguous US and Alaska with a record in the study period (1,861)
- SRTM 30 m elevation (OpenTopoData) and Hansen GFC 2024 v1.12 canopy cover (treecover2000, 0 where
  any loss 2001-2024), read at each point

Run from the repo root: `python3 -I pairs.py <dir>`, `python3 -I env.py <dir>`, `python3 -I apply.py <dir>`.
Results in `summary.txt`; sensors passing all three criteria in `candidates_pass_all.csv`.

Caveats: today's locations; canopy re-derivation matches the stored value exactly for 62 of 92 used
sensors, and the re-derived criteria pass 86 of 91 used pairs; no check of whether each sensor has
temperature data in the period; no SRTM north of 60 N.

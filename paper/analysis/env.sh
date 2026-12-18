# Settings of the run the revised manuscript reports. Source it from the repository root:
#   source paper/analysis/env.sh
# The scripts read these variables; without them they fall back to earlier defaults
# (63 candidate features, the Temporal model as the main model, a narrower search, 20 trials).
export PA_PARQUET="$PWD/paper/analysis/train.parquet"   # written by make_parquet.py from the released CSV
export PA_OUT="$PWD/paper/results"                      # where results are read and written
export PA_MAIN=Spatial                                  # the main model uses the 26 features of the current hour
export PA_FEATURE_SETS=feature_sets_26.json             # 26 spatial features; 56 with the 30 temporal ones
export PA_SEARCH=wide                                   # tree depth up to 14, up to 20,000 boosting rounds
export PA_N_TRIALS=50                                   # Optuna trials per model

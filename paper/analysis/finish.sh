#!/bin/bash
# The steps that follow the model fits: tables, error patterns, summaries and figures.
#
# The fits themselves are listed, with their commands and dependencies, in cluster/nocut_tasks.txt
# (28 XGBoost models, the leave-sensors-out folds, the other algorithms and the added-variable tests).
# This script runs every later step whose inputs are present in paper/results and whose log is missing
# or older than its inputs, so it can be run repeatedly while fits are still under way.
#
# The repository holds the summaries these steps wrote (paper/results), not the row-level predictions
# (pred_*.parquet) or the boosters (*.ubj) they read: those come back when the fits are rerun.
#
# Usage:  bash paper/analysis/finish.sh [--figure5]
#   --figure5  also computes Figure 5 and SI Figure S3 (about 2 h of SHAP on a laptop; needs the six
#              Spatial-TempStrat boosters in paper/results/models)
# Figure 4 needs four public shapefiles; set PA_STATES_SHP, PA_KOPPEN_SHP, PA_RIVERS_SHP and
# PA_LAKES_SHP (see paper/figures/generate_figure4.py) or the step is reported as failed.
set -u
cd "$(dirname "$0")/../.."
A="$PWD/paper/analysis"; W="$PWD/paper/results"
export PA_MAIN=Spatial PA_FEATURE_SETS=feature_sets_26.json PA_OUT="$W" \
       PA_PARQUET="${PA_PARQUET:-$A/train.parquet}" PA_SEARCH=wide PA_N_TRIALS=50
L="$W/finish"; mkdir -p "$L" "$W/figures/shap" "$W/models"
FIG5=0
for a in "$@"; do case "$a" in --figure5) FIG5=1;; esac; done

DONE=(); WAIT=(); FAILED=()
step () {          # step <name> "<input files, space separated, relative to $W>" <command...>
  local name="$1" inputs="$2"; shift 2
  local f newest=""
  for f in $inputs; do
    if [ ! -e "$W/$f" ]; then WAIT+=("$name (needs $f)"); return; fi
    if [ -z "$newest" ] || [ "$W/$f" -nt "$newest" ]; then newest="$W/$f"; fi
  done
  if [ -f "$L/$name.ok" ] && { [ -z "$newest" ] || [ "$L/$name.ok" -nt "$newest" ]; }; then return; fi
  echo "$(date '+%F %T') $name"
  "$@" > "$L/$name.log" 2>&1; local rc=$?
  if [ $rc -eq 0 ]; then touch "$L/$name.ok"; DONE+=("$name")
  else rm -f "$L/$name.ok"; FAILED+=("$name"); echo "    FAILED rc=$rc (see $L/$name.log)"; tail -3 "$L/$name.log" | sed 's/^/    /'; fi
}

PRED=pred_Spatial-National__station_temp__National.parquet
ALL_MODELS=$(sed 's|^|models/|; s|$|.json|' "$A/cluster/model_order.txt" | tr '\n' ' ')
GEN=""; for v in full_all reduced_all full_qc reduced_qc; do for k in 0 1 2 3 4; do GEN="$GEN generalization/${v}_fold$k.json"; done; done

step per_sensor_mae    "$PRED"                                python3 "$A/per_sensor_mae.py"
step error_timing      "$PRED pred_grouped_Spatial.parquet"   python3 "$A/error_timing.py"
step humidity_regimes  "$PRED pred_grouped_Spatial.parquet"   python3 "$A/humidity_regimes.py"
step uhi_preservation  "$PRED pred_grouped_Spatial.parquet"   python3 "$A/uhi_preservation.py"
step figure3           "$PRED"                                python3 "$A/make_figure3.py"
step figure4           "$PRED"                                env PA_PRED="$W/$PRED" PA_FIG_OUT="$W/figures/figure4.png" python3 paper/figures/generate_figure4.py
step generalization_summary "$GEN generalization/qc_flags.json" python3 "$A/generalization_experiments.py"
step table2            "$ALL_MODELS"                          python3 "$A/make_table2.py"
step scenario_ladder   "grouped_cv.json split_protocols/week.json split_protocols/chrono.json warmup/summary.json $PRED" python3 "$A/scenario_ladder.py"
step figure_s1         "$ALL_MODELS"                          env PA_FIG_DIR="$W/figures" python3 "$A/make_figure_s1.py"
step figure_capacity   "capacity_curves.json"                 env PA_FIG_DIR="$W/figures" python3 "$A/make_figure_capacity.py"
step si_shap_tables    "figures/figure5_groups.json figures/figure_s2_groups.json"   python3 "$A/make_si_shap_tables.py"

if [ $FIG5 = 1 ]; then
  UBJ=""
  for t in station_temp temp_error; do for s in Cold Normal Hot; do UBJ="$UBJ models/Spatial-TempStrat__${t}__$s.ubj"; done; done
  step figure5 "$UBJ" \
       env PA_FIG5_OUT="$W/figures/shap/figure5.png" PA_FIGS2_OUT="$W/figures/shap/figure_s2_shap_station_temp.png" \
           PA_PIE_OUT="$W/figure5_pie_shares.json" python3 paper/figures/generate_figure5.py
fi

echo
echo "ran now : ${DONE[*]:-none}"
[ ${#FAILED[@]} -gt 0 ] && echo "FAILED  : ${FAILED[*]}"
if [ ${#WAIT[@]} -gt 0 ]; then echo "waiting :"; printf '  %s\n' "${WAIT[@]}"; fi
exit ${#FAILED[@]}

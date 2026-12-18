#!/bin/bash
# Finishes one Optuna search of the no-cut rerun (a LightGBM task of cluster/nocut_tasks.txt) sooner than the
# single queue worker that holds it: K processes add trials to the same journal at once, each with its own
# sampler seed, until 50 trials are finished or running (algo_comparison.py, PA_TRIALS_ONLY). The search is
# otherwise unchanged: same partition, weights, search space and 50 trials; the results keep the first 50
# finished trials by number.
#
#   ROLE=holder: takes the task's claim from the queue worker OLD (cancels it), marks trials left running by
#                that worker as failed, runs the K processes, then the task's own command, which finds the
#                trials done and makes the final fit, and writes the done marker.
#   ROLE=extra : only adds trials (K more processes); no claim, no final fit.
#
#   ROLE=holder TASK=LGB3 OLD=33038426 K=4 sbatch -p mit_preemptable -c 64 --mem=96G -t 4:00:00 --requeue \
#       paper/analysis/cluster/nocut_lgb_parallel.sbatch
#SBATCH --job-name=pa_ncp
#SBATCH --output=logs/pa_ncp_%j.out
#SBATCH --export=ALL
set -uo pipefail
source "$HOME/pa_env/bin/activate"
A="$PWD/paper/analysis"; Q="$A/../results/queue"; TASKS="$A/cluster/nocut_tasks.txt"
export A PA_PARQUET="$A/train.parquet" PA_OUT="$A/../results" PA_FEATURE_SETS=feature_sets_26.json \
       PA_MAIN=Spatial PA_SEARCH=wide PA_N_TRIALS=50
unset PA_DEVICE
ME=$SLURM_JOB_ID; TASK=${TASK:?}; ROLE=${ROLE:?}; K=${K:-4}
cmd=$(grep "^$TASK|" "$TASKS" | cut -d'|' -f5-)   # the command itself may contain |
[ -n "$cmd" ] || { echo "no task $TASK"; exit 1; }
[ -e "$Q/$TASK.done" ] && { echo "$TASK already done"; exit 0; }
echo "$(date '+%F %T') $ROLE for $TASK on $(hostname), $K processes x $((SLURM_CPUS_PER_TASK / K)) threads"

if [ "$ROLE" = holder ]; then
  if [ -d "$Q/$TASK.claim" ]; then
    read -r h _ < "$Q/$TASK.claim/job"
    if [ "$h" != "$ME" ]; then
      [ -n "${OLD:-}" ] && [ "$h" = "$OLD" ] || { echo "claim held by $h, not by OLD=${OLD:-}"; exit 1; }
      scancel "$OLD"
      for i in $(seq 60); do [ -d "$Q/$TASK.claim" ] || break; sleep 5; done
      rm -rf "$Q/$TASK.claim"
    else
      rm -rf "$Q/$TASK.claim"   # own claim from before a requeue
    fi
  fi
  mkdir "$Q/$TASK.claim" || { echo "claim taken meanwhile"; exit 1; }
  echo "$ME cpu $(hostname) $(date '+%F %T')" > "$Q/$TASK.claim/job"
  rm -f "$Q/$TASK.failed"   # a cancelled worker may have marked the task failed on its way out
  # trials still marked running belong to processes that no longer exist (the cancelled worker, or this job
  # before a requeue); mark them failed so that they do not count towards the 50
  name=$(bash -c "python3 $A/algo_comparison.py --list" | grep LightGBM | sed -n "${TASK#LGB}p")
  python3 - "$PA_OUT/algo_comparison/studies/$name.log" "$name" <<'EOF'
import sys, optuna
from optuna.storages import JournalStorage
from optuna.storages.journal import JournalFileBackend
from optuna.trial import TrialState
st = optuna.load_study(study_name=sys.argv[2], storage=JournalStorage(JournalFileBackend(sys.argv[1])))
n = 0
for t in st.trials:
    if t.state == TrialState.RUNNING:
        st._storage.set_trial_state_values(t._trial_id, TrialState.FAIL); n += 1
print(f"{sum(t.state == TrialState.COMPLETE for t in st.trials)} trials complete; marked {n} stale running trials failed")
EOF
  trap 'kill $(jobs -p) 2>/dev/null; rm -rf "$Q/$TASK.claim"; echo "$(date "+%F %T") stopped"; exit 143' TERM INT
fi

[ "$ROLE" = extra ] && sleep 180   # let the holder first mark the stale running trials failed
T=$((SLURM_CPUS_PER_TASK / K))
for k in $(seq "$K"); do
  s=$k; [ "$ROLE" = extra ] && s=$((k + 10))
  PA_TRIALS_ONLY=$s PA_N_JOBS=$T bash -c "$cmd" > "logs/pa_ncp_${ME}_$k.log" 2>&1 < /dev/null &
  sleep 20   # stagger the starts so that the processes do not all read the journal at the same moment
done
wait
echo "$(date '+%F %T') trial processes finished"
[ "$ROLE" = holder ] || exit 0

PA_N_JOBS=$SLURM_CPUS_PER_TASK bash -c "$cmd" < /dev/null; rc=$?
echo "$(date '+%F %T') final run rc=$rc"
if [ $rc -eq 0 ]; then echo "$ME cpu $(hostname) $(date '+%F %T')" > "$Q/$TASK.done"
else echo "$ME cpu $(hostname) $(date '+%F %T') rc=$rc" > "$Q/$TASK.failed"; fi
rm -rf "$Q/$TASK.claim"

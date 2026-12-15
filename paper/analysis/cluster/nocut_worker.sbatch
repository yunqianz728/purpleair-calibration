#!/bin/bash
# Worker for the rerun without the 1%/99% cut on sensor temperature (train.parquet,
# output results/). Same scripts, settings and seed as the f26_ jobs; only the scheduling differs:
# instead of one fixed task per array element, every worker takes the next task from cluster/nocut_tasks.txt
# whose dependencies are done and that fits in its remaining time, so GPU and CPU jobs on any partition
# share the work as soon as they start.
#
#   Claims: results/queue/<task>.claim (mkdir is atomic); done/failed markers next to it.
#   A claim whose job is no longer running (preempted, timed out) is released, and the next worker resumes
#   the task: the Optuna searches keep a journal (studies/<name>.log), so finished trials are not repeated.
#   A failed task is not retried; tasks that depend on it are skipped.
#
# Submit with the partition settings on the command line, e.g.
#   KIND=gpu sbatch --array=1-12%2 -p mit_normal_gpu -A mit_amf_standard_gpu --qos=mit_amf_standard_gpu \
#       --gres=gpu:1 -c 16 --mem=64G -t 6:00:00 paper/analysis/cluster/nocut_worker.sbatch
#   KIND=cpu sbatch --array=1-8 -p mit_preemptable -c 32 --mem=64G -t 12:00:00 paper/analysis/cluster/nocut_worker.sbatch
#SBATCH --job-name=pa_ncw
#SBATCH --output=logs/pa_ncw_%A_%a.out
#SBATCH --export=ALL
set -uo pipefail
source "$HOME/pa_env/bin/activate"
A="$PWD/paper/analysis"; Q="$A/../results/queue"; TASKS="$A/cluster/nocut_tasks.txt"
mkdir -p "$Q"
export A PA_PARQUET="$A/train.parquet" PA_OUT="$A/../results" PA_FEATURE_SETS=feature_sets_26.json \
       PA_MAIN=Spatial PA_SEARCH=wide PA_N_TRIALS=50 PA_N_JOBS=$SLURM_CPUS_PER_TASK
KIND=${KIND:?set KIND=gpu or KIND=cpu}
if [ "$KIND" = gpu ]; then export PA_DEVICE=cuda; else unset PA_DEVICE; fi
# workers may be submitted before the data are uploaded: wait up to 2 h for the marker written after the upload
for i in $(seq 120); do [ -f "$PA_PARQUET.ready" ] && break; [ $i = 1 ] && echo "waiting for $PA_PARQUET.ready"; sleep 60; done
[ -f "$PA_PARQUET.ready" ] || { echo "no data after 2 h"; exit 1; }
ME="$SLURM_JOB_ID"
END=${SLURM_JOB_END_TIME:-}
if [ -z "$END" ]; then e=$(squeue -h -j "$ME" -o %e 2>/dev/null); END=$( [ -n "$e" ] && date -d "$e" +%s || echo $(( $(date +%s) + 3600 )) ); fi
echo "worker $ME ($KIND, $SLURM_CPUS_PER_TASK CPUs, $SLURM_JOB_PARTITION) on $(hostname), ends $(date -d @$END '+%F %T')"

# A requeued job keeps its id: claims it holds are from its previous run.
for c in "$Q"/*.claim; do
  [ -f "$c/job" ] || continue
  read -r h _ < "$c/job"
  [ "$h" = "$ME" ] && { rm -rf "$c"; echo "released own claim from before requeue: $(basename "$c" .claim)"; }
done

cur=""; CHILD=""
trap '[ -n "$CHILD" ] && kill "$CHILD" 2>/dev/null; [ -n "$cur" ] && rm -rf "$Q/$cur.claim"; echo "$(date "+%F %T") stopped, released ${cur:-nothing}"; exit 143' TERM INT

stale () {   # stale <task>: the claim's job has ended or is waiting again
  # A claim younger than 5 min is never taken over: sacct still shows a job that has just started as PENDING,
  # and on 2026-12-14 four workers that started in the same second took CAT1 from each other this way.
  # Both sacct and the controller (squeue) must say the job is not running.
  local h s q age
  [ -f "$Q/$1.claim/job" ] || return 1
  read -r h _ < "$Q/$1.claim/job"
  [ "$h" = "$ME" ] && return 1
  age=$(( $(date +%s) - $(stat -c %Y "$Q/$1.claim/job" 2>/dev/null || date +%s) ))
  [ "$age" -lt 300 ] && return 1
  s=$(sacct -n -X -j "$h" -o state 2>/dev/null | head -1 | tr -d ' ') || return 1
  [ -n "$s" ] && [ "$s" != RUNNING ] || return 1
  q=$(squeue -h -j "$h" -o %T 2>/dev/null)
  [ "$q" != RUNNING ] && [ "$q" != COMPLETING ]
}

refresh_end () {   # the time limit can be changed while a job waits or runs; ask the scheduler each round
  local e; e=$(squeue -h -j "$ME" -o %e 2>/dev/null)
  [ -n "$e" ] && [ "$e" != Unknown ] && END=$(date -d "$e" +%s 2>/dev/null || echo "$END")
}
idle=0
while :; do
  refresh_end
  left=$(( (END - $(date +%s)) / 60 ))
  pick=""; open=0; nofit=0
  while IFS='|' read -r name where est deps cmd; do
    case "$name" in ''|'#'*) continue;; esac
    case "$where" in gpu) [ "$KIND" = gpu ] || continue;; cpu) [ "$KIND" = cpu ] || continue;; any) ;; *) continue;; esac
    [ -e "$Q/$name.done" ] || [ -e "$Q/$name.failed" ] && continue
    ready=1; blocked=0
    for d in $deps; do [ -e "$Q/$d.failed" ] && blocked=1; [ -e "$Q/$d.done" ] || ready=0; done
    [ $blocked = 1 ] && continue
    open=1
    [ $ready = 1 ] || continue
    if [ "$KIND" = gpu ]; then m=${est%/*}; else m=${est#*/}; fi
    [ "$m" = - ] && continue
    if [ $((m + 10)) -gt $left ]; then [ -d "$Q/$name.claim" ] || nofit=1; continue; fi
    if [ -d "$Q/$name.claim" ] && stale "$name"; then
      rm -rf "$Q/$name.claim"; echo "$(date '+%F %T') released stale claim of $name"
    fi
    mkdir "$Q/$name.claim" 2>/dev/null || continue
    # the holder writes done/failed before it removes its claim, so a task finished meanwhile shows here
    if [ -e "$Q/$name.done" ] || [ -e "$Q/$name.failed" ]; then rm -rf "$Q/$name.claim"; continue; fi
    echo "$ME $KIND $(hostname) $(date '+%F %T')" > "$Q/$name.claim/job"
    pick="$name"; run="$cmd"; break
  done < "$TASKS"

  if [ -n "$pick" ]; then
    cur=$pick; idle=0
    echo "$(date '+%F %T') START $pick ($left min left): $run"
    bash -c "$run" < /dev/null & CHILD=$!
    wait "$CHILD"; rc=$?; CHILD=""
    echo "$(date '+%F %T') END $pick rc=$rc"
    if [ $rc -eq 0 ]; then echo "$ME $KIND $(hostname) $(date '+%F %T')" > "$Q/$pick.done"
    else echo "$ME $KIND $(hostname) $(date '+%F %T') rc=$rc" > "$Q/$pick.failed"; fi
    rm -rf "$Q/$pick.claim"; cur=""
  elif [ $open = 0 ]; then
    echo "$(date '+%F %T') no task left for a $KIND worker"; exit 0
  elif [ $nofit = 1 ]; then
    echo "$(date '+%F %T') the ready tasks need more than the $left min left; exiting so a new worker takes them"; exit 0
  else
    idle=$((idle + 1))
    [ $idle -ge 45 ] && { echo "$(date '+%F %T') waited 45 min for dependencies; exiting"; exit 0; }
    sleep 60
  fi
done

#!/bin/bash
# Submits the workers for the rerun without the 16-115 degF cut. Run from the repository root on the cluster after
# train.parquet is uploaded and its .ready marker written (the workers also wait for it).
# The workers share the task list cluster/nocut_tasks.txt; see cluster/nocut_worker.sbatch.
#
# Time limits: short limits start at once through backfill; a 6 h GPU or 12 h CPU job waited many hours
# on 2026-12-13 (mit_normal_gpu allows at most 6 h). A worker only starts a task that fits in the time it
# has left, and a task stopped at the limit resumes from its Optuna journal in the next worker.
set -eu
W=paper/analysis/cluster/nocut_worker.sbatch
# two GPUs on the AMF QoS (its per-user limit); %2 keeps two running and starts the next when one ends
KIND=gpu sbatch --parsable --array=1-12%2 -p mit_normal_gpu -A mit_amf_standard_gpu --qos=mit_amf_standard_gpu \
     --gres=gpu:1 -c 16 --mem=64G -t 3:20:00 "$W"
# up to four more GPUs on the preemptable partition (its per-user limit), when they are free
KIND=gpu sbatch --parsable --array=1-8%4 -p mit_preemptable --gres=gpu:1 -c 16 --mem=64G -t 3:20:00 --requeue "$W"
# CPU workers on the preemptable partition; the three longest CPU tasks (LightGBM) need the 12 h ones
KIND=cpu sbatch --parsable --array=1-3 -p mit_preemptable -c 32 --mem=64G -t 12:00:00 --requeue "$W"
KIND=cpu sbatch --parsable --array=1-21 -p mit_preemptable -c 32 --mem=64G -t 4:00:00 --requeue "$W"
# tasks that need 4-5 h on 32 CPUs (LightGBM 1 and 3; M9, M10, M21, M24 when no GPU is free) do not fit
# in a 4 h worker
KIND=cpu sbatch --parsable --array=1-4 -p mit_preemptable -c 32 --mem=64G -t 5:30:00 --requeue "$W"
# four CPU workers on the AMF CPU QoS (half of its 256-CPU limit, leaving room for other jobs)
KIND=cpu sbatch --parsable --array=1-4 -p mit_normal -A mit_amf_standard_cpu --qos=mit_amf_standard_cpu \
     -c 32 --mem=64G -t 4:00:00 "$W"

# 2026-12-14, after the scratch quota filled at 01:13 and the workers were resubmitted: maintenance
# maint_dec14 (05:00-23:00, most GPU nodes) and monthly_maint (15 Dec 00:00-21:00, all nodes) were booked,
# so the GPU workers got -t 2:40:00 (to end before 05:00), every task but CatBoost was made `any`, and four
# more 12 h CPU workers were added for X33, X63, X33_98 and S_seed (about 6-8 h each on CPU).

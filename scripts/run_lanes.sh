#!/usr/bin/env bash
# Run run_lectures on CUDA_LANES GPU lanes plus CPU_LANES CPU lanes at once.
# Each lane takes its own --shard of the lectures and runs them in order.
# Extra args go to every lane, e.g. `bash scripts/run_lanes.sh --no-summary`.
# Lane counts can be overridden in .env or the environment.
set -euo pipefail
cd "$(dirname "$0")/.."
set -a; source .env; set +a
export PYTHONIOENCODING=utf-8
# Lanes use at most MAX_CPU_PCT of the logical cores: this shell is pinned to
# that share and every lane (and its ffmpeg) inherits the mask. 80 leaves room
# for other apps so the machine stays under 95% (85 still peaked at 95.5%).
# Git Bash only.
MAX_CPU_PCT=${MAX_CPU_PCT:-80}
if [[ -r /proc/$$/winpid ]]; then
  cores=$(($(nproc) * MAX_CPU_PCT / 100))
  powershell -NoProfile -c "(Get-Process -Id $(cat /proc/$$/winpid)).ProcessorAffinity = $(((1 << cores) - 1))"
fi
PY=${PY:-.venv-cuda/Scripts/python.exe}
# Defaults measured 2026-11-26 on an RTX 5060 8 GB, 24 threads, SenseVoice:
# 3+3 pins the CPU near 100%; each CUDA lane holds about 2 GB of VRAM, so
# a 4th does not fit. Retune on other hardware.
CUDA_LANES=${CUDA_LANES:-3}
CPU_LANES=${CPU_LANES:-3}
N=$((CUDA_LANES + CPU_LANES))
mkdir -p temp/run
for ((i = 0; i < N; i++)); do
  if ((i < CUDA_LANES)); then p=cuda; else p=cpu; fi
  ASR_PROVIDER=$p "$PY" -u -m scripts.run_lectures --shard "$i/$N" "$@" \
    > "temp/run/lane-$i-$p.log" 2>&1 &
  sleep 20  # stagger logins and model loads
done
wait

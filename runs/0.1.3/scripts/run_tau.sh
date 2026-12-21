#!/usr/bin/env bash
# τ-bench (sierra-research/tau-bench): guarded then bare. Hard stop 03:00.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VENDOR="$ROOT/vendors/tau-bench"
OUT="$ROOT/results/set2/tau"
LOG="$ROOT/logs/tau.log"
mkdir -p "$OUT" "$ROOT/logs"

MODEL="${TAU_MODEL:-alibaba/deepseek-v4.1-flash-1017}"
NUM_TASKS="${TAU_NUM_TASKS:-5}"
ENV_NAME="${TAU_ENV:-airline}"
DEADLINE_H=3
DEADLINE_M=0

KEY="$(python3 - <<'PY'
from pathlib import Path
for line in Path("/home/a/dockerfiles/litellm-vi/.env").read_text().splitlines():
    if line.startswith("LITELLM_MASTER_KEY="):
        print(line.split("=",1)[1].strip().strip("'\""))
        break
PY
)"

deadline_hit() {
  local h m
  h=$(date +%H); m=$(date +%M)
  (( 10#$h > DEADLINE_H || (10#$h == DEADLINE_H && 10#$m >= DEADLINE_M) ))
}

cd "$VENDOR"
uv venv .venv >>"$LOG" 2>&1 || true
# shellcheck disable=SC1091
source .venv/bin/activate
uv pip install -e . 'litellm>=1.40' openai >>"$LOG" 2>&1

run_one() {
  local mode="$1" base="$2"
  if deadline_hit; then
    echo "STOP deadline before $mode" | tee -a "$LOG"
    return 2
  fi
  echo "=== tau $mode base=$base $(date -Is) ===" | tee -a "$LOG"
  export OPENAI_API_KEY="$KEY"
  export OPENAI_BASE_URL="$base"
  export OPENAI_API_BASE="$base"
  # Entry point is vendors/tau-bench/run.py (package tau_bench.run has no __main__).
  set +e
  python run.py \
    --env "$ENV_NAME" \
    --model-provider openai \
    --model "$MODEL" \
    --user-model-provider openai \
    --user-model "$MODEL" \
    --agent-strategy tool-calling \
    --max-concurrency 2 \
    --end-index "$NUM_TASKS" \
    --num-trials 1 \
    --log-dir "$OUT/${mode}_logs" \
    >"$OUT/${mode}.stdout.txt" 2>>"$LOG"
  local rc=$?
  set -e
  # Summarize rewards from checkpoint JSON written into log-dir
  python3 - <<PY >>"$LOG" 2>&1 || true
import json, glob
from pathlib import Path
from statistics import mean
d = Path("$OUT/${mode}_logs")
files = sorted(d.glob("*.json")) if d.exists() else []
rewards = []
for f in files:
    try:
        data = json.loads(f.read_text())
        if isinstance(data, list):
            rewards.extend([float(x.get("reward", 0)) for x in data if isinstance(x, dict)])
    except Exception as e:
        print("parse", f, e)
summary = {
  "mode": "$mode",
  "n": len(rewards),
  "mean_reward": (mean(rewards) if rewards else None),
  "pass_rate": (sum(1 for r in rewards if r >= 1 - 1e-6) / len(rewards) if rewards else None),
  "rewards": rewards,
  "ckpt_files": [str(f) for f in files],
}
Path("$OUT/${mode}_summary.json").write_text(json.dumps(summary, indent=2) + "\n")
print(json.dumps(summary))
PY
  echo "tau $mode exit=$rc" | tee -a "$LOG"
  return $rc
}

: >"$LOG"
run_one guarded "http://litellm.localhost/v1" || true
if ! deadline_hit; then
  run_one bare "http://127.0.0.1:4000/v1" || true
else
  echo "SKIP bare — deadline" | tee -a "$LOG"
fi

python3 - <<PY
import json
from pathlib import Path
from datetime import datetime
meta = {
  "finished_local": datetime.now().isoformat(timespec="seconds"),
  "model": "$MODEL",
  "env": "$ENV_NAME",
  "num_tasks": int("$NUM_TASKS"),
  "guardrails_image": "ghcr.io/cloud-ru-tech/guardrails-llm-filter:0.1.3",
}
Path("$OUT/meta.json").write_text(json.dumps(meta, indent=2)+"\n")
print(json.dumps(meta, indent=2))
PY
echo DONE_TAU

#!/usr/bin/env bash
# τ²-bench: guarded then bare. Hard stop before 03:00 local.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VENDOR="$ROOT/vendors/tau2-bench"
OUT="$ROOT/results/set2/tau2"
LOG="$ROOT/logs/tau2.log"
mkdir -p "$OUT" "$ROOT/logs"

MODEL="${TAU2_MODEL:-alibaba/deepseek-v4.1-flash-1017}"
NUM_TASKS="${TAU2_NUM_TASKS:-5}"
DOMAIN="${TAU2_DOMAIN:-airline}"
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

LLM_ARGS_GUARDED=$(python3 - <<PY
import json
print(json.dumps({
  "api_base": "http://litellm.localhost/v1",
  "api_key": """$KEY""",
  "temperature": 0.0,
}))
PY
)
LLM_ARGS_BARE=$(python3 - <<PY
import json
print(json.dumps({
  "api_base": "http://127.0.0.1:4000/v1",
  "api_key": """$KEY""",
  "temperature": 0.0,
}))
PY
)

cd "$VENDOR"
# install once
uv sync --frozen 2>>"$LOG" || uv sync 2>>"$LOG"

run_one() {
  local mode="$1" args="$2" save="$3"
  if deadline_hit; then
    echo "STOP deadline before $mode" | tee -a "$LOG"
    return 2
  fi
  echo "=== tau2 $mode $(date -Is) ===" | tee -a "$LOG"
  # Prefer openai/ prefix for LiteLLM OpenAI-compatible
  set +e
  uv run tau2 run \
    --domain "$DOMAIN" \
    --num-trials 1 \
    --num-tasks "$NUM_TASKS" \
    --agent-llm "openai/${MODEL}" \
    --agent-llm-args "$args" \
    --user-llm "openai/${MODEL}" \
    --user-llm-args "$args" \
    --save-to "$save" \
    >>"$LOG" 2>&1
  local rc=$?
  set -e
  echo "tau2 $mode exit=$rc" | tee -a "$LOG"
  return $rc
}

run_one guarded "$LLM_ARGS_GUARDED" "$OUT/guarded" || true
if ! deadline_hit; then
  run_one bare "$LLM_ARGS_BARE" "$OUT/bare" || true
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
  "domain": "$DOMAIN",
  "num_tasks": int("$NUM_TASKS"),
  "guardrails_image": "ghcr.io/cloud-ru-tech/guardrails-llm-filter:0.1.3",
}
Path("$OUT/meta.json").write_text(json.dumps(meta, indent=2)+"\n")
print(json.dumps(meta, indent=2))
PY
echo DONE_TAU2

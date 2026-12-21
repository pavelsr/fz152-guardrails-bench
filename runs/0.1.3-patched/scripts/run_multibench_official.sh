#!/usr/bin/env bash
# Official MULTIBENCH harness from cloud-ru-tech/guardrails-llm-filter.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VENDOR="$ROOT/vendors/guardrails-llm-filter"
OUT="$ROOT/results/set1/multibench_official"
mkdir -p "$OUT" "$ROOT/logs"
N="${FZ152_SAMPLE_N:-2000}"
export GUARDRAILS_SCAN_URL="${GUARDRAILS_SCAN_URL:-http://127.0.0.1:9080/v1/scan}"

# multibench.py hardcodes localhost:9080 — ensure that matches
cd "$VENDOR"
START=$(date -u +%Y-%m-%dT%H:%M:%SZ)
{
  echo "started_utc=$START"
  echo "sample_n=$N"
  echo "scan_url=$GUARDRAILS_SCAN_URL"
  echo "commit=$(git rev-parse HEAD)"
  uv run --with datasets python3 tests/benchmarks/pii_recall/multibench.py "$N"
} 2>&1 | tee "$ROOT/logs/multibench_official.log"
END=$(date -u +%Y-%m-%dT%H:%M:%SZ)
cp -a "$ROOT/logs/multibench_official.log" "$OUT/stdout.log"
cat >"$OUT/meta.json" <<EOF
{"started_utc":"$START","finished_utc":"$END","sample_n":$N,"commit":"$(git rev-parse HEAD)","image":"ghcr.io/cloud-ru-tech/guardrails-llm-filter:0.1.3"}
EOF
echo "DONE multibench official → $OUT"

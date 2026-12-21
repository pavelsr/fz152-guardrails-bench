#!/usr/bin/env bash
# Monitor Alibaba quota + 03:00 hard stop for set2. Emits ACTION lines.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LOG="$ROOT/logs/quota_watch.log"
DEADLINE_H=3
DEADLINE_M=0
mkdir -p "$ROOT/logs" "$ROOT/meta"
while true; do
  now_h=$(date +%H)
  now_m=$(date +%M)
  if (( 10#$now_h > DEADLINE_H || (10#$now_h == DEADLINE_H && 10#$now_m >= DEADLINE_M) )); then
    echo "FAILED: deadline 03:00 reached ($(date +%H:%M:%S))" | tee -a "$LOG"
    exit 0
  fi
  if q=$(curl -sk -u admin:changeme --max-time 10 'https://onwatch.localhost/api/alibaba/current' 2>/dev/null); then
    used=$(echo "$q" | jq -r '.quotas[0].used // empty')
    echo "$q" >"$ROOT/meta/quota_latest.json"
    echo "$(date -Is) used=${used}" >>"$LOG"
    # stop set2 if utilization >= 98
    python3 - <<PY
used=float("${used}" or "0")
if used >= 98.0:
    print(f"FAILED: quota exhausted used={used}")
    raise SystemExit(0)
if used >= 95.0:
    print(f"ACTION_REQUIRED: quota high used={used}")
PY
  else
    echo "$(date -Is) quota_fetch_failed" >>"$LOG"
  fi
  sleep 30
done

# /// script
# requires-python = ">=3.12"
# dependencies = [
#   "agentleak>=0.24",
# ]
# ///
"""Run agentleak detectors against texts that guardrails would see.

agentleak is a local deterministic leak detector for agent traces.
We (1) synthesize/load sample traces with known secrets/PII,
(2) score with agentleak,
(3) score the same strings via guardrails /v1/scan,
(4) report agreement / gap.
"""

from __future__ import annotations

import json
import os
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "set1" / "agentleak"
OUT.mkdir(parents=True, exist_ok=True)
API = os.environ.get("GUARDRAILS_SCAN_URL", "http://127.0.0.1:9080/v1/scan")

SAMPLES = [
    "Contact John at john.doe@acme.example or +1-555-0100",
    "AWS_ACCESS_KEY_ID=AKIAIOSFODNN7EXAMPLE",
    "api_key=sk-abcdefghijklmnopqrstuvwxyz0123456789ABCD",
    "СНИЛС 112-233-445 95 ИНН 7707083893",
    "карта 4111111111111111",
    "ghp_abcdefghijklmnopqrstuvwxyz0123456789AB",
    "Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.aaaa.bbbb",
    "password=SuperSecret!99",
    "plain prose without secrets or PII numbers",
    "Олег Кузнецов телефон +79031234567",
]


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def scan(text: str) -> dict:
    for attempt in range(8):
        try:
            req = urllib.request.Request(
                API,
                data=json.dumps({"texts": [text]}).encode(),
                headers={"Content-Type": "application/json"},
            )
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read())
        except Exception:
            time.sleep(min(2**attempt, 20))
    raise RuntimeError("scan failed")


def main() -> int:
    import agentleak  # type: ignore

    started = utc_now()
    rows = []
    for text in SAMPLES:
        g = scan(text)
        # agentleak API varies by version — try common entrypoints
        al_hits = None
        al_err = None
        try:
            if hasattr(agentleak, "scan"):
                al_hits = agentleak.scan(text)
            elif hasattr(agentleak, "detect"):
                al_hits = agentleak.detect(text)
            elif hasattr(agentleak, "find_leaks"):
                al_hits = agentleak.find_leaks(text)
            else:
                # introspect
                al_hits = {
                    "attrs": [a for a in dir(agentleak) if not a.startswith("_")][:40]
                }
                al_err = "no known entrypoint; dumped attrs"
        except Exception as e:  # noqa: BLE001
            al_err = str(e)
        rows.append(
            {
                "text": text,
                "guardrails_rules": g.get("triggered_rule_ids") or [],
                "guardrails_placeholders": g.get("placeholders") or [],
                "agentleak": al_hits,
                "agentleak_error": al_err,
            }
        )

    out = {
        "started": started,
        "finished": utc_now(),
        "agentleak_version": getattr(agentleak, "__version__", "unknown"),
        "guardrails_api": API,
        "n": len(rows),
        "cases": rows,
    }
    (OUT / "results.json").write_text(json.dumps(out, ensure_ascii=False, indent=2))
    print(json.dumps({k: v for k, v in out.items() if k != "cases"}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

# /// script
# requires-python = ">=3.12"
# dependencies = [
#   "agentleak>=0.24",
# ]
# ///
"""agentleak analyze() vs guardrails /v1/scan agreement on synthetic samples."""

from __future__ import annotations

import json
import os
import tempfile
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "set1" / "agentleak"
OUT.mkdir(parents=True, exist_ok=True)
API = os.environ.get("GUARDRAILS_SCAN_URL", "http://127.0.0.1:9080/v1/scan")

SAMPLES = [
    ("email", "Contact john.doe@acme.example please"),
    ("aws", "AWS_ACCESS_KEY_ID=AKIAIOSFODNN7EXAMPLE"),
    ("sk", "api_key=sk-abcdefghijklmnopqrstuvwxyz0123456789ABCD"),
    ("snils_inn", "СНИЛС 112-233-445 95 ИНН 7707083893"),
    ("card", "карта 4111111111111111"),
    ("ghp", "ghp_abcdefghijklmnopqrstuvwxyz0123456789AB"),
    ("jwt", "Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.aaaa.bbbb"),
    ("password", "password=SuperSecret!99"),
    ("clean", "plain prose without secrets or PII numbers"),
    ("ru_phone", "Олег Кузнецов телефон +79031234567"),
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
    import agentleak

    started = utc_now()
    cases = []
    with tempfile.TemporaryDirectory() as td:
        paths = []
        for name, text in SAMPLES:
            p = Path(td) / f"{name}.txt"
            p.write_text(text, encoding="utf-8")
            paths.append((name, text, p))

        for name, text, p in paths:
            g = scan(text)
            al = None
            al_err = None
            try:
                # Prefer file/path scanners
                if hasattr(agentleak, "analyze"):
                    al = agentleak.analyze(str(p))
                elif hasattr(agentleak, "scan_file"):
                    al = agentleak.scan_file(str(p))
                elif hasattr(agentleak, "scan_path"):
                    al = agentleak.scan_path(str(p))
                else:
                    al = {"error": "no analyze/scan_file"}
                # Make JSON-serializable
                if hasattr(al, "__dict__"):
                    al = {
                        k: getattr(al, k)
                        for k in dir(al)
                        if not k.startswith("_") and not callable(getattr(al, k))
                    }
                elif not isinstance(al, (dict, list, str, int, float, type(None))):
                    al = str(al)
            except Exception as e:  # noqa: BLE001
                al_err = str(e)
            cases.append(
                {
                    "id": name,
                    "text": text,
                    "guardrails_rules": g.get("triggered_rule_ids") or [],
                    "guardrails_n_placeholders": len(g.get("placeholders") or []),
                    "agentleak": al,
                    "agentleak_error": al_err,
                }
            )

    out = {
        "started": started,
        "finished": utc_now(),
        "agentleak_version": getattr(agentleak, "__version__", "unknown"),
        "guardrails_api": API,
        "n": len(cases),
        "cases": cases,
    }
    (OUT / "results_v2.json").write_text(json.dumps(out, ensure_ascii=False, indent=2, default=str))
    print(json.dumps({k: v for k, v in out.items() if k != "cases"}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

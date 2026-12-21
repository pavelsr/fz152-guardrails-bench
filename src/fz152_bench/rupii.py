from __future__ import annotations

import json
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from fz152_bench.paths import vendors_dir

HF_IDS = (
    "metrika-labs/ru-pii",
    "metrika-labs/ru_pii",
    "metrika-labs/russian-pii",
)


def _hf_status(dataset_id: str) -> dict[str, Any]:
    url = f"https://huggingface.co/api/datasets/{dataset_id}"
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            body = resp.read().decode("utf-8", errors="replace")
            return {"id": dataset_id, "http_status": resp.status, "body_prefix": body[:200]}
    except urllib.error.HTTPError as exc:
        return {"id": dataset_id, "http_status": exc.code, "body_prefix": exc.read().decode("utf-8", errors="replace")[:200]}
    except Exception as exc:  # noqa: BLE001
        return {"id": dataset_id, "error": str(exc)}


def _vendor_eval_rows(root: Path) -> list[str]:
    found: list[str] = []
    if not root.exists():
        return found
    for path in root.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in {".json", ".jsonl", ".csv"}:
            continue
        if any(part in {".git", "media"} for part in path.parts):
            continue
        found.append(str(path.relative_to(root)))
    return found


def run_rupii_skip() -> dict[str, Any]:
    vendor = vendors_dir() / "ru-pii"
    vendor_files = sorted(str(path.relative_to(vendor)) for path in vendor.rglob("*") if path.is_file() and ".git" not in path.parts) if vendor.exists() else []
    eval_rows = _vendor_eval_rows(vendor)
    hf = [_hf_status(dataset_id) for dataset_id in HF_IDS]
    available = [item for item in hf if item.get("http_status") == 200]
    if available or eval_rows:
        raise RuntimeError(
            "ru-pii eval data appeared; refusing to record a skip without scoring: "
            + json.dumps({"hf": available, "eval_rows": eval_rows}, ensure_ascii=False)
        )
    return {
        "status": "verified_skip",
        "reason": "no public eval set and vendor tree has no eval rows",
        "hf_checks": hf,
        "vendor_dir": str(vendor),
        "vendor_files": vendor_files,
        "vendor_eval_rows": eval_rows,
        "score": None,
    }

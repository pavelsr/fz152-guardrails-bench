# /// script
# requires-python = ">=3.12"
# dependencies = [
#   "urllib3>=2.0",
# ]
# ///
"""Shared client for guardrails-llm-filter POST /v1/scan with retries."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from typing import Any


DEFAULT_SCAN_URL = "http://127.0.0.1:9080/v1/scan"


def scan_text(
    text: str,
    *,
    url: str = DEFAULT_SCAN_URL,
    timeout: float = 30.0,
    retries: int = 8,
    backoff: float = 2.0,
) -> dict[str, Any]:
    """Call /v1/scan. Retries transport errors (network ≤2 min disconnects)."""
    body = json.dumps({"text": text}).encode("utf-8")
    last: Exception | None = None
    for attempt in range(retries):
        req = urllib.request.Request(
            url,
            data=body,
            method="POST",
            headers={"Content-Type": "application/json", "Accept": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except (TimeoutError, urllib.error.URLError, ConnectionError, OSError) as e:
            last = e
            time.sleep(min(backoff * (2**attempt), 30.0))
        except urllib.error.HTTPError as e:
            # 5xx: retry; 4xx: fail
            if 500 <= e.code < 600:
                last = e
                time.sleep(min(backoff * (2**attempt), 30.0))
                continue
            raise
    raise RuntimeError(f"/v1/scan failed after {retries} tries: {last}") from last


def masked_text(resp: dict[str, Any]) -> str:
    mt = resp.get("masked_texts") or resp.get("masked_text") or []
    if isinstance(mt, list):
        return mt[0] if mt else ""
    return str(mt)


def placeholder_spans(resp: dict[str, Any], original: str) -> list[tuple[int, int, str]]:
    """Best-effort: map placeholders back to original offsets via `placeholders`."""
    spans: list[tuple[int, int, str]] = []
    for p in resp.get("placeholders") or []:
        orig = p.get("original") or ""
        if not orig:
            continue
        start = original.find(orig)
        if start < 0:
            continue
        spans.append((start, start + len(orig), p.get("rule_id") or "UNKNOWN"))
    return spans

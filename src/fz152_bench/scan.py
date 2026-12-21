from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from typing import Any


class ScanError(RuntimeError):
    """Scan API request failed."""


def scan_texts(
    texts: list[str],
    *,
    url: str,
    timeout: float = 60.0,
    retries: int = 8,
) -> dict[str, Any]:
    body = json.dumps({"texts": texts}).encode("utf-8")
    last: Exception | None = None
    attempts = max(retries, 1)
    for attempt in range(attempts):
        req = urllib.request.Request(
            url,
            data=body,
            method="POST",
            headers={"Content-Type": "application/json", "Accept": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if 400 <= exc.code < 500:
                raise ScanError(f"scan HTTP {exc.code}") from exc
            last = exc
        except (TimeoutError, urllib.error.URLError, ConnectionError, OSError) as exc:
            last = exc
        if attempt + 1 < attempts:
            time.sleep(min(2**attempt, 20))
    raise ScanError(f"scan failed after {attempts} tries: {last}") from last


def scan_text(text: str, *, url: str, retries: int = 8) -> dict[str, Any]:
    return scan_texts([text], url=url, retries=retries)


def masked_text(response: dict[str, Any], fallback: str) -> str:
    masked = response.get("masked_texts") or response.get("masked_text") or []
    if isinstance(masked, list):
        return str(masked[0]) if masked else fallback
    return str(masked)

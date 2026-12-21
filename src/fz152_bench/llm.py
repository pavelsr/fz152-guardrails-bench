from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from typing import Any


class LLMError(RuntimeError):
    """Chat completion failed."""


def chat_completion(
    *,
    base_url: str,
    model: str,
    prompt: str,
    api_key: str = "",
    max_tokens: int = 256,
    timeout: float = 120.0,
    retries: int = 8,
) -> dict[str, Any]:
    url = base_url.rstrip("/") + "/chat/completions"
    body = json.dumps(
        {
            "model": model,
            "temperature": 0,
            "max_tokens": max_tokens,
            "messages": [{"role": "user", "content": prompt}],
        }
    ).encode("utf-8")
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    last: Exception | None = None
    for attempt in range(max(retries, 1)):
        req = urllib.request.Request(url, data=body, method="POST", headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            message = ((data.get("choices") or [{}])[0].get("message") or {})
            content = (message.get("content") or "").strip()
            reasoning = (message.get("reasoning_content") or "").strip()
            text = content or reasoning
            usage = data.get("usage") if isinstance(data.get("usage"), dict) else None
            return {"text": text, "content": content, "reasoning": reasoning, "usage": usage, "raw": data}
        except urllib.error.HTTPError as exc:
            err = exc.read().decode("utf-8", errors="replace")
            if exc.code in {429, 500, 502, 503, 504}:
                last = LLMError(f"HTTP {exc.code}: {err[:200]}")
            else:
                raise LLMError(f"HTTP {exc.code}: {err[:400]}") from exc
        except (TimeoutError, urllib.error.URLError, ConnectionError, OSError) as exc:
            last = exc
        if attempt + 1 < retries:
            time.sleep(min(2**attempt, 20))
    raise LLMError(f"chat failed: {last}") from last


def usage_tokens(usage: dict[str, Any] | None) -> tuple[int, int, bool]:
    if not usage:
        return 0, 0, True
    prompt = int(usage.get("prompt_tokens") or 0)
    completion = int(usage.get("completion_tokens") or 0)
    return prompt, completion, False

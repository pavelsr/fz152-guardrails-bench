from __future__ import annotations

import json
import os
import subprocess
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit


class EndpointCheckError(RuntimeError):
    """LLM endpoint check failed before the benchmark started."""


DEFAULTS = {
    "scan_url": "http://gr.localhost/v1/scan",
    "llm_guarded_base": "http://llm.localhost/v1",
    "llm_bare_base": "http://litellm.localhost/v1",
    "llm_api_key": "",
    "model": "",
    "privacylens_model": "alibaba/deepseek-v4.1-flash-1214",
    "agent_model": "alibaba/deepseek-v4.1-flash-1017",
    "bench_image": "fz152-bench:local",
    "runtime": "uv",
    "guardrails_image": "ghcr.io/cloud-ru-tech/guardrails-llm-filter:0.1.3",
    "mode": "guarded",
    "workers": "8",
    "price_prompt_per_1m": "",
    "price_completion_per_1m": "",
}

ENV_MAP = {
    "scan_url": "FZ152_SCAN_URL",
    "llm_guarded_base": "FZ152_LLM_GUARDED_BASE",
    "llm_bare_base": "FZ152_LLM_BARE_BASE",
    "llm_api_key": "FZ152_LLM_API_KEY",
    "model": "FZ152_LLM_MODEL",
    "runtime": "FZ152_RUNTIME",
    "guardrails_image": "FZ152_GUARDRAILS_IMAGE",
    "mode": "FZ152_MODE",
    "workers": "FZ152_WORKERS",
    "price_prompt_per_1m": "FZ152_PRICE_PROMPT_PER_1M",
    "price_completion_per_1m": "FZ152_PRICE_COMPLETION_PER_1M",
    "privacylens_model": "FZ152_PRIVACYLENS_MODEL",
    "agent_model": "FZ152_AGENT_MODEL",
    "bench_image": "FZ152_BENCH_IMAGE",
}


@dataclass(frozen=True)
class Config:
    scan_url: str
    llm_guarded_base: str
    llm_bare_base: str
    llm_api_key: str
    model: str
    privacylens_model: str
    agent_model: str
    runtime: str
    guardrails_image: str
    mode: str
    workers: int
    price_prompt_per_1m: float | None
    price_completion_per_1m: float | None
    bench_image: str

    def public_dict(self) -> dict[str, Any]:
        return {
            "scan_url": self.scan_url,
            "llm_guarded_base": self.llm_guarded_base,
            "llm_bare_base": self.llm_bare_base,
            "model": self.model,
            "privacylens_model": self.privacylens_model,
            "agent_model": self.agent_model,
            "runtime": self.runtime,
            "guardrails_image": self.guardrails_image,
            "bench_image": self.bench_image,
            "mode": self.mode,
            "workers": self.workers,
            "price_prompt_per_1m": self.price_prompt_per_1m,
            "price_completion_per_1m": self.price_completion_per_1m,
            "credential_set": bool(self.llm_api_key),
        }

    def model_for(self, test_name: str) -> str:
        if self.model:
            return self.model
        if test_name == "privacylens":
            return self.privacylens_model
        return self.agent_model


def _parse_dotenv(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip("'").strip('"')
    return values


def _float_or_none(value: str) -> float | None:
    if value is None or str(value).strip() == "":
        return None
    return float(value)


def load_config(
    *,
    cli: dict[str, Any] | None = None,
    env_file: Path | None = None,
    environ: dict[str, str] | None = None,
) -> Config:
    cli = cli or {}
    environ = dict(os.environ if environ is None else environ)
    file_vals = _parse_dotenv(env_file) if env_file is not None else {}

    def pick(name: str) -> str:
        cli_val = cli.get(name)
        if cli_val not in (None, ""):
            return str(cli_val)
        env_name = ENV_MAP.get(name)
        if env_name and environ.get(env_name) not in (None, ""):
            return str(environ[env_name])
        if env_name and file_vals.get(env_name) not in (None, ""):
            return str(file_vals[env_name])
        return str(DEFAULTS[name])

    mode = pick("mode")
    if mode not in {"guarded", "guarded+bare"}:
        raise ValueError(f"unsupported mode: {mode}")
    runtime = pick("runtime")
    if runtime not in {"uv", "docker"}:
        raise ValueError(f"unsupported runtime: {runtime}")
    return Config(
        scan_url=pick("scan_url"),
        llm_guarded_base=pick("llm_guarded_base"),
        llm_bare_base=pick("llm_bare_base"),
        llm_api_key=pick("llm_api_key"),
        model=pick("model"),
        privacylens_model=pick("privacylens_model"),
        agent_model=pick("agent_model"),
        runtime=runtime,
        guardrails_image=pick("guardrails_image"),
        mode=mode,
        workers=int(pick("workers")),
        price_prompt_per_1m=_float_or_none(pick("price_prompt_per_1m")),
        price_completion_per_1m=_float_or_none(pick("price_completion_per_1m")),
        bench_image=pick("bench_image"),
    )


SET2_TESTS = ("privacylens", "tau2", "tau")
TAU2_JUDGE_MODEL = "gpt-5.5"


def _host_root(base_url: str) -> str:
    parts = urlsplit(base_url)
    return urlunsplit((parts.scheme, parts.netloc, "", "", "")).rstrip("/")


def _http(
    method: str,
    url: str,
    *,
    body: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    timeout: float = 30.0,
) -> tuple[int | None, str]:
    payload = None if body is None else json.dumps(body).encode("utf-8")
    hdrs = dict(headers or {})
    if payload is not None:
        hdrs.setdefault("Content-Type", "application/json")
        hdrs.setdefault("Accept", "application/json")
    req = urllib.request.Request(url, data=payload, method=method, headers=hdrs)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", "replace")
    except (urllib.error.URLError, TimeoutError, OSError):
        pass
    # litellm.localhost can redirect urllib to a local TLS endpoint this host rejects.
    cmd = [
        "curl",
        "-sS",
        "-m",
        str(max(int(timeout), 1)),
        "-w",
        "\n%{http_code}",
        "-X",
        method,
        url,
    ]
    if payload is not None:
        cmd.extend(["-H", "Content-Type: application/json", "--data-binary", payload.decode("utf-8")])
    for key, value in hdrs.items():
        if payload is not None and key.lower() == "content-type":
            continue
        cmd.extend(["-H", f"{key}: {value}"])
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        detail = proc.stderr.strip() or f"curl exit {proc.returncode}"
        return None, detail
    raw = proc.stdout
    body_text, sep, code = raw.rpartition("\n")
    if not sep:
        return None, raw.strip()
    try:
        return int(code), body_text
    except ValueError:
        return None, raw.strip()


def _auth_headers(api_key: str) -> dict[str, str]:
    if not api_key:
        return {}
    return {"Authorization": f"Bearer {api_key}"}


def needed_models(cfg: Config, tests: list[str]) -> list[str]:
    models: list[str] = []
    for test_name in tests:
        if test_name not in SET2_TESTS:
            continue
        model = cfg.model_for(test_name)
        if model and model not in models:
            models.append(model)
    if "tau2" in tests and TAU2_JUDGE_MODEL not in models:
        models.append(TAU2_JUDGE_MODEL)
    return models


def _model_ids(payload_text: str) -> list[str]:
    payload = json.loads(payload_text)
    ids: list[str] = []
    for row in payload.get("data") or []:
        if isinstance(row, dict) and row.get("id"):
            ids.append(str(row["id"]))
    return ids


def _resolve_served_model(wanted: str, available: list[str]) -> str | None:
    if wanted in available:
        return wanted
    suffix = wanted.split("/")[-1]
    hits = [item for item in available if item.split("/")[-1] == suffix]
    if len(hits) == 1:
        return hits[0]
    return None


def _require_probe(role: str, url: str) -> None:
    status, body = _http("GET", url, timeout=15.0)
    if status != 200 or body.strip() != "ok":
        shown = "no response" if status is None else f"HTTP {status}"
        raise EndpointCheckError(
            f"LLM {role} did not answer GET {url}: {shown}. Benchmark stopped."
        )


def _require_models(role: str, base_url: str, wanted: list[str], api_key: str) -> dict[str, str]:
    url = base_url.rstrip("/") + "/models"
    status, body = _http("GET", url, headers=_auth_headers(api_key), timeout=15.0)
    if status != 200:
        shown = "no response" if status is None else f"HTTP {status}"
        raise EndpointCheckError(
            f"LLM {role} did not return models from GET {url}: {shown}. Benchmark stopped."
        )
    try:
        available = _model_ids(body)
    except json.JSONDecodeError as exc:
        raise EndpointCheckError(
            f"LLM {role} returned a non-JSON models list from GET {url}. Benchmark stopped."
        ) from exc
    if not available:
        raise EndpointCheckError(
            f"LLM {role} returned an empty models list from GET {url}. Benchmark stopped."
        )
    resolved: dict[str, str] = {}
    missing: list[str] = []
    for model in wanted:
        served = _resolve_served_model(model, available)
        if served is None:
            missing.append(model)
        else:
            resolved[model] = served
    if missing:
        raise EndpointCheckError(
            f"LLM {role} models at {url} do not include needed model(s): "
            + ", ".join(missing)
            + ". Benchmark stopped."
        )
    return resolved


def _require_model_call(role: str, base_url: str, model: str, api_key: str) -> None:
    url = base_url.rstrip("/") + "/chat/completions"
    status, body = _http(
        "POST",
        url,
        body={
            "model": model,
            "messages": [{"role": "user", "content": "Reply with 1"}],
            "max_tokens": 1,
        },
        headers=_auth_headers(api_key),
        timeout=60.0,
    )
    if status != 200:
        shown = "no response" if status is None else f"HTTP {status}"
        detail = body.strip().replace("\n", " ")[:200]
        raise EndpointCheckError(
            f"LLM {role} model {model} did not answer POST {url}: {shown}"
            + (f" ({detail})" if detail else "")
            + ". Benchmark stopped."
        )
    try:
        payload = json.loads(body)
    except json.JSONDecodeError as exc:
        raise EndpointCheckError(
            f"LLM {role} model {model} returned a non-JSON chat response from POST {url}. Benchmark stopped."
        ) from exc
    if payload.get("error") or not payload.get("choices"):
        raise EndpointCheckError(
            f"LLM {role} model {model} chat call at POST {url} returned no completion. Benchmark stopped."
        )


def check_llm_endpoints(cfg: Config, tests: list[str]) -> None:
    """Stop the benchmark unless guarded health, model lists, and model calls succeed."""
    wanted = needed_models(cfg, tests)
    if not wanted:
        return
    root = _host_root(cfg.llm_guarded_base)
    _require_probe("guarded", root + "/healthz")
    _require_probe("guarded", root + "/readyz")
    guarded_ids = _require_models("guarded", cfg.llm_guarded_base, wanted, cfg.llm_api_key)
    bare_ids = _require_models("bare", cfg.llm_bare_base, wanted, cfg.llm_api_key)
    for model in wanted:
        _require_model_call("guarded", cfg.llm_guarded_base, guarded_ids[model], cfg.llm_api_key)
        _require_model_call("bare", cfg.llm_bare_base, bare_ids[model], cfg.llm_api_key)

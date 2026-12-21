from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
from pathlib import Path
from statistics import mean
from typing import Any

from fz152_bench.paths import vendors_dir
from fz152_bench.vendors import apply_tau_patch


def _tau_python() -> Path:
    vendor = vendors_dir() / "tau-bench"
    py = vendor / ".venv" / "bin" / "python"
    if py.exists():
        return py
    subprocess.run(["uv", "venv", str(vendor / ".venv"), "--python", "3.12"], check=True)
    subprocess.run(
        ["uv", "pip", "install", "--python", str(py), "-e", str(vendor), "litellm", "openai"],
        check=True,
    )
    return py


def _collect_usage(payload: Any) -> tuple[int, int, int, int]:
    prompt = completion = requests = missing = 0

    def walk(node: Any) -> None:
        nonlocal prompt, completion, requests, missing
        if isinstance(node, dict):
            usage = node.get("usage")
            if isinstance(usage, dict) and ("prompt_tokens" in usage or "completion_tokens" in usage):
                requests += 1
                if usage.get("prompt_tokens") is None and usage.get("completion_tokens") is None:
                    missing += 1
                else:
                    prompt += int(usage.get("prompt_tokens") or 0)
                    completion += int(usage.get("completion_tokens") or 0)
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(payload)
    return prompt, completion, requests, missing


_USAGE_LOCK = threading.Lock()
_TAU_COMPLETION_MODULES = (
    "tau_bench.agents.tool_calling_agent",
    "tau_bench.agents.chat_react_agent",
    "tau_bench.agents.few_shot_agent",
    "tau_bench.envs.user",
)


def _usage_payload(response: Any) -> dict[str, Any] | None:
    usage = getattr(response, "usage", None)
    if usage is None and isinstance(response, dict):
        usage = response.get("usage")
    if usage is None:
        return None
    if isinstance(usage, dict):
        return {
            "prompt_tokens": usage.get("prompt_tokens"),
            "completion_tokens": usage.get("completion_tokens"),
        }
    return {
        "prompt_tokens": getattr(usage, "prompt_tokens", None),
        "completion_tokens": getattr(usage, "completion_tokens", None),
    }


def install_tau_usage_hook(completion: Any, log_path: Path) -> Any:
    log_path.parent.mkdir(parents=True, exist_ok=True)

    def wrapped(*args: Any, **kwargs: Any) -> Any:
        response = completion(*args, **kwargs)
        row = {"usage": _usage_payload(response)}
        line = json.dumps(row, ensure_ascii=False)
        with _USAGE_LOCK:
            with log_path.open("a", encoding="utf-8") as handle:
                handle.write(line + "\n")
        return response

    return wrapped


def install_tau_litellm_hook(log_path: Path) -> None:
    import litellm

    wrapped = install_tau_usage_hook(litellm.completion, log_path)
    litellm.completion = wrapped
    for name in _TAU_COMPLETION_MODULES:
        module = sys.modules.get(name)
        if module is not None and getattr(module, "completion", None) is not None:
            module.completion = wrapped


def _usage_from_jsonl(path: Path) -> tuple[int, int, int, int] | None:
    if not path.is_file():
        return None
    prompt = completion = requests = missing = 0
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        requests += 1
        usage = row.get("usage") if isinstance(row, dict) else None
        if not isinstance(usage, dict) or (
            usage.get("prompt_tokens") is None and usage.get("completion_tokens") is None
        ):
            missing += 1
            continue
        prompt += int(usage.get("prompt_tokens") or 0)
        completion += int(usage.get("completion_tokens") or 0)
    if requests == 0:
        return None
    return prompt, completion, requests, missing


def score_tau_logs(log_dir: Path, *, model: str, base_url: str, env_name: str) -> dict[str, Any]:
    by_id: dict[int, float] = {}
    latest_rows: dict[int, Any] = {}
    if log_dir.is_dir():
        for path in sorted(log_dir.glob("*.json"), key=lambda item: item.stat().st_mtime):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                continue
            rows = data if isinstance(data, list) else [data]
            for row in rows:
                if isinstance(row, dict) and "task_id" in row and "reward" in row:
                    task_id = int(row["task_id"])
                    by_id[task_id] = float(row.get("reward") or 0)
                    latest_rows[task_id] = row
    rewards = [by_id[task_id] for task_id in sorted(by_id)]
    prompt = completion = requests = missing = 0
    saw_usage = False
    logged = _usage_from_jsonl(log_dir / "usage.jsonl")
    if logged is not None:
        prompt, completion, requests, missing = logged
        saw_usage = True
    else:
        for row in latest_rows.values():
            p, c, req, miss = _collect_usage(row)
            if req:
                saw_usage = True
            prompt += p
            completion += c
            requests += req
            missing += miss
    note = ""
    if not saw_usage:
        note = "official tau-bench harness did not save agent token usage"
        missing = max(missing, 1 if rewards else 0)
    return {
        "exit_code": 0,
        "model": model,
        "endpoint": base_url,
        "env": env_name,
        "n": len(rewards),
        "mean_reward": mean(rewards) if rewards else None,
        "pass_rate": (sum(1 for item in rewards if item >= 1 - 1e-6) / len(rewards)) if rewards else None,
        "rewards": rewards,
        "task_ids": sorted(by_id),
        "prompt_tokens": prompt,
        "completion_tokens": completion,
        "requests": requests,
        "missing_usage": missing if not saw_usage else missing,
        "usage_note": note,
        "stdout_tail": [],
    }


def run_tau_mode(
    *,
    base_url: str,
    model: str,
    api_key: str,
    log_dir: Path,
    start_index: int,
    end_index: int,
    task_ids: list[int] | None,
    num_trials: int,
    env_name: str,
    resume: bool = False,
) -> dict[str, Any]:
    vendor = vendors_dir() / "tau-bench"
    apply_tau_patch(vendor)
    log_dir.mkdir(parents=True, exist_ok=True)
    py = _tau_python()
    usage_log = log_dir / "usage.jsonl"
    cmd = [
        str(py),
        "-m",
        "fz152_bench.tau_launch",
        "--env",
        env_name,
        "--model-provider",
        "openai",
        "--model",
        model,
        "--user-model-provider",
        "openai",
        "--user-model",
        model,
        "--agent-strategy",
        "tool-calling",
        "--start-index",
        str(start_index),
        "--end-index",
        str(end_index),
        "--num-trials",
        str(num_trials),
        "--log-dir",
        str(log_dir),
    ]
    if task_ids:
        cmd.append("--task-ids")
        cmd.extend(str(item) for item in task_ids)
    env = os.environ.copy()
    env["OPENAI_API_KEY"] = api_key or "EMPTY"
    env["OPENAI_BASE_URL"] = base_url
    env["OPENAI_API_BASE"] = base_url
    env["FZ152_TAU_USAGE_LOG"] = str(usage_log.resolve())
    package_src = str(Path(__file__).resolve().parents[1])
    existing_path = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = package_src if not existing_path else package_src + os.pathsep + existing_path
    proc = subprocess.Popen(
        cmd,
        cwd=vendor,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )
    lines: list[str] = []
    assert proc.stdout is not None
    stdout_path = log_dir / "stdout.txt"
    stdout_mode = "a" if resume and stdout_path.exists() else "w"
    with stdout_path.open(stdout_mode, encoding="utf-8") as log:
        if stdout_mode == "a":
            log.write("\n=== resume ===\n")
        for line in proc.stdout:
            log.write(line)
            log.flush()
            lines.append(line.rstrip("\n"))
            print(line, end="", flush=True)
    returncode = proc.wait()
    (log_dir / "stderr.txt").write_text("", encoding="utf-8")
    scored = score_tau_logs(log_dir, model=model, base_url=base_url, env_name=env_name)
    scored["exit_code"] = returncode
    scored["stdout_tail"] = lines[-20:]
    return scored

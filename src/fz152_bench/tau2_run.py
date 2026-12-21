from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from statistics import mean
from typing import Any

from fz152_bench.paths import vendors_dir


def _tau2_python() -> Path:
    vendor = vendors_dir() / "tau2-bench"
    py = vendor / ".venv" / "bin" / "python"
    if py.exists():
        probe = subprocess.run([str(py), "-c", "import tau2"], capture_output=True, text=True)
        if probe.returncode == 0:
            return py
    subprocess.run(["uv", "sync", "--frozen"], cwd=vendor, check=False)
    if not py.exists():
        subprocess.run(["uv", "sync"], cwd=vendor, check=True)
    probe = subprocess.run([str(py), "-c", "import tau2"], capture_output=True, text=True)
    if probe.returncode != 0:
        raise RuntimeError(f"tau2 environment is not usable: {probe.stderr[-400:]}")
    return py


def _collect_usage(payload: Any) -> tuple[int, int, int, int, bool]:
    prompt = completion = requests = missing = 0
    saw = False

    def walk(node: Any) -> None:
        nonlocal prompt, completion, requests, missing, saw
        if isinstance(node, dict):
            usage = node.get("usage")
            if isinstance(usage, dict):
                saw = True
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
    return prompt, completion, requests, missing, saw


def _find_results(save_to: Path, vendor: Path) -> Path | None:
    candidates = [
        save_to / "results.json",
        save_to,
        vendor / "data" / "simulations" / save_to.name / "results.json",
    ]
    for path in candidates:
        if path.is_file():
            return path
        if path.is_dir():
            hit = path / "results.json"
            if hit.is_file():
                return hit
    return None


def run_tau2_mode(
    *,
    base_url: str,
    model: str,
    api_key: str,
    save_to: Path,
    domain: str,
    task_split_name: str,
    num_tasks: int | None,
    task_ids: list[str] | None,
    num_trials: int,
    auto_resume: bool = False,
) -> dict[str, Any]:
    vendor = vendors_dir() / "tau2-bench"
    save_to.parent.mkdir(parents=True, exist_ok=True)
    python = _tau2_python()
    llm_args = json.dumps({"api_base": base_url, "temperature": 0.0})
    cmd = [
        str(python),
        "-c",
        "from tau2.cli import main; main()",
        "run",
        "--domain",
        domain,
        "--task-split-name",
        task_split_name,
        "--num-trials",
        str(num_trials),
        "--agent-llm",
        f"openai/{model}",
        "--agent-llm-args",
        llm_args,
        "--user-llm",
        f"openai/{model}",
        "--user-llm-args",
        llm_args,
        "--save-to",
        str(save_to),
    ]
    if num_tasks is not None:
        cmd.extend(["--num-tasks", str(num_tasks)])
    if task_ids:
        cmd.append("--task-ids")
        cmd.extend(task_ids)
    results_exist = (save_to / "results.json").is_file() or save_to.is_file()
    if auto_resume or results_exist:
        cmd.append("--auto-resume")
    env = os.environ.copy()
    env["OPENAI_API_KEY"] = api_key or "EMPTY"
    env["OPENAI_API_BASE"] = base_url
    env["OPENAI_BASE_URL"] = base_url
    log_dir = save_to.parent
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
    stdout_path = log_dir / f"{save_to.name}.stdout.txt"
    stdout_mode = "a" if (auto_resume or results_exist) and stdout_path.exists() else "w"
    with stdout_path.open(stdout_mode, encoding="utf-8") as log:
        if stdout_mode == "a":
            log.write("\n=== resume ===\n")
        for line in proc.stdout:
            log.write(line)
            log.flush()
            lines.append(line.rstrip("\n"))
            print(line, end="", flush=True)
    returncode = proc.wait()
    (log_dir / f"{save_to.name}.stderr.txt").write_text("", encoding="utf-8")
    results_path = _find_results(save_to, vendor)
    rewards: list[float] = []
    prompt = completion = requests = missing = 0
    saw = False
    n_tasks = 0
    infra_ids: list[str] = []
    if results_path and results_path.is_file():
        data = json.loads(results_path.read_text(encoding="utf-8"))
        simulations = data.get("simulations") or data.get("results") or []
        if isinstance(data, list):
            simulations = data
        for sim in simulations:
            if not isinstance(sim, dict):
                continue
            if sim.get("termination_reason") == "infrastructure_error":
                infra_ids.append(str(sim.get("task_id")))
            reward = None
            if isinstance(sim.get("reward_info"), dict):
                reward = sim["reward_info"].get("reward")
            if reward is None:
                reward = sim.get("reward")
            if reward is not None:
                rewards.append(float(reward))
        n_tasks = len(simulations) if isinstance(simulations, list) else 0
        prompt, completion, requests, missing, saw = _collect_usage(data)
        dest = save_to.parent / f"{save_to.name}.results.json"
        if results_path.resolve() != dest.resolve():
            dest.write_text(results_path.read_text(encoding="utf-8"), encoding="utf-8")
    note = "" if saw else "tau2 results did not contain token usage"
    return {
        "exit_code": returncode,
        "model": model,
        "endpoint": base_url,
        "domain": domain,
        "task_split_name": task_split_name,
        "n": len(rewards),
        "n_simulations": n_tasks,
        "infrastructure_error_task_ids": infra_ids,
        "mean_reward": mean(rewards) if rewards else None,
        "rewards": rewards,
        "prompt_tokens": prompt,
        "completion_tokens": completion,
        "requests": requests,
        "missing_usage": missing if saw else (1 if rewards or returncode == 0 else 0),
        "usage_note": note,
        "results_path": str(results_path) if results_path else None,
        "stdout_tail": lines[-20:],
        "stderr_tail": [],
    }

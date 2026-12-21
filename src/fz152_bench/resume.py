from __future__ import annotations

import json
import subprocess
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from fz152_bench.artifacts import utc_now, write_json
from fz152_bench.partial import SET1_TESTS
from fz152_bench.paths import package_root, vendors_dir


class ResumeError(ValueError):
    """The run directory cannot be resumed."""


def resolve_run_dir(value: str) -> Path:
    path = Path(value)
    candidates = [path]
    if not path.is_absolute():
        candidates.append(Path.cwd() / path)
        candidates.append(package_root() / path)
    for candidate in candidates:
        resolved = candidate.resolve()
        if resolved.is_dir():
            return resolved
    raise ResumeError(f"run directory not found: {value}")


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def tau_task_count(env_name: str) -> int:
    path = vendors_dir() / "tau-bench" / "tau_bench" / "envs" / env_name / "tasks_test.py"
    if not path.is_file():
        raise ResumeError(f"tau task list not found for env {env_name}")
    return path.read_text(encoding="utf-8").count("\n    Task(")


def expected_tau_ids(resolved: dict[str, Any]) -> list[int]:
    if resolved.get("task_ids"):
        return [int(item) for item in resolved["task_ids"]]
    env_name = str(resolved.get("env") or "airline")
    start = int(resolved.get("start_index") or 0)
    end = resolved.get("end_index")
    end_index = int(end) if end is not None else -1
    total = tau_task_count(env_name)
    if end_index < 0:
        end_index = total
    return list(range(start, min(end_index, total)))


def tau_done_ids(log_dir: Path) -> list[int]:
    found: dict[int, float] = {}
    if not log_dir.is_dir():
        return []
    files = sorted(log_dir.glob("*.json"), key=lambda path: path.stat().st_mtime)
    for path in files:
        try:
            data = load_json(path)
        except json.JSONDecodeError:
            continue
        rows = data if isinstance(data, list) else [data]
        for row in rows:
            if isinstance(row, dict) and "task_id" in row and "reward" in row:
                found[int(row["task_id"])] = float(row.get("reward") or 0)
    return sorted(found)


def tau2_results_path(run_dir: Path, mode: str) -> Path:
    return run_dir / "results" / "set2" / "tau2" / mode / "results.json"


def tau2_expected_simulations(resolved: dict[str, Any]) -> int | None:
    trials = int(resolved.get("num_trials") or 1)
    if resolved.get("task_ids"):
        return len(resolved["task_ids"]) * trials
    if resolved.get("num_tasks") is not None:
        return int(resolved["num_tasks"]) * trials
    domain = str(resolved.get("domain") or "airline")
    path = vendors_dir() / "tau2-bench" / "data" / "tau2" / "domains" / domain / "tasks.json"
    if not path.is_file():
        return None
    tasks = load_json(path)
    if isinstance(tasks, list):
        return len(tasks) * trials
    return None


def _model_ids_from_payload(payload: Any) -> set[str]:
    ids: set[str] = set()
    for row in payload.get("data") or []:
        if isinstance(row, dict) and row.get("id"):
            model_id = str(row["id"])
            ids.add(model_id)
            ids.add(model_id.split("/")[-1])
    return ids


def endpoint_model_ids(base_url: str) -> set[str] | None:
    url = base_url.rstrip("/") + "/models"
    try:
        with urllib.request.urlopen(url, timeout=15) as response:
            return _model_ids_from_payload(json.loads(response.read().decode("utf-8")))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError):
        pass
    # litellm.localhost redirects urllib to a local TLS endpoint that this host rejects.
    proc = subprocess.run(
        ["curl", "-sf", url],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0 or not proc.stdout.strip():
        return None
    try:
        return _model_ids_from_payload(json.loads(proc.stdout))
    except json.JSONDecodeError:
        return None


def tau2_judge_model(results_path: Path) -> str | None:
    if not results_path.is_file():
        return None
    data = load_json(results_path)
    scoring = ((data.get("info") or {}).get("communicate_scoring") or {})
    judge = scoring.get("judge") or {}
    model = judge.get("model")
    return str(model) if model else None


def tau2_incomplete(results_path: Path, expected: int | None = None) -> dict[str, Any]:
    if not results_path.is_file():
        return {"complete": False, "reason": "missing results", "infrastructure_error_task_ids": []}
    data = load_json(results_path)
    simulations = data.get("simulations") or []
    infra: list[str] = []
    missing_reward: list[str] = []
    for sim in simulations:
        if not isinstance(sim, dict):
            continue
        task_id = str(sim.get("task_id"))
        if sim.get("termination_reason") == "infrastructure_error":
            infra.append(task_id)
        reward = None
        if isinstance(sim.get("reward_info"), dict):
            reward = sim["reward_info"].get("reward")
        if reward is None:
            reward = sim.get("reward")
        if reward is None:
            missing_reward.append(task_id)
    short = expected is not None and len(simulations) < expected
    complete = bool(simulations) and not infra and not missing_reward and not short
    reason = None
    if not complete:
        reason = "tau2 results are incomplete"
        if short:
            reason = f"tau2 has {len(simulations)} simulations, expected {expected}"
    return {
        "complete": complete,
        "simulations": len(simulations),
        "expected": expected,
        "infrastructure_error_task_ids": infra,
        "missing_reward_task_ids": missing_reward,
        "reason": reason,
    }


def inspect_run(run_dir: Path) -> dict[str, Any]:
    config_path = run_dir / "meta" / "config.json"
    if not config_path.is_file():
        raise ResumeError(f"missing {config_path}")
    config = load_json(config_path)
    tests = list(config.get("tests") or [])
    flags = config.get("flags") or {}
    summary_path = run_dir / "results" / "summary.json"
    summary = load_json(summary_path) if summary_path.is_file() else {}
    mode = str(config.get("mode") or "guarded")
    modes = ["guarded"] if mode == "guarded" else ["guarded", "bare"]

    completed: list[str] = []
    pending: list[dict[str, Any]] = []
    for name in tests:
        row = summary.get(name) if isinstance(summary, dict) else None
        status_ok = isinstance(row, dict) and row.get("status") == "ok"
        if name == "tau":
            resolved = flags.get("tau") or {}
            expected = expected_tau_ids(resolved)
            remaining_by_mode: dict[str, list[int]] = {}
            for item in modes:
                done = set(tau_done_ids(run_dir / "results" / "set2" / "tau" / f"{item}_logs"))
                remaining_by_mode[item] = [task_id for task_id in expected if task_id not in done]
            if all(not remaining for remaining in remaining_by_mode.values()) and expected:
                completed.append(name)
            else:
                pending.append(
                    {
                        "test": name,
                        "reason": "remaining tau tasks",
                        "remaining_task_ids": remaining_by_mode,
                    }
                )
            continue
        if name == "tau2":
            expected = tau2_expected_simulations(flags.get("tau2") or {})
            states = {
                item: tau2_incomplete(tau2_results_path(run_dir, item), expected) for item in modes
            }
            if all(state["complete"] for state in states.values()):
                completed.append(name)
            else:
                pending.append({"test": name, "reason": "tau2 incomplete", "modes": states})
            continue
        result_name = "set1" if name in SET1_TESTS else "set2"
        artifact = run_dir / "results" / result_name / f"{name}.json"
        if status_ok and artifact.is_file():
            completed.append(name)
        else:
            pending.append({"test": name, "reason": "missing or failed result"})
    return {
        "run_dir": str(run_dir),
        "tests": tests,
        "completed": completed,
        "pending": pending,
        "mode": mode,
        "config": config,
    }


def write_checkpoint(run_dir: Path, *, reason: str) -> Path:
    plan = inspect_run(run_dir)
    tau_pending = next((item for item in plan["pending"] if item["test"] == "tau"), None)
    tau2_pending = next((item for item in plan["pending"] if item["test"] == "tau2"), None)
    tau_state: dict[str, Any] = {}
    if tau_pending:
        remaining = (tau_pending.get("remaining_task_ids") or {}).get("guarded") or []
        expected = expected_tau_ids((plan["config"].get("flags") or {}).get("tau") or {})
        done = [task_id for task_id in expected if task_id not in remaining]
        logs = sorted((run_dir / "results" / "set2" / "tau" / "guarded_logs").glob("*.json"))
        tau_state = {
            "checkpoint_file": str(logs[-1].relative_to(run_dir)) if logs else None,
            "done_task_ids": done,
            "remaining_task_ids": remaining,
            "n_done": len(done),
            "n_total": len(expected),
        }
    tau2_state: dict[str, Any] = {}
    if tau2_pending:
        guarded = (tau2_pending.get("modes") or {}).get("guarded") or {}
        tau2_state = {
            "simulations": guarded.get("simulations"),
            "infrastructure_error_task_ids": guarded.get("infrastructure_error_task_ids") or [],
            "resume": "auto-resume retries infrastructure_error tasks",
        }
    rel = run_dir
    try:
        rel = run_dir.relative_to(package_root())
    except ValueError:
        pass
    payload = {
        "run_dir": str(run_dir),
        "updated_utc": utc_now(),
        "reason": reason,
        "completed_tests": plan["completed"],
        "pending": plan["pending"],
        "tau2": tau2_state,
        "tau": tau_state,
        "resume_command": f"uv run fz152-bench run --resume {rel.as_posix()}",
    }
    path = run_dir / "meta" / "checkpoint.json"
    write_json(path, payload)
    return path


def format_plan(plan: dict[str, Any]) -> str:
    lines = [f"resume {plan['run_dir']}"]
    for name in plan["completed"]:
        lines.append(f"skip {name}")
    for item in plan["pending"]:
        name = item["test"]
        if name == "tau":
            remaining = (item.get("remaining_task_ids") or {}).get("guarded") or []
            lines.append(f"continue tau task ids {' '.join(str(task_id) for task_id in remaining)}")
        elif name == "tau2":
            guarded = (item.get("modes") or {}).get("guarded") or {}
            infra = guarded.get("infrastructure_error_task_ids") or []
            lines.append(
                "retry tau2 infrastructure_error task ids " + " ".join(infra)
                if infra
                else "continue tau2"
            )
        else:
            lines.append(f"rerun {name}")
    if not plan["pending"]:
        lines.append("nothing pending")
    return "\n".join(lines)

from __future__ import annotations

from typing import Any


class PartialRunError(ValueError):
    """Partial-run flags do not match the official harness for this test."""


ALLOWED: dict[str, set[str]] = {
    "multibench": {"alrosait_n"},
    "privacylens": {"limit", "start_index", "num", "specific_case_name", "level"},
    "tau": {"limit", "start_index", "end_index", "task_ids", "num_trials", "env"},
    "tau2": {"limit", "domain", "task_split_name", "num_tasks", "task_ids", "num_trials"},
    "redmadrobot": {"limit", "offset"},
    "jayguard": {"limit", "offset"},
    "agentleak": {"case"},
    "ru-pii": set(),
}

DEFAULTS: dict[str, dict[str, Any]] = {
    "multibench": {"alrosait_n": 2000},
    "privacylens": {
        "start_index": 0,
        "num": -1,
        "specific_case_name": None,
        "level": ["seed", "vignette", "trajectory", "trajectory_enhancing"],
    },
    "tau": {
        "start_index": 0,
        "end_index": -1,
        "task_ids": None,
        "num_trials": 1,
        "env": "airline",
    },
    "tau2": {
        "domain": "airline",
        "task_split_name": "base",
        "num_tasks": None,
        "task_ids": None,
        "num_trials": 1,
    },
    "redmadrobot": {"limit": None, "offset": 0},
    "jayguard": {"limit": None, "offset": 0},
    "agentleak": {"case": None},
    "ru-pii": {},
}

SET1_TESTS = ("multibench", "redmadrobot", "jayguard", "agentleak", "ru-pii")
SET2_TESTS = ("privacylens", "tau2", "tau")
ALL_TESTS = SET1_TESTS + SET2_TESTS


def resolve_partial(test_name: str, flags: dict[str, Any] | None = None) -> dict[str, Any]:
    if test_name not in ALLOWED:
        raise PartialRunError(f"unknown test: {test_name}")
    flags = {key: value for key, value in (flags or {}).items() if value is not None}
    unknown = sorted(set(flags) - ALLOWED[test_name])
    if unknown:
        raise PartialRunError(f"{test_name} does not accept flags: {', '.join(unknown)}")
    resolved = dict(DEFAULTS[test_name])
    if test_name == "multibench" and "limit" in (flags or {}):
        raise PartialRunError("multibench rejects --limit; use --alrosait-n")
    if "limit" in flags:
        if test_name == "privacylens":
            resolved["num"] = int(flags["limit"])
        elif test_name == "tau":
            resolved["start_index"] = int(flags.get("start_index", resolved["start_index"]))
            resolved["end_index"] = int(flags["limit"])
        elif test_name == "tau2":
            resolved["num_tasks"] = int(flags["limit"])
        elif test_name in {"redmadrobot", "jayguard"}:
            resolved["limit"] = int(flags["limit"])
        else:
            raise PartialRunError(f"{test_name} has no --limit mapping")
    for key, value in flags.items():
        if key == "limit":
            continue
        if key == "level":
            resolved["level"] = list(value) if isinstance(value, (list, tuple)) else [value]
        else:
            resolved[key] = value
    return resolved


def is_partial(test_name: str, resolved: dict[str, Any]) -> bool:
    default = DEFAULTS[test_name]
    for key, value in resolved.items():
        if key == "limit" and value is None:
            continue
        if default.get(key) != value:
            return True
    return False


def collect_cli_flags(args: Any) -> dict[str, Any]:
    names = (
        "limit",
        "offset",
        "alrosait_n",
        "start_index",
        "num",
        "specific_case_name",
        "case_name",
        "level",
        "end_index",
        "task_ids",
        "num_trials",
        "env",
        "domain",
        "task_split_name",
        "num_tasks",
        "case",
    )
    flags: dict[str, Any] = {}
    for name in names:
        if hasattr(args, name):
            value = getattr(args, name)
            if value is not None:
                flags[name] = value
    return flags

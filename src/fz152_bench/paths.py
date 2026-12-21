from __future__ import annotations

import os
from pathlib import Path


def package_root() -> Path:
    env = os.environ.get("FZ152_ROOT")
    if env:
        return Path(env).resolve()
    cwd = Path.cwd().resolve()
    if (cwd / "pyproject.toml").exists() or (cwd / "AGENTS.md").exists():
        return cwd
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "pyproject.toml").exists() and (parent / "src" / "fz152_bench").exists():
            return parent
    return cwd


def pins_path() -> Path:
    packaged = Path(__file__).resolve().parent / "pins" / "versions.json"
    if packaged.exists():
        return packaged
    return package_root() / "runs" / "0.1.3" / "meta" / "versions.json"


def vendors_dir() -> Path:
    env = os.environ.get("FZ152_VENDORS_DIR")
    if env:
        return Path(env).resolve()
    return package_root() / "vendors"


def runs_dir() -> Path:
    env = os.environ.get("FZ152_RUNS_DIR")
    if env:
        return Path(env).resolve()
    return package_root() / "runs"

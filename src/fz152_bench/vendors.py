from __future__ import annotations

import json
import subprocess
from pathlib import Path

from fz152_bench.paths import pins_path, vendors_dir


TAU_OLD = (
    'ckpt_path = f"{config.log_dir}/{config.agent_strategy}-'
    "{config.model.split('/')[-1]}-{config.temperature}_range_"
    '{config.start_index}-{config.end_index}_user-{config.user_model}-'
    '{config.user_strategy}_{time_str}.json"'
)
TAU_NEW = '''# Sanitize model ids that contain '/' (e.g. litellm 'alibaba/…') so ckpt path is a single file.
    _agent = config.model.replace("/", "_")
    _user = config.user_model.replace("/", "_")
    ckpt_path = f"{config.log_dir}/{config.agent_strategy}-{_agent}-{config.temperature}_range_{config.start_index}-{config.end_index}_user-{_user}-{config.user_strategy}_{time_str}.json"'''


def _run(cmd: list[str], cwd: Path | None = None) -> str:
    proc = subprocess.run(cmd, cwd=cwd, check=True, capture_output=True, text=True)
    return proc.stdout.strip()


def apply_tau_patch(repo: Path) -> None:
    path = repo / "tau_bench" / "run.py"
    text = path.read_text(encoding="utf-8")
    if '_agent = config.model.replace("/", "_")' in text:
        return
    if TAU_OLD not in text:
        raise RuntimeError(f"tau-bench run.py does not contain the expected ckpt_path line: {path}")
    path.write_text(text.replace(TAU_OLD, TAU_NEW, 1), encoding="utf-8")


def download_vendors(dest: Path | None = None) -> Path:
    dest = dest or vendors_dir()
    dest.mkdir(parents=True, exist_ok=True)
    pins = json.loads(pins_path().read_text(encoding="utf-8"))["vendors"]
    for name, meta in pins.items():
        url = meta["url"]
        commit = meta["commit"]
        repo = dest / name
        print(f"=== {name} {commit} ===", flush=True)
        if repo.exists() and not (repo / ".git").is_dir():
            raise RuntimeError(f"{repo} exists and is not a git clone")
        if not (repo / ".git").is_dir():
            subprocess.run(["git", "clone", url, str(repo)], check=True)
        current = _run(["git", "-C", str(repo), "rev-parse", "HEAD"])
        if current != commit:
            dirty = _run(["git", "-C", str(repo), "status", "--porcelain"])
            if dirty:
                raise RuntimeError(f"{name} has local changes and is not at {commit}; refuse to overwrite")
            subprocess.run(["git", "-C", str(repo), "fetch", "origin", commit], check=True)
            subprocess.run(["git", "-C", str(repo), "checkout", "--detach", commit], check=True)
        if name == "tau-bench":
            apply_tau_patch(repo)
        got = _run(["git", "-C", str(repo), "rev-parse", "HEAD"])
        if got != commit:
            raise RuntimeError(f"{name} HEAD {got} != pin {commit}")
        print(f"OK {name} {got}", flush=True)
    print(f"DONE vendors → {dest}", flush=True)
    return dest

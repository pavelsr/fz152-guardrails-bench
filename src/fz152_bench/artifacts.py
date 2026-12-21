from __future__ import annotations

import hashlib
import json
import os
import platform
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fz152_bench.paths import pins_path, runs_dir


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def utc_stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def image_tag(image: str) -> str:
    tag = image.rsplit(":", 1)[-1] if ":" in image else image
    return "".join(ch if ch.isalnum() or ch in "._-" else "-" for ch in tag)


def new_run_dir(image: str) -> Path:
    root = runs_dir()
    root.mkdir(parents=True, exist_ok=True)
    path = root / f"{utc_stamp()}-{image_tag(image)}"
    suffix = 1
    while path.exists():
        path = root / f"{utc_stamp()}-{image_tag(image)}-{suffix}"
        suffix += 1
    for name in ("meta", "results", "reports", "logs"):
        (path / name).mkdir(parents=True, exist_ok=True)
    return path


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def copy_pins(run_dir: Path) -> None:
    shutil.copyfile(pins_path(), run_dir / "meta" / "versions.json")


def write_host_fingerprint(run_dir: Path) -> None:
    text = "\n".join(
        [
            f"utc={utc_now()}",
            f"platform={platform.platform()}",
            f"python={platform.python_version()}",
            f"hostname={platform.node()}",
            f"cwd={os.getcwd()}",
        ]
    )
    (run_dir / "meta" / "host_fingerprint.txt").write_text(text + "\n", encoding="utf-8")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_sha256sums(run_dir: Path) -> Path:
    lines: list[str] = []
    for path in sorted(run_dir.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(run_dir).as_posix()
        if rel == "meta/SHA256SUMS":
            continue
        lines.append(f"{sha256_file(path)}  {rel}")
    out = run_dir / "meta" / "SHA256SUMS"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out

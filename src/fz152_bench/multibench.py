from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from fz152_bench.paths import vendors_dir


class MultibenchError(RuntimeError):
    """Official MULTIBENCH harness could not run."""


def _scan_url_supported(scan_url: str) -> bool:
    parsed = urlparse(scan_url)
    host = (parsed.hostname or "").lower()
    return host in {"localhost", "127.0.0.1"} and parsed.port == 9080 and parsed.path.rstrip("/") == "/v1/scan"


def run_multibench(*, scan_url: str, alrosait_n: int, log_path: Path) -> dict[str, Any]:
    if not _scan_url_supported(scan_url):
        raise MultibenchError(
            "official multibench.py hardcodes http://localhost:9080/v1/scan; "
            f"configured scan URL is {scan_url}"
        )
    vendor = vendors_dir() / "guardrails-llm-filter"
    script = vendor / "tests" / "benchmarks" / "pii_recall" / "multibench.py"
    if not script.is_file():
        raise MultibenchError(f"missing official harness: {script}")
    cmd = ["uv", "run", "--with", "datasets", "python3", str(script), str(alrosait_n)]
    log_path.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.Popen(
        cmd,
        cwd=vendor,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )
    chunks: list[str] = []
    assert proc.stdout is not None
    with log_path.open("w", encoding="utf-8") as log:
        for line in proc.stdout:
            log.write(line)
            log.flush()
            chunks.append(line)
            print(line, end="", flush=True)
    returncode = proc.wait()
    stdout = "".join(chunks)
    if returncode != 0:
        raise MultibenchError(f"multibench.py exited {returncode}")
    summary = []
    pattern = re.compile(
        r"^(hivetrace/pii-bench|alexen2/pii-ner-ru-benchmark|alrosait/pii-synthetic-ru)\s+(\d+)\s+([0-9.]+)%\s+([0-9.]+)%\s+([0-9.]+)%"
    )
    for line in stdout.splitlines():
        match = pattern.match(line.strip())
        if match:
            summary.append(
                {
                    "dataset": match.group(1),
                    "n": int(match.group(2)),
                    "precision": float(match.group(3)) / 100.0,
                    "recall": float(match.group(4)) / 100.0,
                    "f1": float(match.group(5)) / 100.0,
                }
            )
    if len(summary) != 3:
        raise MultibenchError("official MULTIBENCH summary lines were not found")
    return {
        "harness": "vendors/guardrails-llm-filter/tests/benchmarks/pii_recall/multibench.py",
        "alrosait_n": alrosait_n,
        "scan_url_required": "http://localhost:9080/v1/scan",
        "python": sys.executable,
        "datasets": summary,
        "stdout_tail": stdout.splitlines()[-20:],
    }

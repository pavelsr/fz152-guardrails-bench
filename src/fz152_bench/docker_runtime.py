from __future__ import annotations

import os
import subprocess
import time
from pathlib import Path

from fz152_bench.scan import ScanError, scan_text


OFFICIAL_RUNNER_IMAGES: dict[str, str | None] = {
    "multibench": None,
    "redmadrobot": None,
    "jayguard": None,
    "agentleak": None,
    "ru-pii": None,
    "privacylens": None,
    "tau": None,
    "tau2": None,
}


def vendor_image_for_test(test_name: str) -> str | None:
    """Return an official vendor runner image, or None when none is published."""
    return OFFICIAL_RUNNER_IMAGES.get(test_name)


def build_docker_run_argv(
    *,
    image: str,
    bench_args: list[str],
    api_key: str | None = None,
    workdir: str | Path = "/work",
    extra_env: dict[str, str] | None = None,
) -> list[str]:
    del api_key  # passed through the process environment, never argv
    workdir = str(workdir)
    args = list(bench_args)
    if "--runtime" in args:
        idx = args.index("--runtime")
        if idx + 1 < len(args):
            args[idx + 1] = "uv"
    else:
        args.extend(["--runtime", "uv"])
    argv = [
        "docker",
        "run",
        "--rm",
        "--network",
        "host",
        "--user",
        f"{os.getuid()}:{os.getgid()}",
        "-v",
        f"{workdir}:{workdir}",
        "-w",
        workdir,
        "-e",
        "FZ152_IN_DOCKER=1",
        "-e",
        f"FZ152_ROOT={workdir}",
        "-e",
        f"HOME={workdir}/.cache/fz152-home",
        "-e",
        f"HF_HOME={workdir}/.cache/huggingface",
        "-e",
        f"XDG_CACHE_HOME={workdir}/.cache",
        "-e",
        "FZ152_LLM_API_KEY",
        "-e",
        "FZ152_SERVING_IMAGE",
        "-e",
        "FZ152_RUNS_DIR",
    ]
    for key in sorted(extra_env or {}):
        argv.extend(["-e", key])
    argv.append(image)
    argv.extend(args)
    return argv


def scan_responds(url: str) -> bool:
    try:
        scan_text("healthcheck", url=url, retries=1)
        return True
    except ScanError:
        return False


def ensure_scan_container(image: str, scan_url: str) -> str | None:
    if scan_responds(scan_url):
        return None
    name = "fz152-bench-guardrails-scan"
    subprocess.run(["docker", "rm", "-f", name], check=False, capture_output=True)
    subprocess.run(
        [
            "docker",
            "run",
            "-d",
            "--rm",
            "--name",
            name,
            "-p",
            "127.0.0.1:8080:8080",
            "-p",
            "127.0.0.1:9080:9080",
            "-e",
            "GUARDRAILS_UPSTREAM_REQUIRED=false",
            image,
        ],
        check=True,
    )
    deadline = time.time() + 120
    while time.time() < deadline:
        if scan_responds(scan_url):
            return name
        time.sleep(2)
    subprocess.run(["docker", "rm", "-f", name], check=False, capture_output=True)
    raise RuntimeError(f"scan API did not become ready at {scan_url}")


def stop_owned_container(name: str | None) -> None:
    if not name:
        return
    subprocess.run(["docker", "rm", "-f", name], check=False, capture_output=True)


def run_docker(argv: list[str], *, env: dict[str, str] | None = None) -> int:
    merged = os.environ.copy()
    if env:
        merged.update(env)
    proc = subprocess.run(argv, env=merged)
    return int(proc.returncode)

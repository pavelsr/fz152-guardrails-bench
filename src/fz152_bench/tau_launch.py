from __future__ import annotations

import os
import runpy
import sys
from pathlib import Path

from fz152_bench.tau_run import install_tau_litellm_hook


def main() -> None:
    log_path = os.environ.get("FZ152_TAU_USAGE_LOG")
    if not log_path:
        raise SystemExit("FZ152_TAU_USAGE_LOG is required")
    install_tau_litellm_hook(Path(log_path))
    run_py = Path.cwd() / "run.py"
    if not run_py.is_file():
        raise SystemExit(f"tau-bench entry point not found: {run_py}")
    sys.argv = [str(run_py), *sys.argv[1:]]
    runpy.run_path(str(run_py), run_name="__main__")


if __name__ == "__main__":
    main()

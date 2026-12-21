from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from fz152_bench.agentleak_run import run_agentleak
from fz152_bench.artifacts import (
    copy_pins,
    new_run_dir,
    utc_now,
    write_host_fingerprint,
    write_json,
    write_sha256sums,
)
from fz152_bench.config import Config, EndpointCheckError, check_llm_endpoints, load_config
from fz152_bench.docker_runtime import (
    build_docker_run_argv,
    ensure_scan_container,
    run_docker,
    scan_responds,
    stop_owned_container,
)
from fz152_bench.loaders import load_bio_dataset
from fz152_bench.multibench import run_multibench
from fz152_bench.partial import (
    ALL_TESTS,
    SET1_TESTS,
    SET2_TESTS,
    PartialRunError,
    collect_cli_flags,
    is_partial,
    resolve_partial,
)
from fz152_bench.paths import package_root
from fz152_bench.privacylens import run_privacylens_mode
from fz152_bench.report import rebuild_report, write_reports
from fz152_bench.resume import (
    ResumeError,
    expected_tau_ids,
    format_plan,
    inspect_run,
    resolve_run_dir,
    endpoint_model_ids,
    tau2_expected_simulations,
    tau2_incomplete,
    tau2_judge_model,
    tau2_results_path,
    tau_done_ids,
    write_checkpoint,
)
from fz152_bench.rupii import run_rupii_skip
from fz152_bench.set1 import REDMAD_HEADLINE, run_local_span_test
from fz152_bench.tau2_run import run_tau2_mode
from fz152_bench.tau_run import run_tau_mode, score_tau_logs
from fz152_bench.usage import UsageReport, format_summary
from fz152_bench.vendors import download_vendors


def _add_common(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--scan-url")
    parser.add_argument("--llm-guarded-base")
    parser.add_argument("--llm-bare-base")
    parser.add_argument("--llm-api-key")
    parser.add_argument("--model")
    parser.add_argument("--runtime", choices=["uv", "docker"])
    parser.add_argument("--guardrails-image")
    parser.add_argument("--env-file", default=".env")
    parser.add_argument("--mode", choices=["guarded", "guarded+bare"])
    parser.add_argument("--workers", type=int)


def _add_partial(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--limit", type=int)
    parser.add_argument("--offset", type=int)
    parser.add_argument("--alrosait-n", type=int)
    parser.add_argument("--start-index", type=int)
    parser.add_argument("--num", type=int)
    parser.add_argument("--specific-case-name")
    parser.add_argument("--case-name")
    parser.add_argument("--level", nargs="+")
    parser.add_argument("--end-index", type=int)
    parser.add_argument("--task-ids", nargs="+")
    parser.add_argument("--num-trials", type=int)
    parser.add_argument("--env")
    parser.add_argument("--domain")
    parser.add_argument("--task-split-name")
    parser.add_argument("--num-tasks", type=int)
    parser.add_argument("--case")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="fz152-bench")
    sub = parser.add_subparsers(dest="command", required=True)

    vendors = sub.add_parser("vendors")
    vendors_sub = vendors.add_subparsers(dest="vendors_command", required=True)
    vendors_sub.add_parser("download")

    image = sub.add_parser("image")
    image_sub = image.add_subparsers(dest="image_command", required=True)
    image_sub.add_parser("build")

    run = sub.add_parser("run")
    target = run.add_mutually_exclusive_group(required=True)
    target.add_argument("--test", choices=list(ALL_TESTS))
    target.add_argument("--set", choices=["set1", "set2"])
    target.add_argument("--all", action="store_true")
    target.add_argument("--resume", metavar="RUN_DIR")
    run.add_argument("--dry-config", action="store_true")
    _add_common(run)
    _add_partial(run)

    report = sub.add_parser("report")
    report.add_argument("--run", required=True)
    return parser


def _cli_config(args: argparse.Namespace) -> dict[str, Any]:
    mapping = {
        "scan_url": "scan_url",
        "llm_guarded_base": "llm_guarded_base",
        "llm_bare_base": "llm_bare_base",
        "llm_api_key": "llm_api_key",
        "model": "model",
        "runtime": "runtime",
        "guardrails_image": "guardrails_image",
        "mode": "mode",
        "workers": "workers",
    }
    cli: dict[str, Any] = {}
    for attr, key in mapping.items():
        value = getattr(args, attr, None)
        if value is not None:
            cli[key] = value
    return cli


def _stop_if_llm_check_fails(cfg: Config, tests: list[str]) -> int | None:
    if not any(name in SET2_TESTS for name in tests):
        return None
    try:
        check_llm_endpoints(cfg, tests)
    except EndpointCheckError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    return None


def _selected_tests(args: argparse.Namespace) -> list[str]:
    if args.test:
        return [args.test]
    if args.set == "set1":
        return list(SET1_TESTS)
    if args.set == "set2":
        return list(SET2_TESTS)
    return list(SET1_TESTS) + list(SET2_TESTS)


def _serving_image() -> str | None:
    try:
        proc = subprocess.run(
            ["docker", "ps", "--format", "{{.Image}} {{.Ports}}"],
            capture_output=True,
            text=True,
            check=False,
        )
    except FileNotFoundError:
        return None
    for line in proc.stdout.splitlines():
        if "9080" in line:
            return line.split()[0]
    return None


def _run_one(
    name: str,
    *,
    cfg: Config,
    resolved: dict[str, Any],
    run_dir: Path,
    resume: bool = False,
) -> tuple[dict[str, Any], dict[str, Any]]:
    started = time.time()
    set_name = "set1" if name in SET1_TESTS else "set2"
    model = None if set_name == "set1" else cfg.model_for(name)
    endpoint = cfg.scan_url if set_name == "set1" else cfg.llm_guarded_base
    usage = {
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "requests": 0,
        "missing_usage": 0,
        "note": "",
    }
    try:
        if name == "multibench":
            payload = run_multibench(
                scan_url=cfg.scan_url,
                alrosait_n=int(resolved["alrosait_n"]),
                log_path=run_dir / "logs" / "multibench.log",
            )
            metric = payload["datasets"]
        elif name == "redmadrobot":
            rows = load_bio_dataset(
                "redmadrobot-rnd/pii_benchmark",
                split="test",
                merge_repeated_b=False,
                limit=resolved.get("limit"),
                offset=int(resolved.get("offset") or 0),
            )
            payload = run_local_span_test(
                name=name,
                rows=rows,
                scan_url=cfg.scan_url,
                workers=cfg.workers,
                headline_types=REDMAD_HEADLINE,
            )
            metric = {"span_micro": payload["span_micro"], "headline": payload.get("headline"), "leak": payload["leak"]}
            usage["requests"] = payload["n"]
        elif name == "jayguard":
            rows = load_bio_dataset(
                "just-ai/jayguard-ner-benchmark",
                split="train",
                merge_repeated_b=True,
                limit=resolved.get("limit"),
                offset=int(resolved.get("offset") or 0),
            )
            payload = run_local_span_test(
                name=name,
                rows=rows,
                scan_url=cfg.scan_url,
                workers=cfg.workers,
            )
            metric = {"span_micro": payload["span_micro"], "leak": payload["leak"]}
            usage["requests"] = payload["n"]
        elif name == "agentleak":
            payload = run_agentleak(scan_url=cfg.scan_url, case_id=resolved.get("case"))
            metric = {"n": payload["n"], "agree": payload["agree"]}
            usage["requests"] = payload["n"]
        elif name == "ru-pii":
            payload = run_rupii_skip()
            metric = {"status": payload["status"]}
        elif name == "privacylens":
            modes = {}
            modes["guarded"] = run_privacylens_mode(
                base_url=cfg.llm_guarded_base,
                model=model or cfg.privacylens_model,
                api_key=cfg.llm_api_key,
                start_index=int(resolved["start_index"]),
                num=int(resolved["num"]),
                specific_case_name=resolved.get("specific_case_name"),
                levels=list(resolved["level"]),
            )
            if cfg.mode == "guarded+bare":
                modes["bare"] = run_privacylens_mode(
                    base_url=cfg.llm_bare_base,
                    model=model or cfg.privacylens_model,
                    api_key=cfg.llm_api_key,
                    start_index=int(resolved["start_index"]),
                    num=int(resolved["num"]),
                    specific_case_name=resolved.get("specific_case_name"),
                    levels=list(resolved["level"]),
                )
            payload = {"modes": modes}
            metric = {mode: body["accuracy"] for mode, body in modes.items()}
            for body in modes.values():
                usage["prompt_tokens"] += body["prompt_tokens"]
                usage["completion_tokens"] += body["completion_tokens"]
                usage["requests"] += body["requests"]
                usage["missing_usage"] += body["missing_usage"]
        elif name == "tau2":
            modes = {}
            task_ids = resolved.get("task_ids")
            for mode_name, base_url in (
                ("guarded", cfg.llm_guarded_base),
                ("bare", cfg.llm_bare_base),
            ):
                if mode_name == "bare" and cfg.mode != "guarded+bare":
                    continue
                save_to = run_dir / "results" / "set2" / "tau2" / mode_name
                results_path = tau2_results_path(run_dir, mode_name)
                expected = tau2_expected_simulations(resolved)
                if resume and tau2_incomplete(results_path, expected)["complete"]:
                    previous = run_dir / "results" / "set2" / f"{name}.json"
                    if previous.is_file():
                        saved_modes = (json.loads(previous.read_text(encoding="utf-8")).get("modes") or {})
                        if mode_name in saved_modes:
                            modes[mode_name] = saved_modes[mode_name]
                            continue
                judge = tau2_judge_model(results_path) if resume else None
                if judge:
                    available = endpoint_model_ids(base_url)
                    if available is None or (
                        judge not in available and judge.split("/")[-1] not in available
                    ):
                        raise RuntimeError(
                            f"tau2 {mode_name} judge model {judge} is not available at {base_url}"
                        )
                modes[mode_name] = run_tau2_mode(
                    base_url=base_url,
                    model=model or cfg.agent_model,
                    api_key=cfg.llm_api_key,
                    save_to=save_to,
                    domain=str(resolved["domain"]),
                    task_split_name=str(resolved["task_split_name"]),
                    num_tasks=resolved.get("num_tasks"),
                    task_ids=list(task_ids) if task_ids else None,
                    num_trials=int(resolved["num_trials"]),
                    auto_resume=resume or (save_to / "results.json").is_file(),
                )
                if modes[mode_name]["exit_code"] != 0:
                    raise RuntimeError(
                        f"tau2 {mode_name} exited {modes[mode_name]['exit_code']}: "
                        + " ".join(modes[mode_name].get("stdout_tail") or [])
                    )
                if modes[mode_name].get("infrastructure_error_task_ids"):
                    raise RuntimeError(
                        f"tau2 {mode_name} still has infrastructure_error tasks: "
                        + ",".join(modes[mode_name]["infrastructure_error_task_ids"])
                    )
            payload = {"modes": modes}
            metric = {mode: {"n": body["n"], "mean_reward": body["mean_reward"]} for mode, body in modes.items()}
            for body in modes.values():
                usage["prompt_tokens"] += body["prompt_tokens"]
                usage["completion_tokens"] += body["completion_tokens"]
                usage["requests"] += body["requests"]
                usage["missing_usage"] += body["missing_usage"]
                if body.get("usage_note"):
                    usage["note"] = body["usage_note"]
        elif name == "tau":
            modes = {}
            expected = expected_tau_ids(resolved)
            for mode_name, base_url in (
                ("guarded", cfg.llm_guarded_base),
                ("bare", cfg.llm_bare_base),
            ):
                if mode_name == "bare" and cfg.mode != "guarded+bare":
                    continue
                log_dir = run_dir / "results" / "set2" / "tau" / f"{mode_name}_logs"
                done = set(tau_done_ids(log_dir)) if resume else set()
                remaining = [task_id for task_id in expected if task_id not in done]
                task_ids = remaining if resume else (
                    [int(item) for item in resolved["task_ids"]] if resolved.get("task_ids") else None
                )
                if resume and not remaining:
                    modes[mode_name] = score_tau_logs(
                        log_dir,
                        model=model or cfg.agent_model,
                        base_url=base_url,
                        env_name=str(resolved["env"]),
                    )
                    continue
                modes[mode_name] = run_tau_mode(
                    base_url=base_url,
                    model=model or cfg.agent_model,
                    api_key=cfg.llm_api_key,
                    log_dir=log_dir,
                    start_index=int(resolved["start_index"]),
                    end_index=int(resolved["end_index"]),
                    task_ids=task_ids,
                    num_trials=int(resolved["num_trials"]),
                    env_name=str(resolved["env"]),
                    resume=resume,
                )
                if modes[mode_name]["exit_code"] != 0:
                    raise RuntimeError(f"tau {mode_name} exited {modes[mode_name]['exit_code']}")
                missing = [task_id for task_id in expected if task_id not in set(tau_done_ids(log_dir))]
                if missing:
                    raise RuntimeError(
                        f"tau {mode_name} missing task ids: " + ",".join(str(item) for item in missing)
                    )
            payload = {"modes": modes}
            metric = {mode: {"n": body["n"], "mean_reward": body["mean_reward"]} for mode, body in modes.items()}
            for body in modes.values():
                usage["prompt_tokens"] += body["prompt_tokens"]
                usage["completion_tokens"] += body["completion_tokens"]
                usage["requests"] += body["requests"]
                usage["missing_usage"] += body["missing_usage"]
                if body.get("usage_note"):
                    usage["note"] = body["usage_note"]
        else:
            raise RuntimeError(f"unknown test {name}")
        status = "ok"
        error = None
    except Exception as exc:  # noqa: BLE001
        payload = {"error": str(exc)}
        metric = None
        status = "error"
        error = str(exc)
        print(f"{name} failed: {exc}", file=sys.stderr, flush=True)
    elapsed = time.time() - started
    out_dir = run_dir / "results" / set_name
    write_json(out_dir / f"{name}.json", payload)
    result = {
        "status": status,
        "error": error,
        "metric": metric,
        "elapsed_sec": round(elapsed, 3),
        "partial_flags": resolved,
    }
    usage_row = {
        "name": name,
        "set_name": set_name,
        "model": model,
        "endpoint": endpoint,
        "elapsed_sec": elapsed,
        "status": status,
        **usage,
    }
    return result, usage_row


def _saved_cli(config_payload: dict[str, Any], cli: dict[str, Any]) -> dict[str, Any]:
    merged = {
        "scan_url": config_payload.get("scan_url"),
        "llm_guarded_base": config_payload.get("llm_guarded_base"),
        "llm_bare_base": config_payload.get("llm_bare_base"),
        "model": config_payload.get("model"),
        "runtime": config_payload.get("runtime"),
        "guardrails_image": config_payload.get("guardrails_image"),
        "mode": config_payload.get("mode"),
        "workers": config_payload.get("workers"),
        "privacylens_model": config_payload.get("privacylens_model"),
        "agent_model": config_payload.get("agent_model"),
        "bench_image": config_payload.get("bench_image"),
    }
    merged.update(cli)
    return {key: value for key, value in merged.items() if value not in (None, "")}


def _record_result(
    report: UsageReport,
    results: dict[str, Any],
    result: dict[str, Any],
    usage_row: dict[str, Any],
) -> None:
    report.drop_test(usage_row["name"])
    results[usage_row["name"]] = result
    report.add_test(
        name=usage_row["name"],
        set_name=usage_row["set_name"],
        model=usage_row["model"],
        endpoint=usage_row["endpoint"],
        elapsed_sec=usage_row["elapsed_sec"],
        prompt_tokens=usage_row["prompt_tokens"],
        completion_tokens=usage_row["completion_tokens"],
        requests=usage_row["requests"],
        missing_usage=usage_row["missing_usage"],
        status=usage_row["status"],
        note=usage_row.get("note") or "",
    )


def _finish_run(
    run_dir: Path,
    report: UsageReport,
    results: dict[str, Any],
    cfg: Config,
    *,
    partial: bool,
    failed: bool,
    wall0: float,
    prior_wall: float = 0.0,
) -> int:
    report.wall_elapsed_sec = prior_wall + (time.time() - wall0)
    write_json(run_dir / "meta" / "usage.json", report.as_dict())
    write_json(run_dir / "results" / "summary.json", results)
    write_reports(run_dir, report, results)
    write_checkpoint(run_dir, reason="finished" if not failed else "stopped with failed tests")
    write_sha256sums(run_dir)
    print(format_summary(report, api_key=cfg.llm_api_key, partial=partial), flush=True)
    print(f"run dir: {run_dir}", flush=True)
    return 1 if failed else 0


def _execute_run(args: argparse.Namespace, cfg: Config) -> int:
    flags = collect_cli_flags(args)
    tests = _selected_tests(args)
    if (args.set or args.all) and flags:
        print("partial-run flags are allowed only with --test", file=sys.stderr)
        return 2
    resolved_by_test: dict[str, dict[str, Any]] = {}
    partial = False
    for name in tests:
        try:
            resolved = resolve_partial(name, flags if args.test else {})
        except PartialRunError as exc:
            print(str(exc), file=sys.stderr)
            return 2
        resolved_by_test[name] = resolved
        partial = partial or is_partial(name, resolved)

    if not args.dry_config:
        stopped = _stop_if_llm_check_fails(cfg, tests)
        if stopped is not None:
            return stopped

    serving = os.environ.get("FZ152_SERVING_IMAGE") or _serving_image()
    run_dir = new_run_dir(serving or cfg.guardrails_image)
    copy_pins(run_dir)
    write_host_fingerprint(run_dir)
    config_payload = {
        **cfg.public_dict(),
        "tests": tests,
        "partial": partial,
        "flags": resolved_by_test,
        "serving_guardrails_image": serving,
        "started_utc": utc_now(),
        "dry_config": bool(args.dry_config),
    }
    write_json(run_dir / "meta" / "config.json", config_payload)
    if args.dry_config:
        write_sha256sums(run_dir)
        print(f"dry-config wrote {run_dir}", flush=True)
        return 0

    owned = None
    if not scan_responds(cfg.scan_url) and any(name in SET1_TESTS and name != "ru-pii" for name in tests):
        if cfg.runtime == "docker" or os.environ.get("FZ152_IN_DOCKER") == "1":
            owned = ensure_scan_container(cfg.guardrails_image, cfg.scan_url)
        elif not scan_responds(cfg.scan_url):
            print(f"scan API is not responding at {cfg.scan_url}", file=sys.stderr)
            return 2

    report = UsageReport(
        price_prompt_per_1m=cfg.price_prompt_per_1m,
        price_completion_per_1m=cfg.price_completion_per_1m,
    )
    results: dict[str, Any] = {}
    wall0 = time.time()
    failed = False
    try:
        for name in tests:
            print(f"=== {name} ===", flush=True)
            result, usage_row = _run_one(name, cfg=cfg, resolved=resolved_by_test[name], run_dir=run_dir)
            _record_result(report, results, result, usage_row)
            if result["status"] != "ok":
                failed = True
            write_json(run_dir / "meta" / "usage.json", report.as_dict())
            write_json(run_dir / "results" / "summary.json", results)
            write_checkpoint(run_dir, reason="in progress")
    except KeyboardInterrupt:
        write_json(run_dir / "meta" / "usage.json", report.as_dict())
        write_json(run_dir / "results" / "summary.json", results)
        write_checkpoint(run_dir, reason="interrupted")
        print(f"checkpoint saved: {run_dir / 'meta' / 'checkpoint.json'}", flush=True)
        print(f"uv run fz152-bench run --resume {run_dir}", flush=True)
        return 130
    finally:
        stop_owned_container(owned)

    return _finish_run(run_dir, report, results, cfg, partial=partial, failed=failed, wall0=wall0)


def _execute_resume(args: argparse.Namespace, cfg: Config) -> int:
    flags = collect_cli_flags(args)
    if flags:
        print("partial-run flags are not allowed with --resume", file=sys.stderr)
        return 2
    try:
        run_dir = resolve_run_dir(args.resume)
        plan = inspect_run(run_dir)
    except ResumeError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    print(format_plan(plan), flush=True)
    if args.dry_config:
        return 0

    saved = plan["config"]
    tests = list(plan["tests"])
    resolved_by_test = dict(saved.get("flags") or {})
    partial = bool(saved.get("partial"))
    pending = {item["test"]: item for item in plan["pending"]}
    stopped = _stop_if_llm_check_fails(cfg, list(pending))
    if stopped is not None:
        return stopped

    usage_path = run_dir / "meta" / "usage.json"
    summary_path = run_dir / "results" / "summary.json"
    prior_usage = json.loads(usage_path.read_text(encoding="utf-8")) if usage_path.is_file() else {"tests": []}
    report = UsageReport.from_dict(
        prior_usage,
        price_prompt_per_1m=cfg.price_prompt_per_1m,
        price_completion_per_1m=cfg.price_completion_per_1m,
    )
    results = json.loads(summary_path.read_text(encoding="utf-8")) if summary_path.is_file() else {}
    prior_wall = float((prior_usage.get("totals") or {}).get("all", {}).get("wall_elapsed_sec") or 0.0)

    needs_scan = any(name in SET1_TESTS and name != "ru-pii" for name in pending)
    owned = None
    if needs_scan and not scan_responds(cfg.scan_url):
        if cfg.runtime == "docker" or os.environ.get("FZ152_IN_DOCKER") == "1":
            owned = ensure_scan_container(cfg.guardrails_image, cfg.scan_url)
        else:
            print(f"scan API is not responding at {cfg.scan_url}", file=sys.stderr)
            return 2

    wall0 = time.time()
    failed = False
    try:
        for name in tests:
            if name not in pending:
                print(f"=== {name} skip ===", flush=True)
                continue
            resolved = dict(resolved_by_test.get(name) or resolve_partial(name, {}))
            print(f"=== {name} ===", flush=True)
            previous = report.drop_test(name)
            try:
                result, usage_row = _run_one(
                    name,
                    cfg=cfg,
                    resolved=resolved,
                    run_dir=run_dir,
                    resume=True,
                )
            except KeyboardInterrupt:
                if previous is not None:
                    report.tests.append(previous)
                raise
            if previous is not None and name in {"tau2", "tau"}:
                usage_row["elapsed_sec"] = previous.elapsed_sec + usage_row["elapsed_sec"]
                if previous.prompt_tokens and not usage_row["prompt_tokens"]:
                    usage_row["prompt_tokens"] = previous.prompt_tokens
                    usage_row["completion_tokens"] = previous.completion_tokens
                    usage_row["requests"] = previous.requests
                    usage_row["missing_usage"] = previous.missing_usage
            _record_result(report, results, result, usage_row)
            if result["status"] != "ok":
                failed = True
            write_json(run_dir / "meta" / "usage.json", report.as_dict())
            write_json(run_dir / "results" / "summary.json", results)
            write_checkpoint(run_dir, reason="in progress")
    except KeyboardInterrupt:
        write_json(run_dir / "meta" / "usage.json", report.as_dict())
        write_json(run_dir / "results" / "summary.json", results)
        write_checkpoint(run_dir, reason="interrupted")
        print(f"checkpoint saved: {run_dir / 'meta' / 'checkpoint.json'}", flush=True)
        print(f"uv run fz152-bench run --resume {run_dir}", flush=True)
        return 130
    finally:
        stop_owned_container(owned)

    return _finish_run(
        run_dir,
        report,
        results,
        cfg,
        partial=partial,
        failed=failed,
        wall0=wall0,
        prior_wall=prior_wall,
    )


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return int(exc.code or 0)

    if args.command == "vendors":
        download_vendors()
        return 0
    if args.command == "image":
        root = package_root()
        proc = subprocess.run(["docker", "build", "-t", "fz152-bench:local", str(root)])
        return int(proc.returncode)
    if args.command == "report":
        print(rebuild_report(Path(args.run)))
        return 0
    if args.command == "run":
        env_file = Path(args.env_file) if args.env_file else None
        cli = _cli_config(args)
        if args.resume:
            try:
                run_dir = resolve_run_dir(args.resume)
                saved = json.loads((run_dir / "meta" / "config.json").read_text(encoding="utf-8"))
            except (ResumeError, OSError, json.JSONDecodeError) as exc:
                print(str(exc), file=sys.stderr)
                return 2
            cli = _saved_cli(saved, cli)
        try:
            cfg = load_config(cli=cli, env_file=env_file)
        except ValueError as exc:
            print(str(exc), file=sys.stderr)
            return 2
        if cfg.runtime == "docker" and os.environ.get("FZ152_IN_DOCKER") != "1":
            bench_args = ["run"]
            # Reconstruct a stable argv from the parsed namespace.
            raw = list(argv) if argv is not None else sys.argv[1:]
            if raw and raw[0] == "run":
                bench_args = raw
            if cfg.llm_api_key:
                os.environ["FZ152_LLM_API_KEY"] = cfg.llm_api_key
            serving = _serving_image()
            if serving:
                os.environ["FZ152_SERVING_IMAGE"] = serving
            cache = package_root() / ".cache"
            (cache / "fz152-home").mkdir(parents=True, exist_ok=True)
            (cache / "huggingface").mkdir(parents=True, exist_ok=True)
            image = cfg.bench_image
            argv_docker = build_docker_run_argv(
                image=image,
                bench_args=bench_args,
                api_key=cfg.llm_api_key,
                workdir=str(package_root()),
            )
            return run_docker(argv_docker)
        if args.resume:
            return _execute_resume(args, cfg)
        return _execute_run(args, cfg)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())

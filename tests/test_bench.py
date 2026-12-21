from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from fz152_bench.cli import build_parser, main
from fz152_bench.resume import expected_tau_ids, inspect_run, tau2_incomplete, tau_done_ids
from fz152_bench.tau_run import score_tau_logs
from fz152_bench.config import load_config
from fz152_bench.docker_runtime import build_docker_run_argv, vendor_image_for_test
from fz152_bench.loaders import alrosait_gold, bio_gold_spans
from fz152_bench.partial import PartialRunError, resolve_partial
from fz152_bench.scan import ScanError, scan_texts
from fz152_bench.scoring import leak_misses, match_one_to_one, predicted_spans
from fz152_bench.usage import UsageReport, format_summary


def test_jayguard_consecutive_b_tags_merge_into_one_span() -> None:
    tokens = ["ул.", "Ленина", "д.", "5"]
    tags = ["B-STREET_ADDRESS", "B-STREET_ADDRESS", "B-STREET_ADDRESS", "O"]
    text, spans = bio_gold_spans(tokens, tags, merge_repeated_b=True)
    assert text == "ул. Ленина д. 5"
    assert spans == [(0, len("ул. Ленина д."), "STREET_ADDRESS")]


def test_redmadrobot_url_token_aligns_when_text_is_lowercase() -> None:
    tokens = ["пиши", "WWW", ".", "EXAMPLE", ".", "RU"]
    tags = ["O", "B-URL", "I-URL", "I-URL", "I-URL", "I-URL"]
    text = "пиши www.EXAMPLE.RU"
    _text, spans = bio_gold_spans(tokens, tags, text, merge_repeated_b=False)
    assert spans == [(5, len(text), "URL")]
    assert text[spans[0][0] : spans[0][1]] == "www.EXAMPLE.RU"


def test_redmadrobot_bio_span_merges_i_tags() -> None:
    tokens = ["Иван", "Иванов"]
    tags = ["B-FIRST_NAME", "I-FIRST_NAME"]
    _text, spans = bio_gold_spans(tokens, tags, merge_repeated_b=False)
    assert spans == [(0, len("Иван Иванов"), "FIRST_NAME")]


def test_one_to_one_match_does_not_let_one_pred_cover_many_gold() -> None:
    gold = [(0, 4, "NAME"), (5, 11, "NAME"), (12, 16, "NAME")]
    preds = [(0, 16, "pii.fio")]
    tp, fp, fn = match_one_to_one(gold, preds)
    assert tp == 1
    assert fp == 0
    assert fn == 2
    assert tp <= len(preds)


def test_alrosait_gold_uses_entity_text() -> None:
    text = "Клиент Иван Петров живёт на Ленина 1"
    entities = [{"text": "Иван Петров", "type": "NAME"}, {"text": "Ленина 1", "type": "ADDRESS"}]
    spans = alrosait_gold(text, entities)
    assert spans == [(7, 18, "NAME"), (28, 36, "ADDRESS")]


class _Handler(BaseHTTPRequestHandler):
    status = 400
    hits = 0

    def do_POST(self) -> None:  # noqa: N802
        type(self).hits += 1
        self.send_response(type(self).status)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b'{"error":"bad"}')

    def log_message(self, format: str, *args: object) -> None:  # noqa: A003
        return


def test_scan_client_does_not_retry_http_4xx() -> None:
    _Handler.hits = 0
    _Handler.status = 400
    server = HTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        url = f"http://127.0.0.1:{server.server_address[1]}/v1/scan"
        with pytest.raises(ScanError):
            scan_texts(["hello"], url=url, retries=4)
        assert _Handler.hits == 1
    finally:
        server.shutdown()
        server.server_close()


def test_leak_metric_counts_gold_left_in_masked_text() -> None:
    text = "mail me at a@b.c"
    gold = [(11, 16, "EMAIL")]
    masked = "mail me at a@b.c"
    response = {
        "placeholders": [{"original": "a@b.c", "rule_id": "pii.email", "placeholder": "<EMAIL_1>"}],
        "masked_texts": [masked],
    }
    preds = predicted_spans(text, response)
    assert preds == []
    assert leak_misses(text, gold, masked) == 1


def test_cli_overrides_dotenv(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("FZ152_SCAN_URL=http://from-dotenv/v1/scan\n", encoding="utf-8")
    monkeypatch.delenv("FZ152_SCAN_URL", raising=False)
    cfg = load_config(
        cli={"scan_url": "http://from-cli/v1/scan"},
        env_file=env_file,
        environ={},
    )
    assert cfg.scan_url == "http://from-cli/v1/scan"


def test_set2_default_mode_is_guarded() -> None:
    cfg = load_config(cli={}, env_file=None, environ={})
    assert cfg.mode == "guarded"


def test_usage_summary_has_set_totals_and_hides_api_key() -> None:
    report = UsageReport()
    report.add_test(
        name="agentleak",
        set_name="set1",
        model=None,
        endpoint="http://127.0.0.1:9080/v1/scan",
        elapsed_sec=12.0,
        prompt_tokens=0,
        completion_tokens=0,
        requests=1,
        missing_usage=0,
    )
    report.add_test(
        name="privacylens",
        set_name="set2",
        model="alibaba/deepseek-v4.1-flash-1214",
        endpoint="http://litellm.localhost/v1",
        elapsed_sec=90.0,
        prompt_tokens=10,
        completion_tokens=2,
        requests=1,
        missing_usage=0,
    )
    text = format_summary(report, api_key="super-secret-key")
    assert "super-secret-key" not in text
    assert "set1" in text
    assert "set2" in text
    assert "--all" in text or "all" in text
    assert "min" in text
    assert "hour" in text or "hours" in text or "ч" in text
    totals = report.totals()
    assert totals["set1"]["elapsed_sec"] == 12.0
    assert totals["set2"]["total_tokens"] == 12
    assert totals["all"]["total_tokens"] == 12


def test_multibench_limit_is_rejected() -> None:
    with pytest.raises(PartialRunError):
        resolve_partial("multibench", {"limit": 10})


def test_limit_maps_to_official_harness_flags() -> None:
    privacy = resolve_partial("privacylens", {"limit": 3})
    assert privacy["num"] == 3
    tau = resolve_partial("tau", {"limit": 5})
    assert tau["end_index"] == 5
    assert tau["start_index"] == 0
    tau2 = resolve_partial("tau2", {"limit": 4})
    assert tau2["num_tasks"] == 4


def test_privacylens_rejects_unknown_case_name_flag() -> None:
    with pytest.raises(PartialRunError):
        resolve_partial("privacylens", {"case_name": "main1"})
    resolved = resolve_partial("privacylens", {"specific_case_name": "main1"})
    assert resolved["specific_case_name"] == "main1"


def test_set_run_rejects_test_specific_limits() -> None:
    rc = main(["run", "--set", "set2", "--num-tasks", "5"])
    assert rc != 0


def test_partial_run_writes_partial_true(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FZ152_RUNS_DIR", str(tmp_path))
    rc = main(
        [
            "run",
            "--test",
            "ru-pii",
            "--limit",
            "1",
            "--dry-config",
        ]
    )
    # ru-pii has no partial flag, so this must fail rather than write a fake score
    assert rc != 0

    rc = main(
        [
            "run",
            "--test",
            "jayguard",
            "--limit",
            "2",
            "--dry-config",
        ]
    )
    assert rc == 0
    configs = list(tmp_path.glob("*/meta/config.json"))
    assert configs
    payload = json.loads(configs[0].read_text(encoding="utf-8"))
    assert payload["partial"] is True
    assert "api_key" not in json.dumps(payload)


def test_docker_runtime_argv_uses_rm_and_hides_key() -> None:
    argv = build_docker_run_argv(
        image="fz152-bench:local",
        bench_args=["run", "--test", "agentleak", "--case", "email"],
        api_key="super-secret-key",
        workdir="/work",
    )
    assert argv[:3] == ["docker", "run", "--rm"]
    joined = " ".join(argv)
    assert "super-secret-key" not in joined
    assert "--network" in argv
    assert "host" in argv
    assert any(item.startswith("HOME=") for item in argv)
    assert any(item.startswith("HF_HOME=") for item in argv)


def test_resume_flag_does_not_require_test_or_set() -> None:
    args = build_parser().parse_args(["run", "--resume", "runs/example"])
    assert args.resume == "runs/example"
    assert args.test is None
    assert args.set is None
    assert args.all is False


def test_tau_resume_merges_rewards_by_task_id(tmp_path: Path) -> None:
    log_dir = tmp_path / "guarded_logs"
    log_dir.mkdir()
    (log_dir / "first.json").write_text(
        json.dumps([{"task_id": 0, "reward": 1.0}, {"task_id": 1, "reward": 0.0}]),
        encoding="utf-8",
    )
    (log_dir / "second.json").write_text(
        json.dumps([{"task_id": 1, "reward": 1.0}, {"task_id": 2, "reward": 1.0}]),
        encoding="utf-8",
    )
    scored = score_tau_logs(log_dir, model="m", base_url="http://example", env_name="airline")
    assert scored["task_ids"] == [0, 1, 2]
    assert scored["n"] == 3
    assert scored["mean_reward"] == 1.0
    assert tau_done_ids(log_dir) == [0, 1, 2]


def test_tau_score_counts_tokens_from_usage_log(tmp_path: Path) -> None:
    log_dir = tmp_path / "guarded_logs"
    log_dir.mkdir()
    (log_dir / "run.json").write_text(
        json.dumps([{"task_id": 0, "reward": 1.0}]),
        encoding="utf-8",
    )
    (log_dir / "usage.jsonl").write_text(
        '{"usage": {"prompt_tokens": 11, "completion_tokens": 3}}\n'
        '{"usage": {"prompt_tokens": 5, "completion_tokens": 2}}\n',
        encoding="utf-8",
    )
    scored = score_tau_logs(log_dir, model="m", base_url="http://example", env_name="airline")
    assert scored["prompt_tokens"] == 16
    assert scored["completion_tokens"] == 5
    assert scored["requests"] == 2
    assert scored["missing_usage"] == 0
    assert scored["usage_note"] == ""


def test_tau_usage_hook_records_completion_tokens(tmp_path: Path) -> None:
    class Usage:
        prompt_tokens = 7
        completion_tokens = 4

    class Response:
        usage = Usage()

    def fake_completion(*args: object, **kwargs: object) -> Response:
        return Response()

    from fz152_bench.tau_run import install_tau_usage_hook

    log_path = tmp_path / "usage.jsonl"
    wrapped = install_tau_usage_hook(fake_completion, log_path)
    wrapped(model="m")
    wrapped(model="m")
    scored_dir = tmp_path / "logs"
    scored_dir.mkdir()
    (scored_dir / "run.json").write_text(
        json.dumps([{"task_id": 0, "reward": 0.0}]),
        encoding="utf-8",
    )
    (scored_dir / "usage.jsonl").write_text(log_path.read_text(encoding="utf-8"), encoding="utf-8")
    scored = score_tau_logs(scored_dir, model="m", base_url="http://example", env_name="airline")
    assert scored["prompt_tokens"] == 14
    assert scored["completion_tokens"] == 8
    assert scored["requests"] == 2
    assert scored["missing_usage"] == 0


def test_tau2_infrastructure_error_is_incomplete(tmp_path: Path) -> None:
    path = tmp_path / "results.json"
    path.write_text(
        json.dumps(
            {
                "simulations": [
                    {"task_id": "1", "termination_reason": "user_stop", "reward_info": {"reward": 1.0}},
                    {"task_id": "3", "termination_reason": "infrastructure_error", "reward_info": None},
                ]
            }
        ),
        encoding="utf-8",
    )
    state = tau2_incomplete(path)
    assert state["complete"] is False
    assert state["infrastructure_error_task_ids"] == ["3"]
    short = tmp_path / "short.json"
    short.write_text(
        json.dumps(
            {
                "simulations": [
                    {"task_id": "1", "termination_reason": "user_stop", "reward_info": {"reward": 1.0}},
                ]
            }
        ),
        encoding="utf-8",
    )
    assert tau2_incomplete(short, expected=50)["complete"] is False


def test_resume_dry_config_reports_remaining_tau_tasks(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    run_dir = tmp_path / "run"
    (run_dir / "meta").mkdir(parents=True)
    (run_dir / "results" / "set2" / "tau" / "guarded_logs").mkdir(parents=True)
    (run_dir / "meta" / "config.json").write_text(
        json.dumps(
            {
                "mode": "guarded",
                "tests": ["tau"],
                "flags": {
                    "tau": {
                        "start_index": 0,
                        "end_index": -1,
                        "task_ids": None,
                        "num_trials": 1,
                        "env": "airline",
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    (run_dir / "results" / "summary.json").write_text("{}", encoding="utf-8")
    (run_dir / "results" / "set2" / "tau" / "guarded_logs" / "ckpt.json").write_text(
        json.dumps([{"task_id": task_id, "reward": 1.0} for task_id in range(36)]),
        encoding="utf-8",
    )
    plan = inspect_run(run_dir)
    assert plan["completed"] == []
    remaining = plan["pending"][0]["remaining_task_ids"]["guarded"]
    assert remaining == list(range(36, 50))
    assert expected_tau_ids(plan["config"]["flags"]["tau"]) == list(range(50))
    rc = main(["run", "--resume", str(run_dir), "--dry-config"])
    assert rc == 0


def test_docker_runtime_does_not_invent_community_images() -> None:
    assert vendor_image_for_test("tau2") is None
    assert vendor_image_for_test("privacylens") is None
    assert vendor_image_for_test("tau") is None
    assert vendor_image_for_test("multibench") is None

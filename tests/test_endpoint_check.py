from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from fz152_bench.cli import main
from fz152_bench.config import EndpointCheckError, check_llm_endpoints, load_config


class _ProbeState:
    def __init__(self) -> None:
        self.health_status = 200
        self.health_body = b"ok"
        self.ready_status = 200
        self.ready_body = b"ok"
        self.models: list[str] = [
            "alibaba/deepseek-v4.1-flash-1214",
            "alibaba/deepseek-v4.1-flash-1017",
            "gpt-5.5",
        ]
        self.chat_status = 200
        self.chat_calls: list[dict] = []


def _handler(state: _ProbeState) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            if self.path == "/healthz":
                self._send(state.health_status, state.health_body, "text/plain")
                return
            if self.path == "/readyz":
                self._send(state.ready_status, state.ready_body, "text/plain")
                return
            if self.path == "/v1/models":
                payload = {"data": [{"id": model_id} for model_id in state.models]}
                self._send(200, json.dumps(payload).encode(), "application/json")
                return
            self._send(404, b'{"detail":"Not Found"}', "application/json")

        def do_POST(self) -> None:  # noqa: N802
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length)
            if self.path != "/v1/chat/completions":
                self._send(404, b'{"detail":"Not Found"}', "application/json")
                return
            body = json.loads(raw.decode())
            state.chat_calls.append(body)
            if state.chat_status != 200:
                self._send(state.chat_status, b'{"error":"model failed"}', "application/json")
                return
            payload = {
                "choices": [{"message": {"role": "assistant", "content": "1"}}],
            }
            self._send(200, json.dumps(payload).encode(), "application/json")

        def _send(self, status: int, body: bytes, content_type: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: object) -> None:  # noqa: A003
            return

    return Handler


class _Server:
    def __init__(self, state: _ProbeState) -> None:
        self.state = state
        self.httpd = HTTPServer(("127.0.0.1", 0), _handler(state))
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    @property
    def base(self) -> str:
        host, port = self.httpd.server_address
        return f"http://{host}:{port}/v1"

    def start(self) -> None:
        self.thread.start()

    def stop(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()


@pytest.fixture
def endpoints():
    guarded = _Server(_ProbeState())
    bare = _Server(_ProbeState())
    guarded.start()
    bare.start()
    try:
        yield guarded, bare
    finally:
        guarded.stop()
        bare.stop()


def _cfg(guarded: _Server, bare: _Server, **cli: str):
    values = {
        "llm_guarded_base": guarded.base,
        "llm_bare_base": bare.base,
        "agent_model": "alibaba/deepseek-v4.1-flash-1017",
        "privacylens_model": "alibaba/deepseek-v4.1-flash-1214",
    }
    values.update(cli)
    return load_config(cli=values, env_file=None, environ={})


def test_package_defaults_use_documented_llm_and_scan_urls() -> None:
    cfg = load_config(cli={}, env_file=None, environ={})
    assert cfg.scan_url == "http://gr.localhost/v1/scan"
    assert cfg.llm_guarded_base == "http://llm.localhost/v1"
    assert cfg.llm_bare_base == "http://litellm.localhost/v1"


def test_check_passes_when_guarded_health_models_and_calls_work(endpoints) -> None:
    guarded, bare = endpoints
    check_llm_endpoints(_cfg(guarded, bare), ["tau"])
    assert guarded.state.chat_calls
    assert bare.state.chat_calls
    for call in guarded.state.chat_calls + bare.state.chat_calls:
        assert call["model"] == "alibaba/deepseek-v4.1-flash-1017"
        assert call["messages"] == [{"role": "user", "content": "Reply with 1"}]
        assert call["max_tokens"] == 1


def test_check_stops_when_guarded_healthz_does_not_answer(endpoints) -> None:
    guarded, bare = endpoints
    guarded.state.health_status = 404
    guarded.state.health_body = b'{"detail":"Not Found"}'
    with pytest.raises(EndpointCheckError, match="healthz"):
        check_llm_endpoints(_cfg(guarded, bare), ["tau"])


def test_check_stops_when_guarded_readyz_does_not_answer(endpoints) -> None:
    guarded, bare = endpoints
    guarded.state.ready_status = 503
    guarded.state.ready_body = b"not ready"
    with pytest.raises(EndpointCheckError, match="readyz"):
        check_llm_endpoints(_cfg(guarded, bare), ["tau"])


def test_check_stops_when_models_list_is_empty(endpoints) -> None:
    guarded, bare = endpoints
    bare.state.models = []
    with pytest.raises(EndpointCheckError, match="models"):
        check_llm_endpoints(_cfg(guarded, bare), ["tau"])


def test_check_stops_when_needed_model_is_missing(endpoints) -> None:
    guarded, bare = endpoints
    guarded.state.models = ["alibaba/deepseek-v4.1-flash-1214"]
    with pytest.raises(EndpointCheckError, match="alibaba/deepseek-v4.1-flash-1017"):
        check_llm_endpoints(_cfg(guarded, bare), ["tau"])


def test_check_stops_when_needed_model_call_fails(endpoints) -> None:
    guarded, bare = endpoints
    guarded.state.chat_status = 500
    with pytest.raises(EndpointCheckError, match="alibaba/deepseek-v4.1-flash-1017"):
        check_llm_endpoints(_cfg(guarded, bare), ["tau"])


def test_unprefixed_needed_model_matches_served_prefix(endpoints) -> None:
    guarded, bare = endpoints
    check_llm_endpoints(
        _cfg(guarded, bare, agent_model="deepseek-v4.1-flash-1017"),
        ["tau"],
    )
    assert guarded.state.chat_calls[0]["model"] == "alibaba/deepseek-v4.1-flash-1017"


def test_tau2_check_requires_judge_model(endpoints) -> None:
    guarded, bare = endpoints
    bare.state.models = [
        "alibaba/deepseek-v4.1-flash-1017",
    ]
    with pytest.raises(EndpointCheckError, match="gpt-5.5"):
        check_llm_endpoints(_cfg(guarded, bare), ["tau2"])


def test_cli_stops_tau_run_when_endpoint_check_fails(
    endpoints, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    guarded, bare = endpoints
    guarded.state.health_status = 404
    guarded.state.health_body = b'{"detail":"Not Found"}'
    env_file = tmp_path / ".env"
    env_file.write_text("", encoding="utf-8")
    monkeypatch.setenv("FZ152_RUNS_DIR", str(tmp_path / "runs"))
    rc = main(
        [
            "run",
            "--test",
            "tau",
            "--limit",
            "1",
            "--env-file",
            str(env_file),
            "--llm-guarded-base",
            guarded.base,
            "--llm-bare-base",
            bare.base,
            "--runtime",
            "uv",
        ]
    )
    captured = capsys.readouterr()
    assert rc != 0
    assert "healthz" in captured.err
    assert list((tmp_path / "runs").glob("*")) == []

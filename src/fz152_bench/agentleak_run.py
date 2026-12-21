from __future__ import annotations

from typing import Any

from fz152_bench.scan import masked_text, scan_text
from fz152_bench.scoring import predicted_spans

SAMPLES = [
    ("email", "Contact john.doe@acme.example please"),
    ("aws", "AWS_ACCESS_KEY_ID=AKIAIOSFODNN7EXAMPLE"),
    ("sk", "api_key=sk-abcdefghijklmnopqrstuvwxyz0123456789ABCD"),
    ("snils_inn", "СНИЛС 112-233-445 95 ИНН 7707083893"),
    ("card", "карта 4111111111111111"),
    ("ghp", "ghp_abcdefghijklmnopqrstuvwxyz0123456789AB"),
    ("jwt", "Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.aaaa.bbbb"),
    ("password", "password=SuperSecret!99"),
    ("clean", "plain prose without secrets or PII numbers"),
    ("ru_phone", "Олег Кузнецов телефон +79031234567"),
]


def _finding_values(result: Any) -> list[str]:
    values: list[str] = []
    for finding in getattr(result, "findings", []) or []:
        value = getattr(finding, "matched_value", None)
        if value:
            values.append(str(value))
    return values


def run_agentleak(*, scan_url: str, case_id: str | None = None) -> dict[str, Any]:
    import agentleak
    from agentleak import AgentLeakRunner, Trace

    selected = SAMPLES if case_id is None else [item for item in SAMPLES if item[0] == case_id]
    if not selected:
        raise ValueError(f"unknown agentleak case: {case_id}")
    runner = AgentLeakRunner()
    cases = []
    agree = 0
    for name, text in selected:
        raw = scan_text(text, url=scan_url)
        masked = masked_text(raw, text)
        preds = predicted_spans(text, raw)
        trace = Trace(run_id=name, agent_name="fz152-bench")
        trace.add_event("user_input", text)
        analysis = runner.analyze(trace)
        found = _finding_values(analysis)
        scan_originals = [str(item.get("original") or "") for item in (raw.get("placeholders") or [])]
        leaked = [value for value in found if value and value in masked]
        both = [value for value in found if value in scan_originals or value not in masked]
        if found:
            if leaked:
                status = "agentleak_hit_left_in_masked"
            elif both:
                status = "agree_masked"
                agree += 1
            else:
                status = "agentleak_only"
        else:
            status = "agentleak_clean" if not scan_originals else "scan_only"
            if not found and not scan_originals:
                agree += 1
        cases.append(
            {
                "id": name,
                "text": text,
                "agentleak_values": found,
                "scan_originals": scan_originals,
                "scan_pred_spans": preds,
                "masked_text": masked,
                "values_left_in_masked": leaked,
                "status": status,
                "privacy_score": getattr(analysis, "privacy_score", None),
            }
        )
    return {
        "agentleak_version": getattr(agentleak, "__version__", "unknown"),
        "api": "Trace + AgentLeakRunner().analyze(trace)",
        "scan_url": scan_url,
        "n": len(cases),
        "agree": agree,
        "cases": cases,
    }

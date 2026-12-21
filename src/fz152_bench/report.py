from __future__ import annotations

import json
from pathlib import Path

from fz152_bench.usage import UsageReport, format_summary


def write_reports(run_dir: Path, report: UsageReport, results: dict) -> None:
    reports = run_dir / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Сводка прогона",
        "",
        f"Каталог: `{run_dir}`",
        "",
        "## Тесты",
        "",
    ]
    for name, payload in results.items():
        status = payload.get("status", "ok")
        lines.append(f"- `{name}`: {status}")
        metric = payload.get("metric")
        if metric is not None:
            lines.append(f"  - метрика: `{json.dumps(metric, ensure_ascii=False)}`")
    lines.extend(["", "## Время и токены", "", "```", format_summary(report), "```", ""])
    (reports / "summary.md").write_text("\n".join(lines), encoding="utf-8")


def rebuild_report(run_dir: Path) -> str:
    usage_path = run_dir / "meta" / "usage.json"
    payload = json.loads(usage_path.read_text(encoding="utf-8"))
    report = UsageReport()
    for row in payload.get("tests") or []:
        report.add_test(
            name=row["name"],
            set_name=row["set"],
            model=row.get("model"),
            endpoint=row["endpoint"],
            elapsed_sec=float(row["elapsed_sec"]),
            prompt_tokens=int(row["prompt_tokens"]),
            completion_tokens=int(row["completion_tokens"]),
            requests=int(row.get("requests") or 0),
            missing_usage=int(row.get("missing_usage") or 0),
            status=row.get("status") or "ok",
            note=row.get("note") or "",
        )
    results = {}
    results_dir = run_dir / "results"
    if results_dir.exists():
        for path in sorted(results_dir.rglob("*.json")):
            results[str(path.relative_to(results_dir))] = {"status": "recorded"}
    write_reports(run_dir, report, results)
    return format_summary(report)

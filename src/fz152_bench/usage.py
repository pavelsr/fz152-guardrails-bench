from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


def _minutes(seconds: float) -> float:
    return round(seconds / 60.0, 4)


def _hours(seconds: float) -> float:
    return round(seconds / 3600.0, 6)


@dataclass
class TestUsage:
    name: str
    set_name: str
    model: str | None
    endpoint: str
    elapsed_sec: float
    prompt_tokens: int
    completion_tokens: int
    requests: int
    missing_usage: int
    status: str = "ok"
    note: str = ""

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens

    def as_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "set": self.set_name,
            "model": self.model,
            "endpoint": self.endpoint,
            "elapsed_sec": self.elapsed_sec,
            "elapsed_min": _minutes(self.elapsed_sec),
            "elapsed_hours": _hours(self.elapsed_sec),
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "total_tokens": self.total_tokens,
            "requests": self.requests,
            "missing_usage": self.missing_usage,
            "status": self.status,
            "note": self.note,
        }


@dataclass
class UsageReport:
    tests: list[TestUsage] = field(default_factory=list)
    price_prompt_per_1m: float | None = None
    price_completion_per_1m: float | None = None
    wall_elapsed_sec: float | None = None

    def add_test(
        self,
        *,
        name: str,
        set_name: str,
        model: str | None,
        endpoint: str,
        elapsed_sec: float,
        prompt_tokens: int,
        completion_tokens: int,
        requests: int,
        missing_usage: int,
        status: str = "ok",
        note: str = "",
    ) -> None:
        self.tests.append(
            TestUsage(
                name=name,
                set_name=set_name,
                model=model,
                endpoint=endpoint,
                elapsed_sec=elapsed_sec,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                requests=requests,
                missing_usage=missing_usage,
                status=status,
                note=note,
            )
        )

    def _sum(self, rows: list[TestUsage]) -> dict[str, Any]:
        elapsed = sum(row.elapsed_sec for row in rows)
        prompt = sum(row.prompt_tokens for row in rows)
        completion = sum(row.completion_tokens for row in rows)
        return {
            "elapsed_sec": elapsed,
            "elapsed_min": _minutes(elapsed),
            "elapsed_hours": _hours(elapsed),
            "prompt_tokens": prompt,
            "completion_tokens": completion,
            "total_tokens": prompt + completion,
            "requests": sum(row.requests for row in rows),
            "missing_usage": sum(row.missing_usage for row in rows),
            "n_tests": len(rows),
        }

    def totals(self) -> dict[str, dict[str, Any]]:
        set1 = [row for row in self.tests if row.set_name == "set1"]
        set2 = [row for row in self.tests if row.set_name == "set2"]
        all_rows = list(self.tests)
        totals = {"set1": self._sum(set1), "set2": self._sum(set2), "all": self._sum(all_rows)}
        if self.wall_elapsed_sec is not None:
            totals["all"]["wall_elapsed_sec"] = self.wall_elapsed_sec
            totals["all"]["wall_elapsed_min"] = _minutes(self.wall_elapsed_sec)
            totals["all"]["wall_elapsed_hours"] = _hours(self.wall_elapsed_sec)
        return totals

    def cost(self) -> dict[str, Any]:
        if self.price_prompt_per_1m is None or self.price_completion_per_1m is None:
            return {
                "cost": None,
                "reason": "price not set: FZ152_PRICE_PROMPT_PER_1M and FZ152_PRICE_COMPLETION_PER_1M",
            }
        totals = self.totals()["all"]
        value = (
            totals["prompt_tokens"] * self.price_prompt_per_1m
            + totals["completion_tokens"] * self.price_completion_per_1m
        ) / 1_000_000
        return {"cost": value, "reason": None}

    def as_dict(self) -> dict[str, Any]:
        return {
            "tests": [row.as_dict() for row in self.tests],
            "totals": self.totals(),
            "cost": self.cost(),
        }

    @classmethod
    def from_dict(
        cls,
        payload: dict[str, Any],
        *,
        price_prompt_per_1m: float | None = None,
        price_completion_per_1m: float | None = None,
    ) -> UsageReport:
        report = cls(
            price_prompt_per_1m=price_prompt_per_1m,
            price_completion_per_1m=price_completion_per_1m,
        )
        for row in payload.get("tests") or []:
            report.add_test(
                name=row["name"],
                set_name=row["set"],
                model=row.get("model"),
                endpoint=row["endpoint"],
                elapsed_sec=float(row["elapsed_sec"]),
                prompt_tokens=int(row.get("prompt_tokens") or 0),
                completion_tokens=int(row.get("completion_tokens") or 0),
                requests=int(row.get("requests") or 0),
                missing_usage=int(row.get("missing_usage") or 0),
                status=row.get("status") or "ok",
                note=row.get("note") or "",
            )
        return report

    def drop_test(self, name: str) -> TestUsage | None:
        kept: list[TestUsage] = []
        removed: TestUsage | None = None
        for row in self.tests:
            if row.name == name and removed is None:
                removed = row
            else:
                kept.append(row)
        self.tests = kept
        return removed


def format_summary(report: UsageReport, api_key: str | None = None, partial: bool = False) -> str:
    del api_key  # never print secrets
    lines = [
        "test | set | model | endpoint | min | hours | prompt | completion | total | cost",
    ]
    cost_info = report.cost()
    for row in report.tests:
        lines.append(
            " | ".join(
                [
                    row.name,
                    row.set_name,
                    row.model or "-",
                    row.endpoint,
                    f"{_minutes(row.elapsed_sec)} min",
                    f"{_hours(row.elapsed_sec)} hours",
                    str(row.prompt_tokens),
                    str(row.completion_tokens),
                    str(row.total_tokens),
                    "null" if cost_info["cost"] is None else str(cost_info["cost"]),
                ]
            )
        )
    totals = report.totals()
    for label in ("set1", "set2", "all"):
        block = totals[label]
        title = "--all" if label == "all" else label
        lines.append(
            f"{title} | min {block['elapsed_min']} | hours {block['elapsed_hours']} | "
            f"prompt {block['prompt_tokens']} | completion {block['completion_tokens']} | "
            f"total {block['total_tokens']}"
        )
    if partial:
        lines.append("partial: true")
    if cost_info["cost"] is None:
        lines.append(f"cost: null ({cost_info['reason']})")
    else:
        lines.append(f"cost: {cost_info['cost']}")
    return "\n".join(lines)

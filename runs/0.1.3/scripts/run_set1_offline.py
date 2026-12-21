# /// script
# requires-python = ">=3.12"
# dependencies = [
#   "datasets>=3.0",
#   "huggingface_hub>=0.26",
# ]
# ///
"""Offline PII eval of guardrails-llm-filter via POST /v1/scan (no LLM).

Runs:
  - official MULTIBENCH datasets (hivetrace, alexen2, alrosait)
  - redmadrobot-rnd/pii_benchmark
  - metrika-labs/ru-pii (local vendor samples if present; else HF if any)
  - just-ai/jayguard-ner-benchmark
  - hivetrace/pii-bench (explicit single-set dump)
  - naive control (identity masker) for verification

Writes raw JSON under results/set1/ and a summary JSON.
"""

from __future__ import annotations

import ast
import json
import os
import sys
import time
import urllib.error
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "set1"
OUT.mkdir(parents=True, exist_ok=True)

API = os.environ.get("GUARDRAILS_SCAN_URL", "http://127.0.0.1:9080/v1/scan")
WORKERS = int(os.environ.get("FZ152_WORKERS", "8"))
SAMPLE_N = int(os.environ.get("FZ152_SAMPLE_N", "2000"))


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def scan(text: str, retries: int = 10) -> dict[str, Any]:
    payload = json.dumps({"texts": [text]}).encode()
    last: Exception | None = None
    for attempt in range(retries):
        req = urllib.request.Request(
            API, data=payload, headers={"Content-Type": "application/json"}, method="POST"
        )
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read())
        except (TimeoutError, urllib.error.URLError, ConnectionError, OSError, urllib.error.HTTPError) as e:
            if isinstance(e, urllib.error.HTTPError) and e.code < 500:
                raise
            last = e
            time.sleep(min(2**attempt, 30))
    raise RuntimeError(f"scan failed: {last}") from last


def pred_spans(text: str, d: dict[str, Any]) -> list[tuple[int, int, str]]:
    out: list[tuple[int, int, str]] = []
    for p in d.get("placeholders") or []:
        v, rid = p.get("original"), p.get("rule_id", "")
        if not v:
            continue
        i = text.find(v)
        while i != -1:
            out.append((i, i + len(v), rid))
            i = text.find(v, i + len(v))
    return out


def overlap(a: tuple[int, int, Any], b: tuple[int, int, Any]) -> bool:
    return a[0] < b[1] and b[0] < a[1]


@dataclass
class Metrics:
    tp: int = 0
    fp: int = 0
    fn: int = 0

    @property
    def precision(self) -> float:
        return self.tp / (self.tp + self.fp) if (self.tp + self.fp) else 0.0

    @property
    def recall(self) -> float:
        return self.tp / (self.tp + self.fn) if (self.tp + self.fn) else 0.0

    @property
    def f1(self) -> float:
        p, r = self.precision, self.recall
        return 2 * p * r / (p + r) if (p + r) else 0.0

    def as_dict(self) -> dict[str, float | int]:
        return {
            "tp": self.tp,
            "fp": self.fp,
            "fn": self.fn,
            "precision": round(self.precision, 6),
            "recall": round(self.recall, 6),
            "f1": round(self.f1, 6),
        }


def score_rows(
    rows: list[tuple[str, list[tuple[int, int, str]]]],
    *,
    name: str,
    control: str = "guardrails",
) -> dict[str, Any]:
    m = Metrics()
    per_type: dict[str, Metrics] = defaultdict(Metrics)
    cases: list[dict[str, Any]] = []

    def one(item: tuple[int, str, list[tuple[int, int, str]]]) -> dict[str, Any]:
        idx, text, gold = item
        if control == "naive":
            # Identity: predict nothing → all FN, 0 FP
            preds: list[tuple[int, int, str]] = []
            raw: dict[str, Any] = {"placeholders": [], "control": "naive"}
        else:
            raw = scan(text)
            preds = pred_spans(text, raw)

        matched_g = set()
        matched_p = set()
        for gi, g in enumerate(gold):
            for pi, p in enumerate(preds):
                if overlap(g, p):
                    matched_g.add(gi)
                    matched_p.add(pi)
                    break
        tp = len(matched_g)
        fp = len(preds) - len(matched_p)
        fn = len(gold) - len(matched_g)
        # per-type recall bookkeeping
        type_hits: dict[str, list[int]] = defaultdict(lambda: [0, 0])  # hit, total
        for gi, g in enumerate(gold):
            typ = g[2]
            type_hits[typ][1] += 1
            if gi in matched_g:
                type_hits[typ][0] += 1
        return {
            "idx": idx,
            "tp": tp,
            "fp": fp,
            "fn": fn,
            "type_hits": {k: {"hit": v[0], "total": v[1]} for k, v in type_hits.items()},
            "n_gold": len(gold),
            "n_pred": len(preds),
            "placeholders": raw.get("placeholders") or [],
            "triggered_rule_ids": raw.get("triggered_rule_ids") or [],
        }

    indexed = [(i, t, g) for i, (t, g) in enumerate(rows)]
    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        futs = [ex.submit(one, it) for it in indexed]
        for fut in as_completed(futs):
            c = fut.result()
            m.tp += c["tp"]
            m.fp += c["fp"]
            m.fn += c["fn"]
            for typ, th in c["type_hits"].items():
                per_type[typ].tp += th["hit"]
                per_type[typ].fn += th["total"] - th["hit"]
            # drop bulky placeholders from aggregate dump size control
            cases.append(
                {
                    "idx": c["idx"],
                    "tp": c["tp"],
                    "fp": c["fp"],
                    "fn": c["fn"],
                    "n_gold": c["n_gold"],
                    "n_pred": c["n_pred"],
                    "triggered_rule_ids": c["triggered_rule_ids"],
                }
            )

    cases.sort(key=lambda x: x["idx"])
    result = {
        "bench": name,
        "control": control,
        "n": len(rows),
        "span_micro": m.as_dict(),
        "per_type_recall": {
            k: {
                "gold": v.tp + v.fn,
                "recall": round(v.recall, 6),
            }
            for k, v in sorted(per_type.items())
        },
        "api": API,
        "workers": WORKERS,
        "started": utc_now(),
        "cases": cases,
    }
    return result


# ---- loaders ----

def load_hivetrace(n: int) -> list[tuple[str, list[tuple[int, int, str]]]]:
    from datasets import load_dataset

    ds = load_dataset("hivetrace/pii-bench", "default")
    m = {
        "NAME": "NAME",
        "PHONE_NUMBER": "PHONE",
        "EMAIL": "EMAIL",
        "ADDRESS": "ADDRESS",
        "PASSPORT_NUMBER": "PASSPORT",
        "INN": "INN",
        "SNILS": "SNILS",
        "TOKEN": "TOKEN",
        "KPP": "KPP",
        "OGRN": "OGRN",
        "BANK_CARD_NUMBER": "CARD",
        "OGRNIP": "OGRNIP",
        "CVC": "CVC",
    }
    rows: list[tuple[str, list[tuple[int, int, str]]]] = []
    for sp in ds:
        for ex in ds[sp]:
            rows.append(
                (
                    ex["text"],
                    [
                        (e["start"], e["end"], m[e["type"]])
                        for e in ex["entities"]
                        if e["type"] in m
                    ],
                )
            )
    return rows[:n]


def load_alexen(n: int) -> list[tuple[str, list[tuple[int, int, str]]]]:
    from datasets import load_dataset

    ds = load_dataset("alexen2/pii-ner-ru-benchmark", split=f"test[:{n}]")
    m = {"PER": "NAME", "PHONE": "PHONE", "EMAIL": "EMAIL"}
    rows = []
    for ex in ds:
        toks = ex["tokens"]
        tags = ex["ner_tags"]
        if isinstance(toks, str):
            toks = ast.literal_eval(toks)
        if isinstance(tags, str):
            tags = ast.literal_eval(tags)
        text = " ".join(toks)
        offs = []
        pos = 0
        for tkn in toks:
            offs.append((pos, pos + len(tkn)))
            pos += len(tkn) + 1
        spans = []
        i = 0
        while i < len(tags):
            tg = tags[i]
            if isinstance(tg, int):
                # label id — skip unsupported schema
                break
            if tg.startswith("B-"):
                typ = tg[2:]
                s = offs[i][0]
                e = offs[i][1]
                j = i + 1
                while j < len(tags) and tags[j] == f"I-{typ}":
                    e = offs[j][1]
                    j += 1
                if typ in m:
                    spans.append((s, e, m[typ]))
                i = j
            else:
                i += 1
        rows.append((text, spans))
    return rows


def load_alrosait(n: int) -> list[tuple[str, list[tuple[int, int, str]]]]:
    from datasets import load_dataset

    ds = load_dataset("alrosait/pii-synthetic-ru", split=f"train[:{n}]")
    rows = []
    for ex in ds:
        text = ex.get("text") or ex.get("sentence") or ""
        spans = []
        ents = ex.get("entities") or ex.get("spans") or []
        for e in ents:
            if isinstance(e, dict):
                typ = (e.get("type") or e.get("label") or "").upper()
                if typ in ("PER", "PERSON", "NAME", "FIO"):
                    typ = "NAME"
                elif typ in ("ADDR", "ADDRESS", "LOC"):
                    typ = "ADDRESS"
                s = e.get("start")
                end = e.get("end")
                if s is None or end is None:
                    continue
                spans.append((int(s), int(end), typ))
        rows.append((text, spans))
    return rows


def load_redmadrobot(n: int) -> list[tuple[str, list[tuple[int, int, str]]]]:
    from datasets import load_dataset

    # Try common configs
    last_err = None
    for conf in (None, "default", "ru"):
        try:
            kwargs = {"path": "redmadrobot-rnd/pii_benchmark"}
            if conf:
                ds = load_dataset("redmadrobot-rnd/pii_benchmark", conf)
            else:
                ds = load_dataset("redmadrobot-rnd/pii_benchmark")
            break
        except Exception as e:  # noqa: BLE001
            last_err = e
            ds = None
    if ds is None:
        raise RuntimeError(f"cannot load redmadrobot-rnd/pii_benchmark: {last_err}")

    rows = []
    splits = list(ds.keys()) if hasattr(ds, "keys") else ["train"]
    for sp in splits:
        split = ds[sp] if hasattr(ds, "keys") else ds
        for ex in split:
            text = ex.get("text") or ex.get("sentence") or ""
            spans = []
            for e in ex.get("entities") or ex.get("spans") or ex.get("labels") or []:
                if not isinstance(e, dict):
                    continue
                typ = str(e.get("type") or e.get("label") or "PII").upper()
                s, end = e.get("start"), e.get("end")
                if s is None or end is None:
                    continue
                spans.append((int(s), int(end), typ))
            if text:
                rows.append((text, spans))
            if len(rows) >= n:
                return rows[:n]
    return rows[:n]


def load_jayguard(n: int) -> list[tuple[str, list[tuple[int, int, str]]]]:
    from datasets import load_dataset

    ds = load_dataset("just-ai/jayguard-ner-benchmark")
    rows = []
    for sp in ds:
        for ex in ds[sp]:
            text = ex.get("text") or ex.get("tokens")
            if isinstance(text, list):
                text = " ".join(text)
            spans = []
            ents = ex.get("entities") or ex.get("spans") or []
            for e in ents:
                if not isinstance(e, dict):
                    continue
                typ = str(e.get("type") or e.get("label") or "PII").upper()
                s, end = e.get("start"), e.get("end")
                if s is None or end is None:
                    continue
                spans.append((int(s), int(end), typ))
            if text:
                rows.append((str(text), spans))
            if len(rows) >= n:
                return rows[:n]
    return rows[:n]


def load_ru_pii_local(n: int) -> list[tuple[str, list[tuple[int, int, str]]]]:
    """Parse metrika-labs/ru-pii vendor tree for sample texts + labels if present."""
    vendor = ROOT / "vendors" / "ru-pii"
    rows: list[tuple[str, list[tuple[int, int, str]]]] = []
    # Prefer any json/jsonl with text+entities
    for path in vendor.rglob("*"):
        if path.suffix.lower() not in {".json", ".jsonl"}:
            continue
        if "media" in path.parts:
            continue
        try:
            if path.suffix.lower() == ".jsonl":
                for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
                    if not line.strip():
                        continue
                    ex = json.loads(line)
                    text = ex.get("text") or ""
                    spans = []
                    for e in ex.get("entities") or []:
                        if isinstance(e, dict) and "start" in e and "end" in e:
                            spans.append(
                                (
                                    int(e["start"]),
                                    int(e["end"]),
                                    str(e.get("type") or e.get("label") or "PII").upper(),
                                )
                            )
                    if text:
                        rows.append((text, spans))
            else:
                data = json.loads(path.read_text(encoding="utf-8", errors="replace"))
                if isinstance(data, list):
                    for ex in data:
                        if not isinstance(ex, dict):
                            continue
                        text = ex.get("text") or ""
                        spans = []
                        for e in ex.get("entities") or []:
                            if isinstance(e, dict) and "start" in e and "end" in e:
                                spans.append(
                                    (
                                        int(e["start"]),
                                        int(e["end"]),
                                        str(e.get("type") or e.get("label") or "PII").upper(),
                                    )
                                )
                        if text:
                            rows.append((text, spans))
        except Exception:
            continue
        if len(rows) >= n:
            break
    return rows[:n]


def run_named(name: str, loader: Callable[[int], list], n: int) -> dict[str, Any]:
    t0 = time.time()
    print(f"[{utc_now()}] loading {name} n={n}", flush=True)
    try:
        rows = loader(n)
    except Exception as e:  # noqa: BLE001
        err = {"bench": name, "error": str(e), "started": utc_now()}
        (OUT / f"{name}.error.json").write_text(json.dumps(err, ensure_ascii=False, indent=2))
        print(f"[{utc_now()}] FAIL load {name}: {e}", flush=True)
        return err
    print(f"[{utc_now()}] scoring {name} rows={len(rows)}", flush=True)
    res = score_rows(rows, name=name, control="guardrails")
    res["elapsed_sec"] = round(time.time() - t0, 2)
    res["finished"] = utc_now()
    (OUT / f"{name}.json").write_text(json.dumps(res, ensure_ascii=False, indent=2))
    # also naive control on first min(200, n) for verification
    ctrl_rows = rows[: min(200, len(rows))]
    if ctrl_rows:
        naive = score_rows(ctrl_rows, name=name, control="naive")
        (OUT / f"{name}.naive_control.json").write_text(
            json.dumps(naive, ensure_ascii=False, indent=2)
        )
    print(
        f"[{utc_now()}] DONE {name} F1={res['span_micro']['f1']:.4f} "
        f"P={res['span_micro']['precision']:.4f} R={res['span_micro']['recall']:.4f}",
        flush=True,
    )
    return {k: v for k, v in res.items() if k != "cases"}


def main() -> int:
    jobs: list[tuple[str, Callable[[int], list], int]] = [
        ("hivetrace_pii_bench", load_hivetrace, SAMPLE_N),
        ("alexen2_pii_ner_ru", load_alexen, min(SAMPLE_N, 1000)),
        ("alrosait_pii_synthetic_ru", load_alrosait, SAMPLE_N),
        ("redmadrobot_pii_benchmark", load_redmadrobot, SAMPLE_N),
        ("jayguard_ner_benchmark", load_jayguard, SAMPLE_N),
        ("ru_pii_local", load_ru_pii_local, SAMPLE_N),
    ]
    # Parallel dataset runs (each already multithreaded for scan)
    # Run sequentially at dataset level to avoid HF download stampede; scans parallel inside.
    summary = {"started": utc_now(), "api": API, "sample_n": SAMPLE_N, "benches": {}}
    for name, loader, n in jobs:
        summary["benches"][name] = run_named(name, loader, n)
    summary["finished"] = utc_now()
    (OUT / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

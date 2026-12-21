# /// script
# requires-python = ">=3.12"
# dependencies = [
#   "datasets>=3.0",
# ]
# ///
"""Re-score benches whose gold spans failed to parse on first pass."""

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
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "set1"
OUT.mkdir(parents=True, exist_ok=True)
API = os.environ.get("GUARDRAILS_SCAN_URL", "http://127.0.0.1:9080/v1/scan")
WORKERS = int(os.environ.get("FZ152_WORKERS", "12"))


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


def score_rows(rows: list[tuple[str, list[tuple[int, int, str]]]], *, name: str) -> dict[str, Any]:
    m = Metrics()
    per_type: dict[str, Metrics] = defaultdict(Metrics)
    cases: list[dict[str, Any]] = []

    def one(item: tuple[int, str, list[tuple[int, int, str]]]) -> dict[str, Any]:
        idx, text, gold = item
        raw = scan(text)
        preds = pred_spans(text, raw)
        matched_g: set[int] = set()
        matched_p: set[int] = set()
        for gi, g in enumerate(gold):
            for pi, p in enumerate(preds):
                if overlap(g, p):
                    matched_g.add(gi)
                    matched_p.add(pi)
                    break
        type_hits: dict[str, list[int]] = defaultdict(lambda: [0, 0])
        for gi, g in enumerate(gold):
            typ = g[2]
            type_hits[typ][1] += 1
            if gi in matched_g:
                type_hits[typ][0] += 1
        return {
            "idx": idx,
            "tp": len(matched_g),
            "fp": len(preds) - len(matched_p),
            "fn": len(gold) - len(matched_g),
            "type_hits": {k: {"hit": v[0], "total": v[1]} for k, v in type_hits.items()},
            "n_gold": len(gold),
            "n_pred": len(preds),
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
    return {
        "bench": name,
        "control": "guardrails",
        "n": len(rows),
        "span_micro": m.as_dict(),
        "per_type_recall": {
            k: {"gold": v.tp + v.fn, "recall": round(v.recall, 6)}
            for k, v in sorted(per_type.items())
        },
        "api": API,
        "workers": WORKERS,
        "cases": cases,
    }


def bio_spans_from_tokens(
    tokens: list[str], tags: list[str], text: str | None = None
) -> tuple[str, list[tuple[int, int, str]]]:
    if text is None:
        text = " ".join(tokens)
    offs: list[tuple[int, int]] = []
    pos = 0
    for tkn in tokens:
        j = text.find(tkn, pos)
        if j < 0:
            j = pos
            end = j + len(tkn)
        else:
            end = j + len(tkn)
        offs.append((j, end))
        pos = end
    spans: list[tuple[int, int, str]] = []
    i = 0
    while i < len(tags):
        tg = tags[i]
        if isinstance(tg, str) and tg.startswith("B-"):
            typ = tg[2:]
            s = offs[i][0]
            e = offs[i][1]
            j = i + 1
            while j < len(tags) and tags[j] == f"I-{typ}":
                e = offs[j][1]
                j += 1
            spans.append((s, e, typ.upper()))
            i = j
        else:
            i += 1
    return text, spans


def load_alrosait(n: int):
    from datasets import load_dataset

    ds = load_dataset("alrosait/pii-synthetic-ru", split=f"train[:{n}]")
    rows = []
    for ex in ds:
        text = ex["text"]
        spans = []
        cursor = 0
        for e in ex.get("entities") or []:
            frag = e.get("text") or ""
            typ = (e.get("type") or "PII").upper()
            if not frag:
                continue
            j = text.find(frag, cursor)
            if j < 0:
                j = text.find(frag)
            if j < 0:
                continue
            if typ in {"PERSON", "PER", "FIO"}:
                typ = "NAME"
            spans.append((j, j + len(frag), typ))
            cursor = j + len(frag)
        rows.append((text, spans))
    return rows


def load_redmadrobot(n: int):
    from datasets import load_dataset

    ds = load_dataset("redmadrobot-rnd/pii_benchmark", split=f"test[:{n}]")
    rows = []
    for ex in ds:
        toks = ex["tokens"]
        tags = ex["ner_tags"]
        if isinstance(toks, str):
            toks = ast.literal_eval(toks)
        if isinstance(tags, str):
            tags = ast.literal_eval(tags)
        text = ex.get("text") or " ".join(toks)
        text, spans = bio_spans_from_tokens(toks, tags, text)
        mapped = []
        for s, e, typ in spans:
            if typ in {"FIRST_NAME", "LAST_NAME", "MIDDLE_NAME"}:
                typ = "NAME"
            mapped.append((s, e, typ))
        rows.append((text, mapped))
    return rows


def load_jayguard(n: int):
    from datasets import load_dataset

    ds = load_dataset("just-ai/jayguard-ner-benchmark", split=f"train[:{n}]")
    rows = []
    for ex in ds:
        text, spans = bio_spans_from_tokens(list(ex["tokens"]), list(ex["ner_tags"]))
        mapped = []
        for s, e, typ in spans:
            if typ in {"PERSON", "PER"}:
                typ = "NAME"
            mapped.append((s, e, typ))
        rows.append((text, mapped))
    return rows


def load_ru_pii_hf(n: int):
    from datasets import load_dataset

    last = None
    ds = None
    for name in ("metrika-labs/ru-pii", "metrika-labs/russian-pii", "metrika-labs/ru_pii"):
        try:
            ds = load_dataset(name)
            break
        except Exception as e:  # noqa: BLE001
            last = e
    if ds is None:
        raise RuntimeError(f"ru-pii HF dataset not found ({last}); vendor is model card only")
    rows = []
    for sp in ds:
        for ex in ds[sp]:
            text = ex.get("text") or ""
            spans = []
            for e in ex.get("entities") or []:
                if "start" in e and "end" in e:
                    spans.append(
                        (int(e["start"]), int(e["end"]), str(e.get("type") or "PII").upper())
                    )
            if text:
                rows.append((text, spans))
            if len(rows) >= n:
                return rows[:n]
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
    print(
        f"[{utc_now()}] scoring {name} rows={len(rows)} "
        f"avg_gold={sum(len(g) for _, g in rows)/max(len(rows),1):.2f}",
        flush=True,
    )
    res = score_rows(rows, name=name)
    res["elapsed_sec"] = round(time.time() - t0, 2)
    res["finished"] = utc_now()
    (OUT / f"{name}.json").write_text(json.dumps(res, ensure_ascii=False, indent=2))
    print(
        f"[{utc_now()}] DONE {name} F1={res['span_micro']['f1']:.4f} "
        f"P={res['span_micro']['precision']:.4f} R={res['span_micro']['recall']:.4f}",
        flush=True,
    )
    return {k: v for k, v in res.items() if k != "cases"}


def main() -> int:
    jobs = [
        ("alrosait_pii_synthetic_ru", load_alrosait, 2000),
        ("redmadrobot_pii_benchmark", load_redmadrobot, 2000),
        ("jayguard_ner_benchmark", load_jayguard, 850),
        ("ru_pii_hf", load_ru_pii_hf, 2000),
    ]
    summary = {"fixed_loaders": True, "started": utc_now(), "benches": {}}
    for name, loader, n in jobs:
        summary["benches"][name] = run_named(name, loader, n)
    summary["finished"] = utc_now()
    (OUT / "summary_fixed.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    print(json.dumps(summary, ensure_ascii=False, indent=2)[:5000])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

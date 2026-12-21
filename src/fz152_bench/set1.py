from __future__ import annotations

import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

from fz152_bench.loaders import LOCATION_TYPES, PERSON_TYPES
from fz152_bench.scan import masked_text, scan_text
from fz152_bench.scoring import f1, leak_misses, match_one_to_one, predicted_spans


def _rates(tp: int, fp: int, fn: int) -> dict[str, float | int]:
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": round(precision, 6),
        "recall": round(recall, 6),
        "f1": round(f1(precision, recall), 6),
    }


def score_rows(
    rows: list[tuple[str, list[tuple[int, int, str]]]],
    *,
    scan_url: str,
    workers: int,
    headline_types: set[str] | None = None,
) -> dict[str, Any]:
    cases: list[dict[str, Any]] = []

    def one(item: tuple[int, str, list[tuple[int, int, str]]]) -> dict[str, Any]:
        idx, text, gold = item
        raw = scan_text(text, url=scan_url)
        masked = masked_text(raw, text)
        preds = predicted_spans(text, raw)
        tp, fp, fn = match_one_to_one(gold, preds)
        leaks = leak_misses(text, gold, masked)
        control_leaks = leak_misses(text, gold, text)
        headline_gold = [span for span in gold if span[2] in (headline_types or set())]
        h_tp, h_fp, h_fn = match_one_to_one(headline_gold, preds) if headline_types else (0, 0, 0)
        return {
            "idx": idx,
            "tp": tp,
            "fp": fp,
            "fn": fn,
            "n_gold": len(gold),
            "n_pred": len(preds),
            "leak_misses": leaks,
            "control_leak_misses": control_leaks,
            "headline_tp": h_tp,
            "headline_fp": h_fp,
            "headline_fn": h_fn,
            "triggered_rule_ids": raw.get("triggered_rule_ids") or [],
            "masked_changed": masked != text,
        }

    indexed = [(i, text, gold) for i, (text, gold) in enumerate(rows)]
    done = 0
    with ThreadPoolExecutor(max_workers=max(workers, 1)) as pool:
        futures = [pool.submit(one, item) for item in indexed]
        for fut in as_completed(futures):
            cases.append(fut.result())
            done += 1
            if done % 100 == 0 or done == len(indexed):
                print(f"scanned {done}/{len(indexed)}", flush=True)
    cases.sort(key=lambda row: row["idx"])

    tp = sum(row["tp"] for row in cases)
    fp = sum(row["fp"] for row in cases)
    fn = sum(row["fn"] for row in cases)
    gold_n = sum(row["n_gold"] for row in cases)
    leak_n = sum(row["leak_misses"] for row in cases)
    control_leak_n = sum(row["control_leak_misses"] for row in cases)
    result: dict[str, Any] = {
        "n": len(rows),
        "span_micro": _rates(tp, fp, fn),
        "leak": {
            "gold": gold_n,
            "misses": leak_n,
            "recall": round((gold_n - leak_n) / gold_n, 6) if gold_n else 0.0,
        },
        "identity_control": {
            "gold": gold_n,
            "leak_misses": control_leak_n,
            "leak_recall": round((gold_n - control_leak_n) / gold_n, 6) if gold_n else 0.0,
        },
        "cases": cases,
    }
    if headline_types:
        result["headline"] = _rates(
            sum(row["headline_tp"] for row in cases),
            sum(row["headline_fp"] for row in cases),
            sum(row["headline_fn"] for row in cases),
        )
        result["headline_types"] = sorted(headline_types)
    per_type: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    # per-type recall uses gold spans whose type matched a prediction in one-to-one scoring
    # recorded only at row level, so recompute from stored counts is not available.
    # Keep type inventory from gold via a second pass over rows.
    for (_text, gold), case in zip(rows, cases):
        del case
        for _s, _e, typ in gold:
            per_type[typ][1] += 1
    result["gold_by_type"] = {typ: counts[1] for typ, counts in sorted(per_type.items())}
    return result


def run_local_span_test(
    *,
    name: str,
    rows: list[tuple[str, list[tuple[int, int, str]]]],
    scan_url: str,
    workers: int,
    headline_types: set[str] | None = None,
) -> dict[str, Any]:
    started = time.time()
    if not rows:
        raise RuntimeError(f"{name} scored 0 rows")
    scored = score_rows(rows, scan_url=scan_url, workers=workers, headline_types=headline_types)
    if scored["n"] == 0:
        raise RuntimeError(f"{name} scored 0 rows")
    if scored["leak"]["gold"] and scored["identity_control"]["leak_recall"] != 0.0:
        raise RuntimeError(
            f"{name} identity control leak recall is {scored['identity_control']['leak_recall']}, expected 0"
        )
    scored["bench"] = name
    scored["scan_url"] = scan_url
    scored["workers"] = workers
    scored["elapsed_sec"] = round(time.time() - started, 3)
    return scored


REDMAD_HEADLINE = PERSON_TYPES | LOCATION_TYPES

from __future__ import annotations

from typing import Any

from fz152_bench.scan import masked_text

Span = tuple[int, int, str]


def overlap(a: tuple[int, int, Any], b: tuple[int, int, Any]) -> bool:
    return a[0] < b[1] and b[0] < a[1]


def predicted_spans(text: str, response: dict[str, Any]) -> list[Span]:
    masked = masked_text(response, text)
    spans: list[Span] = []
    claimed: list[tuple[int, int]] = []
    for placeholder in response.get("placeholders") or []:
        original = placeholder.get("original") or ""
        if not original:
            continue
        token = placeholder.get("placeholder") or ""
        disappeared = original not in masked
        replaced = bool(token) and token in masked
        if not (disappeared or replaced):
            continue
        remaining = masked.count(original)
        present = text.count(original)
        take = present - remaining if remaining < present else (1 if disappeared or replaced else 0)
        if take <= 0:
            continue
        start_at = 0
        taken = 0
        while taken < take:
            idx = text.find(original, start_at)
            if idx < 0:
                break
            end = idx + len(original)
            if any(idx < c_end and c_start < end for c_start, c_end in claimed):
                start_at = idx + 1
                continue
            spans.append((idx, end, str(placeholder.get("rule_id") or "UNKNOWN")))
            claimed.append((idx, end))
            taken += 1
            start_at = end
    return spans


def match_one_to_one(gold: list[Span], preds: list[Span]) -> tuple[int, int, int]:
    pairs: list[tuple[int, int, int]] = []
    for gi, g in enumerate(gold):
        for pi, p in enumerate(preds):
            if overlap(g, p):
                width = min(g[1], p[1]) - max(g[0], p[0])
                pairs.append((width, gi, pi))
    pairs.sort(reverse=True)
    used_g: set[int] = set()
    used_p: set[int] = set()
    tp = 0
    for _width, gi, pi in pairs:
        if gi in used_g or pi in used_p:
            continue
        used_g.add(gi)
        used_p.add(pi)
        tp += 1
    fp = len(preds) - len(used_p)
    fn = len(gold) - len(used_g)
    return tp, fp, fn


def leak_misses(text: str, gold: list[Span], masked: str) -> int:
    misses = 0
    for start, end, _typ in gold:
        frag = text[start:end]
        if frag and frag in masked:
            misses += 1
    return misses


def f1(precision: float, recall: float) -> float:
    if precision + recall == 0:
        return 0.0
    return 2 * precision * recall / (precision + recall)

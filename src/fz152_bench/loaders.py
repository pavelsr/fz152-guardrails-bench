from __future__ import annotations

import ast
from typing import Any


class LoaderError(RuntimeError):
    """Dataset schema does not match the expected layout."""


def _find_token(text: str, token: str, pos: int) -> int:
    found = text.find(token, pos)
    if found >= 0:
        return found
    # redmadrobot keeps URLs lowercased while tokens stay uppercase.
    lowered = token.lower()
    if len(lowered) == len(token):
        found = text.lower().find(lowered, pos)
        if found >= 0 and len(text[found : found + len(token)]) == len(token):
            return found
    return -1


def _as_list(value: Any) -> list[Any]:
    if isinstance(value, str):
        return list(ast.literal_eval(value))
    return list(value)


def bio_gold_spans(
    tokens: list[str],
    tags: list[str],
    text: str | None = None,
    *,
    merge_repeated_b: bool,
) -> tuple[str, list[tuple[int, int, str]]]:
    if text is None:
        text = " ".join(tokens)
    offs: list[tuple[int, int]] = []
    pos = 0
    for token in tokens:
        found = _find_token(text, token, pos)
        if found < 0:
            raise LoaderError(f"token {token!r} not found in text at offset {pos}")
        end = found + len(token)
        offs.append((found, end))
        pos = end
    spans: list[tuple[int, int, str]] = []
    i = 0
    while i < len(tags):
        tag = tags[i]
        if isinstance(tag, str) and tag.startswith("B-"):
            typ = tag[2:]
            start = offs[i][0]
            end = offs[i][1]
            j = i + 1
            while j < len(tags):
                nxt = tags[j]
                if nxt == f"I-{typ}" or (merge_repeated_b and nxt == f"B-{typ}"):
                    end = offs[j][1]
                    j += 1
                    continue
                break
            spans.append((start, end, typ.upper()))
            i = j
        else:
            i += 1
    return text, spans


def alrosait_gold(text: str, entities: list[dict[str, Any]] | str | None) -> list[tuple[int, int, str]]:
    if isinstance(entities, str):
        entities = ast.literal_eval(entities)
    spans: list[tuple[int, int, str]] = []
    cursor = 0
    for entity in entities or []:
        frag = entity.get("text") or entity.get("value") or ""
        typ = str(entity.get("type") or entity.get("label") or "PII").upper()
        if not frag:
            continue
        idx = text.find(frag, cursor)
        if idx < 0:
            idx = text.find(frag)
        if idx < 0:
            continue
        spans.append((idx, idx + len(frag), typ))
        cursor = idx + len(frag)
    return spans


def require_fields(row: dict[str, Any], fields: tuple[str, ...], dataset: str) -> None:
    missing = [field for field in fields if field not in row]
    if missing:
        raise LoaderError(f"{dataset} row missing fields: {missing}")


PERSON_TYPES = {"FIRST_NAME", "LAST_NAME", "MIDDLE_NAME", "PERSON", "PER", "NAME"}
LOCATION_TYPES = {
    "CITY",
    "COUNTRY",
    "DISTRICT",
    "HOUSE",
    "REGION",
    "STREET",
    "STREET_ADDRESS",
    "ADDRESS",
    "LOCATION",
    "GPE",
}


def load_bio_dataset(
    dataset_id: str,
    *,
    split: str,
    merge_repeated_b: bool,
    limit: int | None = None,
    offset: int = 0,
) -> list[tuple[str, list[tuple[int, int, str]]]]:
    from datasets import load_dataset

    ds = load_dataset(dataset_id, split=split)
    rows: list[tuple[str, list[tuple[int, int, str]]]] = []
    end = None if limit is None else offset + limit
    for index, ex in enumerate(ds):
        if index < offset:
            continue
        if end is not None and index >= end:
            break
        require_fields(ex, ("tokens", "ner_tags"), dataset_id)
        tokens = _as_list(ex["tokens"])
        tags = _as_list(ex["ner_tags"])
        text = ex.get("text")
        text, spans = bio_gold_spans(tokens, tags, text, merge_repeated_b=merge_repeated_b)
        if not text:
            raise LoaderError(f"{dataset_id} row {index} has empty text")
        rows.append((text, spans))
    if not rows:
        raise LoaderError(f"{dataset_id} produced 0 rows")
    if sum(len(spans) for _text, spans in rows) == 0:
        raise LoaderError(f"{dataset_id} produced 0 gold spans")
    return rows

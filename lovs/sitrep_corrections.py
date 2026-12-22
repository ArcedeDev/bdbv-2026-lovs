# SPDX-License-Identifier: Apache-2.0
"""Reviewed corrections to figures stored in the SitRep promotions.

A promotion that a frozen forecast round used as an input is bound to that round
by SHA-256, so its bytes cannot change without stopping the round from
resolving. When a check against the published report later shows that a stored
figure is wrong, or repeats an earlier edition, the correction goes in
`data/sitrep_promotion_corrections.json` and is applied when figures are read
for a new publication. The promotion keeps its original bytes.

A correction names one leaf value:

  sitrep          edition number
  path            dotted path inside the promotion's `figures`; a list row is
                  selected by a field value, `rows[zone=Katwa].confirmed_deaths`
  stored          the promotion's current value (null when the field is absent)
  corrected       the value to use instead, or null to withhold the stored one
  page            page of the published report, or null when none was published
  reason          plain English
  kind            `transcription`: our record was wrong
                  `publisher_repeat`: the report reprints an earlier edition's
                  figure as the day's; the value is withheld
                  `note`: the value stands and the reason must travel with it
  repeats_sitrep  the earlier edition whose figure is repeated, when there is one

`stored` must equal the promotion's value. A mismatch raises: a correction
written against other bytes is never applied.
"""
from __future__ import annotations

import copy
import json
import pathlib
import re
from collections.abc import Iterable, Mapping
from typing import Any

from lovs import sitrep_promotions

CORRECTIONS_PATH = sitrep_promotions.REPO_ROOT / "data" / "sitrep_promotion_corrections.json"
SCHEMA_VERSION = "sitrep-promotion-corrections/v1"
KINDS = ("transcription", "publisher_repeat", "note")
REQUIRED_FIELDS = {"sitrep", "path", "stored", "corrected", "page", "reason", "kind"}
OPTIONAL_FIELDS = {"repeats_sitrep"}

_SEGMENT = re.compile(r"([^.\[\]]+)(?:\[([^=\[\]]+)=([^\[\]]+)\])?")


class SitRepCorrectionError(ValueError):
    """A corrections file or entry that cannot be applied safely."""


def parse_path(path: str) -> list[tuple[str, tuple[str, str] | None]]:
    """Split a path into (key, row selector or None) steps."""
    steps: list[tuple[str, tuple[str, str] | None]] = []
    position = 0
    while position < len(path):
        match = _SEGMENT.match(path, position)
        if match is None:
            raise SitRepCorrectionError(f"unreadable path: {path!r}")
        steps.append((match[1], (match[2], match[3]) if match[2] else None))
        position = match.end()
        if position < len(path):
            if path[position] != "." or position + 1 == len(path):
                raise SitRepCorrectionError(f"unreadable path: {path!r}")
            position += 1
    if not steps or steps[-1][1] is not None:
        raise SitRepCorrectionError(f"path must end in a field name: {path!r}")
    return steps


def _parent(figures: Any, path: str, *, create_row: bool = False) -> tuple[dict[str, Any] | None, str]:
    """The mapping that holds the path's last field, or None when a row is absent."""
    steps = parse_path(path)
    node = figures
    for key, selector in steps[:-1]:
        node = node.get(key) if isinstance(node, dict) else None
        if node is None:
            raise SitRepCorrectionError(f"{path}: {key!r} is not in the promotion")
        if selector is None:
            continue
        if not isinstance(node, list):
            raise SitRepCorrectionError(f"{path}: {key!r} is not a list of rows")
        field, value = selector
        rows = [row for row in node if isinstance(row, dict) and row.get(field) == value]
        if len(rows) > 1:
            raise SitRepCorrectionError(f"{path}: {field}={value} matches {len(rows)} rows")
        if not rows:
            if not create_row:
                return None, steps[-1][0]
            node.append({field: value})
            rows = [node[-1]]
        node = rows[0]
    if not isinstance(node, dict):
        raise SitRepCorrectionError(f"{path}: the last field's parent is not a mapping")
    return node, steps[-1][0]


def read_value(figures: Mapping[str, Any], path: str) -> Any:
    """The value at `path`; None when the field or its row is absent."""
    parent, field = _parent(figures, path)
    return None if parent is None else parent.get(field)


def _same(left: Any, right: Any) -> bool:
    # 1 == True and 1 == 1.0 in Python; only the first would hide a changed type.
    return isinstance(left, bool) == isinstance(right, bool) and left == right


def validate_corrections(document: Mapping[str, Any]) -> list[dict[str, Any]]:
    if document.get("schema_version") != SCHEMA_VERSION:
        raise SitRepCorrectionError(f"schema_version must be {SCHEMA_VERSION}")
    entries = document.get("corrections")
    if not isinstance(entries, list) or not entries:
        raise SitRepCorrectionError("corrections must be a non-empty list")
    seen: set[tuple[int, str]] = set()
    for entry in entries:
        label = f"SR{entry.get('sitrep')} {entry.get('path')}"
        fields = set(entry)
        if not REQUIRED_FIELDS <= fields or fields - REQUIRED_FIELDS - OPTIONAL_FIELDS:
            raise SitRepCorrectionError(f"{label}: unexpected or missing fields")
        if not isinstance(entry["sitrep"], int) or isinstance(entry["sitrep"], bool):
            raise SitRepCorrectionError(f"{label}: sitrep must be a number")
        parse_path(entry["path"])
        if entry["kind"] not in KINDS:
            raise SitRepCorrectionError(f"{label}: unknown kind {entry['kind']!r}")
        if entry["page"] is not None and (not isinstance(entry["page"], int) or entry["page"] < 1):
            raise SitRepCorrectionError(f"{label}: page must be a page number or null")
        if not isinstance(entry["reason"], str) or not entry["reason"].strip():
            raise SitRepCorrectionError(f"{label}: a reason is required")
        for value in (entry["stored"], entry["corrected"]):
            if isinstance(value, (dict, list)):
                raise SitRepCorrectionError(f"{label}: a correction covers one leaf value")
        repeated = entry.get("repeats_sitrep")
        if repeated is not None and not (isinstance(repeated, int) and repeated < entry["sitrep"]):
            raise SitRepCorrectionError(f"{label}: repeats_sitrep must be an earlier edition")
        unchanged = _same(entry["stored"], entry["corrected"])
        if unchanged != (entry["kind"] == "note"):
            raise SitRepCorrectionError(f"{label}: only a note, and every note, keeps the stored value")
        if entry["kind"] == "publisher_repeat" and (
            repeated is None or (entry["corrected"] is not None and entry["stored"] is not None)
        ):
            raise SitRepCorrectionError(f"{label}: a repeat names its edition and withholds the value")
        key = (entry["sitrep"], entry["path"])
        if key in seen:
            raise SitRepCorrectionError(f"{label}: corrected twice")
        seen.add(key)
    return entries


def load_corrections(path: pathlib.Path = CORRECTIONS_PATH) -> list[dict[str, Any]]:
    return validate_corrections(json.loads(path.read_text(encoding="utf-8")))


def corrections_for(corrections: Iterable[Mapping[str, Any]], sitrep: int) -> list[Mapping[str, Any]]:
    return [entry for entry in corrections if entry["sitrep"] == sitrep]


def corrected_promotion(payload: Mapping[str, Any], corrections: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    """A copy of one promotion with its corrections applied.

    Raises when a stored value no longer matches the promotion.
    """
    out = copy.deepcopy(dict(payload))
    figures = out["figures"]
    for entry in corrections_for(corrections, out["sitrep_number"]):
        found = read_value(figures, entry["path"])
        if not _same(found, entry["stored"]):
            raise SitRepCorrectionError(
                f"SR{entry['sitrep']} {entry['path']}: the correction expects {entry['stored']!r}, "
                f"the promotion holds {found!r}"
            )
        if entry["kind"] == "note":
            continue
        parent, field = _parent(figures, entry["path"], create_row=True)
        assert parent is not None
        parent[field] = entry["corrected"]
    return out


def corrected_promotions(
    directory: pathlib.Path = sitrep_promotions.PROMOTIONS_DIR,
    corrections_path: pathlib.Path = CORRECTIONS_PATH,
) -> list[dict[str, Any]]:
    """Every reviewed promotion, as it should be read for a new publication."""
    corrections = load_corrections(corrections_path)
    return [
        corrected_promotion(payload, corrections)
        for payload in sitrep_promotions.load_reviewed_promotions(directory)
    ]


def reasons(corrections: Iterable[Mapping[str, Any]], sitrep: int) -> dict[str, str]:
    """Reason text by path for one edition: what a reader of the value must be told."""
    return {entry["path"]: entry["reason"] for entry in corrections_for(corrections, sitrep)}

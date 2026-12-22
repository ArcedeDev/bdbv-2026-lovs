"""Personal and protection details removed from published records after publication.

A few reviewed SitRep promotions described one identifiable person, or how response staff and sites are protected. Frozen forecast rounds bind those files by
SHA-256, and the resolution evidence feed refuses a rewritten note, so a silent edit would break both. Each
removal is therefore recorded in ``data/public_text_redactions.json``: the file's hash before and after, the
place of every sentence changed with its new wording, and one hash of everything else in the file. That last
hash was the same before the removal and is checked on every read, so no figure, date or status can change
under this record. The removed wording is not repeated here.
"""
from __future__ import annotations

import copy
import hashlib
import json
import pathlib
from typing import Any

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
RECORD_PATH = REPO_ROOT / "data" / "public_text_redactions.json"
SCHEMA_VERSION = "public-text-redactions/v1"
BLANK = "[text recorded in public_text_redactions.json]"


class RedactionError(ValueError):
    """The record and the published file disagree."""


def text_sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _parent(document: Any, pointer: str) -> tuple[Any, Any]:
    *steps, last = pointer.lstrip("/").split("/")
    node = document
    for step in steps:
        node = node[int(step)] if isinstance(node, list) else node[step]
    return node, int(last) if isinstance(node, list) else last


def text_at(document: Any, pointer: str) -> str:
    node, key = _parent(document, pointer)
    value = node[key]
    if not isinstance(value, str):
        raise RedactionError(f"{pointer} is not a sentence; only text can be redacted")
    return value


def replace_text(document: Any, pointer: str, text: str) -> None:
    text_at(document, pointer)
    node, key = _parent(document, pointer)
    node[key] = text


def rest_sha256(document: Any, pointers: list[str]) -> str:
    """Hash of the whole document with the redacted sentences blanked."""
    rest = copy.deepcopy(document)
    for pointer in pointers:
        replace_text(rest, pointer, BLANK)
    return text_sha256(json.dumps(rest, sort_keys=True, separators=(",", ":"), ensure_ascii=True))


def load(path: pathlib.Path = RECORD_PATH) -> list[dict[str, Any]]:
    record = json.loads(path.read_text(encoding="utf-8"))
    if record.get("schema_version") != SCHEMA_VERSION:
        raise RedactionError(f"{path.name}: unknown schema {record.get('schema_version')!r}")
    return record["redactions"]


def accepts(relative_path: str, bound_sha256: str, data: bytes, redactions: list[dict[str, Any]] | None = None) -> bool:
    """Whether ``data`` is the file bound by ``bound_sha256``, unchanged but for its recorded redaction."""
    actual = hashlib.sha256(data).hexdigest()
    if actual == bound_sha256:
        return True
    for entry in load() if redactions is None else redactions:
        if (entry["path"], entry.get("sha256_before"), entry.get("sha256_after")) != (relative_path, bound_sha256, actual):
            continue
        document = json.loads(data)
        return (rest_sha256(document, [t["pointer"] for t in entry["texts"]]) == entry["rest_sha256"]
                and all(text_at(document, t["pointer"]) == t["text"] for t in entry["texts"]))
    return False


def redacted(relative_path: str, document: Any) -> Any:
    """An earlier copy of a published document with its recorded redactions applied, for comparing versions."""
    out = copy.deepcopy(document)
    for entry in load():
        if entry["path"] != relative_path:
            continue
        for change in entry["texts"]:
            if text_sha256(text_at(out, change["pointer"])) == change["text_sha256_before"]:
                replace_text(out, change["pointer"], change["text"])
    return out

# SPDX-License-Identifier: Apache-2.0
"""Guard: public text names no vaccine, treatment product or study.

Every tracked file in this repository is public. Public text describes a vaccine, a
treatment or a study without its name ("a study not named here", "a candidate vaccine",
"one product and another"), as the reviewed pages do. This test reads every tracked text
file, and the cells of the published workbook, and fails on any listed name.

One set of files is exempt: the reviewed SitRep promotions whose bytes a frozen tournament
round binds by SHA-256 (`build_receipt.inputs`, role `reviewed_sitrep_promotion`). Resolving
a round refuses any change to those bytes, so they keep the words the reviewer wrote, and
every projection built from them (the source manifest, the evidence chains, the vaccine
scenarios and the downstream surfaces) carries the neutral wording instead. The exemption
holds only while a file's bytes match the bound hash, and only up to SitRep 212, so a
promotion that is not bound, a bound one that changes, or a later one a future round binds
is scanned like any other file.

The names are written split, as the release leak scan writes its needles, so this file
does not match itself. PDFs are not read: the brief PDF is rendered from brief/brief.html,
which is read.
"""
from __future__ import annotations

import json
import pathlib
import re
import subprocess
import unittest
import zipfile

from lovs import public_repo_hygiene
from lovs import text_redactions

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
ROUNDS_DIR = REPO_ROOT / "data" / "model-tournament" / "rounds"


def _needle(*parts: str) -> str:
    return "".join(parts)


# Names matched in any case, as whole words.
_ANY_CASE = (
    # Studies and trials.
    _needle("BRA", "VO"), _needle("Tuma", "ini"), _needle("EBO-", "PEP"), _needle("Ebopa", "lu"),
    # Vaccines and candidates.
    _needle("Erve", "bo"), _needle("rV", "SV"), _needle("VSV-", "EBOV"), _needle("VSV-", "BDBV"),
    _needle("ChAd", "Ox1"), _needle("mRNA-", "1469"), _needle("MVA-", "CR19"),
    _needle("Zab", "deno"), _needle("Mva", "bea"), _needle("Ad26", r"\.ZEBOV"),
    # Treatments (the second is a misprint of the first in some SitReps).
    _needle("MBP", "134"), _needle("MPB", "134"), _needle("remde", "sivir"), _needle("obelde", "sivir"),
    _needle("maftivi", "mab"), _needle("ansuvi", "mab"), _needle("Inma", "zeb"), _needle("Eba", "nga"),
    _needle("mAb", "114"), _needle("BiSp", "107") + "(?:LS)?",
)
# Study names that are also ordinary words: matched only in the form a study name takes.
_EXACT = (
    _needle("Ora", "cle"),
    _needle("ORA", "CLE"),
    _needle("PART", "NERS"),
    _needle("PREV", "AIL"),
    _needle("Part", "ners") + r"(?=,\s*EBO| (?:[Tt]rial|[Ss]tud(?:y|ies))\b)",
)
NAME_PATTERN = re.compile(
    r"(?<![A-Za-z])(?:(?i:" + "|".join(_ANY_CASE) + r")|" + "|".join(_EXACT) + r")(?![A-Za-z])"
)


# The last SitRep whose promotion a frozen round binds with the reviewer's names in it. Later
# promotions are written without names, so a round that binds one later exempts nothing.
_LAST_NAMED_PROMOTION = 212


def _sitrep_number(rel: str) -> int | None:
    match = re.match(r"data/sitrep_promotions/sitrep-(\d+)-", rel)
    return int(match.group(1)) if match else None


def _tracked() -> list[str]:
    """Every tracked path, including the published workbook (the hygiene walk skips it)."""
    listed = subprocess.run(
        ["git", "ls-files", "-z"], cwd=REPO_ROOT, check=True, capture_output=True
    ).stdout.decode("utf-8").split("\0")
    skipped = public_repo_hygiene.SKIPPED_SUFFIXES - {".xlsx"}
    return [
        rel
        for rel in listed
        if rel
        and not rel.startswith(public_repo_hygiene.SKIPPED_PATH_PREFIXES)
        and pathlib.PurePosixPath(rel).suffix.lower() not in skipped
    ]


def _bound_promotion_hashes() -> dict[str, set[str]]:
    """Promotion paths a frozen round binds, with every hash bound for each."""
    bound: dict[str, set[str]] = {}
    for path in sorted(ROUNDS_DIR.glob("*.json")):
        doc = json.loads(path.read_text(encoding="utf-8"))
        for row in (doc.get("build_receipt") or {}).get("inputs") or []:
            if row.get("role") == "reviewed_sitrep_promotion":
                bound.setdefault(str(row["path"]), set()).add(str(row["sha256"]))
    return bound


def _texts() -> list[tuple[str, str]]:
    bound = _bound_promotion_hashes()
    out: list[tuple[str, str]] = []
    for rel in _tracked():
        path = REPO_ROOT / rel
        if not path.is_file():
            continue
        data = path.read_bytes()
        number = _sitrep_number(rel)
        if (
            rel in bound
            and number is not None
            and number <= _LAST_NAMED_PROMOTION
            and any(text_redactions.accepts(rel, digest, data) for digest in bound[rel])
        ):
            continue
        if path.suffix.lower() == ".xlsx":
            with zipfile.ZipFile(path) as workbook:
                for name in workbook.namelist():
                    if name.endswith(".xml"):
                        out.append((f"{rel}!{name}", workbook.read(name).decode("utf-8", "ignore")))
            continue
        if b"\0" in data:
            continue
        out.append((rel, data.decode("utf-8", "ignore")))
    return out


def find_names(text: str) -> list[str]:
    return sorted({match.group(0) for match in NAME_PATTERN.finditer(text)})


class PublicTextProductNamesTest(unittest.TestCase):
    def test_no_product_or_study_name_in_public_text(self) -> None:
        texts = _texts()
        self.assertGreater(len(texts), 300, "the walk found almost nothing to read")
        self.assertTrue(any("!xl/" in rel for rel, _ in texts), "the published workbook was not read")
        offenders = [f"{rel}: {names}" for rel, text in texts if (names := find_names(text))]
        self.assertEqual(offenders, [], "public text names a vaccine, treatment or study:\n  " + "\n  ".join(offenders))

    def test_pattern_catches_each_listed_form(self) -> None:
        for sample in (
            _needle("in the BRA", "VO study"), _needle("frozen ERVE", "BO doses"), _needle("one rV", "SV dose"),
            _needle("(3 MBP", "134, 41 remde", "sivir)"), _needle("the Part", "ners, EBO-", "PEP and Ora", "cle studies"),
            _needle("the PART", "NERS trial"), _needle("Tuma", "ini"), _needle("mRNA-", "1469"),
            _needle("BiSp", "107LS"), _needle("ORA", "CLE"), _needle("Part", "ners Trial"),
        ):
            self.assertTrue(find_names(sample), sample)

    def test_pattern_spares_ordinary_words(self) -> None:
        for sample in (
            "Urgent resource mobilisation and advocacy with partners.",
            "Partners named in the line are not carried.",
            "an oracle for the test",
            "a study not named here",
            "Bravoure",
            "data/model-tournament/resolutions",
        ):
            self.assertEqual(find_names(sample), [], sample)

    def test_only_round_bound_bytes_are_exempt(self) -> None:
        bound = _bound_promotion_hashes()
        self.assertTrue(bound, "no frozen round binds a promotion; the exemption must not widen silently")
        self.assertTrue(all(rel.startswith("data/sitrep_promotions/sitrep-") for rel in bound), sorted(bound)[:3])
        numbers = [n for rel in bound if (n := _sitrep_number(rel)) is not None]
        self.assertGreaterEqual(max(numbers), _LAST_NAMED_PROMOTION)


if __name__ == "__main__":
    unittest.main()

"""Details of one identifiable person stay out of public files, and removing them changes nothing else."""
from __future__ import annotations

import copy
import hashlib
import json
import pathlib
import re
import subprocess
import unittest

from lovs import text_redactions as R

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
ROUNDS_DIR = REPO_ROOT / "data" / "model-tournament" / "rounds"
# One person's age or pregnancy. Age bands ("under 5 years old") and counts of people do not match.
ONE_PERSON = re.compile(r"\b(?:an? |the )?(?:confirmed |suspected )?\d{1,2}[- ](?:year|month|week|day)s?[- ]old\b|\bpregnant (?:woman|patient)\b(?! and)", re.I)
# How staff, sites and payments are guarded, or where they are not. A published attack or a closed post is not matched.
SITE_SECURITY = re.compile(
    r"\bguard (?:post|shelter|ration|condition)s?\b|\b(?:rations|shelter) for guards\b|\bpermanent guards\b|\bpolice (?:escort|assigned)"
    r"|\bescort(?:s|ed|ing)? (?:at|of|the) |\bsecuring of the payroll\b|\bfield staff payment\b|\bsecurity (?:cover for|arrangements for|support to|support at)\b"
    r"|\bescortées? pour\b|\blacks? security support\b", re.I)
TEXT_SUFFIXES = {".json", ".md", ".csv", ".txt"}
# Index patients of earlier importations, as WHO and journals published them (the import forecasts are built on it),
# and ministry announcements of imported cases that registered Block 11 binds by hash.
PUBLISHED_CASE_REPORTS = {"data/importation-reference-class.json", "data/international-events.json"}


def _bound() -> dict[str, set[str]]:
    out: dict[str, set[str]] = {}
    for path in ROUNDS_DIR.glob("*.json"):
        for row in (json.loads(path.read_text(encoding="utf-8")).get("build_receipt") or {}).get("inputs") or []:
            out.setdefault(row["path"], set()).add(row["sha256"])
    return out


class TextRedactions(unittest.TestCase):
    def test_every_bound_redaction_is_accepted_and_holds_its_new_wording(self):
        bound = _bound()
        entries = R.load()
        self.assertTrue(entries)
        for entry in entries:
            with self.subTest(entry["path"]):
                data = (REPO_ROOT / entry["path"]).read_bytes()
                for change in entry["texts"]:
                    self.assertNotEqual(change["text_sha256_before"], R.text_sha256(change["text"]))
                    self.assertEqual(change["text"], R.text_at(json.loads(data), change["pointer"]))
                if entry["path"].startswith("data/sitrep_promotions/"):
                    self.assertIn(entry["sha256_before"], bound[entry["path"]])
                    self.assertTrue(R.accepts(entry["path"], entry["sha256_before"], data))

    def test_a_changed_figure_is_never_accepted_as_a_redaction(self):
        entry = next(e for e in R.load() if e["path"].endswith("sitrep-047-2026-06-30.json"))
        document = json.loads((REPO_ROOT / entry["path"]).read_bytes())
        document["new_confirmed_24h"] = (document.get("new_confirmed_24h") or 0) + 1
        forged = json.dumps(document).encode()
        self.assertFalse(R.accepts(entry["path"], entry["sha256_before"], forged))
        # Even a record that names the forged file's hash fails: everything but the listed sentences is hashed.
        claim = copy.deepcopy(entry)
        claim["sha256_after"] = hashlib.sha256(forged).hexdigest()
        self.assertFalse(R.accepts(entry["path"], entry["sha256_before"], forged, [claim]))

    def test_only_text_can_be_redacted(self):
        with self.assertRaises(R.RedactionError):
            R.text_at({"cases": 5}, "/cases")

    def _hits(self, pattern: re.Pattern[str]) -> list[str]:
        listed = subprocess.run(["git", "ls-files", "-z"], cwd=REPO_ROOT, capture_output=True, text=True, check=True).stdout.split("\0")
        hits = []
        for rel in filter(None, listed):
            path = REPO_ROOT / rel
            if rel in PUBLISHED_CASE_REPORTS or path.suffix not in TEXT_SUFFIXES or not path.is_file():
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            hits += [f"{rel}: {text[max(0, m.start() - 40):m.end() + 40]!r}" for m in pattern.finditer(text)]
        return hits

    def test_no_public_file_gives_one_persons_age_or_pregnancy(self):
        self.assertEqual([], self._hits(ONE_PERSON))

    def test_no_public_file_says_how_staff_or_sites_are_guarded(self):
        self.assertEqual([], self._hits(SITE_SECURITY))


if __name__ == "__main__":
    unittest.main()

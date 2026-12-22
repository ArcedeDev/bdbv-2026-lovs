# SPDX-License-Identifier: Apache-2.0
"""The corrections file must match the promotions it corrects, byte for byte.

Promotions named by a frozen forecast round cannot be edited, so a figure found
wrong later is corrected in `data/sitrep_promotion_corrections.json`. These
tests hold the two together: every stored value is the promotion's current one,
the corrected figures close where the stored ones did not, and the bound
promotions still carry the bytes their rounds recorded.
"""
from __future__ import annotations

import copy
import json
import pathlib
import unittest

from lovs import sitrep_corrections as C
from lovs import sitrep_promotions
from lovs import text_redactions

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
ROUNDS_DIR = REPO_ROOT / "data" / "model-tournament" / "rounds"


def _entry(**changes) -> dict:
    entry = {
        "sitrep": 2, "path": "a.rows[zone=X].n", "stored": 1, "corrected": 2,
        "page": 3, "reason": "The page prints 2.", "kind": "transcription",
    }
    return {**entry, **changes}


def _document(*entries: dict) -> dict:
    return {"schema_version": C.SCHEMA_VERSION, "corrections": list(entries)}


class TestReviewedCorrections(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.corrections = C.load_corrections()
        cls.promotions = sitrep_promotions.reviewed_promotions_by_number()
        cls.corrected = {p["sitrep_number"]: p for p in C.corrected_promotions()}

    def test_every_stored_value_is_the_promotions_current_value(self):
        for entry in self.corrections:
            with self.subTest(sitrep=entry["sitrep"], path=entry["path"]):
                figures = self.promotions[entry["sitrep"]]["figures"]
                self.assertEqual(entry["stored"], C.read_value(figures, entry["path"]))

    def test_every_correction_reaches_the_corrected_promotion(self):
        for entry in self.corrections:
            with self.subTest(sitrep=entry["sitrep"], path=entry["path"]):
                figures = self.corrected[entry["sitrep"]]["figures"]
                self.assertEqual(entry["corrected"], C.read_value(figures, entry["path"]))

    def test_a_withheld_repeat_equals_the_edition_it_names(self):
        compared = 0
        for entry in self.corrections:
            if entry["kind"] != "publisher_repeat" or entry["stored"] is None:
                continue
            earlier = C.read_value(self.promotions[entry["repeats_sitrep"]]["figures"], entry["path"])
            # Older promotions omit some cells or store the care split differently;
            # the reviewed page text is the evidence for those.
            if earlier is None or entry["path"].endswith("cte_ct_patients"):
                continue
            with self.subTest(sitrep=entry["sitrep"], path=entry["path"]):
                self.assertEqual(earlier, entry["stored"])
            compared += 1
        self.assertGreater(compared, 150)

    def test_corrected_figures_close(self):
        sr60 = self.corrected[60]["figures"]
        national = sr60["province_operational"]["national"]
        total = sr60["operational_tables"]["contacts_total"]
        rows = sr60["operational_tables"]["contacts_by_province"]
        self.assertEqual((12430, 8382, 67.4), (
            total["contacts_under_follow_up"], total["contacts_seen_24h"], total["followup_rate_pct"]))
        self.assertEqual(total["contacts_seen_24h"], national["contactsSeen"])
        self.assertEqual(total["contacts_under_follow_up"], sum(r["contacts_under_follow_up"] for r in rows))
        self.assertEqual(total["contacts_seen_24h"], sum(r["contacts_seen_24h"] for r in rows))
        self.assertEqual(sr60["contact_followup_rate_pct"], total["followup_rate_pct"])

        sr117 = self.corrected[117]
        for rows in (sr117["figures"]["province_table"],
                     sr117["figures"]["health_zone_table"]["province_totals"]):
            self.assertEqual(sr117["new_confirmed_24h"], sum(r["new_confirmed_24h"] for r in rows))
        self.assertEqual(sr117["new_confirmed_deaths_24h"], sum(
            r["total_confirmed_deaths_24h"] for r in sr117["figures"]["health_zone_table"]["province_totals"]))

        rows = self.corrected[64]["figures"]["health_zone_table"]["rows"]
        nord_kivu = [r for r in rows if r["province"] == "Nord-Kivu"]
        self.assertEqual(130, sum(r["confirmed_deaths"] for r in nord_kivu))

    def test_national_contact_rate_agrees_with_the_headline_in_every_edition(self):
        for number, promotion in self.corrected.items():
            figures = promotion["figures"]
            total = (figures.get("operational_tables") or {}).get("contacts_total") or {}
            pair = total.get("followup_rate_pct"), figures.get("contact_followup_rate_pct")
            if None in pair:
                continue
            with self.subTest(sitrep=number):
                self.assertAlmostEqual(*pair, delta=0.2)

    def test_an_investigation_rate_states_its_basis_since_the_table_changed(self):
        for number, promotion in self.corrected.items():
            total = (promotion["figures"].get("operational_tables") or {}).get("alerts_total") or {}
            if number >= 84 and total.get("investigation_rate_pct") is not None:
                with self.subTest(sitrep=number):
                    self.assertTrue(total.get("investigation_rate_basis"))

    def test_applying_corrections_leaves_the_loaded_promotion_alone(self):
        before = copy.deepcopy(self.promotions[60])
        C.corrected_promotion(self.promotions[60], self.corrections)
        self.assertEqual(before, self.promotions[60])

    def test_promotions_bound_by_a_frozen_round_keep_their_bytes(self):
        bound = 0
        for path in sorted(ROUNDS_DIR.glob("*.json")):
            receipt = json.loads(path.read_text(encoding="utf-8")).get("build_receipt") or {}
            for row in receipt.get("inputs") or []:
                if not row["path"].startswith("data/sitrep_promotions/"):
                    continue
                with self.subTest(round=path.name, promotion=row["path"]):
                    data = (REPO_ROOT / row["path"]).read_bytes()
                    self.assertTrue(text_redactions.accepts(row["path"], row["sha256"], data), "changed outside a recorded redaction")
                bound += 1
        self.assertGreater(bound, 0)


class TestCorrectionRules(unittest.TestCase):
    PROMOTION = {"sitrep_number": 2, "figures": {"a": {"rows": [{"zone": "X", "n": 1}, {"zone": "Y", "n": 5}]}}}

    def test_a_correction_changes_only_its_own_row(self):
        out = C.corrected_promotion(self.PROMOTION, [_entry()])
        self.assertEqual([{"zone": "X", "n": 2}, {"zone": "Y", "n": 5}], out["figures"]["a"]["rows"])

    def test_a_missing_printed_row_is_added(self):
        out = C.corrected_promotion(self.PROMOTION, [_entry(path="a.rows[zone=Z].n", stored=None)])
        self.assertEqual({"zone": "Z", "n": 2}, out["figures"]["a"]["rows"][-1])

    def test_a_note_keeps_the_value_and_gives_its_reason(self):
        note = _entry(kind="note", corrected=1, reason="Covers two days.")
        self.assertEqual(self.PROMOTION, C.corrected_promotion(self.PROMOTION, [note]))
        self.assertEqual({"a.rows[zone=X].n": "Covers two days."}, C.reasons([note], 2))

    def test_a_stored_value_that_moved_is_refused(self):
        for stored in (7, True, None):
            with self.subTest(stored=stored), self.assertRaises(C.SitRepCorrectionError):
                C.corrected_promotion(self.PROMOTION, [_entry(stored=stored)])

    def test_an_ambiguous_row_is_refused(self):
        twice = {"sitrep_number": 2, "figures": {"a": {"rows": [{"zone": "X", "n": 1}, {"zone": "X", "n": 1}]}}}
        with self.assertRaises(C.SitRepCorrectionError):
            C.corrected_promotion(twice, [_entry()])

    def test_malformed_entries_are_refused(self):
        bad = {
            "unknown kind": _entry(kind="typo"),
            "unexplained": _entry(reason=" "),
            "extra field": _entry(author="x"),
            "whole row": _entry(path="a.rows[zone=X]"),
            "broken path": _entry(path="a..n"),
            "not a leaf": _entry(corrected={"n": 2}),
            "changes nothing": _entry(corrected=1),
            "note that changes the value": _entry(kind="note"),
            "repeat without its edition": _entry(kind="publisher_repeat", corrected=None),
            "repeat that supplies a value": _entry(kind="publisher_repeat", repeats_sitrep=1),
            "repeats a later edition": _entry(kind="publisher_repeat", corrected=None, repeats_sitrep=9),
        }
        for label, entry in bad.items():
            with self.subTest(label), self.assertRaises(C.SitRepCorrectionError):
                C.validate_corrections(_document(entry))
        with self.assertRaises(C.SitRepCorrectionError):
            C.validate_corrections(_document(_entry(), _entry()))


if __name__ == "__main__":
    unittest.main()

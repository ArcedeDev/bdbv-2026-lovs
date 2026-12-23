# SPDX-License-Identifier: Apache-2.0
"""Tests for reviewed SitRep promotion payloads."""
from __future__ import annotations

import contextlib
import copy
import hashlib
import io
import json
import pathlib
import tempfile
import unittest
from unittest import mock

from lovs import sitrep_promotion_gate
from lovs import sitrep_promotions
from lovs import release_contract


SR55_RAW_PATH = (
    pathlib.Path(__file__).parents[1]
    / "data"
    / "bundibugyo-2026"
    / "raw"
    / "44706aea5157df826e05f4be706abca3acf93033d0e586a31c8e03711a94d91b"
)


class TestSitRepPromotions(unittest.TestCase):
    def test_sr169_zero_residual_does_not_invent_a_printed_row(self):
        import refresh_pipeline

        promotions = sitrep_promotions.reviewed_promotions_by_number()
        current = refresh_pipeline._promotion_note(169, promotions[169])
        self.assertIn("specifies no unventilated row", current)
        self.assertNotIn("explicit unventilated row", current)
        previous = refresh_pipeline._promotion_note(168, promotions[168])
        self.assertIn("493 deaths", previous)

    def test_sr169_daily_deaths_exclude_retrospective_harmonisation(self):
        promotions = sitrep_promotions.reviewed_promotions_by_number()
        previous, current = (promotions[n]["figures"] for n in (168, 169))
        self.assertEqual(32, current["new_confirmed_deaths_24h"])
        self.assertEqual(
            314,
            current["cumul_deces_parmi_confirmes_drc"]
            - previous["cumul_deces_parmi_confirmes_drc"]
            - current["new_confirmed_deaths_24h"],
        )
        self.assertEqual(5372, sum(
            row["confirmed_deaths"] for row in current["health_zone_table"]["rows"]
        ))

    def test_sr56_structures_reviewed_provincial_bed_occupancy(self):
        promotion = sitrep_promotions.reviewed_promotions_by_number()[56]
        rows = promotion["figures"]["province_operational"]["byProvince"]
        self.assertEqual(89.9, rows["Ituri"]["bedOccupancyPct"])
        self.assertEqual(160.0, rows["Nord-Kivu"]["bedOccupancyPct"])
        self.assertEqual(42.2, rows["Sud-Kivu"]["bedOccupancyPct"])

    def test_sr130_nord_kivu_occupancy_is_a_backed_conflict_not_absent(self):
        promotion = sitrep_promotions.reviewed_promotions_by_number()[130]
        rows = {
            row["province"]: row
            for row in promotion["figures"]["operational_tables"]["care_capacity_by_province"]
        }
        nord_kivu = rows["Nord-Kivu"]
        self.assertIsNone(nord_kivu["occupancy_percent"])
        self.assertEqual("conflict", nord_kivu["occupancy_status"])
        self.assertEqual(66.2, nord_kivu["occupancy_percent_printed"])
        self.assertEqual((338, 308), (nord_kivu["patients"], nord_kivu["beds"]))
        self.assertNotIn("occupancy_status", rows["Ituri"])

        def mutated(**changes):
            payload = copy.deepcopy(promotion)
            row = next(
                r for r in payload["figures"]["operational_tables"]["care_capacity_by_province"]
                if r["province"] == "Nord-Kivu"
            )
            row.update(changes)
            return payload

        for changes in (
            {"occupancy_percent": 66.2},
            {"occupancy_percent_printed": None},
            {"occupancy_status": "absent"},
            {"occupancy_percent_printed": 71.0},
        ):
            with self.subTest(changes=changes):
                with self.assertRaises(sitrep_promotions.SitRepPromotionError):
                    sitrep_promotions.validate_promotion(mutated(**changes), require_reviewed=True)

    def test_reviewed_sitrep18_is_model_ready(self):
        rows = sitrep_promotions.reviewed_promotions_by_number()
        sitrep18 = rows[18]

        self.assertEqual("2026-06-01", sitrep18["data_as_of"])
        self.assertEqual(355, sitrep18["figures"]["country_scope_confirmed_total"])
        self.assertEqual(61, sitrep18["figures"]["country_scope_confirmed_deaths"])
        self.assertEqual(23, sitrep18["figures"]["lab_indicators_24h"]["samples_positive"])

    def test_candidate_payload_cannot_be_model_ready(self):
        payload = sitrep_promotions.candidate_payload_from_sidecar({
            "source_id": "insp-wordpress-sitrep-n019-pdf",
            "registry_id": "insp-wordpress-sitrep-feed",
            "url": "https://insp.cd/sitrep-19.pdf",
            "published_at": "2026-06-03T12:00:00Z",
            "normalized_content": {
                "sitrep_number": 19,
                "publication_date_candidates": ["2026-06-02"],
                "pdf_asset": {"sitrep_number": 19},
            },
        })
        reviewed_candidate = copy.deepcopy(payload)
        reviewed_candidate["review"]["ready_for_model_use"] = True

        with self.assertRaises(sitrep_promotions.SitRepPromotionError):
            sitrep_promotions.validate_promotion(reviewed_candidate)

    @unittest.skipUnless(SR55_RAW_PATH.is_file(), "reviewed SitRep 55 raw bytes unavailable")
    def test_sitrep55_builds_content_addressed_release_envelope(self):
        promotion = sitrep_promotions.reviewed_promotions_by_number()[55]
        release = release_contract.build_release_envelope(promotion)

        self.assertEqual("bdbv-release/v1", release["schema_version"])
        self.assertEqual(
            "bdbv-sr055-2026-07-08-44706aea5157df82",
            release["release_id"],
        )
        self.assertEqual(55, release["edition"])
        self.assertEqual("2026-07-08", release["snapshot_date"])
        self.assertEqual("published", release["publication_state"])
        self.assertEqual(
            "44706aea5157df826e05f4be706abca3acf93033d0e586a31c8e03711a94d91b",
            release["source_receipt"]["sha256"],
        )

    def test_release_envelope_fails_closed_without_structured_receipt(self):
        promotion = copy.deepcopy(sitrep_promotions.reviewed_promotions_by_number()[55])
        promotion.pop("source_receipt")
        with self.assertRaises(release_contract.ReleaseContractError):
            release_contract.build_release_envelope(promotion)

    def test_release_envelope_rejects_boolean_sizes_and_bad_calendar_dates(self):
        promotion = sitrep_promotions.reviewed_promotions_by_number()[55]
        boolean_size = copy.deepcopy(promotion)
        boolean_size["source_receipt"]["byte_length"] = True
        with self.assertRaises(release_contract.ReleaseContractError):
            release_contract.build_release_envelope(boolean_size)

        bad_date = copy.deepcopy(promotion)
        bad_date["data_as_of"] = "2026-02-31"
        with self.assertRaises(release_contract.ReleaseContractError):
            release_contract.build_release_envelope(bad_date)

    def test_release_envelope_rejects_receipt_not_bound_to_local_raw_archive(self):
        promotion = copy.deepcopy(sitrep_promotions.reviewed_promotions_by_number()[55])
        promotion["source_receipt"]["sha256"] = "0" * 64
        with self.assertRaisesRegex(
            release_contract.ReleaseContractError, "local raw archive"
        ):
            release_contract.build_release_envelope(promotion)

    def test_release_envelope_accepts_restricted_private_raw_archive(self):
        raw = b"restricted official sitrep bytes"
        sha256 = hashlib.sha256(raw).hexdigest()
        promotion = copy.deepcopy(sitrep_promotions.reviewed_promotions_by_number()[55])
        promotion["source_receipt"]["sha256"] = sha256
        promotion["source_receipt"]["byte_length"] = len(raw)
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            public_dir = root / "public"
            private_dir = root / "private"
            private_dir.mkdir()
            (private_dir / sha256).write_bytes(raw)
            with (
                mock.patch.object(release_contract, "_RAW_ARCHIVE_DIR", public_dir),
                mock.patch.object(release_contract, "_PRIVATE_RAW_ARCHIVE_DIR", private_dir),
            ):
                release = release_contract.build_release_envelope(promotion)

        self.assertEqual(sha256, release["source_receipt"]["sha256"])

    def test_historical_promotion_without_receipt_remains_unenriched(self):
        promotion = sitrep_promotions.reviewed_promotions_by_number()[54]
        snapshot = {"as_of": "2026-07-07T23:59:59Z", "convergence": {}}

        self.assertEqual(
            snapshot, release_contract.maybe_enrich_snapshot(snapshot, promotion)
        )

    def test_contract_only_retains_historical_materialization_without_receipt(self):
        import refresh_pipeline

        promotion = sitrep_promotions.reviewed_promotions_by_number()[54]
        snapshot = {"as_of": "2026-07-07T23:59:59Z", "convergence": {}}
        with tempfile.TemporaryDirectory(dir=refresh_pipeline.REPO_ROOT) as tmp:
            output_path = pathlib.Path(tmp) / "historical.json"
            output_path.write_text(json.dumps(snapshot), encoding="utf-8")
            with (
                mock.patch.object(refresh_pipeline, "OUT_PATH", output_path),
                mock.patch.object(
                    refresh_pipeline,
                    "_latest_reviewed_promotion_at_or_before",
                    return_value=(pathlib.Path("sr54.json"), promotion),
                ),
            ):
                self.assertEqual(
                    0,
                    refresh_pipeline.main(
                        ["--as-of", "2026-07-07", "--contract-only"]
                    ),
                )

            self.assertEqual(snapshot, json.loads(output_path.read_text(encoding="utf-8")))

    @unittest.skipUnless(SR55_RAW_PATH.is_file(), "reviewed SitRep 55 raw bytes unavailable")
    def test_contract_enrichment_preserves_materialized_model_values(self):
        snapshot_path = pathlib.Path(__file__).parents[1] / "data" / "live-bdbv-2026-output.json"
        original = json.loads(snapshot_path.read_text(encoding="utf-8"))
        original.pop("release", None)
        nowcast = original["convergence"]["true_burden_nowcast"]
        nowcast.pop("estimate_registry", None)
        original["convergence"]["methodology"] = [
            row
            for row in original["convergence"]["methodology"]
            if row.get("quantity")
            != "Primary sensitivity scenario (care versus ascertainment)"
        ]
        if "care_adjusted" not in nowcast:
            self.skipTest("the live snapshot estimates people ill; the care scenario ended on 2026-12-21")
        nowcast["care_adjusted"]["method"] = "legacy contradictory method"
        untouched = copy.deepcopy(original)

        promotion = sitrep_promotions.reviewed_promotions_by_number()[55]
        enriched = release_contract.enrich_snapshot(original, promotion)

        self.assertEqual(untouched, original)
        self.assertEqual(
            "bdbv-sr055-2026-07-08-44706aea5157df82",
            enriched["release"]["release_id"],
        )
        registry = enriched["convergence"]["true_burden_nowcast"][
            "estimate_registry"
        ]
        self.assertEqual("primary_sensitivity", registry[0]["display_role"])
        self.assertIn("NOT a measured care correction", registry[0]["method"])

        projected = copy.deepcopy(enriched)
        projected.pop("release")
        projected_nowcast = projected["convergence"]["true_burden_nowcast"]
        projected_nowcast.pop("estimate_registry")
        projected["convergence"]["methodology"] = [
            row
            for row in projected["convergence"]["methodology"]
            if row.get("quantity")
            != "Primary sensitivity scenario (care versus ascertainment)"
        ]
        projected_nowcast["care_adjusted"]["method"] = "legacy contradictory method"
        self.assertEqual(untouched, projected)

    def test_gate_requires_reviewed_coverage_through_release_date(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = pathlib.Path(tmp)
            source = sitrep_promotions.PROMOTIONS_DIR / "sitrep-018-2026-06-01.json"
            (directory / source.name).write_text(source.read_text(encoding="utf-8"), encoding="utf-8")

            ok = sitrep_promotion_gate.validate(directory, require_through="2026-06-01")
            self.assertEqual("2026-06-01", ok["latest_data_as_of"])

            with self.assertRaises(sitrep_promotions.SitRepPromotionError):
                sitrep_promotion_gate.validate(directory, require_through="2026-06-02")

    def test_sr119_denominator_scope_break_is_explicit_and_reconciled(self):
        """A changed province roster must never masquerade as footprint improvement."""
        promotion = sitrep_promotions.reviewed_promotions_by_number()[119]
        footprint = promotion["figures"]["affected_health_zone_footprint"]
        self.assertEqual(62, footprint["affected"])
        self.assertEqual(167, footprint["total_in_affected_provinces"])
        self.assertEqual(105, footprint["not_affected_in_affected_provinces"])
        self.assertFalse(footprint["series_comparable_to_prior"])
        self.assertEqual(118, footprint["scope_change_from_sitrep"])
        self.assertEqual(
            footprint["affected"] + footprint["not_affected_in_affected_provinces"],
            footprint["total_in_affected_provinces"],
        )
        self.assertIn("must not be plotted as improvement", footprint["scope_change_note"].lower())



class TestMovementDetailAdvisory(unittest.TestCase):
    """The movement-detail listing prompts the reviewer. It never fails a promotion."""

    # Synthetic sentences. The places are not in the outbreak area on purpose.
    FLAGGED = (
        "One body conveyed from Lyon to Turin through Modane on 3 March after a death on 1 March as printed.",
        "A body passed at the Modane control point without checks.",
        "1 body was held at the Modane PoE.",
        "A confirmed case travelled from Lyon to Turin by road.",
        "One suspect was intercepted at the Modane PoC.",
        "A contact left via Modane before follow-up ended.",
        "A patient was moved on 3 March after a death on 1 March in the same household.",
        "The body was stopped at the control point of Modane.",
        "The deceased was transported from Lyon to Turin.",
        "The remains were carried through Modane.",
        "The index case travelled via Modane.",
        "Le cas index a voyagé de Lyon à Turin.",
        "Le défunt a été transporté de Lyon à Turin.",
        "A confirmed-positive body was intercepted at the Modane PoC in public transport.",
        "Un corps a été transporté de Lyon à Turin en passant par Modane.",
        "Une dépouille a été interceptée au point de contrôle de Modane.",
        "Un cas confirmé a voyagé de Lyon à Turin.",
        "Un contact est parti via Modane.",
        "Une patiente a été transférée le 3 mars après un décès le 1er mars.",
        "Le corps a été retenu au PoC de Modane.",
    )
    PASSING = (
        "4 bodies intercepted at Tshopo points of control.",
        "The Avakubi control points are out of service because of insecurity.",
        "One body conveyed into the DRC from a neighbouring country, with route and dates withheld here.",
        "A body passed a control point without control amid threats from the crowd against the staff.",
        "Contact follow-up covers five reporting provinces.",
        "3 bodies were carried from Lyon to Turin without control measures.",
        "One confirmed case was identified among the suspects in Nord-Ubangi.",
        "The Tshopo threats (SR173, SR180) and the closure from SR173 to SR177 were printed before.",
        "11 bodies were intercepted at the Modane PoC.",
        "A contact was followed from Monday to Sunday.",
        "A patient was followed from March to April.",
        "One suspect was confirmed via GeneXpert.",
        "A contact was reached via WhatsApp.",
        "A patient was referred through MSF.",
        "The Modane control point remains out of service.",
        "4 corps interceptés aux points de contrôle de la Tshopo.",
        "Des contacts ont voyagé de Lyon à Turin.",
        "Un corps a été intercepté, le lieu et les dates étant retenus ici.",
    )
    SPLIT_ROUTE = "One body was intercepted without checks; it had travelled from Lyon to Turin."

    def _edition(self, number: int, *extra_challenges: str) -> dict:
        payload = copy.deepcopy(sitrep_promotions.reviewed_promotions_by_number()[182])
        payload["sitrep_number"] = number
        payload["figures"]["narrative"]["challenges"].extend(extra_challenges)
        return payload

    def _directory(self, tmp: str, payload: dict) -> pathlib.Path:
        directory = pathlib.Path(tmp)
        (directory / f"sitrep-{payload['sitrep_number']}-2026-11-13.json").write_text(
            json.dumps(payload, ensure_ascii=False), encoding="utf-8"
        )
        return directory

    def _gate(self, directory: pathlib.Path) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = sitrep_promotion_gate.main(["--dir", str(directory)])
        return code, out.getvalue(), err.getvalue()

    def test_single_person_or_body_movement_sentences_are_listed(self):
        for sentence in self.FLAGGED:
            with self.subTest(sentence=sentence):
                self.assertEqual([1], sitrep_promotions.movement_detail_sentences(sentence))

    def test_aggregate_counts_and_withheld_wording_are_not_listed(self):
        for sentence in self.PASSING:
            with self.subTest(sentence=sentence):
                self.assertEqual([], sitrep_promotions.movement_detail_sentences(sentence))

    def test_a_route_split_from_its_subject_by_a_semicolon_is_listed(self):
        self.assertEqual([1], sitrep_promotions.movement_detail_sentences(self.SPLIT_ROUTE))

    def test_a_subject_does_not_reach_back_across_a_semicolon_or_into_the_next_sentence(self):
        text = (
            "Teams moved from Lyon to Turin; a suspect case was isolated in Haut-Uele. "
            "No intervention effect is established. " + self.FLAGGED[0]
        )
        self.assertEqual([3], sitrep_promotions.movement_detail_sentences(text))

    def test_validation_is_identical_with_and_without_listed_sentences(self):
        floor = sitrep_promotions.MOVEMENT_DETAIL_LISTING_FROM_EDITION
        clean = self._edition(floor)
        flagged = self._edition(floor, self.FLAGGED[0], self.SPLIT_ROUTE)
        for payload in (clean, flagged):
            self.assertIs(payload, sitrep_promotions.validate_promotion(payload, require_reviewed=True))
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            clean_result = sitrep_promotion_gate.validate(self._directory(a, clean))
            flagged_result = sitrep_promotion_gate.validate(self._directory(b, flagged))
            clean_run, flagged_run = self._gate(pathlib.Path(a)), self._gate(pathlib.Path(b))
        self.assertEqual([], clean_result.pop("movement_detail_to_check"))
        self.assertEqual(2, len(flagged_result.pop("movement_detail_to_check")))
        self.assertEqual(clean_result, flagged_result)
        self.assertEqual((0, ""), (clean_run[0], clean_run[2]))
        self.assertEqual((0, ""), (flagged_run[0], flagged_run[2]))
        self.assertEqual(clean_run[1].splitlines()[0], flagged_run[1].splitlines()[0])

    def test_the_listing_gives_file_field_and_index_and_never_the_text(self):
        floor = sitrep_promotions.MOVEMENT_DETAIL_LISTING_FROM_EDITION
        payload = self._edition(floor, "Reported calmly. " + self.FLAGGED[0], self.SPLIT_ROUTE, *self.PASSING[:3])
        payload["figures"]["operational_tables"]["challenges"][0]["finding"] = self.FLAGGED[1]
        with tempfile.TemporaryDirectory() as tmp:
            directory = self._directory(tmp, payload)
            entries = sitrep_promotions.movement_detail_to_check(directory)
            code, out, _ = self._gate(directory)
        name = f"sitrep-{floor}-2026-11-13.json"
        self.assertEqual(
            [
                f"{name}: figures.narrative.challenges[2] sentence 2",
                f"{name}: figures.narrative.challenges[3] sentence 1",
                f"{name}: figures.operational_tables.challenges[0].finding sentence 1",
            ],
            entries,
        )
        self.assertEqual(0, code)
        for entry in entries:
            self.assertIn(entry, out)
        self.assertIn("not a verdict", out)
        self.assertIn("an empty list is not evidence of compliance", out)
        for word in ("Lyon", "Turin", "Modane", "March", "Tshopo points", "Avakubi", "neighbouring"):
            self.assertNotIn(word, out)

    def test_the_heading_and_its_caveat_print_when_nothing_is_listed(self):
        lines = sitrep_promotions.movement_detail_advisory_lines([])
        self.assertIn("to check by hand", lines[0])
        self.assertIn("not a verdict", " ".join(lines))
        self.assertIn("an empty list is not evidence of compliance", " ".join(lines))
        self.assertIn("no sentence listed", lines[-1])

    def test_editions_below_the_listing_floor_are_left_out(self):
        floor = sitrep_promotions.MOVEMENT_DETAIL_LISTING_FROM_EDITION
        self.assertEqual(183, floor)
        with tempfile.TemporaryDirectory() as tmp:
            directory = self._directory(tmp, self._edition(floor - 1, self.FLAGGED[0]))
            self.assertEqual([], sitrep_promotions.movement_detail_to_check(directory))
            self.assertEqual(1, len(sitrep_promotions.movement_detail_to_check(directory, from_edition=1)))

    def test_every_promotion_on_main_still_validates(self):
        rows = sitrep_promotions.load_reviewed_promotions()
        self.assertGreaterEqual(len(rows), 162)
        self.assertEqual(len(rows), len(list(sitrep_promotions.PROMOTIONS_DIR.glob("*.json"))))


class TestDerivedZoneAudit(unittest.TestCase):
    def test_published_daily_audit_matches_its_literal_rows(self):
        for promotion in sitrep_promotions.load_reviewed_promotions():
            table = promotion['figures'].get('health_zone_table', {})
            rows = table.get('day_rows', [])
            for audit in table.get('reconciliation', {}).get('province_arithmetic', []):
                for key, metric in [('daily_cases_sum', 'new_confirmed_24h'), ('daily_community_sum', 'community_deaths_24h'), ('daily_cte_sum', 'cte_deaths_24h'), ('daily_total_sum', 'total_confirmed_deaths_24h')]:
                    if key not in audit:
                        continue
                    actual = sum(row.get(metric) or 0 for row in rows if row.get('province') == audit['province'] and 'ventil' not in row.get('zone', '').lower())
                    self.assertEqual(actual, audit[key], f"{promotion['source_id']} {audit['province']} {key}: derived audit must match literal source rows")

if __name__ == "__main__":
    unittest.main()


class UnprintedPercentageWordingTests(unittest.TestCase):
    """A derived rate (the edition printed none) is never also cited as printed."""

    def _figures(self, note: str) -> dict:
        return {"preserved_conflicts": [note]}

    def test_derived_rate_cited_as_printed_is_refused(self) -> None:
        note = "Occupancy is 429 of 562 beds (76.3%, no percentage printed), withheld (conflict, printed 76.3%)."
        with self.assertRaises(sitrep_promotions.SitRepPromotionError):
            sitrep_promotions._validate_unprinted_percentages(self._figures(note), pathlib.Path("x"))

    def test_derived_rate_cited_as_derived_passes(self) -> None:
        note = "Occupancy is 429 of 562 beds (76.3%, no percentage printed), withheld (conflict, derived 76.3%)."
        sitrep_promotions._validate_unprinted_percentages(self._figures(note), pathlib.Path("x"))

    def test_another_printed_rate_in_the_same_note_passes(self) -> None:
        note = "Ratio 429 of 562 (76.3%, no percentage printed); validated printed 10.0%."
        sitrep_promotions._validate_unprinted_percentages(self._figures(note), pathlib.Path("x"))

    def test_every_reviewed_promotion_holds_the_rule(self) -> None:
        for payload in sitrep_promotions.load_reviewed_promotions():
            sitrep_promotions._validate_unprinted_percentages(payload["figures"], pathlib.Path(str(payload["sitrep_number"])))

# SPDX-License-Identifier: Apache-2.0
"""Tests for sanitized public-health export artifacts."""
from __future__ import annotations

import csv
import hashlib
import json
import contextlib
import io
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from lovs import public_exports
from lovs import snapshot_contract


REPO_ROOT = Path(__file__).resolve().parents[1]


class TestPublicExports(unittest.TestCase):

    def test_public_source_manifest_observations_match_the_source_manifest(self):
        # The curated public manifest repeats values the source manifest holds; a
        # correction to one must reach the other.
        sources = {
            entry["source_id"]: entry
            for entry in json.loads(
                (REPO_ROOT / "data/bundibugyo-2026/manifest.json").read_text(encoding="utf-8")
            )["entries"]
        }
        full = {source_id: entry.get("normalized_content", {}) for source_id, entry in sources.items()}
        public = json.loads((REPO_ROOT / "data/public_source_manifest.json").read_text(encoding="utf-8"))
        for entry in public["entries"]:
            # The source's identity is republished in the public source index.
            for field in ("url", "publisher", "license", "content_hash", "published_at", "retrieved_at", "source_tier"):
                with self.subTest(source_id=entry["source_id"], field=field):
                    self.assertEqual(sources.get(entry["source_id"], {}).get(field), entry.get(field))
            for observation in entry.get("reported_count_observations", []):
                value = full.get(entry["source_id"], {})
                for part in observation["source_field"].split("."):
                    value = value.get(part) if isinstance(value, dict) else None
                with self.subTest(source_id=entry["source_id"], field=observation["source_field"]):
                    self.assertEqual(observation["value"], value)
            # So does the data date, read from the field its basis names.
            basis = entry.get("data_as_of_basis")
            if basis:
                with self.subTest(source_id=entry["source_id"], field=basis):
                    self.assertEqual(entry["data_as_of"], full.get(entry["source_id"], {}).get(basis))

    def test_public_artifacts_are_current(self):
        self.assertEqual([], public_exports.check_public_artifacts())

    def test_check_fails_on_a_hand_edited_dataset_file_even_after_rehashing(self):
        # The release manifest re-hashes the bytes on disk, so an edited CSV whose release hash
        # was refreshed passed --check; it must still match the hash the dataset export recorded.
        with tempfile.TemporaryDirectory() as tmp:
            dataset_dir = Path(tmp) / snapshot_contract.DEFAULT_DATASET_DIR.name
            shutil.copytree(snapshot_contract.DEFAULT_DATASET_DIR, dataset_dir)
            with mock.patch.object(snapshot_contract, "DEFAULT_DATASET_DIR", dataset_dir):
                self.assertEqual(0, public_exports.main(["--check"]))
                audit = dataset_dir / "public_claim_audit.csv"
                audit.write_text(audit.read_text(encoding="utf-8").replace("supported", "corrected", 1), encoding="utf-8")
                stderr = io.StringIO()
                with contextlib.redirect_stderr(stderr):
                    self.assertEqual(1, public_exports.main(["--check"]))
        self.assertIn("public-health-dataset/public_claim_audit.csv: differs from the sha256", stderr.getvalue())

    def test_check_fails_when_the_export_source_is_not_derived_from_the_snapshot(self):
        # The text artifacts are rebuilt from the export source, so an edited source regenerates
        # consistent artifacts; the source itself must match --sanitize-source of the snapshot.
        live = json.loads((REPO_ROOT / public_exports.LIVE_OUTPUT_PATH).read_text(encoding="utf-8"))
        live["reported_counts"]["confirmed"]["primary"] += 1
        with tempfile.TemporaryDirectory() as tmp:
            edited_live = Path(tmp) / "live-bdbv-2026-output.json"
            edited_live.write_text(json.dumps(live), encoding="utf-8")
            with mock.patch.object(public_exports, "LIVE_OUTPUT_PATH", edited_live):
                mismatches = public_exports.check_public_artifacts()
        self.assertEqual(
            ["data/public_export_source.json: differs from what --sanitize-source writes from the snapshot"],
            mismatches,
        )

    def test_check_compares_bytes_not_decoded_text(self):
        # A line-ending rewrite keeps every value but changes the bytes the release manifest hashes.
        committed = {
            path: (REPO_ROOT / path).read_bytes()
            for path in (Path("data/public_snapshot.json"), public_exports.PUBLIC_EXPORT_SOURCE_PATH)
        }
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for path, data in committed.items():
                (root / path).parent.mkdir(parents=True, exist_ok=True)
                (root / path).write_bytes(data.replace(b"\n", b"\r\n"))

            def read_bytes(self):
                relative = self.relative_to(REPO_ROOT) if self.is_relative_to(REPO_ROOT) else None
                if relative in committed:
                    return (root / relative).read_bytes()
                return original(self)

            original = Path.read_bytes
            with mock.patch.object(Path, "read_bytes", read_bytes):
                mismatches = public_exports.check_public_artifacts()
        self.assertEqual(
            [
                "data/public_snapshot.json: stale",
                # The release manifest hashes the export source's bytes on disk.
                "data/release_manifest.json: stale",
                "data/public_export_source.json: differs from what --sanitize-source writes from the snapshot",
            ],
            mismatches,
        )

    def test_generated_public_snapshot_matches_committed_artifact(self):
        required_generated_keys = {
            "headline_evidence_chain_ids",
            "confirmed_death_series",
            "province_burden",
            "date_semantics",
        }
        artifacts = public_exports.build_public_artifacts()
        regen = json.loads(artifacts[Path("data/public_snapshot.json")])
        committed = json.loads((REPO_ROOT / "data/public_snapshot.json").read_text())
        for key in required_generated_keys:
            self.assertIn(key, regen)
            self.assertIn(key, committed)
        self.assertEqual(committed, regen)

    def test_public_snapshot_contains_partner_relevant_fields(self):
        snapshot = json.loads((REPO_ROOT / "data/public_snapshot.json").read_text())
        self.assertEqual("public_source_snapshot", snapshot["snapshot_role"])
        self.assertEqual("bdbv-uga-cod-2026", snapshot["outbreak_id"])
        self.assertEqual("2026-12-14", snapshot["data_as_of"])
        self.assertIn("reported_counts", snapshot)
        self.assertIn("affected_zones", snapshot)
        self.assertIn("zone_attributed_counts", snapshot)
        self.assertIn("source_review_geographies", snapshot)
        self.assertIn("source_ids", snapshot)
        self.assertIn("limitations", snapshot)
        self.assertIn("confirmed", snapshot["reported_counts"])
        self.assertIn("bunia", snapshot["affected_zones"])

    def test_public_snapshot_schema_version_is_1_1(self):
        snapshot = json.loads((REPO_ROOT / "data/public_snapshot.json").read_text())
        self.assertEqual("1.1", snapshot["schema_version"])

    def test_public_snapshot_emits_reported_deaths_for_june2_source(self):
        # BINARY CHECK (Step 1): a June-2 source carrying reported_deaths must
        # surface the confirmed death class on the public snapshot at primary 63,
        # in the same min/max/primary sub-object shape as reported_counts, under
        # schema_version 1.1. Constructed source fixture so the assertion does not
        # depend on the founder-gated production snapshot regeneration.
        june2_source = {
            "outbreak_id": "bdbv-uga-cod-2026",
            "as_of": "2026-06-02T23:59:59Z",
            "data_as_of": "2026-06-02",
            "reported_counts": {
                "confirmed": {
                    "primary": 370,
                    "min": 355,
                    "max": 370,
                    "primary_source_id": "inrb-sitrep-019-2026-06-02",
                    "conflicting_source_ids": ["inrb-sitrep-018-2026-06-01"],
                },
            },
            "reported_deaths": {
                "confirmed": {
                    "primary": 63,
                    "min": 61,
                    "max": 63,
                    "primary_source_id": "inrb-sitrep-019-2026-06-02",
                    "conflicting_source_ids": ["inrb-sitrep-018-2026-06-01"],
                },
            },
        }
        snapshot = public_exports._public_snapshot(june2_source)
        self.assertEqual("1.1", snapshot["schema_version"])
        self.assertIn("reported_deaths", snapshot)
        confirmed_deaths = snapshot["reported_deaths"]["confirmed"]
        self.assertEqual(63, confirmed_deaths["primary"])
        self.assertEqual(61, confirmed_deaths["min"])
        self.assertEqual(63, confirmed_deaths["max"])
        self.assertEqual(
            "inrb-sitrep-019-2026-06-02", confirmed_deaths["primary_source_id"]
        )
        self.assertEqual(
            ["inrb-sitrep-018-2026-06-01"],
            confirmed_deaths["conflicting_source_ids"],
        )
        # No sensitive model-internal fields leak through the death projection.
        self.assertEqual([], public_exports.public_snapshot_findings(snapshot))

    def test_public_snapshot_omits_reported_deaths_when_absent(self):
        # Guarded absence: a source without reported_deaths must not emit the key
        # (and must still carry schema_version 1.1).
        source = {
            "outbreak_id": "bdbv-uga-cod-2026",
            "as_of": "2026-06-02T23:59:59Z",
            "data_as_of": "2026-06-02",
            "reported_counts": {
                "confirmed": {
                    "primary": 370,
                    "min": 355,
                    "max": 370,
                    "primary_source_id": "inrb-sitrep-019-2026-06-02",
                    "conflicting_source_ids": [],
                },
            },
        }
        snapshot = public_exports._public_snapshot(source)
        self.assertEqual("1.1", snapshot["schema_version"])
        self.assertNotIn("reported_deaths", snapshot)

    def test_operational_status_carry_forward_mirrors_onto_response_state(self):
        # BINARY CHECK (Step 3): when the latest SitRep omits a queue field but
        # the value is carried forward from a prior snapshot, the operational
        # sub-object carries status='carried_forward' + carriedForwardFrom, and
        # _response_state() mirrors that provenance verbatim onto the national
        # response axis (it consumes operational_status, never recomputing it).
        reported_counts = {
            "confirmed": {
                "primary": 370,
                "min": 355,
                "max": 370,
                "primary_source_id": "inrb-sitrep-019-2026-06-02",
                "conflicting_source_ids": [],
            },
            # June-2 SitRep #019 omitted the under-investigation split; it is
            # carried forward from June-1 (#018) with an explicit reason.
            "suspected_under_investigation": {
                "primary": 116,
                "min": 116,
                "max": 116,
                "primary_source_id": "inrb-sitrep-018-2026-06-01",
                "conflicting_source_ids": [],
                "carried_forward_from": "2026-06-01T23:59:59Z",
                "carried_forward_reason": "awaiting_next_publication",
            },
            # In-isolation was published fresh in #019.
            "suspected_in_isolation": {
                "primary": 159,
                "min": 159,
                "max": 159,
                "primary_source_id": "inrb-sitrep-019-2026-06-02",
                "conflicting_source_ids": [],
            },
        }
        operational_status = public_exports._operational_status(reported_counts)
        self.assertIsNotNone(operational_status)
        ui = operational_status["suspected_under_investigation"]
        self.assertEqual("carried_forward", ui["status"])
        self.assertEqual("2026-06-01", ui["carriedForwardFrom"])
        self.assertEqual("awaiting_next_publication", ui["carriedForwardReason"])
        self.assertEqual(
            "published", operational_status["suspected_in_isolation"]["status"]
        )

        source = {
            "outbreak_id": "bdbv-uga-cod-2026",
            "as_of": "2026-06-02T23:59:59Z",
            "data_as_of": "2026-06-02",
            "reported_counts": reported_counts,
        }
        response_state = public_exports._response_state(source, operational_status)
        self.assertIsNotNone(response_state)
        national = response_state["national"]
        # Mirrored verbatim onto the national response axis.
        self.assertEqual(
            "carried_forward",
            national["suspected_under_investigation"]["status"],
        )
        self.assertEqual(
            "2026-06-01",
            national["suspected_under_investigation"]["carriedForwardFrom"],
        )
        self.assertEqual(
            "awaiting_next_publication",
            national["suspected_under_investigation"]["carriedForwardReason"],
        )

    def test_public_snapshot_excludes_sensitive_model_fields(self):
        snapshot = json.loads((REPO_ROOT / "data/public_snapshot.json").read_text())
        self.assertEqual([], public_exports.public_snapshot_findings(snapshot))
        text = json.dumps(snapshot, sort_keys=True)
        forbidden_terms = [
            "analysis_dependency_audit",
            "calibration_blocks",
            "calibration_clock",
            "corridors",
            "gamma_shape_rate",
            "mode_b_hypotheses",
            "per_zone_under_ascertainment_bands",
            "risk_adj_lower_50",
            "risk_raw_upper_50",
        ]
        for term in forbidden_terms:
            self.assertNotIn(term, text)

    def test_reported_counts_include_public_authority_sources(self):
        with (REPO_ROOT / "data/public_reported_counts.csv").open() as handle:
            rows = list(csv.DictReader(handle))
        source_ids = {row["source_id"] for row in rows}
        metrics = {row["metric"] for row in rows}
        self.assertIn("who-don602-2026-05-15-live", source_ids)
        self.assertIn("africa-cdc-phecs-2026-05-18-live", source_ids)
        self.assertIn("confirmed_cases", metrics)
        self.assertIn("suspected_cases", metrics)
        self.assertIn("deaths", metrics)

    def test_zone_counts_publish_source_attributed_health_zone_rows(self):
        with (REPO_ROOT / "data/public_zone_counts_2026-05-29.csv").open() as handle:
            rows = list(csv.DictReader(handle))
        by_zone = {row["zone_id"]: row for row in rows}
        self.assertEqual(69, len(rows))
        self.assertEqual("2281", by_zone["bunia"]["confirmed"])
        self.assertEqual("1", by_zone["dungu"]["confirmed"])
        self.assertEqual("1", by_zone["dungu"]["confirmed_deaths"])
        # Mahagi advances to 3 confirmed at SitRep72 (its second case, notified in the
        # day column) and carries its own GRID3 v8.0 polygon, not collapsed into a
        # neighbouring zone.
        self.assertEqual("7", by_zone["mahagi-cod"]["confirmed"])
        # Adja is the 47th zone, newly affected at SitRep66 in Aru Territory, northern
        # Ituri. It entered the roster at 10 confirmed / 1 death in a single cycle rather
        # than as one index case, and like Mahagi carries its OWN GRID3 v8.0 polygon
        # centroid rather than being collapsed into a neighbouring zone.
        self.assertEqual("11", by_zone["adja"]["confirmed"])
        self.assertEqual("1", by_zone["adja"]["confirmed_deaths"])
        # The cumulative surface is laboratory-confirmed only after the
        # 2026-06-02 suspected retirement: the per-zone table carries confirmed
        # and confirmed_deaths, with no suspected column and no revision-cap flag.
        self.assertEqual("849", by_zone["bunia"]["confirmed_deaths"])
        self.assertNotIn("suspected", by_zone["bunia"])
        self.assertEqual("present_with_data", by_zone["bunia"]["source_row_status"])
        self.assertEqual("inrb-sitrep-214-2026-12-14", by_zone["bunia"]["source_id"])
        self.assertEqual("19", by_zone["drodro"]["confirmed"])
        self.assertEqual("9", by_zone["drodro"]["confirmed_deaths"])
        self.assertEqual("99", by_zone["fataki"]["confirmed"])
        self.assertEqual("33", by_zone["fataki"]["confirmed_deaths"])
        self.assertEqual("222", by_zone["musienene"]["confirmed"])
        self.assertEqual("111", by_zone["musienene"]["confirmed_deaths"])
        self.assertEqual("193", by_zone["mabalako"]["confirmed"])
        self.assertEqual("351", by_zone["nia-nia"]["confirmed"])
        self.assertEqual("228", by_zone["mutwanga"]["confirmed"])
        self.assertEqual("34", by_zone["biena"]["confirmed"])
        self.assertEqual("16", by_zone["manguredjipa"]["confirmed"])
        self.assertEqual("5", by_zone["ganga"]["confirmed"])
        self.assertEqual("97", by_zone["mutwanga"]["confirmed_deaths"])
        self.assertEqual("1", by_zone["buta"]["confirmed"])
        self.assertEqual("6", by_zone["tshopo-cod"]["confirmed"])
        self.assertEqual("4", by_zone["yakoma"]["confirmed"])
        self.assertEqual("0", by_zone["yakoma"]["confirmed_deaths"])
        # SR181 newly lists Watsa (Haut-Uele); it keeps its own row.
        self.assertEqual("33", by_zone["watsa"]["confirmed"])
        self.assertEqual("7", by_zone["watsa"]["confirmed_deaths"])

    def test_release_manifest_hashes_public_outputs(self):
        manifest = json.loads((REPO_ROOT / "data/release_manifest.json").read_text())
        paths = {row["path"] for row in manifest["artifacts"]}
        source_inputs = {row["path"] for row in manifest["source_inputs"]}
        self.assertIn("data/public_export_source.json", source_inputs)
        self.assertIn("data/public_source_manifest.json", source_inputs)
        self.assertIn("data/public_calibration_commitments.json", source_inputs)
        self.assertNotIn("data/live-bdbv-2026-output.json", source_inputs)
        self.assertNotIn("data/bundibugyo-2026/manifest.json", source_inputs)
        self.assertIn("data/public_calibration_status.json", paths)
        self.assertIn("data/public_calibration_ledger.csv", paths)
        self.assertIn("data/public_precommitment_targets.csv", paths)
        self.assertIn("data/public_blindspots.json", paths)
        self.assertIn("data/public_latency_observatory.csv", paths)
        self.assertIn("data/public_nowcast_status.json", paths)
        self.assertIn("data/public_snapshot.json", paths)
        self.assertIn("data/public_reported_counts.csv", paths)
        self.assertIn("data/public_zone_counts_2026-05-29.csv", paths)
        self.assertIn("READONLY_INTERFACE_PUBLIC.md", paths)
        self.assertIn("CALIBRATION_LEDGER_PUBLIC.md", paths)
        self.assertIn("METHODOLOGY_PUBLIC.md", paths)
        self.assertIn("METHOD_CARDS_PUBLIC.md", paths)
        self.assertIn("WORKED_SNAPSHOT_REVIEW.md", paths)
        self.assertIn("PUBLIC_ADAPTATION_GUIDE.md", paths)
        self.assertIn("PUBLIC_HEALTH_USE_CASES.md", paths)
        self.assertIn("CALIBRATION_RESOLUTION_PUBLIC.md", paths)
        self.assertIn("examples/README.md", paths)
        self.assertIn("examples/local_aggregate_input.example.json", paths)
        self.assertIn("examples/source_manifest_minimal.example.json", paths)
        self.assertIn("examples/public_calibration_commitments.example.csv", paths)
        self.assertIn("examples/review_public_methodology.py", paths)
        self.assertIn("examples/review_local_aggregate.py", paths)
        self.assertIn("examples/summarize_public_package.py", paths)
        self.assertIn("GLOSSARY.md", paths)
        self.assertIn("CITATION.cff", paths)
        self.assertIn("schemas/README.md", paths)
        self.assertIn("schemas/public_snapshot.schema.json", paths)
        self.assertIn("schemas/public_source_manifest.schema.json", paths)
        self.assertIn("schemas/public_calibration_status.schema.json", paths)
        self.assertIn("schemas/public_blindspots.schema.json", paths)
        self.assertIn("schemas/public_nowcast_status.schema.json", paths)
        self.assertIn("schemas/local_aggregate_input.schema.json", paths)

    def test_public_calibration_ledger_is_accountability_only(self):
        with (REPO_ROOT / "data/public_calibration_ledger.csv").open() as handle:
            rows = list(csv.DictReader(handle))
        # 91 after the 2026-06-04 block's rows (088-091) joined on 2026-09-26; 224 with
        # Blocks 8, 9 and 10 (092-224, registered 2026-10-04); 233 with Block 11 (225-233,
        # registered 2026-10-07); 279 with Blocks 12 and 13 (234-279, registered 2026-11-12);
        # 352 with Blocks 14 and 15 (280-352, registered 2026-11-18); 436 with Blocks 16 and 17
        # (353-436, registered 2026-12-17).
        self.assertEqual(436, len(rows))
        self.assertEqual("bdbv-2026-cal-001", rows[0]["ledger_id"])
        # Rows are open at registration and move to resolved as commitments are
        # scored against public reports; both are valid public states
        # (Block 1 resolved 2 YES + 2 NO on 2026-06-19).
        self.assertLessEqual(
            {row["status"] for row in rows}, {"open", "resolved", "not_evaluable"}
        )
        self.assertIn("commitment_hash", rows[0])
        forbidden_columns = {
            "risk_adj_50",
            "risk_raw_lower_50",
            "risk_raw_upper_50",
            "feature_weights",
            "posterior_parameters",
            "hypothesis_id",
            "block_id",
        }
        self.assertTrue(forbidden_columns.isdisjoint(rows[0].keys()))

    def test_public_calibration_hashes_are_stable(self):
        with (REPO_ROOT / "data/public_calibration_ledger.csv").open() as handle:
            row = next(csv.DictReader(handle))
        payload = {key: row.get(key, "") for key in public_exports.PUBLIC_CALIBRATION_LEDGER_FIELDS if key != "commitment_hash"}
        encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
        self.assertEqual(hashlib.sha256(encoded).hexdigest(), row["commitment_hash"])

    def test_public_calibration_status_summarizes_blocks(self):
        status = json.loads((REPO_ROOT / "data/public_calibration_status.json").read_text())
        self.assertEqual(436, status["ledger_rows"])
        # The first five blocks have passed their resolution dates. Block 4
        # (2026-08-04) resolved 39 of its 41 pins; SP7 and SP8 are carried as
        # not_evaluable because their conditional antecedents never fired, so
        # they are neither open nor scored. The 2026-06-04 corridor block joined
        # the record on 2026-09-26 with its four pins resolved (all NO), and the
        # 2026-09-01 group (Blocks 5, 6 and 7, 31 pins) resolved on 2026-10-03.
        # Both were pinned before they were public and state their first
        # publication: 2026-06-12 and 2026-09-17. Blocks 8, 9 and 10 (133 pins,
        # registered 2026-10-04) resolved on 2026-11-11, and Block 11 (9 pins,
        # registered 2026-10-07, resolution date 2026-11-04) resolved the same day
        # after its coverage review was recorded. Blocks 12 and 13 (46 pins, registered
        # 2026-11-12, resolution dates 2026-12-10 and 2026-12-08) resolved on 2026-12-14.
        # Blocks 14 and 15 (73 pins, registered 2026-11-18, resolving 2026-12-16) and Blocks 16
        # and 17 (84 pins, registered 2026-12-17, resolving 2027-01-14) are open.
        self.assertEqual(157, status["open_commitments"])
        self.assertEqual(277, status["resolved_commitments"])
        self.assertEqual(2, status["not_evaluable_commitments"])
        self.assertEqual("partially_resolved", status["status"])
        self.assertEqual("2026-12-16", status["next_resolution_date"])
        # Nothing open is past its resolution date at the 2026-12-10 snapshot.
        self.assertEqual([], status["overdue_open_commitments"])
        self.assertEqual(12, len(status["blocks"]))
        ids = [block["public_group_id"] for block in status["blocks"]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertIn("public_group_id", status["blocks"][0])
        september = next(block for block in status["blocks"] if block["registered_at"] == "2026-09-01")
        self.assertEqual(("resolved", 31, 0, "2026-09-17"), (september["status"], september["resolved_count"], september["open_count"], september["first_published_at"]))
        october = next(block for block in status["blocks"] if block["registered_at"] == "2026-10-04")
        self.assertEqual(("resolved", 133, 0, "2026-10-04"), (october["status"], october["resolved_count"], october["open_count"], october["first_published_at"]))
        block11 = next(block for block in status["blocks"] if block["registered_at"] == "2026-10-07")
        self.assertEqual(("2026-10-07", "resolved", 9, 0, "2026-10-07"), (block11["registered_at"], block11["status"], block11["resolved_count"], block11["open_count"], block11["first_published_at"]))
        november = {block["resolution_date"]: block for block in status["blocks"] if block["registered_at"] == "2026-11-12"}
        self.assertEqual(("resolved", 8, 0, "bdbv-2026-public-calibration-2026-11-12-to-2026-12-10"),
                         (november["2026-12-10"]["status"], november["2026-12-10"]["commitment_count"],
                          november["2026-12-10"]["open_count"], november["2026-12-10"]["public_group_id"]))
        self.assertEqual(("resolved", 38, 0), (november["2026-12-08"]["status"],
                         november["2026-12-08"]["commitment_count"], november["2026-12-08"]["open_count"]))
        # Blocks 14 and 15 share one registration and one resolution date, so they are one group.
        late = next(block for block in status["blocks"] if block["registered_at"] == "2026-11-18")
        self.assertEqual(("awaiting_resolution", 73, 73, "2026-12-16", "bdbv-2026-public-calibration-2026-11-18"),
                         (late["status"], late["commitment_count"], late["open_count"], late["resolution_date"],
                          late["public_group_id"]))
        # Blocks 16 and 17 likewise share one registration and one resolution date.
        december = next(block for block in status["blocks"] if block["registered_at"] == "2026-12-17")
        self.assertEqual(("awaiting_resolution", 84, 84, "2027-01-14", "bdbv-2026-public-calibration-2026-12-17",
                          "2026-12-17"),
                         (december["status"], december["commitment_count"], december["open_count"],
                          december["resolution_date"], december["public_group_id"], december["first_published_at"]))
        june = next(block for block in status["blocks"] if block["registered_at"] == "2026-06-04")
        self.assertEqual(("resolved", 4, 0, "2026-06-12"), (june["status"], june["resolved_count"], june["open_count"], june["first_published_at"]))
        self.assertEqual(
            ["2026-06-04", "2026-09-01", "2026-10-04", "2026-10-07", "2026-11-12", "2026-11-12", "2026-11-18",
             "2026-12-17"],
            [block["registered_at"] for block in status["blocks"] if "first_published_at" in block],
        )
        self.assertNotIn("public_block_id", status["blocks"][0])
        block_status = {b["resolution_date"]: b["status"] for b in status["blocks"]}
        self.assertEqual("resolved", block_status["2026-06-19"])
        self.assertEqual("resolved", block_status["2026-06-20"])

    def test_public_precommitment_targets_explain_roles(self):
        with (REPO_ROOT / "data/public_precommitment_targets.csv").open() as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual(436, len(rows))  # 87, the 2026-06-04 block (2026-09-26), Blocks 8-10 (2026-10-04), Block 11 (2026-10-07), Blocks 12-13 (2026-11-12), Blocks 14-15 (2026-11-18), Blocks 16-17 (2026-12-17)
        roles = {row["target_set_role"] for row in rows}
        self.assertIn("watch_target", roles)
        self.assertIn("likely_positive_control", roles)
        self.assertIn("likely_negative_control", roles)
        self.assertIn("blindspot_watch", roles)

    def test_public_latency_observatory_has_measured_and_missing_rows(self):
        with (REPO_ROOT / "data/public_latency_observatory.csv").open() as handle:
            rows = list(csv.DictReader(handle))
        # 46 public sources: the 27 Aug INSP vaccination announcement joins the manifest
        # carrying no data date, so it is counted as missing_data_as_of rather than
        # given a latency it cannot have.
        self.assertEqual(46, len(rows))
        statuses = {row["latency_status"] for row in rows}
        self.assertEqual({"measured", "missing_data_as_of"}, statuses)
        measured = [row for row in rows if row["latency_status"] == "measured"]
        self.assertGreaterEqual(len(measured), 20)
        self.assertTrue(all(row["total_visibility_lag_days"] != "" for row in measured))

    def test_blindspots_and_nowcast_status_are_read_only(self):
        blindspots = json.loads((REPO_ROOT / "data/public_blindspots.json").read_text())
        nowcast = json.loads((REPO_ROOT / "data/public_nowcast_status.json").read_text())
        blindspot_ids = {row["blindspot_id"] for row in blindspots["blindspots"]}
        self.assertIn("restricted-publisher-bytes", blindspot_ids)
        self.assertIn("missing-data-as-of-for-latency", blindspot_ids)
        self.assertEqual("interface_defined_not_issued_for_this_snapshot", nowcast["status"])
        # The confirmed-plus-suspected composite was removed in the 2026-06-02
        # suspected retirement: the only candidate nowcast quantity is the
        # laboratory-confirmed cumulative count.
        self.assertIn("confirmed_cases", nowcast["candidate_quantities"])
        self.assertNotIn("combined_confirmed_plus_suspected_cases", nowcast["candidate_quantities"])

    def test_expanded_public_surface_excludes_sensitive_terms(self):
        paths = [
            "data/public_calibration_status.json",
            "data/public_precommitment_targets.csv",
            "data/public_blindspots.json",
            "data/public_latency_observatory.csv",
            "data/public_nowcast_status.json",
        ]
        forbidden_terms = [
            "risk_adj",
            "risk_raw",
            "mode_b_hypotheses",
            "calibration_blocks",
            "calibration_clock",
            "gamma_shape_rate",
            "hypothesis_id",
            "block_id",
            "source_ingest",
            "private_data_adapter",
        ]
        text = "\n".join((REPO_ROOT / path).read_text() for path in paths)
        for term in forbidden_terms:
            self.assertNotIn(term, text)

    def test_public_usability_docs_are_present_and_safe(self):
        paths = [
            "README.md",
            "PUBLIC_HEALTH_USE_CASES.md",
            "METHODOLOGY_PUBLIC.md",
            "METHOD_CARDS_PUBLIC.md",
            "WORKED_SNAPSHOT_REVIEW.md",
            "CALIBRATION_RESOLUTION_PUBLIC.md",
            "READONLY_INTERFACE_PUBLIC.md",
            "GLOSSARY.md",
            "CITATION.cff",
            "examples/README.md",
            "schemas/README.md",
        ]
        text = "\n".join((REPO_ROOT / path).read_text() for path in paths)
        for expected in (
            "PUBLIC_HEALTH_USE_CASES.md",
            "METHOD_CARDS_PUBLIC.md",
            "WORKED_SNAPSHOT_REVIEW.md",
            "CALIBRATION_RESOLUTION_PUBLIC.md",
            "schemas/",
            "examples/summarize_public_package.py",
            "examples/review_public_methodology.py",
            "frans@arcede.com",
        ):
            self.assertIn(expected, text)
        forbidden_terms = [
            "earth" + "_awake",
            "earth" + "_journal",
            "agent" + "_workspace",
            "compile" + "_agent" + "_brief",
            "arcede" + "://",
            "for" + "ge gate",
            "for" + "ge gates",
            "source_ingest",
            "private_data_adapter",
            "risk_adj",
            "risk_raw",
            "hypothesis_id",
            "block_id",
            "feature_weights",
            "posterior_parameters",
        ]
        for term in forbidden_terms:
            self.assertNotIn(term, text)

    def test_public_json_schemas_match_current_artifacts(self):
        schema_to_artifact = {
            "schemas/public_snapshot.schema.json": "data/public_snapshot.json",
            "schemas/public_source_manifest.schema.json": "data/public_source_manifest.json",
            "schemas/public_calibration_status.schema.json": "data/public_calibration_status.json",
            "schemas/public_blindspots.schema.json": "data/public_blindspots.json",
            "schemas/public_nowcast_status.schema.json": "data/public_nowcast_status.json",
            "schemas/local_aggregate_input.schema.json": "examples/local_aggregate_input.example.json",
        }
        for schema_path, artifact_path in schema_to_artifact.items():
            schema = json.loads((REPO_ROOT / schema_path).read_text())
            artifact = json.loads((REPO_ROOT / artifact_path).read_text())
            self.assertEqual("object", schema["type"])
            self.assertIn("$schema", schema)
            for key in schema["required"]:
                self.assertIn(key, artifact, f"{artifact_path} missing schema-required key {key}")

        manifest_schema = json.loads((REPO_ROOT / "schemas/public_source_manifest.schema.json").read_text())
        minimal_manifest = json.loads((REPO_ROOT / "examples/source_manifest_minimal.example.json").read_text())
        for key in manifest_schema["required"]:
            self.assertIn(key, minimal_manifest)

    def test_public_summary_consumer_is_read_only_and_grounded(self):
        result = subprocess.run(
            [sys.executable, "examples/summarize_public_package.py"],
            cwd=REPO_ROOT,
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual("", result.stderr)
        self.assertEqual(0, result.returncode)
        self.assertIn("BDBV Public Package Summary", result.stdout)
        self.assertIn("confirmed cases: 13366", result.stdout)
        self.assertIn("health-zone rows: 69", result.stdout)
        self.assertIn("open commitments: 157", result.stdout)
        self.assertIn("resolved commitments: 277", result.stdout)
        for term in ("risk_adj", "risk_raw", "feature_weights", "posterior_parameters"):
            self.assertNotIn(term, result.stdout)

    def test_public_methodology_review_consumer_is_read_only_and_grounded(self):
        result = subprocess.run(
            [sys.executable, "examples/review_public_methodology.py"],
            cwd=REPO_ROOT,
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual("", result.stderr)
        self.assertEqual(0, result.returncode)
        self.assertIn("BDBV Public Methodology Review", result.stdout)
        self.assertIn("confirmed primary: 13366", result.stdout)
        self.assertIn("documented attribution gap: 20", result.stdout)
        self.assertIn("rows missing data_as_of for latency: 20", result.stdout)
        self.assertIn("open commitments: 157", result.stdout)
        self.assertIn("resolved commitments: 277", result.stdout)
        self.assertIn("interface_defined_not_issued_for_this_snapshot", result.stdout)
        for term in ("risk_adj", "risk_raw", "feature_weights", "posterior_parameters"):
            self.assertNotIn(term, result.stdout)

    def test_local_aggregate_review_consumer_is_read_only_and_grounded(self):
        result = subprocess.run(
            [sys.executable, "examples/review_local_aggregate.py"],
            cwd=REPO_ROOT,
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual("", result.stderr)
        self.assertEqual(0, result.returncode)
        self.assertIn("BDBV Local Aggregate Review", result.stdout)
        self.assertIn("source-attributed confirmed total: 13346", result.stdout)
        self.assertIn("headline confirmed total: 13366", result.stdout)
        self.assertIn("documented attribution gap: 20", result.stdout)
        self.assertIn("health-zone rows: 69", result.stdout)
        for term in ("risk_adj", "risk_raw", "feature_weights", "posterior_parameters"):
            self.assertNotIn(term, result.stdout)

    def test_local_aggregate_review_accepts_explicit_path(self):
        result = subprocess.run(
            [sys.executable, "examples/review_local_aggregate.py", "examples/local_aggregate_input.example.json"],
            cwd=REPO_ROOT,
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual("", result.stderr)
        self.assertEqual(0, result.returncode)
        self.assertIn("source-attributed confirmed total: 13346", result.stdout)
        self.assertIn("documented attribution gap: 20", result.stdout)

    def test_local_aggregate_review_rejects_malformed_json(self):
        import tempfile

        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
            handle.write("{not valid json")
            temp_path = handle.name
        try:
            result = subprocess.run(
                [sys.executable, "examples/review_local_aggregate.py", temp_path],
                cwd=REPO_ROOT,
                text=True,
                capture_output=True,
                check=False,
            )
        finally:
            Path(temp_path).unlink()
        self.assertNotEqual(0, result.returncode)
        self.assertIn("not valid JSON", result.stderr)

    def test_local_aggregate_review_rejects_missing_key(self):
        import tempfile

        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
            json.dump({"snapshot": {}, "reported_counts": {}, "health_zone_counts": []}, handle)
            temp_path = handle.name
        try:
            result = subprocess.run(
                [sys.executable, "examples/review_local_aggregate.py", temp_path],
                cwd=REPO_ROOT,
                text=True,
                capture_output=True,
                check=False,
            )
        finally:
            Path(temp_path).unlink()
        self.assertNotEqual(0, result.returncode)
        self.assertIn("missing required keys", result.stderr)

    def test_local_aggregate_review_rejects_wrong_section_type(self):
        import tempfile

        payload = {"snapshot": [], "reported_counts": {}, "health_zone_counts": [], "blindspots": []}
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
            json.dump(payload, handle)
            temp_path = handle.name
        try:
            result = subprocess.run(
                [sys.executable, "examples/review_local_aggregate.py", temp_path],
                cwd=REPO_ROOT,
                text=True,
                capture_output=True,
                check=False,
            )
        finally:
            Path(temp_path).unlink()
        self.assertNotEqual(0, result.returncode)
        self.assertIn("must be a JSON object", result.stderr)

    def test_local_aggregate_review_rejects_extra_args(self):
        result = subprocess.run(
            [sys.executable, "examples/review_local_aggregate.py", "a.json", "b.json"],
            cwd=REPO_ROOT,
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertNotEqual(0, result.returncode)
        self.assertIn("usage", result.stderr)

    def test_calibration_record_inspector_is_read_only_and_grounded(self):
        result = subprocess.run(
            [sys.executable, "examples/show_calibration_record.py"],
            cwd=REPO_ROOT,
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual("", result.stderr)
        self.assertEqual(0, result.returncode)
        self.assertIn("BDBV Public Calibration Record", result.stdout)
        # 91 with the 2026-06-04 block's four rows (2026-09-26); 224 with Blocks 8-10; 233 with Block 11;
        # 279 with Blocks 12 and 13; 352 with Blocks 14 and 15; 436 with Blocks 16 and 17.
        self.assertIn("commitments: 436", result.stdout)
        self.assertIn("verified pre-registration hash: 436/436", result.stdout)
        self.assertIn("every row matches its pre-registered hash", result.stdout)
        for term in ("risk_adj", "risk_raw", "feature_weights", "posterior_parameters"):
            self.assertNotIn(term, result.stdout)

    def test_calibration_record_hashes_match_published_ledger(self):
        import importlib.util

        spec = importlib.util.spec_from_file_location(
            "show_calibration_record", REPO_ROOT / "examples/show_calibration_record.py"
        )
        inspector = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(inspector)
        with (REPO_ROOT / "data/public_calibration_ledger.csv").open(newline="", encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual(436, len(rows))  # 87, the 2026-06-04 block (2026-09-26), Blocks 8-10 (2026-10-04), Block 11 (2026-10-07), Blocks 12-13 (2026-11-12), Blocks 14-15 (2026-11-18), Blocks 16-17 (2026-12-17)
        for row in rows:
            self.assertEqual(row["commitment_hash"], inspector.recompute_commitment_hash(row))

    def test_local_aggregate_example_validates_against_published_schema(self):
        try:
            import jsonschema
        except ImportError:
            self.skipTest("jsonschema is not installed")
        schema = json.loads((REPO_ROOT / "schemas/local_aggregate_input.schema.json").read_text())
        example = json.loads((REPO_ROOT / "examples/local_aggregate_input.example.json").read_text())
        jsonschema.validate(example, schema)

    def test_calibration_status_schema_forbids_interval_keys_on_open_blocks(self):
        # The public calibration-status schema is strict (additionalProperties: false on
        # the root and on every block) so a probability/interval field cannot leak onto an
        # open commitment. The current published artifact must satisfy that strict contract,
        # and a planted interval-like key must be rejected.
        try:
            import jsonschema
        except ImportError:
            self.skipTest("jsonschema is not installed")
        schema = json.loads((REPO_ROOT / "schemas/public_calibration_status.schema.json").read_text())
        status = json.loads((REPO_ROOT / "data/public_calibration_status.json").read_text())
        jsonschema.validate(status, schema)
        self.assertFalse(schema.get("additionalProperties", True))
        self.assertFalse(schema["properties"]["blocks"]["items"].get("additionalProperties", True))
        tampered = json.loads(json.dumps(status))
        tampered["blocks"][0]["risk_adj_upper_95"] = 0.42
        with self.assertRaises(jsonschema.ValidationError):
            jsonschema.validate(tampered, schema)

    def test_public_adaptation_package_is_self_serve_and_safe(self):
        guide = (REPO_ROOT / "PUBLIC_ADAPTATION_GUIDE.md").read_text()
        self.assertIn("frans@arcede.com", guide)
        self.assertIn("examples/", guide)
        local_input = json.loads((REPO_ROOT / "examples/local_aggregate_input.example.json").read_text())
        source_manifest = json.loads((REPO_ROOT / "examples/source_manifest_minimal.example.json").read_text())
        with (REPO_ROOT / "examples/public_calibration_commitments.example.csv").open() as handle:
            commitments = list(csv.DictReader(handle))
        snapshot = json.loads((REPO_ROOT / "data/public_snapshot.json").read_text())
        with (REPO_ROOT / "data/public_zone_counts_2026-05-29.csv").open() as handle:
            public_zone_rows = list(csv.DictReader(handle))
        public_manifest = json.loads((REPO_ROOT / "data/public_source_manifest.json").read_text())
        with (REPO_ROOT / "data/public_calibration_ledger.csv").open() as handle:
            public_ledger_rows = list(csv.DictReader(handle))

        self.assertEqual("1.0-public-example", local_input["schema_version"])
        self.assertEqual("1.0-public-example", source_manifest["schema_version"])
        self.assertEqual(snapshot["outbreak_id"], local_input["outbreak_id"])
        self.assertEqual(snapshot["outbreak_id"], source_manifest["outbreak_id"])
        self.assertEqual(snapshot["as_of"], local_input["snapshot"]["as_of"])
        self.assertEqual(snapshot["data_as_of"], local_input["snapshot"]["data_as_of"])
        self.assertEqual(1, len(commitments))
        self.assertIn("health_zone_counts", local_input)
        self.assertIn("entries", source_manifest)
        self.assertEqual(69, len(local_input["health_zone_counts"]))
        self.assertEqual(2, len(source_manifest["entries"]))

        # Post 2026-06-02 suspected retirement: the cumulative reported-counts
        # surface is laboratory-confirmed only. Confirmed cases is the one
        # cumulative metric carried in the snapshot headline (confirmed deaths
        # are published in the reported-counts table, not the snapshot headline,
        # so they are not cross-checked against snapshot reported_counts here).
        for example_metric, snapshot_metric in (
            ("confirmed_cases", "confirmed"),
        ):
            example = local_input["reported_counts"][example_metric]
            public = snapshot["reported_counts"][snapshot_metric]
            self.assertEqual(public["primary"], example["value"])
            self.assertEqual(public["primary_source_id"], example["primary_source_id"])
            self.assertEqual(public["min"], example["conflict_range"]["min"])
            self.assertEqual(public["max"], example["conflict_range"]["max"])
        self.assertNotIn("suspected", snapshot["reported_counts"])
        self.assertNotIn("suspected_cumulative", snapshot["reported_counts"])

        # The operational axis appears only when the edition publishes a NATIONAL
        # suspected subtotal. SitRep 92 restored one (461); SitRep 93 publishes the
        # suspected split per province only, and those sum to 466 against its own
        # printed national census of 730, so no national subtotal is derived and the
        # block is absent. Presence is edition-dependent; the invariants are not.
        # Whenever the block IS carried it must reach the adaptation example intact
        # and stay explicitly non-summable, because it is operational response status,
        # not a cumulative case class and not a C2 denominator.
        if "operational_status" in snapshot:
            self.assertIn("operational_status", local_input)
            self.assertFalse(local_input["operational_status"]["summable_into_confirmed"])
            in_isolation = snapshot["operational_status"].get("suspected_in_isolation")
            if in_isolation is not None:
                self.assertEqual(
                    in_isolation["value"],
                    local_input["operational_status"]["suspected_in_isolation"]["value"],
                )
        else:
            self.assertNotIn("operational_status", local_input)
        # SR214 prints a national census (1104) that equals its seven provincial
        # censuses, so the review keeps it and the aggregate example carries it as a
        # point-prevalence care census (as in SR213, SR212, SR209 and SR208; SR211 and SR210 withheld theirs).
        axes = [k for k in ("operational_status", "care_census") if k in local_input]
        self.assertEqual(["care_census"], axes)
        self.assertEqual(1104, local_input["care_census"]["patients_in_isolation_or_cte"])
        self.assertEqual(1104, snapshot["responseState"]["provinceCurrent"]["national"]["patientsInIsolation"])

        public_zone_by_id = {row["zone_id"]: row for row in public_zone_rows}
        for row in local_input["health_zone_counts"]:
            public_row = public_zone_by_id[row["zone_id"]]
            for field in ("confirmed", "confirmed_deaths"):
                self.assertEqual(int(public_row[field]), row[field])
            self.assertNotIn("suspected", public_row)
            self.assertEqual(public_row["source_id"], row["source_id"])
            self.assertEqual(public_row["source_data_date"], row["source_data_date"])
            self.assertEqual(public_row["source_row_status"], row["source_row_status"])

        public_manifest_by_id = {row["source_id"]: row for row in public_manifest["entries"]}
        for row in source_manifest["entries"]:
            public_row = public_manifest_by_id[row["source_id"]]
            for field in (
                "publisher",
                "source_tier",
                "published_at",
                "retrieved_at",
                "data_as_of",
                "data_as_of_basis",
                "url",
                "license",
                "raw_archive_status",
                "content_hash",
            ):
                self.assertEqual(public_row[field], row[field])

        # The example commitments csv is a registration-state row; once a live row
        # resolves (cal-001 on 2026-06-19) it carries resolution-mutable columns the
        # registration example does not. Compare the immutable pre-registration columns.
        _resolution_mutable = {"status", "resolved_value", "score_after_resolution", "commitment_hash"}
        for field in public_ledger_rows[0].keys():
            if field in _resolution_mutable:
                continue
            self.assertEqual(public_ledger_rows[0][field], commitments[0][field])

        text = "\n".join(
            [
                guide,
                (REPO_ROOT / "examples/README.md").read_text(),
                json.dumps(local_input, sort_keys=True),
                json.dumps(source_manifest, sort_keys=True),
                "\n".join(",".join(row.values()) for row in commitments),
            ]
        )
        forbidden_terms = [
            "risk_adj",
            "risk_raw",
            "hypothesis_id",
            "block_id",
            "source_ingest",
            "private_data_adapter",
            "earth" + "_awake",
            "agent" + "_workspace",
        ]
        for term in forbidden_terms:
            self.assertNotIn(term, text)


class TestOverdueOpenCommitments(unittest.TestCase):
    """The overdue list, from fixed fixtures: dated from the snapshot as_of and the registered grace."""

    GRACE = {"IN11-intl": 3, "TR8-level": 0}

    def _overdue(self, rows, as_of):
        return public_exports.overdue_open_commitments({"commitments": rows}, as_of, self.GRACE)

    def test_an_open_commitment_past_its_date_and_grace_is_overdue(self):
        rows = [{"ledger_id": "cal-1", "pin_id": "IN11-intl", "status": "open", "resolution_date": "2026-11-04"}]
        self.assertEqual(
            [{"ledger_id": "cal-1", "resolution_date": "2026-11-04", "evidence_grace_days": 3}],
            self._overdue(rows, "2026-11-08T23:59:59Z"),
        )

    def test_an_open_commitment_inside_its_grace_is_not_overdue(self):
        # A resolution date of 2026-11-04 with 3 days of grace runs through 2026-11-07.
        rows = [{"ledger_id": "cal-1", "pin_id": "IN11-intl", "status": "open", "resolution_date": "2026-11-04"}]
        for as_of in ("2026-11-04T23:59:59Z", "2026-11-05T23:59:59Z", "2026-11-07T23:59:59Z"):
            self.assertEqual([], self._overdue(rows, as_of), as_of)

    def test_a_resolved_commitment_past_its_date_is_not_overdue(self):
        rows = [
            {"ledger_id": "cal-1", "pin_id": "IN11-intl", "status": "resolved", "resolution_date": "2026-11-04"},
            {"ledger_id": "cal-2", "pin_id": "TR8-level", "status": "not_evaluable", "resolution_date": "2026-11-01"},
        ]
        self.assertEqual([], self._overdue(rows, "2026-12-01T23:59:59Z"))

    def test_a_block_without_a_registered_grace_is_overdue_the_day_after(self):
        rows = [
            {"ledger_id": "cal-3", "pin_id": "TR8-level", "status": "open", "resolution_date": "2026-11-01"},
            {"ledger_id": "cal-4", "status": "open", "resolution_date": "2026-11-01"},
        ]
        self.assertEqual([], self._overdue(rows, "2026-11-01T23:59:59Z"))
        self.assertEqual(
            [
                {"ledger_id": "cal-3", "resolution_date": "2026-11-01", "evidence_grace_days": 0},
                {"ledger_id": "cal-4", "resolution_date": "2026-11-01", "evidence_grace_days": 0},
            ],
            self._overdue(rows, "2026-11-02T00:00:00Z"),
        )

    def test_the_list_is_dated_from_the_snapshot_never_the_wall_clock(self):
        rows = [{"ledger_id": "cal-1", "pin_id": "IN11-intl", "status": "open", "resolution_date": "2026-11-04"}]
        for as_of in (None, "", "not a date"):
            with self.assertRaises(ValueError):
                self._overdue(rows, as_of)

    def test_a_pin_that_no_block_registers_is_an_error(self):
        rows = [{"ledger_id": "cal-5", "pin_id": "XX-unregistered", "status": "open", "resolution_date": "2026-11-04"}]
        with self.assertRaises(ValueError):
            self._overdue(rows, "2026-11-08T23:59:59Z")

    def test_replay_block_11_before_and_after_its_resolution(self):
        # The nine Block 11 rows as the record held them before their coverage review
        # (open, resolution date 2026-11-04, 3 days of grace), built at the 8 November
        # snapshot: all nine are overdue. The same rows once resolved: none is.
        pins = [
            "IN11-intl-new-country-recent13", "IN11-intl-new-country-stationary",
            "IN11-intl-new-neighbour-recent13", "IN11-intl-new-neighbour-stationary",
            "IN11-intl-new-non-neighbour-recent13", "IN11-intl-new-non-neighbour-stationary",
            "IN11-intl-uganda-case-recent13", "IN11-intl-uganda-case-stationary",
            "IN11-intl-kenya-further-case",
        ]
        grace = {pin: 3 for pin in pins}
        rows = [
            {"ledger_id": f"bdbv-2026-cal-{225 + n}", "pin_id": pin, "status": "open", "resolution_date": "2026-11-04"}
            for n, pin in enumerate(pins)
        ]
        as_of = "2026-11-08T23:59:59Z"
        overdue = public_exports.overdue_open_commitments({"commitments": rows}, as_of, grace)
        self.assertEqual([f"bdbv-2026-cal-{n}" for n in range(225, 234)], [row["ledger_id"] for row in overdue])
        resolved = [dict(row, status="resolved") for row in rows]
        self.assertEqual([], public_exports.overdue_open_commitments({"commitments": resolved}, as_of, grace))

    def test_the_status_carries_an_empty_list_when_nothing_is_overdue(self):
        rows = [{"ledger_id": "cal-1", "pin_id": "IN11-intl", "status": "open", "resolution_date": "2026-11-04",
                 "registered_at": "2026-10-07"}]
        status = public_exports._public_calibration_status(
            {"outbreak_id": "bdbv-uga-cod-2026", "as_of": "2026-11-06T23:59:59Z"}, {"commitments": rows}, self.GRACE
        )
        self.assertEqual([], status["overdue_open_commitments"])


if __name__ == "__main__":
    unittest.main()

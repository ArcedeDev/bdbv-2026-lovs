"""Tests for the LOVS evidence-chain registry."""
from __future__ import annotations

import copy
import pathlib
import tempfile
import unittest

from lovs import lovs_evidence
from lovs import lovs_priors_bundibugyo


class TestEvidenceChains(unittest.TestCase):

    def test_default_registry_validates(self):
        payload = lovs_evidence.load_registry()
        summary = lovs_evidence.validate_registry(payload)
        self.assertEqual(summary["unsupported_attribution"], 2)
        self.assertEqual(summary["corrected"], 29)
        # +1: the v0.2.0 BDBV incubation prior chain (2026-10-14).
        # +1: the tournament round 001 Ango outcome (2026-11-12).
        # Round 002 adds 111 reviewed outcomes including the pre-window exclusion.
        self.assertEqual(summary["derived_supported"], 11 + 111)
        self.assertEqual(summary["needs_primary_source"], 3)
        self.assertEqual(summary["pending"], 1)
        # 14 baseline + SitRep #015/#016 headline-promotion and suspected-
        # revision-doctrine chains + SitRep #017 queue-drawdown / zone-ingest
        # + SitRep #018/#019/#020/#021/#022/#023/#024/#025/#026/#027/#028/#030/#031/#032/#033/#034/#035/#036/#041/#042/#044/#046/#047/#048/#049/#050/#051/#052/#053/#054/#055/#056/#057/#058/#059/#060/#061/#062/#063
        # reviewed promotion chains + the reviewed INRB-UMIE per-zone
        # source-review chain (the SitRep63 reviewed-promotion + source-attribution-lag chains added this cycle).
        # +2: the SitRep 86/87 INSP LinkedIn image-packet chains.
        # +102: the tournament round 001 unscoreable target outcomes (2026-11-12).
        # +1: the SitRep 185 reviewed promotion chain.
        # +1: the SitRep 189 reviewed promotion chain.
        # +4: the SitRep 190, 191, 192 and 193 reviewed promotion chains.
        # +1: the SitRep 194 reviewed promotion chain.
        # +2: the SitRep 195 and 196 reviewed promotion chains.
        # +3: the SitRep 197, 198 and 199 reviewed promotion chains.
        # +3: the SitRep 200, 201 and 202 reviewed promotion chains.
        # +1: the SitRep 204 reviewed promotion chain.
        # +2: the SitRep 206 and 207 reviewed promotion chains.
        # +1: the SitRep 208 reviewed promotion chain.
        # +2: the SitRep 211 and SitRep 212 reviewed promotion chains.
        # +1: the SitRep 213 reviewed promotion chain.
        # +1: the SitRep 214 reviewed promotion chain.
        # +1: the SitRep 215 reviewed promotion chain.
        # +2: the SitRep 216 and 217 reviewed promotion chains.
        # +1: the SitRep 221 reviewed promotion chain.
        self.assertEqual(summary["supported"], 301)

    def test_bdbv_r_prior_chain_is_registered(self):
        payload = lovs_evidence.load_registry()
        chain_ids = {chain["chain_id"] for chain in payload["chains"]}
        priors = lovs_priors_bundibugyo.BUNDIBUGYO_PRIORS_STAGE_TWO
        self.assertIn(
            "ec:lovs:module-d:bdbv-r-prior-gamma:2026-05-20",
            priors.evidence_chain_ids,
        )
        self.assertTrue(set(priors.evidence_chain_ids).issubset(chain_ids))

    def test_unsupported_chain_requires_blocker_step(self):
        payload = copy.deepcopy(lovs_evidence.load_registry())
        chain = payload["chains"][0]
        chain["steps"] = [step for step in chain["steps"] if step["kind"] != "blocker"]
        with self.assertRaises(lovs_evidence.EvidenceChainError):
            lovs_evidence.validate_registry(payload)

    def test_step_source_id_must_resolve_to_declared_source(self):
        payload = copy.deepcopy(lovs_evidence.load_registry())
        payload["chains"][0]["steps"][0]["source_id"] = "src:not-declared"
        with self.assertRaises(lovs_evidence.EvidenceChainError):
            lovs_evidence.validate_registry(payload)

    def test_default_path_points_to_data_registry(self):
        self.assertEqual(
            lovs_evidence.default_registry_path(),
            pathlib.Path(__file__).resolve().parent.parent / "data" / "evidence-chains.json",
        )

    def test_numbers_audit_rows_have_explicit_audit_refs(self):
        payload = lovs_evidence.load_registry()
        summary = lovs_evidence.validate_numbers_audit(registry=payload)
        self.assertGreater(summary["rows"], 0)
        self.assertGreater(summary["evidence_chain"], 0)
        self.assertGreater(summary["audit_gap"], 0)

    def test_may22_zone_attributed_corridor_chain_is_registered(self):
        payload = lovs_evidence.load_registry()
        chains = {chain["chain_id"]: chain for chain in payload["chains"]}
        chain = chains["ec:lovs:method:bdbv-zone-attributed-corridors:2026-05-22"]
        text = " ".join(
            [
                chain["claim"]["statement"],
                chain["claim"]["value"],
                chain["next_action"],
                *(step["finding"] for step in chain["steps"]),
            ]
        )
        for required in (
            # Current corridor source-load uses the reviewed INSP per-health-zone
            # series (forward-only). The country-scope headline 11274 is DRC 11254
            # plus the separately sourced Uganda 20; the DRC zone residual is
            # 11254 - 11254 = 0 across 68 monitored INSP per-zone source zones.
            # Uganda's cases are never reported as a DRC zone residual.
            "14161 = DRC national 14141 + separately dated historical Uganda anchor 20",
            "0 DRC confirmed cases remain unallocated",
            "never assigned to DRC zones",
            "69 monitored INSP per-zone source zones",
            "619",
            "not the current headline confirmed aggregate",
            "not as a validated current-outbreak forecast",
            "not validate the current-outbreak corridor constants",
        ):
            self.assertIn(required, text)
        self.assertNotIn("20 confirmed cases remain unallocated", text)

    def test_numbers_audit_unknown_chain_fails(self):
        payload = lovs_evidence.load_registry()
        with tempfile.TemporaryDirectory() as tmpdir:
            audit_path = pathlib.Path(tmpdir) / "NUMBERS_AUDIT.md"
            audit_path.write_text(
                "| Quantity | Audit ref |\n"
                "|---|---|\n"
                "| bad | ec:lovs:missing:chain:2026-05-21 |\n",
                encoding="utf-8",
            )
            with self.assertRaises(lovs_evidence.EvidenceChainError):
                lovs_evidence.validate_numbers_audit(audit_path, payload)

    def test_numbers_audit_missing_row_marker_fails(self):
        payload = lovs_evidence.load_registry()
        with tempfile.TemporaryDirectory() as tmpdir:
            audit_path = pathlib.Path(tmpdir) / "NUMBERS_AUDIT.md"
            audit_path.write_text(
                "| Quantity | Value |\n"
                "|---|---|\n"
                "| missing marker | 1 |\n",
                encoding="utf-8",
            )
            with self.assertRaises(lovs_evidence.EvidenceChainError):
                lovs_evidence.validate_numbers_audit(audit_path, payload)

    def test_manifest_backed_sources_require_manifest_anchor(self):
        payload = lovs_evidence.load_registry()
        target = next(
            source
            for chain in payload["chains"]
            for source in chain["sources"]
            if source.get("manifest_source_id") == "who-dg-remarks-bdbv-2026-05-22"
        )
        target.pop("manifest_source_id")
        with self.assertRaises(lovs_evidence.EvidenceChainError):
            lovs_evidence.validate_source_anchors(payload)

    def test_source_anchor_summary_covers_default_registry(self):
        payload = lovs_evidence.load_registry()
        summary = lovs_evidence.validate_source_anchors(payload)
        self.assertGreater(summary["manifest_anchored"], 0)
        self.assertGreater(summary["registry_anchored"], 0)
        self.assertGreater(summary["artifact_anchored"], 0)


if __name__ == "__main__":
    unittest.main()

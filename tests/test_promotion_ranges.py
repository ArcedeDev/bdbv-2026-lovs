# SPDX-License-Identifier: Apache-2.0
"""A headline range is what sources say about one date, not two days' totals.

Each promoted SitRep used to widen its range down to the edition before, so every
headline carried a "range across sources" although no source disagreed.
"""
from __future__ import annotations

import copy
import unittest

import export_public_health_dataset
import refresh_pipeline
import release_snapshot
from lovs import lovs_reconciler, sitrep_promotions


def _count(value: int, source: str) -> lovs_reconciler.ReconciledCount:
    return lovs_reconciler.ReconciledCount(
        minimum=value, maximum=value, primary_value=value,
        primary_source_id=source, conflicting_source_ids=("an-earlier-edition",))


class TestPromotionRanges(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.promotions = sitrep_promotions.reviewed_promotions_by_number()

    def _step(self, prior: int, number: int, **figures):
        """Apply one edition on top of the edition before it."""
        before = self.promotions[prior]
        old = before["figures"]
        promotion = copy.deepcopy(self.promotions[number])
        promotion["figures"].update(figures)
        snapshot = lovs_reconciler.OutbreakSnapshot(
            outbreak_id="test", pathogen="BDBV", country_scope=("COD", "UGA"), case_definition_version=None,
            deaths_to_confirmed_tension_flag=False, model_version="test",
            as_of=f"{before['data_as_of']}T23:59:59Z",
            reported_counts={
                "confirmed": _count(old["country_scope_confirmed_total"], before["source_id"]),
                "recovered": _count(old["country_scope_recovered_total"], before["source_id"]),
                "suspected_in_isolation": _count(400, before["source_id"]),
            },
            reported_deaths={"confirmed": _count(old["country_scope_confirmed_deaths"], before["source_id"])},
            affected_zones=(), source_conflict_notes=(), sources=(before["source_id"],),
        )
        return refresh_pipeline.apply_reviewed_sitrep_promotion(snapshot, number, promotion)

    def _gate(self, snapshot) -> list[str]:
        return release_snapshot.check_reconciliation_invariants({"reported_counts": {
            key: {"min": value.minimum, "max": value.maximum, "primary": value.primary_value,
                  "primary_source_id": value.primary_source_id,
                  "conflicting_source_ids": list(value.conflicting_source_ids)}
            for key, value in snapshot.reported_counts.items()}})

    def test_an_ordinary_step_has_no_range_and_keeps_its_trail(self):
        snapshot = self._step(218, 219, cas_suspects_en_isolement=350)
        figures = self.promotions[219]["figures"]
        for block, key, field in (
            (snapshot.reported_counts, "confirmed", "country_scope_confirmed_total"),
            (snapshot.reported_counts, "recovered", "country_scope_recovered_total"),
            (snapshot.reported_deaths, "confirmed", "country_scope_confirmed_deaths"),
        ):
            with self.subTest(key=key, field=field):
                count = block[key]
                self.assertEqual((figures[field],) * 3, (count.minimum, count.primary_value, count.maximum))
                self.assertIn(self.promotions[218]["source_id"], count.conflicting_source_ids)
        census = snapshot.reported_counts["suspected_in_isolation"]
        self.assertEqual((350, 350, 350), (census.minimum, census.primary_value, census.maximum))
        self.assertEqual([], self._gate(snapshot))

    def test_a_cumulative_total_that_falls_still_stops_the_release(self):
        before = self.promotions[218]["figures"]["country_scope_confirmed_total"]
        snapshot = self._step(218, 219, country_scope_confirmed_total=before - 5)
        count = snapshot.reported_counts["confirmed"]
        self.assertEqual((before - 5, before - 5, before), (count.minimum, count.primary_value, count.maximum))
        self.assertTrue(any("is not the band ceiling" in problem for problem in self._gate(snapshot)))

    def test_the_dataset_says_what_a_range_is_and_nothing_when_there_is_none(self):
        note = export_public_health_dataset.range_note
        self.assertEqual("", note({"min": 5, "max": 5, "primary": 5}))
        self.assertEqual("", note({}))
        self.assertIn("no source disagrees", note({"min": 4, "max": 5, "primary": 5}))
        self.assertNotIn("Kinshasa", note({"min": 4, "max": 5, "primary": 5}))


if __name__ == "__main__":
    unittest.main()

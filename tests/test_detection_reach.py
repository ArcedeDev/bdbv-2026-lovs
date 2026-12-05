"""Tests for lovs.detection_reach (the detection-reach indicators artifact).

  * reproducibility: the committed artifact equals a rebuild from the reviewed promotions,
    and it covers every reviewed promotion up to the latest one (no silent drop);
  * explicit gaps: a share is computed only when both of its parts are printed in the same
    edition; otherwise the edition carries a reason, never a skipped value;
  * days covered: a count reconciled from a cumulative difference across a gap is spread
    over the days it covers, and only a basis that opens with that phrase does it (a basis
    that mentions it to deny it, as SitRep 173's does, covers one day);
  * one row per data date: a later SitRep on the same data date wins (the rule in
    lovs/sitrep_overlays.py), and the earlier edition is named on the row, never dropped;
  * cutoff: an artifact built for a date holds no edition dated after it;
  * anchors: values for closed months and for SitRep 203, recomputed by hand in the
    2026-12-05 reviews;
  * public surface: numbers and fixed definition text only, no promotion prose, no positivity.
"""
from __future__ import annotations

import copy
import json
import pathlib
import unittest

from lovs import detection_reach as dr
from lovs.sitrep_promotions import load_reviewed_promotions


def _promotion(sr: int, date: str, *, alerts=None, verified=None, validated=None, community=None,
               cte=None, new=None, movement_basis: str = "") -> dict:
    alerts_total = {}
    if alerts is not None:
        alerts_total["alerts_reported"] = alerts
    if verified is not None:
        alerts_total["alerts_verified_24h"] = verified
    if validated is not None:
        alerts_total["validated_as_suspect"] = validated
    alerts_total["scope_note"] = "free text that must never reach the artifact"
    return {
        "sitrep_number": sr,
        "data_as_of": date,
        "source_id": f"inrb-sitrep-{sr:03d}-{date}",
        "source_url": f"https://example.invalid/sitrep-{sr}.pdf",
        "movement_basis": movement_basis,
        "figures": {
            "new_confirmed_24h": new,
            "community_deaths_24h": community,
            "cte_deaths_24h": cte,
            "operational_tables": {"alerts_total": alerts_total},
            "narrative": {"highlights": ["prose that must never reach the artifact"]},
        },
    }


class CommittedArtifact(unittest.TestCase):
    def setUp(self):
        self.as_of = dr.snapshot_data_as_of()
        self.promotions = [p for p in load_reviewed_promotions() if p["data_as_of"] <= self.as_of]
        self.committed = dr.ARTIFACT_PATH.read_text(encoding="utf-8")

    def test_committed_artifact_equals_a_rebuild_at_the_released_snapshot(self):
        self.assertEqual(self.committed, dr.current_text(),
                         "rebuild with: python3 -m lovs.detection_reach --write")

    def test_every_reviewed_promotion_is_accounted_for(self):
        art = json.loads(self.committed)
        accounted = [r["sitrep"] for r in art["editions"]]
        accounted += [n for r in art["editions"] for n in r.get("same_date_earlier_sitreps", [])]
        self.assertEqual(sorted(accounted), sorted(p["sitrep_number"] for p in self.promotions))
        self.assertEqual(art["as_of"], self.as_of)
        dates = [r["data_as_of"] for r in art["editions"]]
        self.assertEqual(len(dates), len(set(dates)), "one row per data date")


class Shares(unittest.TestCase):
    def test_share_needs_both_parts_in_the_same_edition(self):
        rows = dr.edition_rows([_promotion(84, "2026-08-06", verified=1070, validated=948)])
        row = rows[0]
        self.assertIsNone(row["verified_same_day_share"])
        self.assertIn("verified_same_day_share", row["gaps"])
        self.assertEqual(row["gaps"]["verified_same_day_share"], "alerts_reported not printed")

    def test_verified_above_reported_is_excluded_with_a_reason(self):
        row = dr.edition_rows([_promotion(150, "2026-10-11", alerts=100, verified=120)])[0]
        self.assertIsNone(row["verified_same_day_share"])
        self.assertEqual(row["gaps"]["verified_same_day_share"], "verified exceeds alerts reported")

    def test_outside_center_share(self):
        row = dr.edition_rows([_promotion(203, "2026-12-03", community=30, cte=19)])[0]
        self.assertEqual(row["deaths_outside_treatment_centers_share"], round(30 / 49, 4))

    def test_no_deaths_printed_as_zero_and_zero_is_not_a_share(self):
        row = dr.edition_rows([_promotion(150, "2026-10-11", community=0, cte=0)])[0]
        self.assertIsNone(row["deaths_outside_treatment_centers_share"])
        self.assertEqual(row["gaps"]["deaths_outside_treatment_centers_share"], "no confirmed deaths printed")

    def test_monthly_shares_are_pooled_not_averaged(self):
        rows = dr.edition_rows([
            _promotion(1, "2026-10-01", alerts=100, verified=50),
            _promotion(2, "2026-10-02", alerts=900, verified=900),
        ])
        month = dr.monthly(rows, as_of="2026-10-31")[0]
        self.assertEqual(month["verified_same_day_share"], round(950 / 1000, 4))
        self.assertEqual((month["closes_on"], month["partial"]), ("2026-10-31", False))
        self.assertEqual(month["editions_with"]["verified_same_day_share"], 2)


class DaysCovered(unittest.TestCase):
    def test_cumulative_difference_across_a_gap_is_spread(self):
        rows = dr.edition_rows([
            _promotion(85, "2026-08-07", new=80),
            _promotion(86, "2026-08-09", new=172,
                       movement_basis="reconciled from the cumulative difference against the previous edition"),
            _promotion(87, "2026-08-10", new=68,
                       movement_basis="reconciled from the cumulative difference against the previous edition"),
        ])
        self.assertEqual([r["new_confirmed_days_covered"] for r in rows], [1, 2, 1])
        month = dr.monthly(rows, as_of="2026-08-31")[0]
        self.assertEqual(month["new_confirmed_per_day"], round((80 + 172 + 68) / 4, 1))

    def test_a_24_hour_count_after_a_gap_covers_one_day(self):
        rows = dr.edition_rows([_promotion(172, "2026-11-01", new=60), _promotion(173, "2026-11-03", new=62)])
        self.assertEqual(rows[1]["new_confirmed_days_covered"], 1)

    def test_a_basis_that_denies_a_cumulative_difference_covers_one_day(self):
        rows = dr.edition_rows([
            _promotion(171, "2026-11-01", new=65),
            _promotion(173, "2026-11-03", new=62, movement_basis=(
                "SR173 alone reports 62 new confirmed cases for 2026-11-03. SR172 is not publicly "
                "available. These daily values are not cumulative differences from SR171.")),
        ])
        self.assertEqual(rows[1]["new_confirmed_days_covered"], 1)


class SameDataDate(unittest.TestCase):
    def test_later_sitrep_wins_and_the_earlier_is_named(self):
        rows = dr.edition_rows([
            _promotion(86, "2026-08-09", new=172,
                       movement_basis="reconciled from the cumulative difference against the previous edition"),
            _promotion(87, "2026-08-10", new=68,
                       movement_basis="reconciled from the cumulative difference against the previous edition"),
            _promotion(88, "2026-08-10", new=68, alerts=1605, verified=1488, community=31, cte=19),
        ])
        self.assertEqual([r["sitrep"] for r in rows], [86, 88])
        self.assertEqual(rows[1]["same_date_earlier_sitreps"], [87])
        self.assertEqual(rows[1]["new_confirmed_days_covered"], 1)
        self.assertNotIn("same_date_earlier_sitreps", rows[0])


class Cutoff(unittest.TestCase):
    def test_an_artifact_built_for_a_date_holds_nothing_after_it(self):
        promotions = [_promotion(201, "2026-12-01", new=60), _promotion(202, "2026-12-02", new=70),
                      _promotion(203, "2026-12-03", new=61)]
        art = dr.build_artifact(promotions, as_of="2026-12-02")
        self.assertEqual([r["sitrep"] for r in art["editions"]], [201, 202])
        self.assertEqual((art["as_of"], art["latest_sitrep"]), ("2026-12-02", 202))


class Anchors(unittest.TestCase):
    """Closed months and SitRep 203, as recomputed in review rounds 6 and 7 (2026-12-05;
    .process/2026-12-05-humans-out-of-the-loop/review-round6.md table and review-round7.md)."""

    @classmethod
    def setUpClass(cls):
        art = json.loads(dr.ARTIFACT_PATH.read_text(encoding="utf-8"))
        cls.months = {m["month"]: m for m in art["months"]}
        cls.editions = {r["sitrep"]: r for r in art["editions"]}

    def test_sitrep_203(self):
        r = self.editions[203]
        self.assertEqual((r["alerts_reported"], r["alerts_verified_same_day"], r["validated_as_suspect"]),
                         (4487, 4487, 449))
        self.assertEqual((r["deaths_outside_treatment_centers"], r["deaths_in_treatment_centers"]), (30, 19))

    def test_closed_months(self):
        per_day = {m: self.months[m]["new_confirmed_per_day"] for m in ("2026-08", "2026-09", "2026-10", "2026-11")}
        self.assertEqual(per_day, {"2026-08": 81.1, "2026-09": 70.5, "2026-10": 70.2, "2026-11": 65.0})
        verified = {m: self.months[m]["verified_same_day_share"] for m in ("2026-08", "2026-09", "2026-10", "2026-11")}
        self.assertEqual(verified, {"2026-08": 0.8821, "2026-09": 0.8798, "2026-10": 0.9875, "2026-11": 0.9966})
        validated = {m: self.months[m]["validated_suspect_share"] for m in ("2026-08", "2026-09", "2026-10", "2026-11")}
        self.assertEqual(validated, {"2026-08": 0.1999, "2026-09": 0.1919, "2026-10": 0.1548, "2026-11": 0.1196})
        outside = {m: self.months[m]["deaths_outside_treatment_centers_share"] for m in ("2026-08", "2026-09", "2026-10", "2026-11")}
        self.assertEqual(outside, {"2026-08": 0.6133, "2026-09": 0.6756, "2026-10": 0.639, "2026-11": 0.6328})
        self.assertEqual(self.months["2026-08"]["alerts_per_day"], 1655.2)
        self.assertEqual(self.months["2026-11"]["alerts_per_day"], 3983.5)

    def test_only_sitrep_86_spreads_over_more_than_one_day(self):
        spread = {n: r["new_confirmed_days_covered"] for n, r in self.editions.items()
                  if r["new_confirmed_days_covered"] != 1}
        self.assertEqual(spread, {86: 2})
        self.assertEqual(self.editions[88]["same_date_earlier_sitreps"], [87])


class ReleaseWiring(unittest.TestCase):
    def test_the_release_builds_checks_and_stages_the_artifact(self):
        import release_snapshot as rs
        rel = dr.ARTIFACT_PATH.relative_to(dr.REPO_ROOT).as_posix()
        names = [name for name, _ in rs.PIPELINE_STAGES]
        commands = [" ".join(map(str, cmd)) for _, cmd in rs.PIPELINE_STAGES]
        built = [i for i, cmd in enumerate(commands) if "lovs.detection_reach --write" in cmd]
        self.assertEqual(len(built), 1)
        self.assertLess(names.index("refresh pipeline"), built[0], "build after the snapshot it reads")
        for listing in (rs.DETERMINISTIC_GLOBS, rs.PUBLIC_RELEASE_PATHS, rs.PUBLIC_TEXT_ARTIFACTS):
            self.assertIn(rel, listing)


class PublicSurface(unittest.TestCase):
    def test_no_prose_and_no_positivity(self):
        text = dr.render(dr.build_artifact([_promotion(203, "2026-12-03", alerts=10, verified=10)]))
        self.assertNotIn("must never reach", text)
        self.assertNotIn("positivity_share", text)
        self.assertNotIn("source_url", text)

    def test_edition_keys_are_a_fixed_whitelist(self):
        art = json.loads(dr.ARTIFACT_PATH.read_text(encoding="utf-8"))
        for row in art["editions"]:
            self.assertLessEqual(set(row), dr.EDITION_KEYS, row["sitrep"])
            for reason in row["gaps"].values():
                self.assertIn(reason, dr.GAP_REASONS)


if __name__ == "__main__":
    unittest.main()

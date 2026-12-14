"""Tests for lovs.detection_reach (the detection-reach indicators artifact).

  * reproducibility: the committed artifact equals a rebuild from the reviewed promotions up to
    the released snapshot's data date, and every promotion up to that date is accounted for;
  * explicit gaps: a share is computed only when both of its parts are printed in the same
    edition; otherwise the edition carries a reason, never a skipped value;
  * alerts recorded: the alert table's alerts reported, the same column printed as alerts
    received, or the Total row of the earlier 24-hour alert table; an alert table with a
    recorded source conflict carries no share;
  * days covered: declared per edition that follows a gap, never read from prose; an
    undeclared gap stops the build;
  * one row per data date: a later SitRep on the same data date wins (the rule in
    lovs/sitrep_overlays.py), and the earlier edition is named on the row, never dropped;
  * cutoff: an artifact built for a date holds no edition dated after it;
  * anchors: closed months recomputed by hand, and SitRep 203;
  * public surface: numbers, plain source ids and fixed text only; no promotion prose, no
    positivity.
"""
from __future__ import annotations

import json
import unittest

from lovs import detection_reach as dr
from lovs.sitrep_promotions import load_reviewed_promotions

RECONCILED = "reconciled from the cumulative difference against the previous edition"


def _promotion(sr: int, date: str, *, alerts=None, received=None, verified=None, verified_no_basis=None,
               validated=None, community=None, cte=None, new=None, movement_basis: str = "",
               alerts_24h_total=None, source_id=None) -> dict:
    alerts_total = {}
    for key, value in (("alerts_reported", alerts), ("alerts_received", received),
                       ("alerts_verified_24h", verified), ("alerts_verified", verified_no_basis),
                       ("validated_as_suspect", validated)):
        if value is not None:
            alerts_total[key] = value
    if alerts_total:
        alerts_total["scope_note"] = "free text that must never reach the artifact"
    tables = {"alerts_total": alerts_total}
    if alerts_24h_total is not None:
        tables["alerts_24h"] = {"Total": {"alerts_reported": alerts_24h_total}, "Ituri": {"alerts_reported": 1}}
    return {
        "sitrep_number": sr,
        "data_as_of": date,
        "source_id": source_id or f"inrb-sitrep-{sr:03d}-{date}",
        "source_url": f"https://example.invalid/sitrep-{sr}.pdf",
        "movement_basis": movement_basis,
        "figures": {
            "new_confirmed_24h": new,
            "community_deaths_24h": community,
            "cte_deaths_24h": cte,
            "operational_tables": tables,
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
        self.assertEqual(art["as_of"], self.as_of,
                         "the newest reviewed edition predates the snapshot's data date (a carried-forward "
                         "snapshot?): promote the edition for that date first; see PIPELINE.md step 2")
        dates = [r["data_as_of"] for r in art["editions"]]
        self.assertEqual(len(dates), len(set(dates)), "one row per data date")


class Shares(unittest.TestCase):
    def test_share_needs_both_parts_in_the_same_edition(self):
        row = dr.edition_rows([_promotion(150, "2026-10-11", verified=1070, validated=948)])[0]
        self.assertIsNone(row["verified_24h_share"])
        self.assertEqual(row["gaps"]["verified_24h_share"], "alerts reported not printed")

    def test_verified_above_reported_is_excluded_with_a_reason(self):
        row = dr.edition_rows([_promotion(150, "2026-10-11", alerts=100, verified=120)])[0]
        self.assertIsNone(row["verified_24h_share"])
        self.assertEqual(row["gaps"]["verified_24h_share"], "verified exceeds alerts reported")

    def test_a_verified_count_without_the_24_hour_basis_is_not_combined(self):
        row = dr.edition_rows([_promotion(162, "2026-10-23", alerts=4068, verified_no_basis=3427, validated=549)])[0]
        self.assertIsNone(row["verified_24h_share"])
        self.assertEqual(row["gaps"]["verified_24h_share"], "verified printed on another basis")
        self.assertEqual(row["validated_suspect_share"], round(549 / 4068, 4))

    def test_a_validated_count_on_another_basis_says_so(self):
        promotion = _promotion(60, "2026-07-13", alerts=1156)
        promotion["figures"]["operational_tables"]["alerts_total"]["alerts_validated"] = 268
        row = dr.edition_rows([promotion])[0]
        self.assertIsNone(row["validated_suspect_share"])
        self.assertEqual(row["gaps"]["validated_suspect_share"], "validated printed on another basis")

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
        self.assertEqual(month["verified_24h_share"], round(950 / 1000, 4))
        self.assertEqual(month["pooled"]["verified_24h_share"], [950, 1000])
        self.assertIsNone(month["pooled"]["validated_suspect_share"])
        self.assertEqual(month["editions_with"]["verified_24h_share"], 2)
        self.assertEqual((month["closes_on"], month["partial"]), ("2026-10-31", False))


class AlertsRecorded(unittest.TestCase):
    def test_the_column_printed_as_alerts_received_is_the_denominator(self):
        row = dr.edition_rows([_promotion(85, "2026-08-07", received=1318, verified=1318, validated=443)])[0]
        self.assertEqual(row["alerts_reported"], 1318)
        self.assertEqual((row["verified_24h_share"], row["validated_suspect_share"]), (1.0, round(443 / 1318, 4)))

    def test_before_the_alert_block_the_24_hour_table_total_is_read(self):
        promotion = _promotion(19, "2026-06-02", alerts_24h_total=316)
        promotion["figures"]["operational_tables"]["alerts_24h"]["Total"]["alerts_validated"] = 144
        row = dr.edition_rows([promotion])[0]
        self.assertEqual(row["alerts_reported"], 316)
        self.assertEqual(row["gaps"]["validated_suspect_share"], "validated printed on another basis")

    def test_an_alert_table_with_a_recorded_conflict_carries_no_share(self):
        row = dr.edition_rows([_promotion(84, "2026-08-06", received=1141, verified=1070, validated=948)])[0]
        self.assertEqual(row["alerts_reported"], 1141)
        self.assertIsNone(row["verified_24h_share"])
        self.assertIsNone(row["validated_suspect_share"])
        self.assertEqual(row["gaps"]["validated_suspect_share"], "alert table carries a recorded source conflict")

    def test_a_printed_count_withheld_for_a_source_conflict_is_not_called_unprinted(self):
        # SitRep 212 prints its national verified count and the review withholds it; validated stays.
        promotion = _promotion(212, "2026-12-12", received=4787, validated=447)
        promotion["figures"]["withheld_source_conflict_fields"] = [
            "operational_tables.alerts_total.alerts_verified_24h",
            "operational_tables.alerts_total.verification_rate_pct",
        ]
        row = dr.edition_rows([promotion])[0]
        self.assertIsNone(row["verified_24h_share"])
        self.assertEqual(row["gaps"]["verified_24h_share"], "verified count withheld for a recorded source conflict")
        self.assertEqual(row["validated_suspect_share"], round(447 / 4787, 4))
        self.assertIn(row["gaps"]["verified_24h_share"], dr.GAP_REASONS)

    def test_a_withheld_validated_count_gets_its_own_reason(self):
        promotion = _promotion(212, "2026-12-12", received=4787, verified=4787)
        promotion["figures"]["withheld_source_conflict_fields"] = ["operational_tables.alerts_total.validated_as_suspect"]
        row = dr.edition_rows([promotion])[0]
        self.assertEqual(row["gaps"]["validated_suspect_share"], "validated count withheld for a recorded source conflict")
        self.assertEqual(row["verified_24h_share"], 1.0)

    def test_an_unprinted_verified_count_is_still_called_unprinted(self):
        row = dr.edition_rows([_promotion(212, "2026-12-12", received=4787, validated=447)])[0]
        self.assertEqual(row["gaps"]["verified_24h_share"], "verified count not printed")


class DaysCovered(unittest.TestCase):
    def test_a_declared_cumulative_difference_across_a_gap_is_spread(self):
        rows = dr.edition_rows([
            _promotion(85, "2026-08-07", new=80),
            _promotion(86, "2026-08-09", new=172, movement_basis=RECONCILED),
            _promotion(87, "2026-08-10", new=68, movement_basis=RECONCILED),
        ])
        self.assertEqual([r["new_confirmed_days_covered"] for r in rows], [1, 2, 1])
        month = dr.monthly(rows, as_of="2026-08-31")[0]
        self.assertEqual(month["new_confirmed_per_day"], round((80 + 172 + 68) / 4, 1))

    def test_a_declared_24_hour_count_after_a_gap_covers_one_day(self):
        rows = dr.edition_rows([
            _promotion(171, "2026-11-01", new=65),
            _promotion(173, "2026-11-03", new=62, movement_basis=(
                "SR173 alone reports 62 new confirmed cases for 2026-11-03. SR172 is not publicly "
                "available. These daily values are not cumulative differences from SR171.")),
        ])
        self.assertEqual(rows[1]["new_confirmed_days_covered"], 1)

    def test_an_undeclared_gap_stops_the_build(self):
        with self.assertRaisesRegex(ValueError, "SitRep 999 follows a gap of 3 days"):
            dr.edition_rows([_promotion(998, "2027-01-01", new=1), _promotion(999, "2027-01-04", new=3)])

    def test_a_multi_day_declaration_needs_a_reconciled_basis(self):
        saved = dict(dr.REVIEWED_GAP_EDITIONS)
        try:
            dr.REVIEWED_GAP_EDITIONS[999] = 3
            with self.assertRaisesRegex(ValueError, "SitRep 999: declared 3 days"):
                dr.edition_rows([_promotion(998, "2027-01-01", new=1),
                                 _promotion(999, "2027-01-04", new=3, movement_basis="printed 24-hour columns")])
        finally:
            dr.REVIEWED_GAP_EDITIONS.clear()
            dr.REVIEWED_GAP_EDITIONS.update(saved)


class SameDataDate(unittest.TestCase):
    def test_later_sitrep_wins_and_the_earlier_is_named(self):
        rows = dr.edition_rows([
            _promotion(86, "2026-08-09", new=172, movement_basis=RECONCILED),
            _promotion(87, "2026-08-10", new=68, movement_basis=RECONCILED),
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
    """Closed months and SitRep 203, recomputed by hand from the promotion files.

    New confirmed per day and the September to November shares match review rounds 6 and 7
    (.process/2026-12-05-humans-out-of-the-loop). August's shares and alert mean and June's alert
    mean include editions those rounds missed (SitRep 85's alerts received; SitReps 19 to 21's
    24-hour table), found in the detection-reach review, round 1.
    """

    @classmethod
    def setUpClass(cls):
        art = json.loads(dr.ARTIFACT_PATH.read_text(encoding="utf-8"))
        cls.months = {m["month"]: m for m in art["months"]}
        cls.editions = {r["sitrep"]: r for r in art["editions"]}

    def _values(self, key):
        return {m: self.months[m][key] for m in ("2026-08", "2026-09", "2026-10", "2026-11")}

    def test_sitrep_203(self):
        r = self.editions[203]
        self.assertEqual((r["alerts_reported"], r["alerts_verified_24h"], r["validated_as_suspect"]),
                         (4487, 4487, 449))
        self.assertEqual((r["deaths_outside_treatment_centers"], r["deaths_in_treatment_centers"]), (30, 19))

    def test_closed_months(self):
        self.assertEqual(self._values("new_confirmed_per_day"),
                         {"2026-08": 81.1, "2026-09": 70.5, "2026-10": 70.2, "2026-11": 65.0})
        self.assertEqual(self._values("verified_24h_share"),
                         {"2026-08": 0.886, "2026-09": 0.8798, "2026-10": 0.9875, "2026-11": 0.9966})
        self.assertEqual(self._values("validated_suspect_share"),
                         {"2026-08": 0.2045, "2026-09": 0.1919, "2026-10": 0.1548, "2026-11": 0.1196})
        self.assertEqual(self._values("deaths_outside_treatment_centers_share"),
                         {"2026-08": 0.6133, "2026-09": 0.6756, "2026-10": 0.639, "2026-11": 0.6328})
        self.assertEqual(self._values("alerts_per_day"),
                         {"2026-08": 1626, "2026-09": 2092, "2026-10": 3080, "2026-11": 3983})
        self.assertEqual(self.months["2026-06"]["alerts_per_day"], 725)
        self.assertEqual(self.months["2026-08"]["pooled"]["validated_suspect_share"], [8112, 39674])

    def test_only_sitrep_86_spreads_over_more_than_one_day(self):
        spread = {n: r["new_confirmed_days_covered"] for n, r in self.editions.items()
                  if r["new_confirmed_days_covered"] != 1}
        self.assertEqual(spread, {86: 2})
        self.assertEqual(self.editions[88]["same_date_earlier_sitreps"], [87])

    def test_the_editions_set_apart_say_why(self):
        self.assertEqual(self.editions[84]["gaps"]["verified_24h_share"], "alert table carries a recorded source conflict")
        self.assertEqual(self.editions[162]["gaps"]["verified_24h_share"], "verified printed on another basis")
        self.assertEqual(self.editions[85]["verified_24h_share"], 1.0)


# Every numeric key the reviewed alert tables carry, as of SitRep 203. The module reads
# alerts_reported (or alerts_received, the same column), alerts_verified_24h and
# validated_as_suspect, and names OTHER_VERIFIED_KEYS and OTHER_VALIDATED_KEYS in its gap
# reasons; the rest are investigation, transfer, invalidation and rate fields it does not use.
REVIEWED_ALERT_TABLE_KEYS = frozenset({
    "alerts_deceased", "alerts_investigated", "alerts_live", "alerts_new", "alerts_pending_verification",
    "alerts_received", "alerts_report_j_minus_1", "alerts_reported", "alerts_reported_prose",
    "alerts_reported_row_sum", "alerts_unverified_prose", "alerts_validated", "alerts_validated_deaths",
    "alerts_validated_living", "alerts_verified", "alerts_verified_24h", "alerts_verified_prose",
    "invalidated", "invalidated_deaths", "invalidated_deaths_printed", "invalidated_living",
    "invalidated_living_printed", "invalidated_total", "investigation_rate_pct", "investigation_rate_pct_printed",
    "source_page", "suspected_cases_day", "suspects_investigated", "suspects_investigated_key_messages",
    "suspects_investigated_prose", "suspects_not_investigated", "suspects_not_investigated_key_messages",
    "suspects_not_investigated_table", "suspects_transferred", "transfer_rate_pct_printed",
    "validated_as_suspect", "validated_deaths", "validated_living", "validated_rate_pct_printed",
    "verification_rate_pct", "verification_rate_pct_printed", "verified_rate_pct",
})


class AlertTableKeys(unittest.TestCase):
    def test_every_numeric_alert_table_key_has_been_reviewed(self):
        """A new key may be one of the three counts under another name (as alerts_received was):
        decide which, then add it here and, if it is one of them, to the module."""
        seen = set()
        for p in load_reviewed_promotions():
            alerts = ((p.get("figures") or {}).get("operational_tables") or {}).get("alerts_total") or {}
            seen |= {k for k, v in alerts.items() if isinstance(v, (int, float)) and not isinstance(v, bool)}
        self.assertEqual(sorted(seen - REVIEWED_ALERT_TABLE_KEYS), [])
        for key in (*dr.OTHER_VERIFIED_KEYS, *dr.OTHER_VALIDATED_KEYS):
            self.assertIn(key, REVIEWED_ALERT_TABLE_KEYS)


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

    def test_a_source_id_that_is_not_a_plain_identifier_stops_the_build(self):
        with self.assertRaisesRegex(ValueError, "not a plain identifier"):
            dr.edition_rows([_promotion(203, "2026-12-03", source_id="../private/sitrep-203.pdf")])

    def test_edition_keys_are_a_fixed_whitelist(self):
        art = json.loads(dr.ARTIFACT_PATH.read_text(encoding="utf-8"))
        self.assertTrue(art["editions"])
        for row in art["editions"]:
            self.assertLessEqual(set(row), dr.EDITION_KEYS, row["sitrep"])
            for reason in row["gaps"].values():
                self.assertIn(reason, dr.GAP_REASONS)


if __name__ == "__main__":
    unittest.main()


class WithheldAlertCounts(unittest.TestCase):
    """SitRep 208 prints its national validated and verified counts, and the review withholds them
    (ALERT_TABLE_CONFLICTS). The promotion says so in `withheld_source_conflict_fields`, so a reader
    of the record can tell a withheld count from one the edition did not print."""

    FIELDS = {
        "operational_tables.alerts_total.alerts_verified_24h",
        "operational_tables.alerts_total.validated_as_suspect",
        "operational_tables.alerts_total.verification_rate_pct",
    }

    def test_sitrep_208_lists_its_withheld_alert_counts_and_carries_no_value_for_them(self):
        promotion = next(p for p in load_reviewed_promotions() if p.get("sitrep_number") == 208)
        figures = promotion["figures"]
        self.assertIn(208, dr.ALERT_TABLE_CONFLICTS)
        self.assertTrue(self.FIELDS <= set(figures["withheld_source_conflict_fields"]))
        alerts = figures["operational_tables"]["alerts_total"]
        for path in self.FIELDS:
            self.assertIsNone(alerts[path.rsplit(".", 1)[1]], path)
        self.assertEqual(alerts["alerts_reported"], 5944)

    def test_a_listed_alert_path_names_a_key_of_the_alert_table(self):
        prefix = "operational_tables.alerts_total."
        for p in load_reviewed_promotions():
            figures = p.get("figures") or {}
            alerts = (figures.get("operational_tables") or {}).get("alerts_total") or {}
            for field in figures.get("withheld_source_conflict_fields") or []:
                if field.startswith(prefix):
                    key = field[len(prefix):]
                    self.assertIn(key, alerts, f"SitRep {p.get('sitrep_number')}: {field}")
                    self.assertIsNone(alerts[key], f"SitRep {p.get('sitrep_number')}: {field} is withheld but carries a value")

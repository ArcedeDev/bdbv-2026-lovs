"""Regression checks for the artifact generated during release_snapshot."""
import json
import unittest
from datetime import date, timedelta
from pathlib import Path

import lovs_spillover_backprojection as writer


DATA = Path(__file__).resolve().parents[1] / "data"


class TestSpilloverTiming(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.snapshot = json.loads((DATA / "live-bdbv-2026-output.json").read_text(encoding="utf-8"))
        cls.current = writer.analyze(cls.snapshot)

    def test_release_artifact_matches_writer(self):
        expected = json.dumps(self.current, indent=2).encode()
        self.assertEqual((DATA / "spillover-analysis.json").read_bytes(), expected)

    def test_headline_preserves_the_findings_in_publication_order(self):
        # Independent of the writer and its inputs, even if the artifact is regenerated.
        findings = [
            "21 May 2026. Arcede LOVS estimated a 92.7% chance of at least 6 undetected "
            "generations and gave no start date.",
            "5 June 2026. US CDC’s spillover estimates varied with assumed deaths "
            "(scenario medians 29 January – 19 February 2026).",
            "29 June 2026. Arcede LOVS estimated a median spillover date of 2 February 2026 "
            "(95% interval 27 December 2025 – 5 March 2026).",
            "9 October 2026. A genomic preprint dated the sampled viruses’ common ancestor to "
            "late February 2026 (95% HPDI 21 January – 25 March 2026). "
            "Spillover may have occurred at a different time.",
        ]
        for day, count in (("2026-06-28", 2), ("2026-06-29", 3), ("2026-10-09", 4)):
            with self.subTest(day=day):
                record = writer.analyze({**self.snapshot, "data_as_of": day})
                self.assertEqual(record["headline"], " ".join(findings[:count]))
        self.assertEqual(self.current["headline"], " ".join(findings))

    def test_the_dated_record_and_the_changelog_keep_every_finding(self):
        record = (DATA.parent / "docs" / "spillover-timing.md").read_text(encoding="utf-8")
        order = [record.index(f"- **{day} 2026.**") for day in ("21 May", "5 June", "29 June", "9 October")]
        self.assertEqual(order, sorted(order))
        for finding in ("92.7% chance of six or more transmission generations", "It gave no calendar date",
                        "median spillover date of 2 February 2026", "27 December 2025 to 5 March 2026",
                        "cannot establish prospective accuracy", "With 200 deaths, the median was 29 January 2026",
                        "With 100, it was 8 February", "With 50, it was 19 February",
                        "in late February 2026", "21 January to 25 March"):
            self.assertIn(finding, record)
        changelog = (DATA.parent / "CHANGELOG.md").read_text(encoding="utf-8")
        self.assertIn("The median drifted from 2 February 2026 to\n  22 April 2025.", changelog)

    def test_publications_are_dated_separately_from_current_estimates(self):
        def references(day):
            return writer.analyze({**self.snapshot, "data_as_of": day})["references"]

        self.assertEqual(writer._published_references(date(2026, 5, 20)), {})
        may = writer._published_references(date(2026, 5, 21))
        self.assertEqual(list(may), ["detectionDepth"])
        depth = may["detectionDepth"]
        self.assertEqual(depth["recordedOn"], "2026-05-21")
        self.assertEqual(depth["asOf"], "2026-05-20")
        self.assertEqual((depth["minimumGenerations"], depth["probability"]), (6, 0.927))
        self.assertNotIn("median", depth)
        self.assertIn("/002eeca", depth["sourceUrl"])
        self.assertEqual(self.current["estimates"]["cdcTimeBased"]["publishedOn"], "2026-06-05")
        self.assertEqual(references("2026-06-28"), may)
        published = references("2026-06-29")
        self.assertEqual(list(published), ["detectionDepth", "historical"])
        history = published["historical"]
        self.assertEqual(history["publishedOn"], "2026-06-29")
        self.assertEqual(history["asOf"], "2026-06-27")
        self.assertEqual(history["status"], "historical")
        self.assertIn("/54516250", history["sourceUrl"])
        self.assertEqual(history["modelVersion"], "lovs_spillover_backprojection-v1.1.0")
        self.assertEqual(history["median"], "2026-02-02")
        self.assertEqual(history["iqr"], ["2026-01-20", "2026-02-13"])
        self.assertEqual(history["ci95"], ["2025-12-27", "2026-03-05"])
        self.assertEqual(history["detectionAnchor"], "2026-05-14")
        self.assertEqual((history["rUsed"], history["rCaseConfounded"], history["rtAtCutoff"],
                          history["caseAscertainment"]), (1.6, 2.24, 1.1, 0.40))
        self.assertEqual(references("2026-10-08"), published)
        self.assertEqual(references("2026-10-09"), self.current["references"])
        genomic = self.current["references"]["genomic"]
        self.assertEqual(genomic["publishedOn"], "2026-10-09")
        self.assertEqual((genomic["period"], genomic["month"]), ("late", "2026-02"))
        self.assertEqual(genomic["kind"], "tMRCA")
        self.assertEqual(genomic["hpdi95"], ["2026-01-21", "2026-03-25"])
        self.assertEqual(self.current["references"]["historical"], history)

    def test_cumulative_growth_never_supplies_a_date(self):
        for artifact in (writer.analyze(), self.current):
            self.assertEqual(artifact["schemaVersion"], 2)
            self.assertEqual(artifact["decomposition"]["rBasis"], "cumulative")
            self.assertEqual(artifact["decomposition"]["dataAsOf"], "2026-06-27")
            for name in ("deathAnchored", "confirmedCurve"):
                estimate = artifact["estimates"][name]
                self.assertEqual(estimate["status"], "withheld")
                self.assertTrue(estimate["withheldReason"])
                for key in ("median", "iqr", "ci95"):
                    self.assertIsNone(estimate[key])

    def test_later_reports_update_burden_only(self):
        early = writer.analyze()
        self.assertEqual(self.current["asOf"], self.snapshot["data_as_of"])
        self.assertEqual(self.current["ascertainmentGap"]["confirmedCumulative"],
                         self.snapshot["reported_counts"]["confirmed"]["primary"])
        self.assertEqual(self.current["mortality"]["confirmedDeaths"],
                         self.snapshot["convergence"]["severity_cfr"]["confirmed_deaths"])
        self.assertNotEqual(early["ascertainmentGap"], self.current["ascertainmentGap"])
        later = (date.fromisoformat(self.current["asOf"]) + timedelta(days=30)).isoformat()
        extra = {"date": later, "basis": "confirmed", "deathsConfirmed": self.current["mortality"]["confirmedDeaths"]}
        extended = writer.analyze({
            **self.snapshot,
            "data_as_of": later,
            "confirmed_death_series": [*self.snapshot["confirmed_death_series"], extra],
        })
        self.assertEqual(extended["asOf"], later)
        for key in ("estimates", "spillover", "series"):
            self.assertEqual(early[key], self.current[key])
            self.assertEqual(self.current[key], extended[key])

    def test_window_tracks_cdc_medians_including_the_label(self):
        cdc = self.snapshot["detection_depth_cdc"]
        band = cdc["spillover_band"]
        window = self.current["spillover"]
        self.assertEqual(window["windowStart"], band["earliest_median"])
        self.assertEqual(window["windowEnd"], band["latest_median"])
        self.assertEqual(window["windowLabel"], "29 January – 19 February 2026")
        self.assertEqual(self.current["estimates"]["cdcTimeBased"]["window"], window["windowLabel"])
        self.assertIn(cdc["report_id"], window["basis"])
        changed = {**band, "earliest_median": "2025-12-30", "latest_median": "2026-02-13"}
        revised = writer.analyze({
            **self.snapshot,
            "detection_depth_cdc": {**cdc, "spillover_band": changed},
        })
        self.assertEqual(revised["spillover"]["windowLabel"], "30 December 2025 – 13 February 2026")
        self.assertIn(revised["spillover"]["windowLabel"], revised["headline"])
        self.assertEqual(revised["estimates"]["cdcTimeBased"]["window"], revised["spillover"]["windowLabel"])

    def test_cdc_interior_median_must_stay_in_the_band(self):
        self.assertEqual(self.current["estimates"]["cdcTimeBased"]["mediansByAssumedDeaths"], {
            "50": "2026-02-19", "100": "2026-02-08", "200": "2026-01-29",
        })
        cdc = self.snapshot["detection_depth_cdc"]
        band = {**cdc["spillover_band"], "latest_median": "2026-02-07"}
        with self.assertRaisesRegex(ValueError, "100-death"):
            writer.analyze({**self.snapshot, "detection_depth_cdc": {**cdc, "spillover_band": band}})

    def test_rejects_reversed_and_post_detection_windows(self):
        cdc = self.snapshot["detection_depth_cdc"]
        for end in ("2026-01-01", "2026-05-14", "2026-06-01"):
            band = {**cdc["spillover_band"], "latest_median": end}
            with self.subTest(end=end), self.assertRaisesRegex(ValueError, "precede detection"):
                writer.analyze({**self.snapshot, "detection_depth_cdc": {**cdc, "spillover_band": band}})

    def test_early_record_cannot_leak_into_an_older_snapshot(self):
        with self.assertRaisesRegex(ValueError, "SitRep 44"):
            writer.analyze({**self.snapshot, "data_as_of": "2026-06-26"})

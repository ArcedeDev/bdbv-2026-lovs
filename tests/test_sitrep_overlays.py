# SPDX-License-Identifier: Apache-2.0
"""Tests for the SitRep19 Phase B generation overlays (lovs.sitrep_overlays).

Covers the death-series projection (deathsConfirmed + deathsBasis), the
province-burden floor, and the headline source clock, each built from the same
reviewed source-of-truth the canonical generator uses. ND-correct: a missing
figure is None ("not reported"), never zero.
"""
from __future__ import annotations

import json
import pathlib
import unittest

from lovs import sitrep_overlays as ov
from lovs import sitrep_promotions


REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
FULL_MANIFEST = json.loads((REPO_ROOT / "data/bundibugyo-2026/manifest.json").read_text())


def _promotions():
    return sitrep_promotions.reviewed_promotions_by_number()


class TestDeathBasis(unittest.TestCase):
    def test_basis_confirmed_on_cutoff(self):
        # 2026-06-02 is the laboratory-confirmed cutoff; on/after it the basis is
        # 'confirmed'.
        self.assertEqual("confirmed", ov.death_basis_for_date("2026-06-02"))
        self.assertEqual("confirmed", ov.death_basis_for_date("2026-06-03T23:59:59Z"))

    def test_basis_suspected_before_cutoff(self):
        self.assertEqual("suspected", ov.death_basis_for_date("2026-06-01"))
        self.assertEqual("suspected", ov.death_basis_for_date("2026-05-29"))

    def test_basis_empty_date_defaults_suspected(self):
        # An empty/absent date is the broad register by default (never 'confirmed').
        self.assertEqual("suspected", ov.death_basis_for_date(""))
        self.assertEqual("suspected", ov.death_basis_for_date(None))


class TestConfirmedDeathSeries(unittest.TestCase):
    def test_as_of_excludes_editions_published_after_the_snapshot(self):
        # A back-dated cycle must not carry data from an edition published later.
        # The promotions map holds every reviewed edition on disk, so an unbounded
        # walk quietly puts future points into a historical snapshot; that stays
        # invisible while every snapshot is built at head and shows up the moment
        # the cadence catches up on a missed day.
        bounded = ov.confirmed_death_series(FULL_MANIFEST, _promotions(), as_of="2026-08-09")
        dates = [p["date"] for p in bounded]
        self.assertIn("2026-08-09", dates)
        self.assertNotIn("2026-08-10", dates)
        self.assertEqual(sorted(dates), dates)

    def test_full_series_values_and_basis(self):
        # The apples-to-apples confirmed-death history matches the contract:
        # 26 May 18, 29 May 43, 30 May 43, 31 May 49, 1 Jun 61, 2 Jun 63,
        # 3 Jun 65, 4 Jun 84, 5 Jun 88, 6 Jun 93, 7 Jun 103, 8 Jun 117,
        # 9 Jun 129, 10 Jun 138, 11 Jun 141, 13 Jun 183, 14 Jun 194, 15 Jun 198,
        # 16 Jun 204, 17 Jun 234, 18 Jun 247, 19 Jun 249, 20 Jun 256, 21 Jun 269,
        # 22 Jun 279, 23 Jun 293, 24 Jun 306, 25 Jun 323. The 26 May base
        # (17 DRC + 1 UGA = 18) is composed from the
        # manifest. 4 Jun (#021) is 82 DRC + 2 UGA = 84, carrying the refreshed
        # Uganda MoH 6 Jun anchor. 13 Jun (#030) is 181 DRC + 2 UGA = 183. 14 Jun (#031) is 192 DRC + 2 UGA = 194.
        # 15 Jun (#032) is 196 DRC + 2 UGA = 198. 16 Jun (#033) is
        # 202 DRC + 2 UGA = 204. 17 Jun (#034) is 232 DRC + 2 UGA = 234.
        # 18 Jun (#035) is 245 DRC + 2 UGA = 247. 19 Jun (#036) is
        # 247 DRC + 2 UGA = 249. The SitRep37-61 tail extends the confirmed-death
        # history through 14 Jul (#061) at 798 (796 DRC + 2 UGA); 13 Jul (#060) is
        # 754 DRC + 2 UGA = 756; 12 Jul (#059) is 718 DRC + 2 UGA = 720;
        # 11 Jul (#058) is 702 DRC + 2 UGA = 704; 10 Jul (#057) is
        # 672 DRC + 2 UGA = 674; 9 Jul (#056) is 648 DRC + 2 UGA = 650;
        # 8 Jul (#055) is 625 DRC + 2 UGA = 627; 7 Jul (#054) is
        # 600 DRC + 2 UGA = 602; 6 Jul (#053) is
        # 580 DRC + 2 UGA = 582.
        series = ov.confirmed_death_series(FULL_MANIFEST, _promotions())
        as_pairs = [(p["date"], p["deathsConfirmed"]) for p in series]
        self.assertEqual(
            [
                ("2026-05-26", 18),
                ("2026-05-29", 43),
                ("2026-05-30", 43),
                ("2026-05-31", 49),
                ("2026-06-01", 61),
                ("2026-06-02", 63),
                ("2026-06-03", 65),
                ("2026-06-04", 84),
                ("2026-06-05", 88),
                ("2026-06-06", 93),
                ("2026-06-07", 103),
                ("2026-06-08", 117),
                ("2026-06-09", 129),
                ("2026-06-10", 138),
                ("2026-06-11", 141),
                ("2026-06-13", 183),
                ("2026-06-14", 194),
                ("2026-06-15", 198),
                ("2026-06-16", 204),
                ("2026-06-17", 234),
                ("2026-06-18", 247),
                ("2026-06-19", 249),
                ("2026-06-20", 256),
                ("2026-06-21", 269),
                ("2026-06-22", 279),
                ("2026-06-23", 293),
                ("2026-06-24", 306),
                ("2026-06-25", 323),
                ("2026-06-27", 362),
                ("2026-06-29", 401),
                ("2026-06-30", 440),
                ("2026-07-01", 454),
                ("2026-07-02", 475),
                ("2026-07-03", 494),
                ("2026-07-04", 508),
                ("2026-07-05", 523),
                ("2026-07-06", 582),
                ("2026-07-07", 602),
                ("2026-07-08", 627),
                ("2026-07-09", 650),
                ("2026-07-10", 674),
                ("2026-07-11", 704),
                ("2026-07-12", 720),
                ("2026-07-13", 756),
                ("2026-07-14", 798),
                ("2026-07-15", 830),
                ("2026-07-16", 866),
                ("2026-07-17", 895),
                ("2026-07-18", 932),
                ("2026-07-19", 969),
                ("2026-07-20", 1001),
                ("2026-07-21", 1035),
            ("2026-07-22", 1271),
            ("2026-07-23", 1311),
            ("2026-07-24", 1356),
            ("2026-07-25", 1407),
            ("2026-07-26", 1439),
            ("2026-07-27", 1489),
            ("2026-07-30", 1589),
            ("2026-07-31", 1623),
            ("2026-08-01", 1659),
            ("2026-08-02", 1709),
            ("2026-08-03", 1753),
            ("2026-08-04", 1803),
            ("2026-08-05", 1852),
            ("2026-08-06", 1889),
            ("2026-08-07", 1918),
            ("2026-08-09", 2013),
            ("2026-08-10", 2063),
            ("2026-08-11", 2130),
            ("2026-08-12", 2186),
            ("2026-08-13", 2216),
            ("2026-08-14", 2274),
            ("2026-08-15", 2327),
            ("2026-08-16", 2380),
            ("2026-08-17", 2422),
            ("2026-08-18", 2478),
            ("2026-08-19", 2518),
            ("2026-08-20", 2559),
            ("2026-08-21", 2608),
            ("2026-08-22", 2644),
            ("2026-08-23", 2682),
            ("2026-08-24", 2717),
            ("2026-08-25", 2746),
            ("2026-08-26", 2788),
            ("2026-08-27", 2826),
            ("2026-08-28", 2864),
            ("2026-08-29", 2913),
            ("2026-08-30", 2952),
            ("2026-08-31", 3009),
            ("2026-09-01", 3041),
            ("2026-09-02", 3074),
            ("2026-09-03", 3097),
            ("2026-09-04", 3136),
            ("2026-09-05", 3177),
            ("2026-09-06", 3228),
            ("2026-09-07", 3269),
            ("2026-09-08", 3312),
            ("2026-09-09", 3351),
            ("2026-09-10", 3400),
            ("2026-09-11", 3439),
            ("2026-09-12", 3477),
            ("2026-09-13", 3512),
            ("2026-09-14", 3547),
            ("2026-09-15", 3579),
            ("2026-09-16", 3607),
            ("2026-09-17", 3641),
            ("2026-09-18", 3678),
            ("2026-09-19", 3701),
            ("2026-09-20", 3734),
            ("2026-09-21", 3761),
            ("2026-09-22", 3781),
            ("2026-09-23", 3801),
            ("2026-09-24", 3835),
            ("2026-09-25", 3854),
            ("2026-09-26", 3903),
            ("2026-09-27", 3926),
            ("2026-09-28", 3956),
            ("2026-09-29", 3984),
            ("2026-09-30", 4020),
            ("2026-10-01", 4044),
            ("2026-10-02", 4082),
            ("2026-10-03", 4116),
            ("2026-10-04", 4150),
            ("2026-10-05", 4180),
            ("2026-10-06", 4207),
            ("2026-10-07", 4244),
            ("2026-10-08", 4277),
            ("2026-10-09", 4317),
            ("2026-10-10", 4338),
            ("2026-10-11", 4383),
            ("2026-10-12", 4412),
            ("2026-10-13", 4443),
            ("2026-10-14", 4480),
            ("2026-10-15", 4512),
            ("2026-10-16", 4538),
            ("2026-10-17", 4563),
            ("2026-10-18", 4604),
            ("2026-10-19", 4648),
            ("2026-10-20", 4689),
            ("2026-10-21", 4729),
            ("2026-10-22", 4759),
            ("2026-10-23", 4805),
                ("2026-10-24", 4843),
                ("2026-10-25", 4889),
                ("2026-10-26", 4930),
                ("2026-10-27", 4962),
                ("2026-10-28", 4994),
                ("2026-10-29", 5028),
                ("2026-10-30", 5374),
                ("2026-10-31", 5105),
                ("2026-11-01", 5128),
                ("2026-11-03", 5200),
                ("2026-11-04", 5232),
                ("2026-11-05", 5269),
                ("2026-11-06", 5304),
                ("2026-11-07", 5325),
                ("2026-11-08", 5356),
                ("2026-11-09", 5389),
                ("2026-11-10", 5435),
                ("2026-11-11", 5473),
                ("2026-11-12", 5507),
                ("2026-11-13", 5534),
                ("2026-11-14", 5570),
                ("2026-11-15", 5595),
                ("2026-11-16", 5632),
                ("2026-11-17", 5680),
                ("2026-11-18", 5717),
                ("2026-11-19", 5754),
                ("2026-11-20", 5777),
                ("2026-11-21", 5812),
                ("2026-11-22", 5834),
                ("2026-11-23", 5869),
                ("2026-11-24", 5906),
                ("2026-11-25", 5945),
                ("2026-11-26", 5980),
                ("2026-11-27", 6027),
                ("2026-11-28", 6058),
                ("2026-11-29", 6084),
                ("2026-11-30", 6124),
                ("2026-12-01", 6164),
                ("2026-12-02", 6211),
                ("2026-12-03", 6260),
                ("2026-12-04", 6291),
                ("2026-12-05", 6334),
                ("2026-12-06", 6386),
                ("2026-12-07", 6418),
                ("2026-12-08", 6447),
                ("2026-12-09", 6497),
                ("2026-12-10", 6547),
                ("2026-12-11", 6577),
                ("2026-12-12", 6600),
                ("2026-12-13", 6637),
                ("2026-12-14", 6680),
                ("2026-12-15", 6712),
                ("2026-12-16", 6743),
                ("2026-12-17", 6769),
                ("2026-12-18", 6802),
                ("2026-12-19", 6845),
                ("2026-12-20", 6881),
                ("2026-12-21", 6919),
                ("2026-12-22", 6957),
                ("2026-12-23", 6976),
                ("2026-12-24", 7023),
                ("2026-12-25", 7068),
                ("2026-12-26", 7116),
                ("2026-12-27", 7141),
                ("2026-12-28", 7186),
                ("2026-12-29", 7241),
                ("2026-12-30", 7272),
            ],
            as_pairs,
        )

    def test_jun2_point_is_confirmed_basis_63(self):
        # Contract assertion: the Jun-2 row has deathsConfirmed=63 and
        # deathsBasis='confirmed'.
        series = ov.confirmed_death_series(FULL_MANIFEST, _promotions())
        jun2 = next(p for p in series if p["date"] == "2026-06-02")
        self.assertEqual(63, jun2["deathsConfirmed"])
        self.assertEqual("confirmed", jun2["basis"])
        self.assertEqual("inrb-sitrep-019-2026-06-02", jun2["sourceId"])

    def test_pre_jun2_point_is_suspected_basis_with_history_value(self):
        # Contract assertion: a pre-Jun-2 row carries deathsBasis='suspected'
        # with the right deathsConfirmed history value (31 May -> 49).
        series = ov.confirmed_death_series(FULL_MANIFEST, _promotions())
        may31 = next(p for p in series if p["date"] == "2026-05-31")
        self.assertEqual(49, may31["deathsConfirmed"])
        self.assertEqual("suspected", may31["basis"])
        self.assertEqual("inrb-sitrep-017-2026-05-31", may31["sourceId"])

    def test_base_point_omitted_when_components_absent_nd(self):
        # ND-correct: when the manifest does not expose the base death components
        # (e.g. the sanitized public manifest) and no explicit base is supplied,
        # the 26 May base point is omitted, never fabricated as zero.
        sanitized = {"entries": []}
        series = ov.confirmed_death_series(sanitized, _promotions())
        self.assertNotIn("2026-05-26", [p["date"] for p in series])
        # The SitRep-sourced points still appear.
        self.assertEqual(63, next(p for p in series if p["date"] == "2026-06-02")["deathsConfirmed"])

    def test_explicit_base_value_resolves_point(self):
        # The canonical generator passes the reconciled base explicitly so the
        # 26 May point resolves even when the manifest sanitizes the components.
        series = ov.confirmed_death_series({"entries": []}, _promotions(), base_value=18)
        base = next(p for p in series if p["date"] == "2026-05-26")
        self.assertEqual(18, base["deathsConfirmed"])
        self.assertEqual("suspected", base["basis"])


class TestProvinceBurden(unittest.TestCase):
    def test_province_burden_from_sitrep19(self):
        # The always-fresh June-2 province floor from SitRep #019 Table 1:
        # Ituri 341, Nord-Kivu 19, Sud-Kivu 3, asOf 2026-06-02, sourceId
        # inrb-sitrep-019-2026-06-02. confirmedDeaths come from the same table.
        s19 = _promotions()[19]
        burden = ov.province_burden(s19)
        by_province = {row["province"]: row for row in burden}
        self.assertEqual(
            {"Ituri", "Nord-Kivu", "Sud-Kivu"}, set(by_province)
        )
        self.assertEqual(341, by_province["Ituri"]["confirmed"])
        self.assertEqual(19, by_province["Nord-Kivu"]["confirmed"])
        self.assertEqual(3, by_province["Sud-Kivu"]["confirmed"])
        for row in burden:
            self.assertEqual("2026-06-02", row["asOf"])
            self.assertEqual("inrb-sitrep-019-2026-06-02", row["sourceId"])
            self.assertIn("confirmedDeaths", row)

    def test_province_burden_confirmed_deaths_present(self):
        s19 = _promotions()[19]
        by_province = {row["province"]: row for row in ov.province_burden(s19)}
        self.assertEqual(48, by_province["Ituri"]["confirmedDeaths"])
        self.assertEqual(13, by_province["Nord-Kivu"]["confirmedDeaths"])
        self.assertEqual(1, by_province["Sud-Kivu"]["confirmedDeaths"])

    def test_province_burden_nd_when_deaths_absent(self):
        # ND-correct: a province row that does not report a confirmed-death figure
        # carries confirmedDeaths=None (not zero).
        fixture = {
            "data_as_of": "2026-06-02",
            "source_id": "inrb-sitrep-019-2026-06-02",
            "figures": {
                "health_zone_table": {
                    "province_totals": [
                        {"province": "Ituri", "confirmed": 341},  # no confirmed_deaths
                    ]
                }
            },
        }
        burden = ov.province_burden(fixture)
        self.assertEqual(1, len(burden))
        self.assertIsNone(burden[0]["confirmedDeaths"])
        self.assertEqual(341, burden[0]["confirmed"])

    def test_province_burden_empty_when_no_table(self):
        self.assertEqual([], ov.province_burden({"figures": {}, "data_as_of": "x", "source_id": "y"}))


class TestPerZoneCanonicalIds(unittest.TestCase):
    def test_public_helper_matches_table_name_aliases(self):
        self.assertEqual("beni-cod", ov.per_zone_canonical_id("Beni"))
        self.assertEqual("goma-cod", ov.per_zone_canonical_id("Goma"))
        self.assertEqual("miti-murhesa", ov.per_zone_canonical_id("Miti-Murhesa"))

    def test_sitrep27_table_drives_new_affected_zones(self):
        import refresh_pipeline as rp

        zone_ids = set(rp._promotion_table_zone_ids(27, _promotions()[27]["figures"]))
        self.assertTrue({"kambala", "masereka", "vuhovi", "tchomia"} <= zone_ids)
        self.assertNotIn("autres-zs-donnees-non-ventilees", zone_ids)

    def test_missing_table_zone_metadata_blocks_build(self):
        import refresh_pipeline as rp

        fixture = {"health_zone_table": {"rows": [{"zone": "Not In Gazetteer"}]}}
        with self.assertRaisesRegex(RuntimeError, "missing from data/zones.json"):
            rp._promotion_table_zone_ids(999, fixture)


class TestDependencyAuditDerivations(unittest.TestCase):
    """Blocker 4b/4c: the dep-audit clock basis + corridor counts are derived."""

    def _snapshot(self, *, confirmed_value, source_id, as_of="2026-06-02T23:59:59Z"):
        import refresh_pipeline as rp
        from lovs import lovs_reconciler as lr

        rc = lr.ReconciledCount(
            minimum=confirmed_value,
            maximum=confirmed_value,
            primary_value=confirmed_value,
            primary_source_id=source_id,
            conflicting_source_ids=(),
        )

        class _Snap:
            reported_counts = {"confirmed": rc}

        snap = _Snap()
        snap.as_of = as_of
        return rp, snap

    def test_confirmed_endpoint_clause_is_derived_from_source(self):
        # 4b: the confirmable_underlying_trajectory clock basis names the SitRep
        # the headline actually rides (#019/370/2026-06-02), not a hardcoded #017.
        rp, snap = self._snapshot(
            confirmed_value=370, source_id="inrb-sitrep-019-2026-06-02"
        )
        self.assertEqual(
            "SitRep #019 (370 confirmed, data as of 2026-06-02)",
            rp._confirmed_endpoint_clause(snap),
        )

    def test_confirmed_endpoint_clause_moves_with_headline(self):
        # A different headline source moves the clause automatically.
        rp, snap = self._snapshot(
            confirmed_value=328,
            source_id="inrb-sitrep-017-2026-05-31",
            as_of="2026-05-31T23:59:59Z",
        )
        self.assertEqual(
            "SitRep #017 (328 confirmed, data as of 2026-05-31)",
            rp._confirmed_endpoint_clause(snap),
        )

    def test_confirmed_endpoint_clause_falls_back_for_non_sitrep_source(self):
        rp, snap = self._snapshot(
            confirmed_value=128, source_id="ecdc-bdbv-drc-uga-2026-05-27"
        )
        clause = rp._confirmed_endpoint_clause(snap)
        self.assertIn("ecdc-bdbv-drc-uga-2026-05-27", clause)
        self.assertIn("128 confirmed", clause)


class TestHeadlineSourceClock(unittest.TestCase):
    def test_clock_derives_from_confirmed_primary(self):
        clock = ov.headline_source_clock("inrb-sitrep-019-2026-06-02")
        self.assertEqual(
            {"headline_count_endpoint": "inrb-sitrep-019-2026-06-02"}, clock
        )

    def test_clock_strips_live_suffix(self):
        # The published clock names the public id, not the -live manifest variant.
        clock = ov.headline_source_clock("inrb-sitrep-019-2026-06-02-live")
        self.assertEqual("inrb-sitrep-019-2026-06-02", clock["headline_count_endpoint"])

    def test_clock_empty_when_no_source(self):
        self.assertEqual({}, ov.headline_source_clock(None))
        self.assertEqual({}, ov.headline_source_clock(""))

    def test_invariant_passes_when_clock_matches(self):
        clock = ov.headline_source_clock("inrb-sitrep-019-2026-06-02")
        # No raise.
        ov.assert_headline_clock_matches_source(clock, "inrb-sitrep-019-2026-06-02")

    def test_invariant_fails_on_mismatch(self):
        # A stale clock that names SitRep #018 while the headline rides #019 FAILs.
        stale_clock = {"headline_count_endpoint": "inrb-sitrep-018-2026-06-01"}
        with self.assertRaises(ValueError) as ctx:
            ov.assert_headline_clock_matches_source(stale_clock, "inrb-sitrep-019-2026-06-02")
        self.assertIn("headline_count_endpoint", str(ctx.exception))

    def test_invariant_ok_when_both_absent(self):
        ov.assert_headline_clock_matches_source({}, None)


class TestMakeBriefMethodologyConstants(unittest.TestCase):
    """Blocker 5: the brief Imperial/CFR/doubling prose interpolates the
    structured methodology constants (single source of truth in
    lovs.lovs_death_back_projection), reproducing the prior literals exactly."""

    def test_methodology_constants_source_of_truth(self):
        import make_brief as mb
        from lovs import lovs_death_back_projection as dbp

        mc = mb._methodology_constants()
        self.assertEqual([dbp.IMPERIAL_REFERENCE_LOW, dbp.IMPERIAL_REFERENCE_HIGH], mc["imperial_reference"])
        self.assertEqual(list(dbp.IMPERIAL_CFR_SCENARIOS), mc["cfr"])
        self.assertEqual(dbp.CENTRAL_DOUBLING_TIME_DAYS, mc["central_doubling_time_days"])
        self.assertEqual(list(dbp.OBSERVED_DOUBLING_TIMES_DAYS), mc["observed_doubling_times_days"])

    def test_floated_doubling_overrides_the_static_constant(self):
        """The served doubling time must be the one the published band was built from.

        Reading the static constant here is what let the brief print a 7d central beside
        a band computed at 16d. When the snapshot carries a floated value, it wins, and
        the observed support becomes that value's own 95% interval rather than the frozen
        (5, 7, 11) support, which no longer contains the floated central.
        """
        import json

        import make_brief as mb

        pipeline = json.loads(
            (pathlib.Path(mb.__file__).parent / "data/live-bdbv-2026-output.json")
            .read_text(encoding="utf-8")
        )
        cross = pipeline["convergence"]["true_burden_nowcast"]["estimated_total_cases"]["cross_check"]
        used = cross["doubling_time_days_used"]
        mc = mb._methodology_constants(pipeline)
        if used is None:
            self.assertEqual("plateau", cross["growth_regime"])
            self.assertIsNone(mc["central_doubling_time_days"])
            self.assertEqual([], mc["observed_doubling_times_days"])
            return
        self.assertEqual(used, mc["central_doubling_time_days"])
        self.assertIn("floated", mc["central_doubling_time_basis"])
        obs = mc["observed_doubling_times_days"]
        # The support must bracket its own central. This is the property that failed when
        # a frozen (5, 7, 11) support was published beside a floated central of 16.
        self.assertLessEqual(min(obs), used)
        self.assertGreaterEqual(max(obs), used)
        if cross.get("estimate_kind") == "upper_bound_on_doubling":
            # Ascertainment-confounded: the central is an UPPER BOUND and no interval is
            # published, so the support collapses to the bound itself. It must NOT fall
            # back to the static support, which is the regression this guards.
            self.assertEqual([used], obs)
            self.assertIsNone(cross.get("doubling_time_ci_95"))
            self.assertEqual("floor", cross.get("band_kind"))
        elif (cross.get("doubling_time_ci_95") or {}).get("doubling_high_days") is None:
            # Slow-growth one-sided interval: the fitted lower growth rate is zero,
            # so the upper doubling bound is infinite/unpublished. The support
            # collapses to the floated central rather than reverting to the
            # retired static support.
            self.assertEqual([used], obs)
            self.assertEqual("slow_growth", cross.get("growth_regime"))
        else:
            self.assertEqual(3, len(obs))

    def test_interpolated_strings_reproduce_prior_literals(self):
        # The interpolation must render exactly the prior hand-typed prose:
        # 400-900, CFR 26/33/40, Imperial 14-day central, our 7-day central.
        import make_brief as mb

        mc = mb._methodology_constants()
        self.assertEqual("400-900", f"{mc['imperial_reference'][0]}-{mc['imperial_reference'][1]}")
        self.assertEqual("26/33/40", mb._format_cfr_slashes(mc["cfr"]))
        self.assertEqual("14", mb._format_days(mc["imperial_doubling_time_days"]))
        # With no pipeline snapshot supplied the static fallback is used, so this pins
        # the FALLBACK, not the served value. The served central is floated per cycle.
        self.assertEqual("7", mb._format_days(mc["central_doubling_time_days"]))

    def test_brief_prose_does_not_promote_prior_completeness_or_a_daily_trend(self):
        # Regress the released claim-validity defect against the actual rendered
        # artifact, rather than requiring the generator to contain unsafe prose.
        import html
        import make_brief as mb

        pipeline = json.loads(mb.PIPELINE_OUTPUT_PATH.read_text())
        rendered = (mb.BRIEF_DIR / "brief.html").read_text()
        self.assertIn(html.escape(pipeline["visibility"]["method_caveat"]), rendered)
        self.assertNotIn("captures only an estimated", rendered)
        self.assertNotIn("positivity is RISING", rendered)
        self.assertNotIn("Ascertainment gap is wide and quantifiable", rendered)
        self.assertIn("does not issue a current reporting-completeness percentage", rendered)

    def test_plateau_brief_does_not_substitute_static_growth_or_interval(self):
        import make_brief as mb

        pipeline = json.loads(mb.PIPELINE_OUTPUT_PATH.read_text())
        cross = pipeline["convergence"]["true_burden_nowcast"]["estimated_total_cases"]["cross_check"]
        # Exercise the plateau branch explicitly; the current release may grow.
        cross.update(growth_regime="plateau", doubling_time_days_used=None, doubling_time_ci_95=None)
        modes = mb.compute_mode_a()
        from collections import defaultdict
        rendered = mb.render_html(pipeline, *modes, mb.compute_robustness(), defaultdict(str))
        self.assertIn("not estimated as a finite value (plateau)", rendered)
        self.assertNotIn("roughly 7 days (plateau", rendered)
        self.assertNotIn("plateau, 95% CI", rendered)



class TestCurrentPromotionAuditNote(unittest.TestCase):
    def test_full_report_note_retains_printed_residual_and_table(self):
        import refresh_pipeline

        note = refresh_pipeline._promotion_note(148, _promotions()[148])
        self.assertIn("Tableau 2", note)
        self.assertIn("not applicable confirmed, 493 deaths", note)
        self.assertNotIn("compact source", note)
        self.assertNotIn("None", note)


if __name__ == "__main__":
    unittest.main()


class SourcePublicationClockTests(unittest.TestCase):
    def test_table_data_and_availability_clocks_remain_distinct(self):
        import types
        import refresh_pipeline as rp
        block = rp._reviewed_sitrep_source_load_artifacts(types.SimpleNamespace(as_of='2026-11-07'))['insp_per_zone_block']
        self.assertEqual('2026-11-07', block['as_of_data_date'])
        self.assertEqual('2026-11-08', block['pdf_publication_date'])
        self.assertEqual('2026-11-09T05:19:15Z', block['source_published_at'])
        rows = rp._rebase_zone_counts_to_insp(block)
        self.assertTrue(all(r['source_published_at'] == block['source_published_at'] for r in rows.values()))

    def test_unknown_publication_does_not_fall_back_to_data_date(self):
        import types, copy
        from unittest.mock import patch
        import refresh_pipeline as rp
        promotion = copy.deepcopy(rp._SITREP_PROMOTIONS_BY_NUMBER[177])
        promotion.pop('published_at', None)
        promotion['source_receipt'].pop('wordpress_published_at', None)
        with patch.object(rp, '_latest_reviewed_zone_table_promotion_at_or_before', return_value=(177,promotion)):
            block = rp._reviewed_sitrep_source_load_artifacts(types.SimpleNamespace(as_of='2026-11-07'))['insp_per_zone_block']
        self.assertIsNone(block['source_published_at'])
        rows = rp._rebase_zone_counts_to_insp(block)
        self.assertTrue(all(r['source_published_at'] is None for r in rows.values()))
        self.assertIn('source publication date not established', rp._source_zone_conflict_note(rows))

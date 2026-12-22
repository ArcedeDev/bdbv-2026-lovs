# SPDX-License-Identifier: Apache-2.0
"""Deaths the SitRep assigns to a province but to no health zone."""
from __future__ import annotations

import unittest

from lovs import sitrep_promotions, unassigned_deaths


def _edition(number: int, day: str, count: int, *, ituri: int = 1000, **table) -> dict:
    return {"sitrep_number": number, "data_as_of": day, "figures": {
        "province_table": [{"province": "Ituri", "confirmed_deaths": ituri},
                           {"province": "Nord-Kivu", "confirmed_deaths": 50}],
        "health_zone_table": {
            "rows": [{"province": "Ituri", "zone": "Bunia", "confirmed_deaths": ituri - count},
                     {"province": "Ituri", "zone": "A ventiler", "confirmed_deaths": count},
                     {"province": "Nord-Kivu", "zone": "Beni", "confirmed_deaths": 50}],
            "reconciliation": {"unventilated_confirmed_deaths": count}, **table}}}


class TestUnassignedDeaths(unittest.TestCase):
    def statement(self, *editions, day=None):
        state = unassigned_deaths.from_promotions(editions, day or editions[-1]["data_as_of"])
        return unassigned_deaths.statement(state)

    def test_the_reviewed_editions_give_the_published_sentence(self):
        state = unassigned_deaths.load("2026-12-19")
        self.assertEqual((493, "Ituri", 4170, "2026-09-19", 1), (
            state.count, state.province, state.province_deaths, state.unchanged_since, state.exceptions))
        self.assertEqual(
            "493 confirmed deaths in Ituri (11.8% of the province's) are not assigned to a health zone. "
            "INSP has printed the same number since 19 September, apart from one edition. "
            "Death ratios for Ituri zones taken together are therefore too low; "
            "how much each zone is affected is not known.",
            unassigned_deaths.statement(state),
        )

    def test_a_number_that_moves_is_not_called_unchanged(self):
        text = self.statement(_edition(1, "2026-01-01", 40), _edition(2, "2026-01-02", 45))
        self.assertIn("45 confirmed deaths in Ituri (4.5% of the province's)", text)
        self.assertIn("The edition before printed 40.", text)
        self.assertNotIn("same number", text)

    def test_the_run_starts_after_the_last_real_change(self):
        text = self.statement(*(
            _edition(n, f"2026-01-{n:02d}", count) for n, count in enumerate((45, 1, 2, 3, 45, 45), start=1)))
        self.assertIn("since 5 January.", text)

    def test_no_unassigned_death_makes_no_claim_about_ratios(self):
        self.assertEqual("Every confirmed death is assigned to a health zone.",
                         self.statement(_edition(1, "2026-01-01", 5), _edition(2, "2026-01-02", 0)))

    def test_an_edition_without_its_own_zone_table_has_no_statement(self):
        carried = _edition(2, "2026-01-02", 5, zone_attribution_status=unassigned_deaths.CARRIED_FORWARD)
        self.assertIsNone(unassigned_deaths.from_promotions([_edition(1, "2026-01-01", 5), carried], "2026-01-02"))
        self.assertIsNone(unassigned_deaths.from_promotions([_edition(1, "2026-01-01", 5)], "2026-01-02"))

    def test_the_count_equals_the_national_total_less_the_named_zones(self):
        for number, promotion in sitrep_promotions.reviewed_promotions_by_number().items():
            state = unassigned_deaths.from_promotions([promotion], promotion["data_as_of"])
            if number < 100 or state is None:
                continue
            rows = promotion["figures"]["health_zone_table"]["rows"]
            named = sum(row["confirmed_deaths"] or 0 for row in rows
                        if unassigned_deaths.UNASSIGNED_ROW_TOKEN not in str(row["zone"]).lower())
            with self.subTest(sitrep=number):
                self.assertEqual(promotion["figures"]["cumul_deces_parmi_confirmes_drc"] - named, state.count)


if __name__ == "__main__":
    unittest.main()

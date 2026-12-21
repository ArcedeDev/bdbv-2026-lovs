# SPDX-License-Identifier: Apache-2.0
"""Blocks 16 and 17: Block 13 and Block 14 repeated, re-priced through SitRep 214."""
from __future__ import annotations

import copy
import datetime as dt
import glob
import hashlib
import json
import unittest
from pathlib import Path

from lovs import forecast_scoring as fs
from lovs.forecast import opsforecast as of
from lovs.forecast import opsresolver, pins_block7 as p7, pins_block8 as p8, pins_block13 as p13
from lovs.forecast import pins_block14 as p14, pins_block16 as p16

APPENDED_AT_RESOLUTION = ("outcome", "resolved_as_of", "outcome_series", "resolution_provenance")


def _ledger() -> dict:
    return json.loads(p16.LEDGER.read_text(encoding="utf-8"))


def _ledger_blocks() -> list[dict]:
    blocks = {b["block_id"]: b for b in _ledger()["blocks"]}
    return [blocks[block_id] for block_id in p16.BLOCK_IDS]


def _strip(block: dict) -> dict:
    block = copy.deepcopy(block)
    block["registration"].pop("registration_receipt", None)
    for pin in block["points"]:
        for key in APPENDED_AT_RESOLUTION:
            pin.pop(key, None)
    return block


class GenerationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.blocks = p16.build_blocks()
        cls.b16, cls.b17 = cls.blocks

    def test_committed_blocks_regenerate_exactly(self) -> None:
        self.assertEqual([_strip(b) for b in _ledger_blocks()], self.blocks)

    def test_blocks_follow_block_15_with_their_labels_and_generator(self) -> None:
        ledger = _ledger()
        labels = [b.get("label") for b in ledger["blocks"]]
        at = labels.index("Block 16")
        self.assertEqual(labels[at - 1:at + 2], ["Block 15", "Block 16", "Block 17"])
        for block_id in p16.BLOCK_IDS:
            self.assertEqual(ledger["_meta"]["generators"][block_id], "lovs/forecast/pins_block16.py")

    def test_substrate_is_hash_pinned_and_cut_off(self) -> None:
        raw = p16.SUBSTRATE.read_bytes()
        self.assertEqual(p16.SUBSTRATE_SHA256, hashlib.sha256(raw).hexdigest())
        rows = p16.load_substrate()
        late = copy.deepcopy(rows) + [dict(rows[-1], data_as_of="2026-12-15", published_at="2026-12-17")]
        with self.assertRaises(p16.RegistrationError):
            p16.build_blocks(late)

    def test_substrate_keeps_every_earlier_row_and_never_fills_sitrep_172(self) -> None:
        earlier = json.loads(p16.PREVIOUS_SUBSTRATE.read_text(encoding="utf-8"))["rows"]
        rows = p16.load_substrate()
        self.assertEqual(204, len(earlier))
        self.assertEqual(earlier, rows[:len(earlier)])
        self.assertEqual(["211", "212", "213", "214"], [r["sitrep"] for r in rows[len(earlier):]])
        self.assertNotIn("2026-11-02", {r["data_as_of"] for r in rows})
        self.assertNotIn("172", {r["sitrep"] for r in rows})
        # Block 14's substrate is a prefix too.
        block14 = p14.load_substrate()
        self.assertEqual(block14, rows[:len(block14)])

    def test_substrate_matches_the_reviewed_promotions(self) -> None:
        # Every field a pin here reads, for SitReps 186 to 214, against the reviewed record.
        rows = {r["sitrep"]: r for r in p16.load_substrate()}
        fields = {
            "confirmed_total": ("cumul_cas_confirmes_drc",),
            "confirmed_deaths_total": ("cumul_deces_parmi_confirmes_drc",),
            "cumulative_recovered": ("gueris",),
            "health_zones_touched": ("affected_health_zone_footprint", "affected"),
            "contact_followup_percent": ("contact_followup_rate_pct",),
            "new_confirmed_today": ("new_confirmed_24h",),
            "new_confirmed_deaths_today": ("new_confirmed_deaths_24h",),
        }
        compared = 0
        for path in sorted(glob.glob(str(p16.REPO / "data" / "sitrep_promotions" / "sitrep-*.json"))):
            record = json.loads(Path(path).read_text(encoding="utf-8"))
            if not ("2026-11-16" <= record["data_as_of"][:10] <= p16.SOURCE_CUTOFF["data_as_of"]):
                continue
            row = rows[str(record["sitrep_number"]).zfill(3)]
            self.assertEqual(record["data_as_of"][:10], row["data_as_of"][:10])
            self.assertEqual(record["published_at"][:10], row["published_at"][:10])
            for column, keys in fields.items():
                value = record["figures"]
                for key in keys:
                    value = value.get(key) if isinstance(value, dict) else None
                self.assertEqual(value, row[column], (record["sitrep_number"], column))
                compared += 1
            table = record["figures"]["operational_tables"]["patient_movement_by_province"]
            census = next(r["patients_in_isolation_end_day"] for r in table if r["province"] == "Nord-Kivu")
            self.assertEqual(census, (row["isolation_by_province"] or {}).get("Nord-Kivu"))
        self.assertEqual(29 * len(fields), compared)

    def test_timing_and_horizon(self) -> None:
        self.assertEqual(31, (p16.WINDOW_END - dt.date.fromisoformat(p16.SOURCE_CUTOFF["data_as_of"])).days)
        self.assertEqual(p16.HORIZON_DAYS, 31)
        for block in self.blocks:
            self.assertEqual(("2026-12-17", "2026-12-18", "2027-01-14T23:59:59Z"),
                             (block["pinned_at"], block["window_opens"], block["resolves_at"]))
            self.assertEqual("2026-12-17T23:59:59Z", block["registration"]["registration_deadline_utc"])
            self.assertEqual({"sitrep": "214", "data_as_of": "2026-12-14", "published_at": "2026-12-16"},
                             block["registration"]["source_cutoff"])

    def test_methods_and_question_shape_are_block_8s_and_9s(self) -> None:
        for name in ("HORIZON_DAYS", "LEVELS", "PATHS", "BLOCK", "DRIFT_DAYS", "LEVELS_DAYS", "LOW_COUNT_RUNGS"):
            self.assertEqual(getattr(p8, name), getattr(p16, name), name)
        self.assertEqual([(m.key, m.series, m.step, m.kind, m.derived) for m in p13.BLOCK13_METRICS],
                         [(m.key, m.series, m.step, m.kind, m.derived) for m in p16.BLOCK16_METRICS])
        kept = [m for m in p14.BLOCK14_METRICS if m.key not in ("positivity", "alerts")]
        self.assertEqual([(m.key, m.series, m.step, m.kind, m.derived) for m in kept],
                         [(m.key, m.series, m.step, m.kind, m.derived) for m in p16.BLOCK17_METRICS])
        for m in p16.BLOCK16_METRICS + p16.BLOCK17_METRICS:
            self.assertIn("on or before 2027-01-14", m.question)
            self.assertNotIn("2026-12-17", m.question)

    def test_every_question_names_the_value_it_resolves_on(self) -> None:
        for m in p16.BLOCK16_METRICS + p16.BLOCK17_METRICS:
            if m.key == "lag":
                self.assertIn("UTC date it was first posted on insp.cd (published_at in the reviewed record)",
                              m.question)
                self.assertNotIn("{t} days?", m.question)
                continue
            self.assertIn("reviewed record of that SitRep (data/sitrep_promotions)", m.question, m.key)
            self.assertIn("withholds as a source conflict does not count", m.question, m.key)
            self.assertIn("from 2026-12-18 to 2027-01-14", m.question, m.key)
        by_key = {m.key: m.question for m in p16.BLOCK16_METRICS + p16.BLOCK17_METRICS}
        for key in ("confirmed", "deaths", "recovered", "newcases", "newdeaths"):
            self.assertIn("DRC national count, which leaves out Uganda", by_key[key])
        self.assertIn("in the DRC", by_key["zones"])
        self.assertIn("provinces that report contacts that day", by_key["followup"])
        self.assertIn("the total counts", by_key["nkisolation"])
        self.assertIn("outside CTE/CT", by_key["nkisolation"])
        # Block 17 keeps Block 14's basis wording for the two questions that carried it.
        block14 = {m.key: m.question for m in p14.BLOCK14_METRICS}
        for key in ("lag", "nkisolation"):
            self.assertEqual(block14[key].replace("2026-11-19", "2026-12-18").replace("2026-12-16", "2027-01-14"),
                             by_key[key])
        for pin in self.b17["points"]:
            key = pin["question_id"].split(":")[1].split("-le-")[0]
            if key in p16.BASIS_NOTES:
                self.assertIn(p16.BASIS_NOTES[key], pin["rationale"])

    def test_the_resolver_reads_what_the_questions_name(self) -> None:
        rows = p16.load_substrate()
        nk = {o.date: o.value for o in p7.province_isolation_series(rows, "Nord-Kivu")}
        lag = {o.date: o.value for o in p7.publication_lag_series(rows)}
        self.assertEqual(678, nk[dt.date(2026, 12, 14)])
        self.assertEqual(2, lag[dt.date(2026, 12, 14)])
        self.assertEqual(13346, of.series(rows, "confirmed_total")[-1].value)  # DRC, not 13,366 with Uganda

    def test_dropped_metrics_and_why(self) -> None:
        dropped = {d["metric"] for d in self.b17["pre_registration"]["dropped_metrics"]}
        self.assertEqual({"hospital_isolation_total", "samples_analyzed", "lab_positivity_percent",
                          "alerts_reported"}, dropped)
        rows = p16.load_substrate()
        # Positivity and samples: last printed 2026-12-05, so neither can be priced from the cutoff.
        for series in ("lab_positivity_percent", "samples_analyzed"):
            self.assertEqual(dt.date(2026, 12, 5), of.series(rows, series)[-1].date, series)
        # Alerts: from SitRep 207 the printed total carries the previous day's alerts.
        carried = []
        for n in range(206, 215):
            path = glob.glob(str(p16.REPO / "data" / "sitrep_promotions" / f"sitrep-{n}-*.json"))[0]
            alerts = json.loads(Path(path).read_text(encoding="utf-8"))["figures"]["operational_tables"]["alerts_total"]
            carried.append(alerts.get("alerts_report_j_minus_1"))
        self.assertEqual([None, 324, 912, 211, 395, 299, 180, 395, 268], carried)
        for metric in dropped:
            self.assertNotIn(metric, {p["metric"] for p in self.b17["points"]})
        self.assertIn("as alerts did at SitRep 207", self.b17["pre_registration"]["basis_rule"])

    def test_roles(self) -> None:
        self.assertEqual({(p8.DRIFT, "incumbent"), (p8.INCUMBENT, "challenger")},
                         {(p["method"], p["role"]) for p in self.b16["points"]})
        self.assertEqual({(p8.INCUMBENT, "incumbent"), (p8.RECENT_LEVELS, "challenger")},
                         {(p["method"], p["role"]) for p in self.b17["points"]})
        self.assertEqual(38, len(self.b16["points"]))
        self.assertEqual(46, len(self.b17["points"]))
        self.assertEqual(5, len({p["metric"] for p in self.b17["points"]}))

    def test_each_question_is_paired_at_one_threshold(self) -> None:
        for block, methods in ((self.b16, [p8.DRIFT, p8.INCUMBENT]), (self.b17, [p8.INCUMBENT, p8.RECENT_LEVELS])):
            by_q: dict[str, list[dict]] = {}
            for pin in block["points"]:
                by_q.setdefault(pin["question_id"], []).append(pin)
            for qid, pins in by_q.items():
                self.assertEqual(sorted(methods), sorted(p["method"] for p in pins), qid)
                self.assertEqual(1, len({p["threshold"] for p in pins}), qid)

    def test_prices_rise_with_the_threshold(self) -> None:
        for block in self.blocks:
            for method in {p["method"] for p in block["points"]}:
                for metric in {p["metric"] for p in block["points"]}:
                    ladder = sorted((p["threshold"], p["probability"]) for p in block["points"]
                                    if p["method"] == method and p["metric"] == metric)
                    self.assertEqual([x[1] for x in ladder], sorted(x[1] for x in ladder), (method, metric))

    def test_every_series_is_priced_from_the_cutoff_day(self) -> None:
        for block in self.blocks:
            for pin in block["points"]:
                self.assertEqual("2026-12-14", pin["last_observed_date"], pin["pin_id"])

    def test_seeds_are_new_and_pin_ids_unique_across_the_ledger(self) -> None:
        earlier = {pin["generator"].get("seed") for b in _ledger()["blocks"] if b["block_id"] not in p16.BLOCK_IDS
                   for pin in b["points"]}
        seeds = {pin["generator"]["seed"] for b in self.blocks for pin in b["points"]}
        self.assertFalse(seeds & earlier)
        self.assertFalse(seeds & p8.RESERVED_SEEDS)
        self.assertEqual(2 * (len(p16.BLOCK16_METRICS) + len(p16.BLOCK17_METRICS)), len(seeds))
        ids = [pin["pin_id"] for b in _ledger()["blocks"] for pin in b["points"]]
        self.assertEqual(len(ids), len(set(ids)))

    def test_low_count_questions_are_not_repeated(self) -> None:
        low = p16.low_count_check(p16.load_substrate())
        self.assertEqual((39.0, "2026-11-20", 109.0, False),
                         (low["month_low"], low["month_low_date"], low["month_high"], low["repeat"]))
        self.assertEqual(30, p16.LOW_RUNG_REACH)
        self.assertIn("neither is carried", self.b17["pre_registration"]["low_count_and_feed_not_repeated"])
        self.assertIn("at or below 30", self.b17["pre_registration"]["low_count_and_feed_not_repeated"])
        self.assertFalse([p for b in self.blocks for p in b["points"]
                          if p["method"] in ("termination_bootstrap", "gap_bootstrap")])
        # A month that reached a low rung would carry them, which this generator refuses to do silently.
        rows = p16.load_substrate()
        low_day = copy.deepcopy(rows)
        low_day[-2] = dict(low_day[-2], new_confirmed_today=30)
        self.assertTrue(p16.low_count_check(low_day)["repeat"])
        with self.assertRaises(p16.RegistrationError):
            p16.build_blocks(low_day)

    def test_block_16_decision_rule(self) -> None:
        rule = self.b16["pre_registration"]["decision_rule"]
        self.assertIn("paired_block_decision(need=3, of_metrics=4)", rule)
        self.assertIn("passed the drift method's probability first and the level bootstrap's second", rule)
        self.assertIn("returns to provisional status", rule)
        # Drift first, level second: the difference is level minus drift, negative when the level
        # bootstrap is better, and a win for it on 3 of 4 suspends the permanent adoption.
        self.assertLess(fs.paired_metric_differences([("m", 0.8, 0.2, 0)])["m"], 0)
        got = fs.paired_block_decision({"a": -0.1, "b": -0.1, "c": -0.1, "d": 0.05}, need=3, of_metrics=4)
        self.assertEqual("adopt_challenger_provisionally", got["outcome"])

    def test_block_17_decision_rule(self) -> None:
        rule = self.b17["pre_registration"]["decision_rule"]
        self.assertIn("paired_block_decision(need=4, of_metrics=5)", rule)
        self.assertIn("ceil(6 x 5 / 9) = 4", rule)
        self.assertIn("If Block 14 keeps the incumbent or is inconclusive", rule)
        self.assertIn("If Block 14 adopts the challenger provisionally", rule)
        five = {str(i): -0.1 for i in range(5)}
        self.assertEqual(4, fs.paired_block_decision(five, need=4, of_metrics=5)["required_wins"])
        self.assertEqual("inconclusive", fs.paired_block_decision(five, need=6, of_metrics=9)["outcome"])
        self.assertEqual(4, fs.paired_block_decision({str(i): -0.1 for i in range(4)}, need=4,
                                                     of_metrics=5)["required_wins"])
        self.assertEqual("inconclusive", fs.paired_block_decision({str(i): -0.1 for i in range(3)}, need=4,
                                                                  of_metrics=5)["outcome"])


class ResolutionTest(unittest.TestCase):
    def test_pending_then_resolves_from_a_covering_series(self) -> None:
        b16, b17 = _ledger_blocks()
        rows = p16.load_substrate()
        for block, metric, column in ((b17, "contact_followup_percent", "contact_followup_percent"),
                                      (b16, "health_zones_touched", "health_zones_touched")):
            pin = next(p for p in block["points"] if p["metric"] == metric)
            self.assertEqual(opsresolver.STATUS_PENDING,
                             opsresolver.resolve_pin(pin, block, rows, dt.date(2027, 1, 14))["status"])
            self.assertEqual(opsresolver.STATUS_STALE,
                             opsresolver.resolve_pin(pin, block, rows, dt.date(2027, 1, 15))["status"])
            last = dict(rows[-1], data_as_of="2027-01-14", published_at="2027-01-16", sitrep="245",
                        **{column: pin["threshold"]})
            got = opsresolver.resolve_pin(pin, block, rows + [last], dt.date(2027, 1, 17))
            self.assertEqual(opsresolver.STATUS_YES, got["status"])

    def test_no_question_is_decided_before_the_window_at_registration(self) -> None:
        rows = p16.load_substrate()
        for block in _ledger_blocks():
            self.assertEqual([], p8.questions_decided_before(block, rows, dt.date(2026, 12, 17)))

    def test_a_data_day_before_the_window_never_supplies_the_end_value(self) -> None:
        # A SitRep for 2026-12-15 to 2026-12-17 is outside the window: the end value is the last
        # in-window data day.
        b17 = _ledger_blocks()[1]
        pin = next(p for p in b17["points"] if p["metric"] == "new_confirmed_today")
        rows = p16.load_substrate()
        pre = [dict(rows[-1], data_as_of=f"2026-12-{d}", published_at=f"2026-12-{d + 2}", sitrep=str(200 + d),
                    new_confirmed_today=0) for d in (15, 16, 17)]
        tail = [dict(rows[-1], data_as_of=(dt.date(2026, 12, 18) + dt.timedelta(days=i)).isoformat(),
                     published_at="2027-01-16", sitrep=str(300 + i), new_confirmed_today=pin["threshold"] + 1)
                for i in range(28)]
        got = opsresolver.resolve_pin(pin, b17, rows + pre + tail, dt.date(2027, 1, 17))
        self.assertEqual(opsresolver.STATUS_NO, got["status"])


if __name__ == "__main__":
    unittest.main()

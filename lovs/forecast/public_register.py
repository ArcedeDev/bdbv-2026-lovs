"""Public accountability rows for calibration Blocks 5, 6 and 7, and the 2026-06-04 block.

The public calibration record (data/public_calibration_commitments.json) never
carries a model probability. Each row states the question, the registered tier or
threshold, which way the registered forecast leans, and how the pin resolves.

These rows are derived from the pinned ledgers, never written by hand:
tests/test_public_register.py re-derives them and fails on any difference, so a
reworded question or a changed threshold cannot reach the public record without
also changing the ledger it came from.

The three blocks were pinned on 2026-09-01 in a local commit and first published on
2026-09-17. Every row carries ``first_published_at`` and says so in its notes: the
pin date is when the forecast was made, and the publication date is the earliest
date anyone outside can verify it.

The 2026-06-04 corridor block (four pins to yei-ssd and kisangani-cod) was pinned on
2026-06-04, first published on 2026-06-12 and resolved in the corridor ledger, but it
entered this record only on 2026-09-26. Its rows (june_block_rows) take their outcome
from the ledger point, never from a typed value, and carry no registered side, as the
Blocks 1-3 corridor rows carry none.

Blocks 8, 9 and 10 (pinned 2026-10-04, resolving 2026-11-01) take ledger ids from 092
(october_block_rows). Blocks 8 and 9 price every question twice, once by the incumbent
and once by a challenger; both rows are public, and each says which method made it and
that a challenger row is a comparison, not the programme's forecast of record.

Block 11 (international spread, pinned 2026-10-07, resolving 2026-11-04) takes ledger
ids from 225 (international_block_rows), on the same pattern: each hazard question is
public twice, once per method, and the rows resolve from the reviewed registry.

Blocks 12 and 13 (pinned 2026-11-12) take ledger ids from 234 (november_block_rows):
Block 12 repeats Block 11's international questions with its own country sets, and
Block 13 is the second paired test of the 28-day drift method on the cumulative series,
now priced as the provisional forecaster of record with the level bootstrap beside it.

Blocks 14 and 15 (pinned 2026-11-18) take ledger ids from 280 (block14_15_rows): Block 14
is a second paired test of Block 9's comparison on the fluctuating series, and Block 15
carries Block 10's low-count and feed questions forward, on the same pattern as Blocks 9
and 10.

Blocks 16 and 17 (pinned 2026-12-17) take ledger ids from 353 (block16_17_rows): Block 16
repeats Block 13 with the drift method as the permanent forecaster of record for cumulative
series and the level bootstrap beside it, and Block 17 repeats Block 14's comparison on the
five of its metrics that are neither withheld nor changed in basis beyond what their
questions name.
"""
from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path
from typing import Any, Mapping

from lovs.forecast import pins_block11, pins_block12, pins_block13, pins_block14, pins_block16, pins_block8
from lovs.forecast_scoring import brier_score

REPO_ROOT = Path(__file__).resolve().parents[2]
CORRIDOR_LEDGER = REPO_ROOT / "data" / "calibration-ledger.json"
OPERATIONAL_LEDGER = REPO_ROOT / "data" / "operational-calibration-ledger.json"
RESOLUTION_EVIDENCE = REPO_ROOT / "data" / "calibration-resolution-evidence.json"
# Named as a repository path in public rows, as the operational series is.
INTERNATIONAL_EVENTS = "data/international-events.json"

CORRIDOR_BLOCK_ID = "calibration-block:bdbv-uga-cod-2026:2026-09-01"
OPERATIONAL_BLOCK_ID = "operational-block:bdbv-uga-cod-2026:2026-09-01"
STRUCTURAL_BLOCK_ID = "operational-block:bdbv-uga-cod-2026:2026-09-01:structural"

FIRST_LEDGER_NUMBER = 57
FIRST_PUBLISHED_AT = "2026-09-17"
PUBLICATION_NOTE = (
    "Pinned 2026-09-01 in a local commit and first published 2026-09-17 "
    "(ArcedeDev/bdbv-2026-lovs 6d710d5). The verifiable public pre-registration "
    "date is 2026-09-17."
)
CORRIDOR_RESOLUTION_POLICY = (
    "Resolve from public MOH, WHO, Africa CDC, CDC, ECDC, INRB, or other cited public "
    "authority reporting whose evidence covers the window through the resolution date. "
    "Evidence that stops short of the resolution date leaves the pin open; silence "
    "never resolves a pin NO."
)
OPERATIONAL_RESOLUTION_POLICY = (
    "Resolve from INSP/INRB situation reports for the DRC outbreak, read by data day. "
    "A series that stops short of the resolution date leaves the pin open; a missing "
    "report never resolves a pin NO."
)

# Block ids and dates come from the generator, so the register cannot drift from it.
TRAJECTORY_BLOCK_ID = pins_block8.BLOCK8_ID
RESPONSE_BLOCK_ID = pins_block8.BLOCK9_ID
LOWCOUNT_FEED_BLOCK_ID = pins_block8.BLOCK10_ID
OCTOBER_BLOCK_IDS = (TRAJECTORY_BLOCK_ID, RESPONSE_BLOCK_ID, LOWCOUNT_FEED_BLOCK_ID)
OCTOBER_FIRST_LEDGER_NUMBER = 92
OCTOBER_FIRST_PUBLISHED_AT = "2026-10-04"
INTERNATIONAL_BLOCK_ID = pins_block11.BLOCK11_ID
INTERNATIONAL_FIRST_LEDGER_NUMBER = 225
INTERNATIONAL_FIRST_PUBLISHED_AT = "2026-10-07"
BLOCK12_ID = pins_block12.BLOCK12_ID
BLOCK13_ID = pins_block13.BLOCK13_ID
NOVEMBER_BLOCK_IDS = (BLOCK12_ID, BLOCK13_ID)
NOVEMBER_FIRST_LEDGER_NUMBER = 234
NOVEMBER_FIRST_PUBLISHED_AT = "2026-11-12"
BLOCK14_ID = pins_block14.BLOCK14_ID
BLOCK15_ID = pins_block14.BLOCK15_ID
BLOCK14_15_IDS = (BLOCK14_ID, BLOCK15_ID)
BLOCK14_FIRST_LEDGER_NUMBER = 280
BLOCK14_FIRST_PUBLISHED_AT = "2026-11-18"
BLOCK16_ID = pins_block16.BLOCK16_ID
BLOCK17_ID = pins_block16.BLOCK17_ID
BLOCK16_17_IDS = (BLOCK16_ID, BLOCK17_ID)
BLOCK16_FIRST_LEDGER_NUMBER = 353
BLOCK16_FIRST_PUBLISHED_AT = "2026-12-17"

_AXIS_BY_BLOCK = {
    OPERATIONAL_BLOCK_ID: "operational", STRUCTURAL_BLOCK_ID: "structural",
    TRAJECTORY_BLOCK_ID: "intensity", RESPONSE_BLOCK_ID: "operational",
    LOWCOUNT_FEED_BLOCK_ID: "structural", INTERNATIONAL_BLOCK_ID: "international",
    BLOCK12_ID: "international", BLOCK13_ID: "intensity",
    BLOCK14_ID: "operational", BLOCK15_ID: "structural",
    BLOCK16_ID: "intensity", BLOCK17_ID: "operational",
}
_PIN_PREFIX_BY_BLOCK = {
    OPERATIONAL_BLOCK_ID: "OP6", STRUCTURAL_BLOCK_ID: "ST7",
    TRAJECTORY_BLOCK_ID: "TR8", RESPONSE_BLOCK_ID: "RS9", LOWCOUNT_FEED_BLOCK_ID: "LF10",
    INTERNATIONAL_BLOCK_ID: "IN11", BLOCK12_ID: "IN12", BLOCK13_ID: "TR13",
    BLOCK14_ID: "RS14", BLOCK15_ID: "LF15",
    BLOCK16_ID: "TR16", BLOCK17_ID: "RS17",
}


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _block(ledger: Mapping[str, Any], block_id: str) -> Mapping[str, Any]:
    # Exactly one: a second copy of a block would let these rows and the block-hash
    # gate read different blocks under one id.
    matches = [block for block in ledger["blocks"] if block["block_id"] == block_id]
    if len(matches) != 1:
        raise ValueError(f"the ledger carries {len(matches)} blocks with id {block_id}; expected exactly one")
    return matches[0]


def _target_names() -> dict[str, Any]:
    """One published place name per target zone, from the feed entries that state one.

    Entries for one target that state different names are an error, so list order can
    never choose the name a public question prints. An entry without a name is skipped.
    """
    names: dict[str, Any] = {}
    for entry in _load(RESOLUTION_EVIDENCE)["evidence"]:
        name = entry.get("target_name")
        if name is None:
            continue
        if names.setdefault(entry["target_zone"], name) != name:
            raise ValueError(f"feed entries for {entry['target_zone']} disagree on target_name")
    return names


def lean(probability: float) -> str:
    """Direction of a registered forecast, without the number."""
    if probability > 0.55:
        return "leans YES"
    if probability < 0.45:
        return "leans NO"
    return "is close to even"


def _forecast_type(pin: Mapping[str, Any]) -> str:
    shape = pin["shape"]
    if shape in ("ends_below", "ends_above"):
        return "operational_level_threshold"
    if shape == "ever_above":
        return "operational_excursion_threshold"
    if shape == "sustained7_below":
        return "operational_sustained_threshold"
    rule = (pin.get("resolution_rule") or {}).get("rule")
    if rule in ("arrivals_at_least", "no_silence_longer_than"):
        return "reporting_cadence_commitment"
    return "operational_event_occurrence"


def _tier(pin: Mapping[str, Any]) -> str:
    shape, threshold = pin["shape"], pin["threshold"]
    rule = pin.get("resolution_rule") or {}
    if shape == "ends_below":
        return f"threshold:<={threshold:g}"
    if shape == "ends_above":
        return f"threshold:>={threshold:g}"
    if shape == "ever_above":
        return f"threshold:any>={threshold:g}"
    if shape == "sustained7_below":
        return f"sustained7:<={threshold:g}"
    if rule.get("rule") == "any_day_at_or_below":
        return f"event:any_day<={rule['value']}"
    if rule.get("rule") == "arrivals_at_least":
        return f"threshold:>={rule['count']}_reports"
    if rule.get("rule") == "no_silence_longer_than":
        return f"cadence:no_gap_over_{rule['days']}d"
    raise ValueError(f"no public tier for {pin['pin_id']}")


def _baseline(pin: Mapping[str, Any]) -> str:
    value, day = pin.get("last_observed_value"), pin.get("last_observed_date")
    rule = (pin.get("resolution_rule") or {}).get("rule")
    if value is None or not day:
        return f"frozen extract, last data day {day or '2026-08-28'}"
    if rule in ("arrivals_at_least", "no_silence_longer_than"):
        return f"{value:g} reports arrived in the 30 days to {day}"
    return f"{value:g} on {day} (last observation in the frozen extract)"


# The ledger's selection notes quote earlier blocks' probabilities ("resolved NO in
# Block 1 at p=0.375"). The public record carries no probability, so they are cut.
_PROBABILITY_PHRASE = re.compile(r"\s*at p=\d*\.\d+(?:\s*and\s*\d*\.\d+)?")


def _public_note(text: str) -> str:
    return _PROBABILITY_PHRASE.sub("", text).strip()


def _public_pin_id(block_id: str, pin: Mapping[str, Any]) -> str:
    return f"{_PIN_PREFIX_BY_BLOCK[block_id]}-{pin['pin_id'].split(':')[-1]}"


def evidence_grace_days_by_pin_id() -> dict[str, int]:
    """The evidence grace each operational block registers, keyed by public pin id.

    A block that registers no ``evidence_grace_days`` has none, as the resolver reads it
    (lovs/forecast/opsresolver.py). Corridor rows carry no pin id, and the corridor
    ledger registers no grace.
    """
    operational = _load(OPERATIONAL_LEDGER)
    grace: dict[str, int] = {}
    for block_id in _PIN_PREFIX_BY_BLOCK:
        block = _block(operational, block_id)
        days = int((block.get("registration") or {}).get("evidence_grace_days", 0))
        for pin in block["points"]:
            pin_id = _public_pin_id(block_id, pin)
            if pin_id in grace:
                raise ValueError(f"two operational pins share the public pin id {pin_id}")
            grace[pin_id] = days
    return grace


def _ledger_points() -> list[tuple[str, str, Mapping[str, Any], Mapping[str, Any]]]:
    """``(ledger_id, block_id, block, point)`` for every Blocks 5-7 pin, in ledger-id order.

    The one place the public ledger ids are assigned: the six corridor points sorted by
    target, then the operational and the structural pins in ledger order.
    """
    corridor = _block(_load(CORRIDOR_LEDGER), CORRIDOR_BLOCK_ID)
    operational = _load(OPERATIONAL_LEDGER)
    ordered = [
        (CORRIDOR_BLOCK_ID, corridor, point)
        for point in sorted(corridor["points"], key=lambda p: p["target"])
    ]
    for block_id in (OPERATIONAL_BLOCK_ID, STRUCTURAL_BLOCK_ID):
        block = _block(operational, block_id)
        ordered.extend((block_id, block, pin) for pin in block["points"])
    return [
        (f"bdbv-2026-cal-{FIRST_LEDGER_NUMBER + offset:03d}", block_id, block, point)
        for offset, (block_id, block, point) in enumerate(ordered)
    ]


def _resolution_fields(block: Mapping[str, Any], point: Mapping[str, Any]) -> dict[str, Any]:
    """A resolved pin's public outcome, taken from its ledger point; nothing for an open pin.

    As for the June block, the row carries the outcome and where it was read from, never
    the probability or a score.
    """
    if "outcome" not in point:
        return {}
    window = f"between {block['pinned_at']} and {block['resolves_at'][:10]}"
    reports: list[str] = []
    if "outcome_series" in point:
        source = point["outcome_series"]
        note = (f"Resolved {_OUTCOME_VALUE[point['outcome']].upper()} from {source}, the reviewed SitRep "
                f"series through the resolution date, read as of {point['resolved_as_of']}.")
    elif "outcome_reports" in point:
        # An international event pin: the registry is the source, and the qualifying
        # reports (none for a NO) are named so a reader can open each one.
        source, reports = INTERNATIONAL_EVENTS, list(point["outcome_reports"])
        found = (f"qualifying report {', '.join(reports)}" if reports else
                 "no qualifying report in the window or its evidence grace")
        note = (f"Resolved {_OUTCOME_VALUE[point['outcome']].upper()} from {source}: {found}, read as of "
                f"{point['resolved_as_of']} after the coverage review made {point['coverage_reviewed_at']}, "
                "which names its sources.")
        if point.get("resolution_basis"):
            # An outcome that rests on a ruling rather than an authority statement says so
            # in the row itself, not only in the registry.
            note = f"{note} {point['resolution_basis']}"
    else:
        evidence = point["outcome_evidence"]
        source = evidence["source_id"]
        if point["outcome"] == 1:
            note = (f"A laboratory-confirmed BDBV case was confirmed in {point['target']} on "
                    f"{evidence['first_in_window_confirmation_date']}, {window}.")
        else:
            note = f"No laboratory-confirmed BDBV case was confirmed in {point['target']} {window}."
    return {
        "resolution_evidence_source_ids": [source, *reports],
        "resolution_note": note,
        "resolved_value": _OUTCOME_VALUE[point["outcome"]],
        "status": "resolved",
    }


def _corridor_row(
    ledger_id: str, block: Mapping[str, Any], point: Mapping[str, Any], names: Mapping[str, Any]
) -> dict[str, Any]:
    target = point["target"]
    place = names.get(target) or target
    return {
        "control_role": point["control_role"],
        "first_published_at": FIRST_PUBLISHED_AT,
        "forecast_type": "corridor_watch_commitment",
        "geography_class": point["geography_class"],
        "horizon_days": block["horizon_days"],
        "ledger_id": ledger_id,
        "notes": f"{_public_note(point['selection_role'])} {PUBLICATION_NOTE}",
        "outbreak_id": "bdbv-uga-cod-2026",
        "public_question": (
            f"Within the 30-day window (pinned 2026-09-01, resolving 2026-10-01), does "
            f"{place} record a new laboratory-confirmed BDBV case confirmed on or after "
            f"2026-09-01, on the corridor from {point['source'].title()}? Imported and "
            f"travel-linked cases confirmed there count; confirmations dated before "
            f"2026-09-01 do not. This is a falsification test, not a forecast: the "
            f"corridor model's hazard for this target had saturated at effective "
            f"certainty when pinned, so the registered forecast leans YES and a single "
            f"NO falsifies it."
        ),
        "public_value_or_tier": point["risk_tier"],
        "registered_at": block["pinned_at"],
        "registration_baseline": "no confirmation in the target dated on or after 2026-09-01",
        "resolution_date": block["resolves_at"][:10],
        "resolution_source_policy": CORRIDOR_RESOLUTION_POLICY,
        "resolved_value": "",
        "score_after_resolution": "",
        "source_geography": point["source"],
        "status": "open",
        "target_geography": target,
        **_resolution_fields(block, point),
    }


def _operational_row(
    ledger_id: str, block_id: str, block: Mapping[str, Any], pin: Mapping[str, Any]
) -> dict[str, Any]:
    province = "nord-kivu-cod" if pin["metric"] == "nordkivu_isolation" else "cod"
    if pin.get("bias_test"):
        role = "low_band_bias_test"
    elif block_id == STRUCTURAL_BLOCK_ID:
        role = "structural_method_comparison"
    else:
        role = "operational_capacity"
    return {
        "control_role": role,
        "first_published_at": FIRST_PUBLISHED_AT,
        "forecast_type": _forecast_type(pin),
        "geography_class": "in_country",
        "horizon_days": pin["horizon_days"],
        "ledger_id": ledger_id,
        "notes": (
            f"{'Low-band bias test: one of four pins registered to measure whether low forecasts come in more often than priced. ' if pin.get('bias_test') else ''}"
            f"{PUBLICATION_NOTE}"
        ),
        "outbreak_id": "bdbv-uga-cod-2026",
        "pin_id": _public_pin_id(block_id, pin),
        "public_question": f"{pin['public_question']} The registered forecast {lean(pin['probability'])}.",
        "public_value_or_tier": _tier(pin),
        "registered_at": block["pinned_at"],
        "registration_baseline": _baseline(pin),
        "resolution_date": block["resolves_at"][:10],
        "resolution_source_policy": OPERATIONAL_RESOLUTION_POLICY,
        "resolved_value": "",
        "score_after_resolution": "",
        "source_geography": "",
        "status": "open",
        "target_geography": province,
        **_resolution_fields(block, pin),
    }


def public_rows() -> list[dict[str, Any]]:
    """The 31 public rows for Blocks 5, 6 and 7, in ledger-id order."""
    names = _target_names()
    return [
        _corridor_row(ledger_id, block, point, names)
        if block_id == CORRIDOR_BLOCK_ID
        else _operational_row(ledger_id, block_id, block, point)
        for ledger_id, block_id, block, point in _ledger_points()
    ]


JUNE_BLOCK_ID = "calibration-block:bdbv-uga-cod-2026:2026-06-04"
JUNE_FIRST_LEDGER_NUMBER = 88
JUNE_FIRST_PUBLISHED_AT = "2026-06-12"
JUNE_PUBLICATION_NOTE = (
    "Pinned 2026-06-04 and first published in this repository 2026-06-12: commit 571ab58 of "
    "ArcedeDev/bdbv-2026-lovs carries this pin in its brief and corridor ledger, and the "
    "GitHub activity log records its first push at 2026-06-12T22:20:12Z, when branch "
    "bdbv-sitrep25-build was created at 770327d (the branch stands restored at 4e489e7). "
    "arcede.com showed the pin earlier, but that site's source is not public. GitHub "
    "shows no public history of a repository's visibility, so that push is the public "
    "record a reader can check. The pin entered this record on 2026-09-26."
)
_OUTCOME_VALUE = {1: "yes", 0: "no"}
_ISO_DAY = re.compile(r"\d{4}-\d{2}-\d{2}")


def _iso_day(text: str) -> dt.date | None:
    if not _ISO_DAY.fullmatch(text):
        return None
    try:
        return dt.date.fromisoformat(text)
    except ValueError:
        return None


def _corridor_record(ledger: Mapping[str, Any], day: str, *, before_corrections: bool) -> tuple[int, int, float]:
    """``(YES, NO, mean Brier)`` over the corridor blocks whose window closed by ``day``.

    Each point counts the outcome it carried on ``day``: after the corrections dated
    ``day``, or before them with ``before_corrections``, read from its
    superseded_outcomes, so a later correction cannot move the figures. Blocks that
    resolve after ``day`` are left out, so later resolutions cannot move them either.
    Each Brier is rounded to six places before averaging, as calibration_resolver.py does.
    """
    outcomes: list[int] = []
    scores: list[float] = []
    for block in ledger["blocks"]:
        if block.get("status") != "active" or block["resolves_at"][:10] > day:
            continue
        for point in block["points"]:
            if "outcome" not in point:
                continue
            history = point.get("superseded_outcomes", [])
            if before_corrections:
                outcome = next((e["outcome"] for e in history if e["superseded_at"] >= day), point["outcome"])
            else:
                outcome = next((e["outcome"] for e in history if e["superseded_at"] > day), point["outcome"])
            lo, hi = point["risk_adj_50"]
            outcomes.append(outcome)
            scores.append(round(brier_score((lo + hi) / 2.0, outcome), 6))
    return outcomes.count(1), outcomes.count(0), round(sum(scores) / len(scores), 6)


def _june_resolution_note(
    ledger: Mapping[str, Any], block: Mapping[str, Any], point: Mapping[str, Any], entry: Mapping[str, Any]
) -> str:
    target = point["target"]
    window = f"between {block['pinned_at']} and {block['resolves_at'][:10]}"
    evidence = point["outcome_evidence"]
    if point["outcome"] == 1:
        note = (
            f"A laboratory-confirmed BDBV case was confirmed in {target} on "
            f"{evidence['first_in_window_confirmation_date']}, {window}."
        )
    else:
        note = f"No laboratory-confirmed BDBV case was attributed to {target} {window}."
        if entry.get("first_zone_count_date"):
            first_count = entry["first_zone_count_date"]
            if not isinstance(first_count, str) or _iso_day(first_count) is None:
                raise ValueError(f"{entry['source_id']}: first_zone_count_date {first_count!r} is not an ISO date")
            note += (
                f" The DRC Ministry of Health first counts a case in its health zones on "
                f"{first_count} (the data date of the first promoted SitRep that does), "
                f"after the window."
            )
    if entry.get("counter_reading"):
        # The strongest reading against the outcome travels with it, above all when a
        # correction favours the model.
        note += f" The reading against this outcome: {entry['counter_reading']}"
    for earlier in point.get("superseded_outcomes", []):
        day = earlier["superseded_at"]
        yes0, no0, brier0 = _corridor_record(ledger, day, before_corrections=True)
        yes1, no1, brier1 = _corridor_record(ledger, day, before_corrections=False)
        movement = "lowers" if brier1 < brier0 else "raises"
        direction = "in the model's favour" if brier1 < brier0 else "against the model"
        note += (
            f" Corrected on {day} from {_OUTCOME_VALUE[earlier['outcome']].upper()} to "
            f"{_OUTCOME_VALUE[point['outcome']].upper()} by a dated review "
            f"({earlier['superseded_by']}); the earlier outcome and its evidence "
            f"({earlier['outcome_evidence']['source_id']}) stay on the ledger point. The "
            f"correction moves the corridor record from {yes0} YES / {no0} NO to {yes1} YES / "
            f"{no1} NO and {movement} its mean Brier score, {direction}; the rule for the "
            f"target, not the score, decides the outcome. The amendment in "
            f"data/calibration-ledger.pinned-block-hashes.json gives the figures."
        )
    return note


def june_block_rows() -> list[dict[str, Any]]:
    """The four public rows for the 2026-06-04 corridor block, in ledger order.

    Every value comes from the corridor ledger's block and point, or from the evidence
    entry the point's outcome cites. No probability and no pin_id reach the row (the
    commitment carry-forward skips rows without a pin_id, as it skips Blocks 1-3).
    """
    ledger = _load(CORRIDOR_LEDGER)
    block = _block(ledger, JUNE_BLOCK_ID)
    feed = {(e["target_zone"], e["source_id"]): e for e in _load(RESOLUTION_EVIDENCE)["evidence"]}
    rows = []
    for offset, point in enumerate(block["points"]):
        entry = feed[(point["target"], point["outcome_evidence"]["source_id"])]
        rows.append(
            {
                "control_role": point["control_role"],
                "first_published_at": JUNE_FIRST_PUBLISHED_AT,
                "forecast_type": "corridor_watch_commitment",
                "geography_class": point["geography_class"],
                "horizon_days": block["horizon_days"],
                "ledger_id": f"bdbv-2026-cal-{JUNE_FIRST_LEDGER_NUMBER + offset:03d}",
                "notes": f"{_public_note(point['selection_role']).rstrip('.')}. {JUNE_PUBLICATION_NOTE}",
                "outbreak_id": "bdbv-uga-cod-2026",
                "public_question": (
                    f"Does at least one new laboratory-confirmed BDBV case appear in "
                    f"{point['target']} between {block['pinned_at']} and {block['resolves_at'][:10]}, given "
                    f"continued reporting from {point['source']}? This restates the "
                    f"calibration point the brief published on {JUNE_FIRST_PUBLISHED_AT}, "
                    f"without its probability range."
                ),
                "public_value_or_tier": point["risk_tier"],
                "registered_at": block["pinned_at"],
                "resolution_date": block["resolves_at"][:10],
                "resolution_evidence_source_ids": [entry["source_id"], *entry.get("source_ids", [])],
                "resolution_note": _june_resolution_note(ledger, block, point, entry),
                "resolution_source_policy": CORRIDOR_RESOLUTION_POLICY,
                "resolved_value": _OUTCOME_VALUE[point["outcome"]],
                "score_after_resolution": "",
                "source_geography": point["source"],
                "status": "resolved",
                "target_geography": point["target"],
            }
        )
    return rows


def axis_by_pin() -> dict[str, str]:
    """Registered forecast axis for each Blocks 6 to 17 public pin id."""
    ledger = _load(OPERATIONAL_LEDGER)
    return {
        _public_pin_id(block_id, pin): _AXIS_BY_BLOCK[block_id]
        for block_id in (OPERATIONAL_BLOCK_ID, STRUCTURAL_BLOCK_ID, *OCTOBER_BLOCK_IDS,
                         INTERNATIONAL_BLOCK_ID, *NOVEMBER_BLOCK_IDS, *BLOCK14_15_IDS, *BLOCK16_17_IDS)
        for pin in _block(ledger, block_id)["points"]
    }


def lean_by_ledger_id() -> dict[str, tuple[str, str, str]]:
    """``ledger_id -> (identity field, identity value, registered lean)`` for Blocks 5-17.

    The lean is the phrase the public question registered ("leans YES", "leans NO" or
    "is close to even"), from the same ``lean()`` call that wrote it, so a reader of the
    question and a reader of lovs/forecast/registered_side.py see one registration. No
    probability leaves this module. The identity is the public row field that names the
    pin at that ledger id (``pin_id`` for Blocks 6 and 7; ``target_geography`` for
    Block 5, whose rows carry no pin id), so a caller can refuse a row that does not
    match. A Block 5 corridor point leans on its risk_adj_50 interval midpoint, the
    point probability the resolver uses (calibration_resolver.midpoint); its public
    question states that lean in fixed words.
    """
    out: dict[str, tuple[str, str, str]] = {}
    for ledger_id, block_id, _block_doc, point in (
            _ledger_points() + _october_points() + _international_points() + _november_points()
            + _block14_15_points() + _block16_17_points()):
        if block_id == CORRIDOR_BLOCK_ID:
            lo, hi = point["risk_adj_50"]
            out[ledger_id] = ("target_geography", point["target"], lean((lo + hi) / 2.0))
        else:
            out[ledger_id] = ("pin_id", _public_pin_id(block_id, point), lean(point["probability"]))
    return out


# --- Blocks 8, 9 and 10 ---------------------------------------------------------

OCTOBER_WINDOW_OPENS = pins_block8.WINDOW_OPENS
OCTOBER_PUBLICATION_NOTE = (
    f"Pinned {pins_block8.PINNED_AT} and first published {OCTOBER_FIRST_PUBLISHED_AT} in "
    "ArcedeDev/bdbv-2026-lovs. Priced from SitRep data through 2026-10-01; questions about a "
    f"path, an event or the feed count only data days from {OCTOBER_WINDOW_OPENS}."
)
_METHOD_PHRASE = {
    "level_bootstrap": ("Priced by the incumbent level bootstrap, the programme's forecaster "
                        "of record."),
    "drift_bootstrap_28d": ("Priced by the 28-day drift challenger, a comparison method beside "
                            "the incumbent, not the programme's forecast of record."),
    "recent_levels_21d": ("Priced by the 21-day levels challenger, a comparison method beside "
                          "the incumbent, not the programme's forecast of record."),
    "termination_bootstrap": "Priced by the termination bootstrap, the forecaster of record.",
    "gap_bootstrap": "Priced by the gap bootstrap over SitRep arrival intervals, the forecaster of record.",
}
_OCTOBER_ROLE = {
    "incumbent": "method_comparison_incumbent",
    "challenger": "method_comparison_challenger",
}


def _october_points() -> list[tuple[str, str, Mapping[str, Any], Mapping[str, Any]]]:
    """Blocks 8, 9 and 10 in ledger order, numbered from 092."""
    ledger = _load(OPERATIONAL_LEDGER)
    rows = []
    for block_id in OCTOBER_BLOCK_IDS:
        block = _block(ledger, block_id)
        rows.extend((block_id, block, point) for point in block["points"])
    return [
        (f"bdbv-2026-cal-{OCTOBER_FIRST_LEDGER_NUMBER + offset:03d}", block_id, block, point)
        for offset, (block_id, block, point) in enumerate(rows)
    ]


def _october_role(block_id: str, pin: Mapping[str, Any]) -> str:
    if pin["role"] in _OCTOBER_ROLE:
        return _OCTOBER_ROLE[pin["role"]]
    if pin["method"] == "termination_bootstrap":
        return "low_count_falsification_test"
    return "feed_continuity"


def october_block_rows() -> list[dict[str, Any]]:
    """The public rows for Blocks 8, 9 and 10, in ledger-id order, with no probability."""
    out = []
    for ledger_id, block_id, block, pin in _october_points():
        province = "nord-kivu-cod" if pin["metric"] == "nordkivu_isolation" else "cod"
        out.append({
            "control_role": _october_role(block_id, pin),
            "first_published_at": OCTOBER_FIRST_PUBLISHED_AT,
            "forecast_type": _forecast_type(pin),
            "geography_class": "in_country",
            "horizon_days": pin["horizon_days"],
            "ledger_id": ledger_id,
            "notes": f"{_METHOD_PHRASE[pin['method']]} {OCTOBER_PUBLICATION_NOTE}",
            "outbreak_id": "bdbv-uga-cod-2026",
            "pin_id": _public_pin_id(block_id, pin),
            "public_question": (
                f"{pin['public_question']} The "
                f"{'challenger' + chr(39) + 's ' if pin['role'] == 'challenger' else ''}registered "
                f"forecast {lean(pin['probability'])}."),
            "public_value_or_tier": _tier(pin),
            "registered_at": block["pinned_at"],
            "registration_baseline": _baseline(pin),
            "resolution_date": block["resolves_at"][:10],
            "resolution_source_policy": OPERATIONAL_RESOLUTION_POLICY,
            "resolved_value": "",
            "score_after_resolution": "",
            "source_geography": "",
            "status": "open",
            "target_geography": province,
            **_resolution_fields(block, pin),
        })
    return out


def _append_rows(rows: list[dict[str, Any]], path: Path) -> int:
    """Append derived rows to the public record; refuses to rewrite any existing row."""
    record = _load(path)
    have = {row["ledger_id"] for row in record["commitments"]}
    clash = sorted(have & {row["ledger_id"] for row in rows})
    if clash:
        raise ValueError(f"public record already holds {clash[:3]}; rows are appended once")
    record["commitments"].extend(rows)
    path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    return len(rows)


def append_october_rows(path: Path = REPO_ROOT / "data" / "public_calibration_commitments.json") -> int:
    """Append the Blocks 8-10 rows to the public record once."""
    return _append_rows(october_block_rows(), path)


# --- Block 11: international spread ------------------------------------------------

INTERNATIONAL_RESOLUTION_POLICY = (
    "Resolve from WHO (Disease Outbreak News, regional office releases, Director-General "
    "statements), ECDC, US CDC, Africa CDC or the ministry of health or national public health "
    "agency of the reporting country, recorded in data/international-events.json. A report that "
    "would satisfy the question counts when it is first published within the window, or within "
    f"{pins_block11.EVIDENCE_GRACE_DAYS} days after it for a confirmation dated in the window. "
    "The question is void if such a report outside the frozen substrate was published before the "
    "window, or if such a report published by the end of the grace states a confirmation date "
    "before the window. No pin is scored without a recorded coverage review, naming its sources, "
    "made after the grace closes and covering it; silence never resolves a pin NO."
)
INTERNATIONAL_NESTED_NOTE = (
    "The three new-country questions share one hazard and are nested (a new neighbour or a new "
    "non-neighbour is also a new country), so they are not independent forecasts."
)
INTERNATIONAL_PUBLICATION_NOTE = (
    f"Pinned {pins_block11.PINNED_AT} and first published {INTERNATIONAL_FIRST_PUBLISHED_AT} in "
    f"ArcedeDev/bdbv-2026-lovs. Priced from reports through {pins_block11.SOURCE_CUTOFF}; only "
    f"reports first published from {pins_block11.WINDOW_OPENS} count."
)
_INTERNATIONAL_METHOD_PHRASE = {
    pins_block11.RECENT: ("Priced by the recent-hazard method (the last 13 weekly periods), the "
                          "forecaster of record for this block."),
    pins_block11.STATIONARY: ("Priced by the stationary-hazard method (every weekly period since "
                              "the outbreak was declared), a comparison method beside the recent "
                              "method, not the programme's forecast of record."),
    pins_block11.REFERENCE_METHOD: ("Priced from a documented reference class of travel-related "
                                    "importations into countries without ongoing transmission, the "
                                    "forecaster of record."),
}
_INTERNATIONAL_TARGET = {
    "block11:new-country": ("multi_country", "new_country"),
    "block11:new-neighbour": ("multi_country", "new_drc_land_neighbour"),
    "block11:new-non-neighbour": ("multi_country", "new_non_neighbour_country"),
    "block11:uganda-case": ("cross_border", "uga"),
    "block11:kenya-further-case": ("international", "ken"),
}


def _international_points() -> list[tuple[str, str, Mapping[str, Any], Mapping[str, Any]]]:
    """Block 11 in ledger order, numbered from 225."""
    block = _block(_load(OPERATIONAL_LEDGER), INTERNATIONAL_BLOCK_ID)
    return [
        (f"bdbv-2026-cal-{INTERNATIONAL_FIRST_LEDGER_NUMBER + offset:03d}", INTERNATIONAL_BLOCK_ID, block, point)
        for offset, point in enumerate(block["points"])
    ]


def _international_baseline(pin: Mapping[str, Any]) -> str:
    if pin["question_id"] == "block11:uganda-case":
        return "Uganda: 20 confirmed, unchanged since 2026-06-21"
    if pin["question_id"] == "block11:kenya-further-case":
        return "Kenya: 1 confirmed (imported), reported 2026-10-06"
    names = pins_block11.COUNTRY_NAMES
    affected = ", ".join(names[c] for c in pins_block11.BASELINE_COUNTRIES)
    evacuation = ", ".join(names[c] for c in pins_block11.EVACUATION_ONLY)
    return (f"Countries with a confirmed case at registration: {affected} (evacuated patients only, "
            f"not affected here: {evacuation}); latest first detection Kenya, 2026-10-06")


def international_block_rows() -> list[dict[str, Any]]:
    """The public rows for Block 11, in ledger-id order, with no probability."""
    out = []
    for ledger_id, block_id, block, pin in _international_points():
        geography_class, target = _INTERNATIONAL_TARGET[pin["question_id"]]
        role = {"incumbent": "method_comparison_incumbent",
                "challenger": "method_comparison_challenger"}.get(pin["role"], "onward_transmission_test")
        challenger = "challenger" + chr(39) + "s " if pin["role"] == "challenger" else ""
        out.append({
            "control_role": role,
            "first_published_at": INTERNATIONAL_FIRST_PUBLISHED_AT,
            "forecast_type": pin["forecast_type"],
            "geography_class": geography_class,
            "horizon_days": pin["horizon_days"],
            "ledger_id": ledger_id,
            "notes": " ".join(filter(None, (
                _INTERNATIONAL_METHOD_PHRASE[pin["method"]], INTERNATIONAL_PUBLICATION_NOTE,
                INTERNATIONAL_NESTED_NOTE if geography_class == "multi_country" else ""))),
            "outbreak_id": "bdbv-uga-cod-2026",
            "pin_id": _public_pin_id(block_id, pin),
            "public_question": f"{pin['public_question']} The {challenger}registered forecast {lean(pin['probability'])}.",
            "public_value_or_tier": "event:>=1_report",
            "registered_at": block["pinned_at"],
            "registration_baseline": _international_baseline(pin),
            "resolution_date": block["resolves_at"][:10],
            "resolution_source_policy": INTERNATIONAL_RESOLUTION_POLICY,
            "resolved_value": "",
            "score_after_resolution": "",
            "source_geography": "cod",
            "status": "open",
            "target_geography": target,
            **_resolution_fields(block, pin),
        })
    return out


def append_international_rows(path: Path = REPO_ROOT / "data" / "public_calibration_commitments.json") -> int:
    """Append the Block 11 rows to the public record once."""
    return _append_rows(international_block_rows(), path)


# --- Blocks 12 and 13 -------------------------------------------------------------

_BLOCK12_PUBLICATION_NOTE = (
    f"Pinned {pins_block12.PINNED_AT} and first published {NOVEMBER_FIRST_PUBLISHED_AT} in "
    f"ArcedeDev/bdbv-2026-lovs. Priced from reports through {pins_block12.SOURCE_CUTOFF}; only "
    f"reports first published from {pins_block12.WINDOW_OPENS} count. The second block of the monthly "
    "international series Block 11 began, priced by the same two methods."
)
_BLOCK12_TARGET = {
    "block12:new-country": ("multi_country", "new_country"),
    "block12:new-neighbour": ("multi_country", "new_drc_land_neighbour"),
    "block12:new-non-neighbour": ("multi_country", "new_non_neighbour_country"),
    "block12:uganda-case": ("cross_border", "uga"),
}
_BLOCK13_PUBLICATION_NOTE = (
    f"Pinned {pins_block13.PINNED_AT} and first published {NOVEMBER_FIRST_PUBLISHED_AT} in "
    f"ArcedeDev/bdbv-2026-lovs. Priced from SitRep data through "
    f"{pins_block13.SOURCE_CUTOFF['data_as_of']}; end-of-window questions read the last data day on or "
    f"before {pins_block13.WINDOW_END.isoformat()}."
)
_BLOCK13_METHOD_PHRASE = {
    pins_block13.DRIFT: ("Priced by the 28-day drift method, the provisional forecaster of record for "
                         "cumulative series since Block 8."),
    pins_block13.LEVEL: ("Priced by the level bootstrap over whole-history changes, the forecaster of "
                         "record before Block 8 and now a comparison method beside the provisional "
                         "record, not the programme's forecast of record."),
}


def _november_points() -> list[tuple[str, str, Mapping[str, Any], Mapping[str, Any]]]:
    """Blocks 12 and 13 in ledger order, numbered from 234."""
    ledger = _load(OPERATIONAL_LEDGER)
    rows = []
    for block_id in NOVEMBER_BLOCK_IDS:
        block = _block(ledger, block_id)
        rows.extend((block_id, block, point) for point in block["points"])
    return [
        (f"bdbv-2026-cal-{NOVEMBER_FIRST_LEDGER_NUMBER + offset:03d}", block_id, block, point)
        for offset, (block_id, block, point) in enumerate(rows)
    ]


def _block12_baseline(pin: Mapping[str, Any]) -> str:
    reports = pins_block12.substrate_reports(pins_block11.load_registry())
    if pin["question_id"] == "block12:uganda-case":
        uganda = [r for r in reports if r["country"] == "UGA"][-1]
        return f"Uganda: {uganda['cumulative_confirmed']} confirmed, unchanged since {uganda['reported_on']}"
    names = pins_block12.COUNTRY_NAMES
    latest = [r for r in reports if r["country"] == pins_block12.BASELINE_COUNTRIES[-1]][0]
    affected = ", ".join(names[c] for c in pins_block12.BASELINE_COUNTRIES)
    evacuation = ", ".join(names[c] for c in pins_block12.EVACUATION_ONLY)
    return (f"Countries with a confirmed case at registration: {affected} (evacuated patients only, "
            f"not affected here: {evacuation}); latest first detection "
            f"{names[latest['country']]}, {latest['reported_on']}")


def _challenger_lean(pin: Mapping[str, Any]) -> str:
    challenger = "challenger" + chr(39) + "s " if pin["role"] == "challenger" else ""
    return f"{pin['public_question']} The {challenger}registered forecast {lean(pin['probability'])}."


def _comparison_role(pin: Mapping[str, Any]) -> str:
    return {"incumbent": "method_comparison_incumbent",
            "challenger": "method_comparison_challenger"}[pin["role"]]


def november_block_rows() -> list[dict[str, Any]]:
    """The public rows for Blocks 12 and 13, in ledger-id order, with no probability."""
    out = []
    for ledger_id, block_id, block, pin in _november_points():
        common = {
            "control_role": _comparison_role(pin),
            "first_published_at": NOVEMBER_FIRST_PUBLISHED_AT,
            "horizon_days": pin["horizon_days"],
            "ledger_id": ledger_id,
            "outbreak_id": "bdbv-uga-cod-2026",
            "pin_id": _public_pin_id(block_id, pin),
            "public_question": _challenger_lean(pin),
            "registered_at": block["pinned_at"],
            "resolution_date": block["resolves_at"][:10],
            "resolved_value": "",
            "score_after_resolution": "",
            "status": "open",
        }
        if block_id == BLOCK12_ID:
            geography_class, target = _BLOCK12_TARGET[pin["question_id"]]
            row = {
                **common,
                "forecast_type": pin["forecast_type"],
                "geography_class": geography_class,
                "notes": " ".join(filter(None, (
                    _INTERNATIONAL_METHOD_PHRASE[pin["method"]], _BLOCK12_PUBLICATION_NOTE,
                    INTERNATIONAL_NESTED_NOTE if geography_class == "multi_country" else ""))),
                "public_value_or_tier": "event:>=1_report",
                "registration_baseline": _block12_baseline(pin),
                "resolution_source_policy": INTERNATIONAL_RESOLUTION_POLICY,
                "source_geography": "cod",
                "target_geography": target,
            }
        else:
            row = {
                **common,
                "forecast_type": _forecast_type(pin),
                "geography_class": "in_country",
                "notes": f"{_BLOCK13_METHOD_PHRASE[pin['method']]} {_BLOCK13_PUBLICATION_NOTE}",
                "public_value_or_tier": _tier(pin),
                "registration_baseline": _baseline(pin),
                "resolution_source_policy": OPERATIONAL_RESOLUTION_POLICY,
                "source_geography": "",
                "target_geography": "cod",
            }
        # Field order as in the earlier blocks: the registration fields, then any appended
        # at resolution.
        out.append({**dict(sorted(row.items())), **_resolution_fields(block, pin)})
    return out


def append_november_rows(path: Path = REPO_ROOT / "data" / "public_calibration_commitments.json") -> int:
    """Append the Blocks 12 and 13 rows to the public record once."""
    return _append_rows(november_block_rows(), path)


# --- Blocks 14 and 15 -------------------------------------------------------------

_BLOCK14_PUBLICATION_NOTE = (
    f"Pinned {pins_block14.PINNED_AT} and first published {BLOCK14_FIRST_PUBLISHED_AT} in "
    f"ArcedeDev/bdbv-2026-lovs. Priced from SitRep data through "
    f"{pins_block14.SOURCE_CUTOFF['data_as_of']}; every question reads only data days from "
    f"{pins_block14.WINDOW_OPENS} to {pins_block14.WINDOW_END.isoformat()}."
)


def _block14_15_points() -> list[tuple[str, str, Mapping[str, Any], Mapping[str, Any]]]:
    """Blocks 14 and 15 in ledger order, numbered from 280."""
    ledger = _load(OPERATIONAL_LEDGER)
    rows = []
    for block_id in BLOCK14_15_IDS:
        block = _block(ledger, block_id)
        rows.extend((block_id, block, point) for point in block["points"])
    return [
        (f"bdbv-2026-cal-{BLOCK14_FIRST_LEDGER_NUMBER + offset:03d}", block_id, block, point)
        for offset, (block_id, block, point) in enumerate(rows)
    ]


def block14_15_rows() -> list[dict[str, Any]]:
    """The public rows for Blocks 14 and 15, in ledger-id order, with no probability.

    The same row shape as Blocks 8 to 10: Block 14's two methods keep Block 9's roles and
    method phrases, and Block 15's record rows keep Block 10's.
    """
    out = []
    for ledger_id, block_id, block, pin in _block14_15_points():
        province = "nord-kivu-cod" if pin["metric"] == "nordkivu_isolation" else "cod"
        row = {
            "control_role": _october_role(block_id, pin),
            "first_published_at": BLOCK14_FIRST_PUBLISHED_AT,
            "forecast_type": _forecast_type(pin),
            "geography_class": "in_country",
            "horizon_days": pin["horizon_days"],
            "ledger_id": ledger_id,
            "notes": f"{_METHOD_PHRASE[pin['method']]} {_BLOCK14_PUBLICATION_NOTE}",
            "outbreak_id": "bdbv-uga-cod-2026",
            "pin_id": _public_pin_id(block_id, pin),
            "public_question": _challenger_lean(pin),
            "public_value_or_tier": _tier(pin),
            "registered_at": block["pinned_at"],
            "registration_baseline": _baseline(pin),
            "resolution_date": block["resolves_at"][:10],
            "resolution_source_policy": OPERATIONAL_RESOLUTION_POLICY,
            "resolved_value": "",
            "score_after_resolution": "",
            "source_geography": "",
            "status": "open",
            "target_geography": province,
        }
        out.append({**row, **_resolution_fields(block, pin)})
    return out


def append_block14_15_rows(path: Path = REPO_ROOT / "data" / "public_calibration_commitments.json") -> int:
    """Append the Blocks 14 and 15 rows to the public record once."""
    return _append_rows(block14_15_rows(), path)


# --- Blocks 16 and 17 -------------------------------------------------------------

_BLOCK16_PUBLICATION_NOTE = (
    f"Pinned {pins_block16.PINNED_AT} and first published {BLOCK16_FIRST_PUBLISHED_AT} in "
    f"ArcedeDev/bdbv-2026-lovs. Priced from SitRep data through "
    f"{pins_block16.SOURCE_CUTOFF['data_as_of']}; every question reads only data days from "
    f"{pins_block16.WINDOW_OPENS} to {pins_block16.WINDOW_END.isoformat()}."
)
_BLOCK16_METHOD_PHRASE = {
    pins_block16.DRIFT: ("Priced by the 28-day drift method, the forecaster of record for cumulative "
                         "series, adopted under Block 8's rule and made permanent under Block 13's."),
    pins_block16.LEVEL: ("Priced by the level bootstrap over whole-history changes, a comparison method "
                         "beside the forecaster of record, not the programme's forecast of record."),
}


def _block16_17_points() -> list[tuple[str, str, Mapping[str, Any], Mapping[str, Any]]]:
    """Blocks 16 and 17 in ledger order, numbered from 353."""
    ledger = _load(OPERATIONAL_LEDGER)
    rows = []
    for block_id in BLOCK16_17_IDS:
        block = _block(ledger, block_id)
        rows.extend((block_id, block, point) for point in block["points"])
    return [
        (f"bdbv-2026-cal-{BLOCK16_FIRST_LEDGER_NUMBER + offset:03d}", block_id, block, point)
        for offset, (block_id, block, point) in enumerate(rows)
    ]


def block16_17_rows() -> list[dict[str, Any]]:
    """The public rows for Blocks 16 and 17, in ledger-id order, with no probability.

    The same row shape as Blocks 14 and 15. Block 16's rows say the drift method is the
    forecaster of record; Block 17's keep Block 14's roles and method phrases.
    """
    out = []
    for ledger_id, block_id, block, pin in _block16_17_points():
        province = "nord-kivu-cod" if pin["metric"] == "nordkivu_isolation" else "cod"
        phrase = (_BLOCK16_METHOD_PHRASE if block_id == BLOCK16_ID else _METHOD_PHRASE)[pin["method"]]
        row = {
            "control_role": _comparison_role(pin),
            "first_published_at": BLOCK16_FIRST_PUBLISHED_AT,
            "forecast_type": _forecast_type(pin),
            "geography_class": "in_country",
            "horizon_days": pin["horizon_days"],
            "ledger_id": ledger_id,
            "notes": f"{phrase} {_BLOCK16_PUBLICATION_NOTE}",
            "outbreak_id": "bdbv-uga-cod-2026",
            "pin_id": _public_pin_id(block_id, pin),
            "public_question": _challenger_lean(pin),
            "public_value_or_tier": _tier(pin),
            "registered_at": block["pinned_at"],
            "registration_baseline": _baseline(pin),
            "resolution_date": block["resolves_at"][:10],
            "resolution_source_policy": OPERATIONAL_RESOLUTION_POLICY,
            "resolved_value": "",
            "score_after_resolution": "",
            "source_geography": "",
            "status": "open",
            "target_geography": province,
        }
        out.append({**row, **_resolution_fields(block, pin)})
    return out


def append_block16_17_rows(path: Path = REPO_ROOT / "data" / "public_calibration_commitments.json") -> int:
    """Append the Blocks 16 and 17 rows to the public record once."""
    return _append_rows(block16_17_rows(), path)


if __name__ == "__main__":
    import sys

    if "--block16" in sys.argv:
        print(append_block16_17_rows())
    elif "--block14" in sys.argv:
        print(append_block14_15_rows())
    elif "--november" in sys.argv:
        print(append_november_rows())
    else:
        print(append_international_rows() if "--international" in sys.argv else append_october_rows())


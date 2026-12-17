# SPDX-License-Identifier: Apache-2.0
"""Calibration Blocks 16 and 17, generated from the frozen 2026-12-14 extract.

Block 16 (trajectory) repeats Block 13 on the four cumulative series. Block 13 resolved
on 2026-12-14 and its registered rule made the 28-day drift method's adoption permanent
for cumulative series, so the drift method stays the forecaster of record and the level
bootstrap is priced beside it, at identical thresholds. The threshold rule, steps,
quantile levels, path counts and the 31-day horizon are Block 8's, as in Block 13.

Block 17 (response system) repeats Block 14: Block 9's comparison of the level bootstrap
(incumbent) and the 21-day levels method (challenger), in Block 14's roles, because Block
14, whose window ends on 2026-12-16, has not resolved. It carries five of Block 14's seven
metrics: national lab positivity is not printed from SitRep 206, and from SitRep 207 the
national alert total counts alerts carried over from the day before. Every question names
the value it resolves on.

Block 15's low-count and feed questions are not repeated: they repeat only when a data day
in the month to the cutoff is at or below 30, and none was (low_count_check).

Nothing here is authored. A test regenerates every pin and fails on any difference.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
from pathlib import Path
from typing import Sequence

from lovs.forecast import backtest as bt
from lovs.forecast import opsforecast as of
from lovs.forecast import pins_block8 as p8

REPO = Path(__file__).resolve().parents[2]
LEDGER = REPO / "data" / "operational-calibration-ledger.json"
SUBSTRATE = REPO / "data" / "operational-series-2026-12-14.json"
SUBSTRATE_RELATIVE = "data/operational-series-2026-12-14.json"
SUBSTRATE_SHA256 = "f59cf85be3a60815d4fadf7a8d9e7f74fa2943891c07b029a7f5069678bc259b"
SOURCE_CUTOFF = {"sitrep": "214", "data_as_of": "2026-12-14", "published_at": "2026-12-16"}
# The extract Block 13 resolved from; every one of its rows is unchanged in this substrate.
PREVIOUS_SUBSTRATE = REPO / "data" / "operational-series-2026-12-10.json"

OUTBREAK = p8.OUTBREAK
PINNED_AT = "2026-12-17"
REGISTRATION_DEADLINE_UTC = "2026-12-17T23:59:59Z"
WINDOW_OPENS = "2026-12-18"
RESOLVES_AT = "2027-01-14T23:59:59Z"
WINDOW_END = dt.date(2027, 1, 14)
HORIZON_DAYS = p8.HORIZON_DAYS
LEVELS = p8.LEVELS
PATHS = p8.PATHS
BLOCK = p8.BLOCK
DRIFT_DAYS = p8.DRIFT_DAYS
LEVELS_DAYS = p8.LEVELS_DAYS
LOW_COUNT_RUNGS = p8.LOW_COUNT_RUNGS

BLOCK16_ID = f"operational-block:{OUTBREAK}:{PINNED_AT}:trajectory"
BLOCK17_ID = f"operational-block:{OUTBREAK}:{PINNED_AT}:response"
BLOCK_IDS = (BLOCK16_ID, BLOCK17_ID)

DRIFT = p8.DRIFT
LEVEL = p8.INCUMBENT
RECENT_LEVELS = p8.RECENT_LEVELS
METHOD_TAG = {DRIFT: "drift28", LEVEL: "level", RECENT_LEVELS: "levels21"}
# Block 16: Block 13's roles, now that its rule made the drift method's adoption permanent.
ROLE16 = {DRIFT: "incumbent", LEVEL: "challenger"}
# Block 17: Block 14's roles; Block 14's window ends 2026-12-16 and it has not resolved.
ROLE17 = {LEVEL: "incumbent", RECENT_LEVELS: "challenger"}
TAG17 = {LEVEL: "inc", RECENT_LEVELS: "levels21"}

# Block 16 applies Block 13's rule, with the level bootstrap as the method that must win.
BLOCK13_NEED, BLOCK13_OF_METRICS = 3, 4
# Block 9's rule, 6 of 9, scaled to Block 17's five metrics: ceil(6 x 5 / 9) = 4.
BLOCK9_NEED, BLOCK9_OF_METRICS = 6, 9


# The designer-exposure entry for the independent pre-registration review of this
# registration, as Block 14 records its review. It is written once that review returns.
PRE_REGISTRATION_REVIEW = (
    "Pre-registration review: a second independent review in a separate session on 2026-12-17 "
    "had read the reviewed promotions for SitReps 186 to 214 and, from earlier promotions, the "
    "alert carry-over fields and a few cumulative totals; the recorded outcomes of Blocks 8, 9 "
    "and 13; Block 14's decision rule, alert thresholds and basis notes; and the first review. "
    "It used the evidence store's SitRep packets through SitRep 214 only to rebuild the "
    "extracts, and saw no figure for a data day after 2026-12-14. It regenerated every pin and "
    "found each finding of the first review handled, and it recommended no change to any "
    "question, threshold or decision rule. It set no threshold, probability, window length, "
    "step or method parameter.")


class RegistrationError(RuntimeError):
    """The inputs or timing do not support a registration; generate nothing."""


_LAST = f"On the last SitRep data day on or before {WINDOW_END.isoformat()} that reports it"

# Every question names the value it resolves on: the value this repository's reviewed
# record of the SitRep carries.
_RECORD = (
    "The value is the one in this repository's reviewed record of that SitRep "
    "(data/sitrep_promotions). A value the review withholds as a source conflict does not "
    "count; the question then reads the last edition with a data day from "
    f"{WINDOW_OPENS} to {WINDOW_END.isoformat()} whose record carries one.")
_DRC = "the DRC national count, which leaves out Uganda"

# --- Block 16: Block 13's four cumulative series ------------------------------------

_QUESTION16 = {
    "confirmed": f"{_LAST}, is the cumulative count of confirmed cases, {_DRC}, at or below {{t}}? {_RECORD}",
    "deaths": f"{_LAST}, is the cumulative count of confirmed deaths, {_DRC}, at or below {{t}}? {_RECORD}",
    "recovered": f"{_LAST}, is cumulative recovered, {_DRC}, at or below {{t}}? {_RECORD}",
    "zones": (f"{_LAST}, is the cumulative count of affected health zones in the DRC at or below "
              f"{{t}}? {_RECORD}"),
}

BLOCK16_METRICS: tuple[p8.Metric, ...] = tuple(
    p8.Metric(m.key, m.series, _QUESTION16[m.key], m.step, m.kind, m.derived) for m in p8.BLOCK8_METRICS)

# --- Block 17: Block 14's metrics less those withheld or changed in basis -------------

_B9 = {m.key: m for m in p8.BLOCK9_METRICS}

# Block 9 metrics left out, and why. Block 14 had already left out the first two.
DROPPED_METRICS = {
    "isolation": (
        "hospital_isolation_total, the national care census, left out of Block 14 because the "
        "source withheld it from SitRep 179 to SitRep 185, so it is not one of the seven metrics "
        "Block 17 repeats. It is still withheld as a source conflict in 20 of the 29 editions from "
        "SitRep 186 to SitRep 214 and printed in 9 (SitReps 196, 198, 201, 204, 208, 209, 212, 213 "
        "and 214). Under the registered wording a withheld value does not count, so a question on "
        "it would resolve on whichever edition last printed the census, often days before the "
        "window end."),
    "samples": (
        "samples_analyzed, the national count of samples analysed, left out of Block 14 because "
        "its count moved mostly with what it included. No national count is printed in any "
        "edition from SitRep 206 to SitRep 214, so its last observation is 2026-12-05."),
    "positivity": (
        "lab_positivity_percent, national lab positivity, is not printed in any edition from "
        "SitRep 206 to SitRep 214 (the reviewed record marks it not printed), and the review "
        "withholds it as a source conflict at SitReps 186, 192 to 197, 199 and 200. Its last "
        "observation is 2026-12-05, nine days before the cutoff, so it cannot be priced from "
        "the cutoff day, and a question on it would resolve only if the rate were printed again. "
        "Its Block 9 difference was -0.1078, the challenger's largest win there; the drop was "
        "decided on the withholding alone."),
    "alerts": (
        "alerts_reported, the national alert total, changed basis at SitRep 207 (data "
        "2026-12-07). From that edition the alert table prints carry-over columns, and its "
        "national total counts the alerts carried over from the day before (324, 912, 211, 395, "
        "299, 180, 395 and 268 at SitReps 207 to 214) with those received that day; the reviewed "
        "record states that SitRep 206's total, printed without a carry-over column, is not "
        "comparable. Editions from SitRep 84 to SitRep 206 print no carry-over; 13 editions from "
        "SitRep 69 to SitRep 83 (data 2026-07-22 to 2026-08-05) did. Eight of the 22 data days "
        "the 21-day levels challenger draws from (2026-11-23 to 2026-12-14) are on the new basis, "
        "and the level bootstrap's whole-history changes mix both bases. The carry-over alone "
        "adds 180 to 912 alerts to a day's total, as much as the 400 to 1,000 separating Block "
        "14's alerts thresholds (1,800 to 4,700), so a question on it would resolve largely on "
        "how many alerts were carried over. Its Block 9 difference was +0.0522; the drop was "
        "decided on the basis change alone."),
}

_QUESTION17 = {
    "followup": (
        f"{_LAST}, is the national contact follow-up rate, as printed over the provinces that "
        f"report contacts that day, at or below {{t}} percent? {_RECORD}"),
    "newcases": (
        f"{_LAST}, are new confirmed cases for that day, {_DRC}, at or below {{t}}? {_RECORD}"),
    "newdeaths": (
        f"{_LAST}, are new confirmed deaths for that day, community and CTE deaths together in "
        f"{_DRC}, at or below {{t}}? {_RECORD}"),
    "lag": (
        f"Is the publication lag of the last SitRep, by data day, on or before "
        f"{WINDOW_END.isoformat()} at or below {{t}} day(s), counted from its data day to the "
        "UTC date it was first posted on insp.cd (published_at in the reviewed record)?"),
    "nkisolation": (
        f"{_LAST}, is the total patient census the reviewed record carries for Nord-Kivu at or "
        "below {t}? When the Nord-Kivu table prints a total and a CTE/CT subtotal, the total "
        "counts, and a count printed separately is not added. Some editions count patients "
        f"cared for outside CTE/CT in the total, others leave them out or do not say. {_RECORD}"),
}

# What each pin's rationale discloses about the series it is priced on.
BASIS_NOTES = {
    "followup": (
        "The national rate is over the provinces that report contacts that day: five or six at "
        "SitReps 186 to 204, and four (Ituri, Haut-Uele, Nord-Kivu and Tshopo) at SitReps 205 to "
        "214, after Nord-Ubangi stopped reporting a cohort (at SitRep 208 four print a cohort "
        "while the narrative counts five). The reviewed records note that the "
        "cohort changes between editions."),
    "newdeaths": (
        "The daily count is the community deaths and the CTE deaths among confirmed cases "
        "together; the two parts sum to it in every edition from SitRep 186 to SitRep 214."),
    "nkisolation": (
        "The reviewed record carries the total census the Nord-Kivu care paragraph prints. At "
        "SitReps 186 to 192 and 194 that total includes patients cared for in health facilities "
        "outside CTE/CT (145 to 279); SitRep 193 prints no split; SitRep 195 prints 261 such "
        "patients separately without saying whether its 679 includes them, and from SitRep 196 no "
        "count outside CTE/CT is printed. The census stays between 587 and 718 from SitRep 194 to "
        "SitRep 214, and at SitReps 205 to 214 it closes against the previous census and the printed admissions and "
        "exits. The question resolves on the total the reviewed record carries, whatever its "
        "basis that day."),
    "lag": (
        "The lag counts from the data day to the UTC date of the first insp.cd post "
        "(published_at in the reviewed record), not to the publication date printed in the PDF. "
        "At SitReps 186 to 214 the two give different lags in 21 of 29 editions: by post, 1 day "
        "in 8, 2 days in 20 and 3 days in 1; by PDF date, 1 day in all 29."),
}

BLOCK17_METRICS: tuple[p8.Metric, ...] = tuple(
    p8.Metric(m.key, m.series, _QUESTION17[m.key], m.step, m.kind, m.derived)
    for m in p8.BLOCK9_METRICS if m.key not in DROPPED_METRICS)

# Block 15's questions are carried only when the daily count has come within reach of the
# low rungs: a day at or below 30, the highest of the three low rungs (0, 15 and 30), in the
# month before the cutoff. Rungs 45 and 60 sit inside the count's ordinary range.
LOW_RUNG_REACH = sorted(LOW_COUNT_RUNGS)[2]


def _ledger_seeds(path: Path = LEDGER) -> frozenset[int]:
    """Every seed an existing pin of the operational ledger records, these blocks' aside."""
    ledger = json.loads(path.read_text(encoding="utf-8"))
    return frozenset(
        int(pin["generator"]["seed"]) for block in ledger["blocks"] if block["block_id"] not in BLOCK_IDS
        for pin in block["points"] if isinstance((pin.get("generator") or {}).get("seed"), int))


def derived_seed(*parts: str, taken: frozenset[int] = frozenset()) -> int:
    seed = int(hashlib.sha256("|".join((OUTBREAK, *parts)).encode()).hexdigest()[:8], 16)
    if seed in p8.RESERVED_SEEDS or seed in taken:
        raise RegistrationError(f"derived seed {seed} for {parts} collides with an earlier block")
    return seed


def load_substrate(path: Path = SUBSTRATE) -> list[dict]:
    """The frozen extract, refused unless it is byte-for-byte the registered one."""
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != SUBSTRATE_SHA256:
        raise RegistrationError(f"{path} sha256 {digest} is not the registered {SUBSTRATE_SHA256}")
    rows = json.loads(raw)["rows"]
    check_cutoff(rows)
    return rows


def check_cutoff(rows: Sequence[dict]) -> None:
    """Refuse any input row newer than the registered source cutoff."""
    newest_data = max(str(r.get("data_as_of", ""))[:10] for r in rows)
    newest_published = max(str(r.get("published_at", ""))[:10] for r in rows)
    if newest_data > SOURCE_CUTOFF["data_as_of"] or newest_published > SOURCE_CUTOFF["published_at"]:
        raise RegistrationError(
            f"substrate carries data {newest_data} / publication {newest_published}, past the "
            f"registered cutoff {SOURCE_CUTOFF}")


def check_timing() -> None:
    """The window opens after the deadline, which follows the cutoff; the horizon is Block 8's."""
    deadline = dt.datetime.fromisoformat(REGISTRATION_DEADLINE_UTC.replace("Z", "+00:00"))
    opens = dt.date.fromisoformat(WINDOW_OPENS)
    if opens != deadline.date() + dt.timedelta(days=1):
        raise RegistrationError(f"window_opens {opens} is not the UTC day after {REGISTRATION_DEADLINE_UTC}")
    if dt.date.fromisoformat(PINNED_AT) > deadline.date():
        raise RegistrationError(f"pinned_at {PINNED_AT} is after the deadline {REGISTRATION_DEADLINE_UTC}")
    if dt.date.fromisoformat(SOURCE_CUTOFF["published_at"]) >= dt.date.fromisoformat(PINNED_AT):
        raise RegistrationError("the substrate's last publication is not before the pin date")
    if (WINDOW_END - dt.date.fromisoformat(SOURCE_CUTOFF["data_as_of"])).days != HORIZON_DAYS:
        raise RegistrationError("the window end is not HORIZON_DAYS after the substrate's last data day")
    if RESOLVES_AT[:10] != WINDOW_END.isoformat():
        raise RegistrationError("resolves_at and WINDOW_END disagree")


def _check_ends_on_cutoff(name: str, obs: Sequence[of.Observation]) -> None:
    # The horizon is counted from the cutoff; a series ending earlier would be priced for
    # a different window than its question reads.
    if not obs or obs[-1].date.isoformat() != SOURCE_CUTOFF["data_as_of"]:
        raise RegistrationError(f"{name} ends {obs[-1].date if obs else 'nowhere'}, not on the cutoff day")


def _end_values(metric: p8.Metric, method: str, obs, seed: int) -> list[float]:
    lo, hi = metric.bounds(obs)
    if method == LEVEL:
        return of.end_values(obs, HORIZON_DAYS, seed=seed, n_paths=PATHS, block=BLOCK, lo=lo, hi=hi)
    if method == DRIFT:
        return of.end_values(obs, HORIZON_DAYS, seed=seed, n_paths=PATHS, block=BLOCK, lo=lo, hi=hi,
                             recent_days=DRIFT_DAYS)
    if method == RECENT_LEVELS:
        return of.recent_level_ends(obs, recent_days=LEVELS_DAYS, seed=seed, n_paths=PATHS)
    raise ValueError(method)


def paired_metric_pins(metric: p8.Metric, rows, taken: frozenset[int], *, block_key: str,
                       roles: dict[str, str], tags: dict[str, str], rationale: str,
                       note: str | None = None) -> tuple[list[dict], list[dict]]:
    """Both methods' pins for one metric, and any questions dropped as degenerate.

    `roles` maps the incumbent first and the challenger second; the thresholds sit at the
    quantiles of the 50/50 mixture of their end values, snapped to the metric's step.
    """
    obs = metric.observations(rows)
    _check_ends_on_cutoff(metric.series, obs)
    methods = tuple(roles)
    seeds = {m: derived_seed(block_key, metric.key, m, taken=taken) for m in methods}
    ends = {m: _end_values(metric, m, obs, seeds[m]) for m in methods}
    mix = sorted(ends[methods[0]] + ends[methods[1]])
    thresholds: dict[int, list[float]] = {}
    for q in LEVELS:
        thresholds.setdefault(p8.snap(bt.quantile(mix, q), metric.step), []).append(q)

    pins, dropped = [], []
    for t, levels in thresholds.items():
        prices = {m: p8.share_at_or_below(ends[m], t) for m in methods}
        if len(set(prices.values())) == 1 and prices[methods[0]] in (0.0, 1.0):
            # Both methods certain the same way: not a forecast, so not a question.
            dropped.append({"metric": metric.series, "threshold": t, "quantile_levels": levels,
                            "both_methods_priced": prices[methods[0]]})
            continue
        qkey = f"{metric.key}-le-{t}"
        for m in methods:
            pins.append({
                "pin_id": f"operational-pin:{OUTBREAK}:{PINNED_AT}:31d:{qkey}-{tags[m]}",
                "question_id": f"{block_key}:{qkey}",
                "method": m,
                "role": roles[m],
                "metric": metric.series,
                "shape": "ends_below",
                "threshold": t,
                "quantile_levels": levels,
                "public_question": metric.question.format(t=t),
                "rationale": (
                    f"Paired question {qkey}: {rationale} at the same threshold, set at mixture "
                    f"quantile(s) {', '.join(f'{x:g}' for x in levels)} and snapped to a step of "
                    f"{metric.step}." + (f" {note}" if note else "")),
                "bias_test": False,
                "probability": prices[m],
                "horizon_days": HORIZON_DAYS,
                "observations_at_pin": len(obs),
                "last_observed_value": obs[-1].value,
                "last_observed_date": obs[-1].date.isoformat(),
                "generator": {"seed": seeds[m], "paths": PATHS, "block": BLOCK, **p8._method_note(m, metric, obs)},
                "resolution_rule": metric.resolution_rule(),
            })
    return pins, dropped


def low_count_check(rows) -> dict:
    """Whether the daily count has come within reach of Block 10's low rungs."""
    obs = of.series(rows, "new_confirmed_today")
    _check_ends_on_cutoff("new_confirmed_today", obs)
    month = [o for o in obs if (obs[-1].date - o.date).days < 30]
    low = min(month, key=lambda o: (o.value, o.date))
    return {
        "month_from": month[0].date.isoformat(), "month_to": month[-1].date.isoformat(),
        "month_low": low.value, "month_low_date": low.date.isoformat(),
        "month_high": max(o.value for o in month),
        "repeat": low.value <= LOW_RUNG_REACH,
    }


# --- registration -----------------------------------------------------------------

def _registration() -> dict:
    return {
        "source_cutoff": dict(SOURCE_CUTOFF),
        "inputs": [{"path": SUBSTRATE_RELATIVE, "sha256": SUBSTRATE_SHA256}],
        "registration_deadline_utc": REGISTRATION_DEADLINE_UTC,
        "window_opens": WINDOW_OPENS,
        "public_registration": (
            "Public when the pinning commit first reaches the public repository. That UTC time "
            "and commit are appended afterwards as registration_receipt. If the commit is not "
            "public by registration_deadline_utc, the blocks are regenerated with a new deadline "
            "before anything is published. A recorded receipt later than the deadline marks the "
            "blocks void: reported, never scored."),
        "prospective_horizon": (
            f"Priced from data through {SOURCE_CUTOFF['data_as_of']}. End-of-window questions read "
            f"the last data day on or before {WINDOW_END.isoformat()} among data days from "
            f"{WINDOW_OPENS}, so a SitRep for a data day from 2026-12-15 to 2026-12-17 settles no "
            "response question, whether or not it is published before the receipt. A cumulative "
            "total never falls, so one of those SitReps, if published on or before the receipt "
            "date, can settle a trajectory question NO before the window; the void rule then "
            "makes that question void for both methods. No day between the substrate cutoff and "
            "registration is claimed."),
        "designer_exposure": [
            "Design sessions: a first session on 2026-12-16 drafted these blocks from an extract "
            "through SitRep 213 (data 2026-12-13), having read every reviewed SitRep promotion "
            "through SitRep 213, the Blocks 8 to 10 and Blocks 12 and 13 resolutions with their "
            "per-metric results, and Block 14's registered prices. That draft was never registered. "
            "A second session on 2026-12-17 regenerated them from the extract through SitRep 214 "
            "(data 2026-12-14), having read the reviewed promotions for SitReps 186 to 214, the "
            "evidence store's SitRep 214 packet, the same resolutions and the first draft with its "
            "prices and its review. Neither saw a figure for a data day after the cutoff it priced "
            "from. Block 14 resolves on the last data day on or before 2026-12-16, which neither had "
            "seen; the values through 2026-12-14 bear on that outcome, so Block 17's decision rule "
            "states what follows from either Block 14 decision. The first session chose which "
            "metrics to drop and the rule for doing so, the wording that names each question's "
            "value, Block 16's decision rule, Block 17's two branches and the criterion for "
            "repeating Block 15's questions (a data day at or below 30 in the month to the cutoff), "
            "which it set with that month's daily counts in view; the second re-checked each basis "
            "break through SitRep 214 and kept those choices, updating the editions and counts they "
            "cite. Neither set a threshold, probability, window length, step, rung or method "
            "parameter: those are Block 8's and Block 9's.",
            "Pre-registration review of the first draft: an independent review in a separate "
            "session on 2026-12-16 had read the reviewed promotions for SitReps 186 to 213, the "
            "alert carry-over fields of every earlier promotion, the recorded outcomes of Blocks 8, "
            "9 and 13, Block 14's registered prices and the evidence store's SitRep packets through "
            "SitRep 213, and saw no figure for a data day after 2026-12-13. It found that the "
            "Nord-Kivu note left out SitRep 191 and that SitReps 69 to 83 had printed alert "
            "carry-over, and recommended stating the rule applied to basis breaks, the criterion "
            "for repeating Block 15's questions and the value check at resolution; this "
            "registration does. It set no threshold, probability, window length, step or method "
            "parameter.",
            PRE_REGISTRATION_REVIEW,
            "Founder: decided on 2026-11-18 that the monthly trajectory and response blocks continue "
            "until the weekly forecast loop has run eight weeks without a gate failure. A standing "
            "instruction recorded before this registration asked for the next "
            "trajectory and response blocks on a new extract through the last reviewed data day, "
            "with the pin date, deadline, window and horizon fixed by that day; for Block 16's "
            "roles to follow Block 13's resolved rule; for Block 17 to keep Block 14's metrics, "
            "roles and basis wording, to re-check each basis break and drop any metric withheld or "
            "changed in basis; and for the low-count and feed questions to repeat only if the "
            "daily count had come within reach of the low rungs. It set no threshold, probability, "
            "window length, step or method parameter. The founder's own exposure declaration is "
            "recorded with the registration receipt.",
        ],
    }


def _common_pre_registration(n_metrics: int) -> dict:
    floor = 2 / 2 ** n_metrics
    return {
        "unit_of_inference": (
            "the metric. A metric's threshold questions are a ladder on one realised value, not "
            "independent samples."),
        "descriptive_statistics": [
            (f"exact sign-flip p-value over metrics (lovs/forecast_scoring.sign_flip_p_value), "
             f"reported with its smallest attainable two-sided value ({floor:.4g} for {n_metrics} "
             "metrics). Without justified joint sign-exchangeability, which national series that "
             "move together do not provide, the number is descriptive, not calibrated significance "
             "evidence"),
            "PIT position of each realised value among a metric's thresholds, per method",
            "the share of pins priced at or below 0.20 that resolve YES, per method",
            "Brier against the pooled base rate",
        ],
        "unscoreable_policy": (
            "a metric with no covering observation is reported unscoreable and leaves the "
            "endpoint; nothing is imputed"),
    }


def _block16_pre_registration(dropped: list[dict]) -> dict:
    n = len(BLOCK16_METRICS)
    pre = _common_pre_registration(n)
    pre["descriptive_statistics"].append(
        "the Block 8, Block 13 and Block 16 differences side by side, per metric, each as level "
        "bootstrap minus drift method")
    return {
        "comparison": {
            "incumbent": (f"{DRIFT}: the forecaster of record for cumulative series, adopted under "
                          "Block 8's rule and made permanent under Block 13's"),
            "challenger": f"{LEVEL}: whole-history day-over-day changes, priced beside it as the comparison",
            "pairing": "every question is priced by both methods at the identical threshold",
        },
        "unit_of_inference": pre["unit_of_inference"],
        "primary_endpoint": (
            "mean over metrics of each metric's mean threshold-Brier difference, level bootstrap "
            "minus drift method (challenger minus incumbent), over every question this block pins "
            "for that metric. Blocks 8 and 13 reported the opposite sign, drift method minus level "
            "bootstrap"),
        "decision_rule": (
            "the drift method's adoption is permanent under Block 13's rule, so this block asks "
            "whether the level bootstrap now does better by the same rule the drift method met. If "
            "the primary endpoint is below zero AND the level bootstrap's difference is below zero "
            f"on at least {BLOCK13_NEED} of the {n} metrics, the drift method returns to "
            "provisional status for cumulative series, and the next trajectory block is the "
            "deciding test: there the drift method stays the forecaster of record only if it "
            "meets Block 13's rule again, and otherwise the level bootstrap returns. Otherwise the "
            "drift method stays the permanent forecaster of record for cumulative series. A "
            "difference of exactly zero is not a win. If only k metrics are scoreable, the "
            f"requirement becomes ceil({BLOCK13_NEED} x k / {n}) wins; with fewer than "
            f"{BLOCK13_NEED} scoreable metrics the block is inconclusive and the drift method stays. "
            f"Evaluated by lovs/forecast_scoring.paired_block_decision(need={BLOCK13_NEED}, "
            f"of_metrics={BLOCK13_OF_METRICS}) on the differences from paired_metric_differences, "
            "passed the drift method's probability first and the level bootstrap's second, so "
            "adopt_challenger_provisionally means the drift method returns to provisional status. "
            "Pins registered here keep their roles permanently."),
        "void_rule": (
            "a question that a SitRep data day published on or before the registration receipt "
            "date already decides is void for both methods and leaves the endpoint (a running total "
            "that has passed a threshold settles 'at or below' as NO). Identified by "
            "lovs/forecast/pins_block8.questions_decided_before."),
        "descriptive_statistics": pre["descriptive_statistics"],
        "unscoreable_policy": pre["unscoreable_policy"],
        "prior_result": (
            "Block 8 (resolved 2026-11-11), level bootstrap minus drift method: +0.1140 for "
            "confirmed cases, +0.0490 for confirmed deaths, +0.0982 for affected health zones and "
            "-0.1325 for recovered; mean +0.0322, the drift method better on 3 of 4, so it was "
            "adopted provisionally. Block 13 (resolved 2026-12-14): +0.0004 for confirmed cases, "
            "+0.0481 for confirmed deaths, +0.5242 for affected health zones and +0.0489 for "
            "recovered; mean +0.1554, the drift method better on 4 of 4, so its adoption became "
            "permanent."),
        "dropped_degenerate_questions": dropped,
    }


def _block17_pre_registration(dropped: list[dict], low: dict) -> dict:
    n = len(BLOCK17_METRICS)
    need = -(-BLOCK9_NEED * n // BLOCK9_OF_METRICS)
    pre = _common_pre_registration(n)
    pre["descriptive_statistics"].append(
        "the Block 9, Block 14 and Block 17 differences side by side, per metric")
    return {
        "comparison": {
            "incumbent": ("level_bootstrap: whole-history day-over-day changes, the forecaster of "
                          "record for fluctuating series under Block 9's rule"),
            "challenger": RECENT_LEVELS,
            "pairing": "every question is priced by both methods at the identical threshold",
        },
        "unit_of_inference": pre["unit_of_inference"],
        "primary_endpoint": (
            "mean over metrics of each metric's mean threshold-Brier difference, challenger minus "
            "incumbent, over every question this block pins for that metric"),
        "decision_rule": (
            f"Block 9's rule, scaled to the {n} metrics registered here. The challenger wins this "
            "block if the primary endpoint is below zero AND its difference is below zero on at "
            f"least {need} of the {n} metrics, by Block 9's own scaling (ceil({BLOCK9_NEED} x {n} / "
            f"{BLOCK9_OF_METRICS}) = {need}). A difference of exactly zero is not a win. If only k "
            f"metrics are scoreable the requirement becomes ceil({need} x k / {n}) wins, and with "
            f"fewer than {need} scoreable metrics the block is inconclusive, which counts as no win. "
            f"At four scoreable metrics this asks 4 of 4, stricter than ceil({BLOCK9_NEED} x 4 / "
            f"{BLOCK9_OF_METRICS}) = 3. "
            "Evaluated by lovs/forecast_scoring.paired_block_decision("
            f"need={need}, of_metrics={n}) on the differences from paired_metric_differences, passed "
            "the incumbent's probability first and the challenger's second; Block 9's own call "
            f"(need={BLOCK9_NEED}, of_metrics={BLOCK9_OF_METRICS}) would find {n} metrics "
            "inconclusive by construction. Block 14's window ends on 2026-12-16 and it has not "
            "resolved at this block's registration, so this block keeps Block 14's roles and what "
            "follows depends on Block 14's decision. If Block 14 keeps the incumbent or is inconclusive, a win here adopts "
            "the challenger as the provisional forecaster of record for fluctuating series in the "
            "next response block, with the level bootstrap priced beside it, and no win keeps the "
            "incumbent. If Block 14 adopts the challenger provisionally, this block is the further "
            "prospective block Block 14's rule requires: a win here makes the challenger's "
            "adoption permanent for fluctuating series, and no win leaves the level bootstrap as "
            "the forecaster of record, the role it holds in this block. Pins registered here keep "
            "their roles permanently."),
        "void_rule": (
            "no question here can be decided before its window: each reads the last in-window "
            "data day of a fluctuating series, which no earlier publication settles, so "
            "lovs/forecast/pins_block8.questions_decided_before finds none. A recorded "
            "registration receipt later than the deadline marks the block void."),
        "descriptive_statistics": pre["descriptive_statistics"],
        "unscoreable_policy": pre["unscoreable_policy"],
        "prior_result": (
            "Block 9 (resolved 2026-11-11): challenger minus incumbent +0.0522 for alerts, -0.0475 "
            "for contact follow-up, +0.2442 for national isolation, -0.1078 for lab positivity, "
            "+0.0285 for new confirmed deaths, -0.0779 for new confirmed cases, +0.4855 for "
            "Nord-Kivu isolation, -0.0832 for publication lag and +0.0115 for samples analysed; "
            "mean +0.0561, better on 4 of 9 against the 6 required, so the incumbent stayed. On the "
            f"{n} metrics carried here Block 9's differences were -0.0475, -0.0779, +0.0285, "
            "-0.0832 and +0.4855. Block 14 (registered 2026-11-18, 7 metrics) had not resolved."),
        "dropped_metrics": [
            {"metric": _B9[key].series, "block9_key": key, "reason": reason}
            for key, reason in DROPPED_METRICS.items()],
        "basis_rule": (
            "a basis break the question's named value already covers is kept, and each pin's "
            "rationale states it: contact follow-up resolves on the rate printed over the provinces "
            "that report, and the Nord-Kivu question on the total census the record carries, "
            "whatever its basis that day. A metric is dropped when it is withheld or not printed at the "
            "cutoff, or "
            "when its printed value changed what it counts in a way the question cannot name and "
            "by as much as the spacing of a ladder on it, as alerts did at SitRep 207."),
        "basis_notes": {_B9[key].series: note for key, note in BASIS_NOTES.items()},
        "low_count_and_feed_not_repeated": (
            "By the standing instruction, Block 15's low-count ladder (any data day at or below 0, "
            "15, 30, 45 or 60 new confirmed cases) and its two feed questions repeat only when the "
            "daily count has come within reach of the low rungs, taken here as a data day at or "
            f"below {LOW_RUNG_REACH}, the highest of the three low rungs, in the month to the cutoff. "
            f"None was: from {low['month_from']} to {low['month_to']} the daily count stayed between "
            f"{low['month_low']:g} (on {low['month_low_date']}) and {low['month_high']:g}. For "
            "comparison, the month before Blocks 10 and 15 ran from 40 to 99 and from 40 to 97. The "
            "feed questions go with the ladder, as in Blocks 10 and 15, so neither is carried."),
        "dropped_degenerate_questions": dropped,
    }


def build_blocks(rows=None) -> list[dict]:
    """Blocks 16 and 17, deterministically. Raises before generating anything doubtful."""
    check_timing()
    if rows is None:
        rows = load_substrate()
    else:
        check_cutoff(rows)
    taken = _ledger_seeds()

    b16_pins, b16_dropped = [], []
    for metric in BLOCK16_METRICS:
        pins, dropped = paired_metric_pins(
            metric, rows, taken, block_key="block16", roles=ROLE16, tags=METHOD_TAG,
            rationale=("priced by the 28-day drift method, the forecaster of record, and by the "
                       "level bootstrap"))
        b16_pins += pins
        b16_dropped += dropped

    b17_pins, b17_dropped = [], []
    for metric in BLOCK17_METRICS:
        pins, dropped = paired_metric_pins(
            metric, rows, taken, block_key="block17", roles=ROLE17, tags=TAG17,
            rationale="priced by the incumbent and by the 21-day levels challenger",
            note=BASIS_NOTES.get(metric.key))
        b17_pins += pins
        b17_dropped += dropped

    low = low_count_check(rows)
    if low["repeat"]:
        raise RegistrationError(
            f"the daily count reached {low['month_low']:g} on {low['month_low_date']}: Block 15's "
            "questions would be carried, which this generator does not do")
    seeds = {p["generator"]["seed"] for p in b16_pins + b17_pins}
    if len(seeds) != 2 * (len(BLOCK16_METRICS) + len(BLOCK17_METRICS)):
        raise RegistrationError("two of this registration's random streams share a seed")

    common = {"pinned_at": PINNED_AT, "window_opens": WINDOW_OPENS, "resolves_at": RESOLVES_AT,
              "horizon_days": HORIZON_DAYS, "status": "active"}
    return [
        {
            "block_id": BLOCK16_ID, "label": "Block 16", **common,
            "rationale": (
                "Block 16, trajectory: Block 13 repeated on the four cumulative series. Block 13 "
                "resolved on 2026-12-14 with the drift method better on 4 of 4 metrics and a mean "
                "threshold-Brier difference of -0.1554 (drift method minus level bootstrap), which "
                "met its registered rule, so the drift method's adoption is permanent and it is "
                "this block's forecaster of record, with the level bootstrap priced beside it at "
                "the same thresholds. The threshold rule, steps, quantile levels, paths and horizon "
                "are Block 8's. The block asks whether the level bootstrap now does better by the "
                "rule the drift method met; if it does, the drift method returns to provisional "
                "status and the next trajectory block decides. Every question names the value it "
                "resolves on: the DRC national figure in the reviewed record of the SitRep."),
            "registration_note": (
                "Generated by lovs/forecast/pins_block16.build_blocks() from "
                f"{SUBSTRATE_RELATIVE} (sha256 {SUBSTRATE_SHA256}); a test re-runs it and fails on "
                "any difference. Cumulative series are floored at their last value because a running "
                "total never falls. Every row of the 2026-12-10 extract is unchanged in this one, and "
                "both rebuild byte for byte from the evidence store's SitRep packets through SitRep "
                "214. The SitRep 186 to 214 values were checked against the reviewed promotions before "
                "generation, with no difference. Before outcomes are appended, every in-window value read is checked "
                "against data/sitrep_promotions; where they differ, the reviewed record governs, as "
                "each question states."),
            "registration": _registration(),
            "pre_registration": _block16_pre_registration(b16_dropped),
            "points": b16_pins,
        },
        {
            "block_id": BLOCK17_ID, "label": "Block 17", **common,
            "rationale": (
                "Block 17, response system: Block 14 repeated, a further prospective test of Block "
                "9's comparison on the fluctuating series. Each question is priced by the incumbent "
                "level bootstrap and by the 21-day levels challenger at the same threshold, with "
                "Block 9's threshold rule, steps, paths and horizon, in Block 14's roles, because "
                "Block 14, whose window ends on 2026-12-16, has not resolved. It carries five of "
                "Block 14's seven metrics. "
                "National lab positivity is not carried: it is not printed in any edition from "
                "SitRep 206. Alerts are not carried: from SitRep 207 the national total counts "
                "alerts carried over from the day before, which the editions from SitRep 84 to "
                "SitRep 206 did not. National "
                "hospital isolation and samples analysed stay out, as in Block 14. Contact "
                "follow-up and the Nord-Kivu census keep the basis breaks Block 14 named, and each "
                "pin's rationale states them through SitRep 214. Every question names the value it "
                "resolves on: the reviewed record of the SitRep, the total census for Nord-Kivu, "
                "the rate over the provinces that report contacts, and the UTC date of the first "
                "insp.cd post for the publication lag. Block 15's low-count and feed questions are "
                "not repeated: no data day in the month to the cutoff reported 30 or fewer new "
                "confirmed cases, the criterion for repeating them."),
            "registration_note": (
                "Generated by lovs/forecast/pins_block16.build_blocks() from "
                f"{SUBSTRATE_RELATIVE} (sha256 {SUBSTRATE_SHA256}); a test re-runs it and fails on "
                "any difference. Publication lag and Nord-Kivu isolation are derived series built by "
                "lovs/forecast/pins_block7, which the resolver imports. Every row of the 2026-12-10 "
                "extract is unchanged in this one; SitRep 172 (data 2026-11-02) is absent from both "
                "and is not filled. The SitRep 186 to 214 values of every series used here were "
                "checked against the reviewed promotions before generation, with no difference. "
                "Before outcomes are appended, every in-window value read is checked against "
                "data/sitrep_promotions; where they differ, the reviewed record governs, as each "
                "question states."),
            "registration": _registration(),
            "pre_registration": _block17_pre_registration(b17_dropped, low),
            "points": b17_pins,
        },
    ]


def append_to_ledger(path: Path = LEDGER) -> list[str]:
    """Append Blocks 16 and 17. Refuses to touch a ledger that already holds either."""
    ledger = json.loads(path.read_text(encoding="utf-8"))
    blocks = build_blocks()
    existing = {b["block_id"] for b in ledger["blocks"]}
    clash = [b["block_id"] for b in blocks if b["block_id"] in existing]
    if clash:
        raise RegistrationError(f"ledger already holds {clash}; pinned blocks are never rewritten")
    ids = {p["pin_id"] for b in ledger["blocks"] for p in b["points"]}
    for block in blocks:
        for pin in block["points"]:
            if pin["pin_id"] in ids:
                raise RegistrationError(f"pin id {pin['pin_id']} already in the ledger")
            ids.add(pin["pin_id"])
    ledger["blocks"].extend(blocks)
    ledger["_meta"]["generators"].update({b["block_id"]: "lovs/forecast/pins_block16.py" for b in blocks})
    path.write_text(json.dumps(ledger, indent=1, ensure_ascii=True) + "\n", encoding="utf-8")
    return [b["block_id"] for b in blocks]


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--append", action="store_true", help="append the blocks to the ledger")
    args = parser.parse_args()
    if args.append:
        print("\n".join(append_to_ledger()))
    else:
        print(json.dumps(build_blocks(), indent=1))

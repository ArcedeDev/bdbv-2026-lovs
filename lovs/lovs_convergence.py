"""LOVS convergent-signal burden nowcast (true-burden level model + ascertainment + Module D).

Rebuilt 2026-06-09 from the documented equations after the original module was lost
with an ephemeral working tree (see specs/2026-06-09-june7-snapshot-delta-audit.md).

HEADLINE true burden (2026-07-04 rev): GROUND-DERIVED death anchor, recomputed each cycle
from the live death:case signal, NOT a frozen confirmed-multiplier. The prior model froze
M_stock at 2.0/2.5/3.6 (validated once on 2026-06-21) so ascertainment was mechanically
0.40 every cycle regardless of the data; this replaces that with the spreadsheet's own
death-anchor equation, evaluated per cycle:
    true deaths     = confirmed_deaths / death_ascertainment
    true infections = true deaths / IFR = confirmed_deaths / (death_ascertainment x IFR)
    M_stock         = true infections / confirmed   (DERIVED output, floats)
    ascertainment   = confirmed / true infections   (DERIVED output, floats)
death_ascertainment and IFR are the cited, tunable ground parameters (IFR anti-correlated
with the death undercount). Deaths are the well-ascertained binding signal, so the true
burden now tracks the death series, not a fixed ratio on confirmed. Source spreadsheet:
specs/2026-06-22-bdbv-true-burden-capacity-model.xlsx (Multiplier sheet, Cross-check 1).
CAVEAT (regime): the death anchor is valid at/near the Rt~1 PLATEAU (the current and
validated regime) because cumulative deaths have caught up to cumulative infections. During
EXPLOSIVE GROWTH deaths lag infections, so the anchor understates the stock and reads
artificially HIGH ascertainment (see the June growth-phase regression fixtures). A
re-acceleration (e.g. a Nord-Kivu flare) would transiently understate until deaths resolve;
the delay-adjusted (severity_cfr) death timing is the robust upgrade if that regime returns.
Imperial Method 2 (deaths back-projection, with a growth correction) is retained as an
independent EXTERNAL cross-check under estimated_total_cases.cross_check.

Pure stdlib and deterministic. Emits the snake_case shape that
apps/site/lib/scripts/sync-bdbv-lovs.py::_translate_convergence consumes. Wired into
refresh_pipeline.build_snapshot as output["convergence"] and emitted every cycle the
national contact axis is present, so a future regen cannot silently drop it again.
"""

from __future__ import annotations

import math
from datetime import date
from typing import Any, Mapping

from . import external_death_checks, lovs_count_reconciliation

# Convergence-specific priors. These are NOT in methodology_constants (which carries the
# shared CFR, onset-to-death gamma, and doubling time); they are cited per methodology row.
# Death ascertainment (low, central, high) = 1/U for the spreadsheet's ADVERSARIALLY-
# VALIDATED death-undercount band U = (1.9, 1.5, 1.2) -> da = (0.526, 0.667, 0.833). Central
# 0.667 (U=1.5) is SDB-anchored ("safe-and-dignified-burial worst-covered pillar, Mongbwalu";
# community deaths outside the line list) and reproduces the validated M_stock 2.5 and true
# deaths 404 at the SR38 validation point. This replaces the prior looser (0.696, 0.95)
# band (central 0.823), which was never consistent with the validated model (it implied
# M_stock 2.0 / true deaths 327 at SR38). NOTE: this is an EXPLICIT 3-tuple (low, central,
# high), not a 2-tuple midpoint, because 1/1.5 = 0.667 is not the midpoint of the edges.
DEATH_ASCERTAINMENT_BAND = (0.526, 0.667, 0.833)  # low, central, high (= 1/U for U 1.9/1.5/1.2)
SECONDARY_ATTACK_RATE = (0.03, 0.037, 0.09)  # low, spine (Mulongo 2025 BMC 3.7%), high

# LOVS death-anchored TRUE-BURDEN true IFR band (low, central, high) — the ground
# parameter (with death-ascertainment) that DRIVES the headline true burden each cycle.
# Source: specs/2026-06-22-bdbv-true-burden-capacity-model.xlsx (adversarial review
# 2026-06-21), "IFR for anchor": Bundibugyo-plausible true infection-fatality over ALL
# infections. It is ANTI-CORRELATED with the death undercount (a higher undercount implies
# milder missed cases -> lower IFR), so the scenario band pairs (best death-ascertainment,
# high IFR) -> fewest infections and (worst death-ascertainment, low IFR) -> most. The low
# edge is 0.13 (not the anchor sheet's raw 0.12) to honor the review's capping of the
# pessimistic M_stock tail (3.6, not the raw 4.0) at the SR38 validation point.
#
# HEADLINE true burden is now GROUND-DERIVED, not a frozen confirmed-multiplier:
#   true deaths      = confirmed_deaths / death_ascertainment          (the death anchor)
#   true infections  = true deaths / IFR = confirmed_deaths / (death_ascertainment * IFR)
# The implied level multiplier M_stock = true_infections / confirmed and the case
# ascertainment = confirmed / true_infections are DERIVED OUTPUTS that float with THIS
# cycle's confirmed:death ratio; there is no hardcoded 2.5x. This replaces the frozen
# CASE_LEVEL_MULTIPLIER (2.0/2.5/3.6) validated once on 2026-06-21, which mechanically
# pinned ascertainment at 0.40 every cycle regardless of the death signal.
# TUNABLE: death_ascertainment (above) is the death-undercount knob, set to the validated
# SDB-anchored 0.667 (U=1.5). IFR and death-ascertainment are the two cited ground roots.
TRUE_IFR_BAND = (0.13, 0.15, 0.16)  # low, central, high; anti-correlated with death undercount

# PEOPLE-ILL MODEL (people-ill/v1), for snapshots dated after PEOPLE_ILL_AFTER.
#
# TRUE_IFR_BAND above has no cited evidence. It was set on 2026-06-21, when 25% of confirmed
# patients had died, and stayed fixed while that share doubled, so every rise in deaths per
# confirmed case was read as more hidden infections (2.5 to 5.2 per confirmed case). The care scenario's 0.20 was that same value raised to a fixed cap.
#
# The replacement estimates the people the evidence can speak about, those who fell ill:
#   people ill = confirmed deaths / (share of deaths recorded x share of ill people who die)
# FATALITY_IF_ILL (low, central, high): 0.40 is the share of laboratory-confirmed patients who died
# in the 2007 Bundibugyo outbreak (56 cases, MacNeil 2010). The band runs from below the pooled
# record of past outbreaks (33%, 55 of 169, US CDC; 34% with probable cases, Wamala 2010) to above
# this outbreak's confirmed patients (50%), which is probably too high: about one in three new
# confirmed cases is reported as a community death, and people who were ill, survived and were never
# found are not in it. The published range is the middle 90% when both shares vary over their bands
# (triangular, independent). It is a sensitivity range, not a statistical interval.
#
# Infections with no or mild symptoms are not in any report and no blood survey has measured them
# in this outbreak. They are shown as two worked examples: a quarter (a review of past Ebola
# studies, mostly other Ebola viruses, estimated 27%, 95% interval 14.5% to 39.6%, Dean 2016) and
# a half.
PEOPLE_ILL_AFTER = "2026-12-21"
FATALITY_IF_ILL = (0.25, 0.40, 0.55)  # low, central, high
WITHOUT_SYMPTOMS_EXAMPLES = (0.25, 0.50)
PEOPLE_ILL_METHOD = (
    "people ill = confirmed deaths so far / (share of deaths recorded x share of ill people who "
    "die); range is the middle 90% when the two shares vary over their bands; a sensitivity "
    "range, not a statistical interval"
)
INFECTION_EXAMPLES_METHOD = (
    "people ill / (1 - share of infections with no or mild symptoms), worked at a quarter and at "
    "a half; no blood survey has measured that share in this outbreak"
)
PEOPLE_ILL_SOURCES = [
    "Past Bundibugyo outbreaks: about 40% of 56 laboratory-confirmed patients died in Uganda in 2007 (MacNeil 2010, Emerging Infectious Diseases); 33% pooled with probable cases, 55 of 169 (US CDC)",
    "This outbreak: half of confirmed patients had died by 21 December 2026, probably too high for all who fell ill, because about a third of new cases are reported as community deaths and people who recovered unseen are not counted",
    "Infections without symptoms: 27.1%, 95% interval 14.5% to 39.6%, in past studies, mostly of other Ebola viruses (Dean 2016, Clinical Infectious Diseases); mild illness would add to that",
]

CARE_SENSITIVITY_METHOD = (
    "scenario downside: if above-historical lethality (delay-adjusted cCFR over the "
    "historical BDBV CFR 95% high) is care-driven, effective IFR rises and hidden "
    "infections fall; primary sensitivity scenario when available; NOT a measured "
    "care correction or calibrated statistical interval"
)

# Shared CFR / onset-to-death gamma / doubling. Mirrors
# refresh_pipeline.build_methodology_constants() (which is nested inside build_snapshot
# and not reachable from main, where this block is assembled); kept here so the
# convergence block is self-contained and cannot be silently dropped. Update both if the
# published CFR / gamma / doubling are ever revised.
DEFAULT_METHODOLOGY_CONSTANTS = {
    "cfr": {"low_95": 0.26, "central": 0.33, "high_95": 0.4},
    "onset_to_death_gamma": {"alpha": 4.42, "beta_per_day": 0.388, "mean_days": 11.37},
    "central_doubling_time_days": 7.0,
    "observed_doubling_times_days": [5.0, 7.0, 11.0],
}


def _round(value: float) -> int:
    return int(round(value))


# death-anchored-sensitivity/v2 applies to snapshots whose data day is after the last snapshot
# released under v1. Released snapshots are immutable, so the correction is carried forward
# from the next dated snapshot and never restated backwards.
CLOCK_V2_AFTER = "2026-09-15"


def clock_version_for(as_of: str) -> str:
    """The death-anchored estimator version a snapshot dated ``as_of`` is built under."""
    return "v2" if as_of[:10] > CLOCK_V2_AFTER else "v1"


def people_ill_applies(as_of: str) -> bool:
    """Whether a snapshot dated ``as_of`` uses the people-ill model. Released ones never do."""
    return as_of[:10] > PEOPLE_ILL_AFTER


def _triangular_quantile(p: float, band: tuple[float, float, float]) -> float:
    low, mode, high = band
    if p < (mode - low) / (high - low):
        return low + math.sqrt(p * (high - low) * (mode - low))
    return high - math.sqrt((1.0 - p) * (high - low) * (high - mode))


def people_ill_band(confirmed_deaths: int) -> tuple[int, int, int]:
    """People who fell ill (low, central, high) behind ``confirmed_deaths``. No random draws."""
    steps = [(i + 0.5) / 200 for i in range(200)]
    fatality = [_triangular_quantile(p, FATALITY_IF_ILL) for p in steps]
    recorded = [_triangular_quantile(p, DEATH_ASCERTAINMENT_BAND) for p in steps]
    per_death = sorted(1.0 / (f * r) for f in fatality for r in recorded)
    low, high = (per_death[int(q * len(per_death))] for q in (0.05, 0.95))
    central = 1.0 / (FATALITY_IF_ILL[1] * DEATH_ASCERTAINMENT_BAND[1])
    return tuple(_round(confirmed_deaths * v) for v in (low, central, high))  # type: ignore[return-value]


def _people_ill_registry(
    *, confirmed: int, true_burden_nowcast: dict[str, Any]
) -> list[dict[str, Any]]:
    ill = true_burden_nowcast["estimated_total_cases"]
    examples = [row["central"] for row in true_burden_nowcast["infection_examples"]]

    def entry(value: int, **rest: Any) -> dict[str, Any]:
        return {
            "central": value,
            "confirmed_floor": confirmed,
            "estimated_unreported": max(0, value - confirmed),
            "case_ascertainment": round(confirmed / value, 4),
            "multiplier": round(value / confirmed, 2),
            "uncertainty_type": "sensitivity_scenario",
            "provenance": "lovs",
            "is_observed": False,
            **rest,
        }

    return [
        entry(
            ill["central"],
            estimate_id="people-ill/v1",
            display_role="primary_sensitivity",
            label="People who may have fallen ill",
            scenario_range=[ill["low"], ill["high"]],
            validation_status="evidence_range_not_independently_calibrated",
            method=PEOPLE_ILL_METHOD,
            supersedes="care-vs-ascertainment-sensitivity/v1",
        ),
        entry(
            examples[0],
            estimate_id="infections-with-few-symptoms/v1",
            display_role="stress_sensitivity",
            label="Infections if a quarter to a half have no or mild symptoms",
            scenario_range=[examples[0], examples[-1]],
            validation_status="illustration_not_measured",
            method=INFECTION_EXAMPLES_METHOD,
            supersedes="death-anchored-sensitivity/v2",
        ),
    ]


def build_estimate_registry(
    *, confirmed: int, true_burden_nowcast: dict[str, Any], clock_version: str = "v2"
) -> list[dict[str, Any]]:
    """Declare display and uncertainty semantics for existing burden estimates."""
    estimated = true_burden_nowcast.get("estimated_total_cases") or {}
    central = estimated.get("central")
    low = estimated.get("low")
    high = estimated.get("high")
    if not all(isinstance(value, (int, float)) for value in (central, low, high)):
        raise ValueError("estimated_total_cases must carry numeric low/central/high")
    care_adjusted = true_burden_nowcast.get("care_adjusted")
    people_ill = estimated.get("population") == "people_ill"
    registry: list[dict[str, Any]] = (
        _people_ill_registry(confirmed=confirmed, true_burden_nowcast=true_burden_nowcast)
        if people_ill
        else []
    )
    if isinstance(care_adjusted, dict) and isinstance(
        care_adjusted.get("central"), (int, float)
    ):
        care_adjusted["method"] = CARE_SENSITIVITY_METHOD
        care_central = care_adjusted["central"]
        registry.append({
            "estimate_id": "care-vs-ascertainment-sensitivity/v1",
            "display_role": "primary_sensitivity",
            "label": "Primary sensitivity scenario",
            "central": care_central,
            "confirmed_floor": confirmed,
            "estimated_unreported": max(0, round(care_central - confirmed)),
            "case_ascertainment": round(confirmed / care_central, 4),
            "multiplier": round(care_central / confirmed, 2),
            "uncertainty_type": "sensitivity_scenario",
            "validation_status": "heuristic_not_independently_calibrated",
            "provenance": "lovs",
            "method": care_adjusted["method"],
            "is_observed": False,
        })
    # v2 (2026-08-20): the estimator's clock is clamped to the last published data day.
    # v1 measured the series against the snapshot's publication clock, so a publication gap
    # deflated the death anchor on no new data. v1 and v2 agree whenever the source is
    # publishing on cadence; they diverge only across a gap, and v2 is the value that holds
    # still when nothing is reported. The id is bumped rather than silently redefined because
    # a consumer pinned to v1 would otherwise see the number move under a stable identifier.
    # Published snapshots dated before the changeover keep their v1 figures; see CHANGELOG.
    v2 = clock_version == "v2"
    if not people_ill:
        registry.append({
            "estimate_id": f"death-anchored-sensitivity/{'v2' if v2 else 'v1'}",
            "display_role": "stress_sensitivity" if registry else "primary_sensitivity",
            "label": "Death-anchored stress sensitivity" if registry else "Primary death-anchored sensitivity",
            "central": central,
            "confirmed_floor": confirmed,
            "estimated_unreported": max(0, round(central - confirmed)),
            "case_ascertainment": round(confirmed / central, 4),
            "multiplier": round(central / confirmed, 2),
            "scenario_range": [low, high],
            "uncertainty_type": "sensitivity_scenario",
            "validation_status": "parameter_sensitivity_not_independently_calibrated",
            "provenance": "lovs",
            "method": (
                "death-anchored IFR and death-ascertainment parameter sensitivity; "
                "v2 clamps the estimator clock to the last published data day so a reporting "
                "gap is never read as observed zero incidence"
            ) if v2 else "death-anchored IFR and death-ascertainment parameter sensitivity",
            **({"supersedes": "death-anchored-sensitivity/v1"} if v2 else {}),
            "is_observed": False,
        })
    cross_check = estimated.get("cross_check")
    if isinstance(cross_check, dict) and all(
        isinstance(cross_check.get(key), (int, float))
        for key in ("low", "central", "high")
    ):
        registry.append({
            "estimate_id": "imperial-method-2-cross-check/v1",
            "display_role": "external_cross_check",
            "label": "Imperial Method 2 external cross-check",
            "central": cross_check["central"],
            "scenario_range": [cross_check["low"], cross_check["high"]],
            "uncertainty_type": "method_sensitivity",
            "validation_status": "adapted_external_method_cross_check",
            "provenance": "external",
            "method": "Imperial Method 2 deaths back-projection adapted to confirmed deaths",
            "is_observed": False,
        })
    return registry


def enrich_estimate_contract(convergence: dict[str, Any]) -> dict[str, Any]:
    """Backfill the additive registry/method row without rerunning model code."""
    nowcast = convergence.get("true_burden_nowcast")
    if not isinstance(nowcast, dict):
        raise ValueError("convergence has no true_burden_nowcast")
    confirmed_pair = (nowcast.get("ascertainment_gap") or {}).get(
        "confirmed_vs_estimated_total_cases"
    )
    if not isinstance(confirmed_pair, list) or not confirmed_pair or not isinstance(
        confirmed_pair[0], int
    ):
        raise ValueError("true_burden_nowcast has no confirmed floor")
    confirmed = confirmed_pair[0]
    if not isinstance(nowcast.get("estimate_registry"), list):
        nowcast["estimate_registry"] = build_estimate_registry(
            confirmed=confirmed,
            true_burden_nowcast=nowcast,
            # A v2 block discloses its analysis clock; a v1 block predates that field.
            clock_version="v2" if "analysis_as_of" in convergence else "v1",
        )
    care_adjusted = nowcast.get("care_adjusted")
    methodology = convergence.setdefault("methodology", [])
    quantity = "Primary sensitivity scenario (care versus ascertainment)"
    if isinstance(care_adjusted, dict) and not any(
        isinstance(row, dict) and row.get("quantity") == quantity
        for row in methodology
    ):
        stress = next(
            row
            for row in nowcast["estimate_registry"]
            if row.get("display_role") == "stress_sensitivity"
        )
        methodology.insert(0, {
            "quantity": quantity,
            "attribution": "Arcede LOVS",
            "provenance": "lovs",
            "equation": "scenario burden = death-ascertainment-adjusted deaths / bounded effective IFR",
            "inputs": {
                "confirmed": confirmed,
                "care_adjusted_central": care_adjusted["central"],
                "death_anchored_stress_central": stress["central"],
            },
            "worked_central": f"{confirmed} confirmed -> {care_adjusted['central']} primary sensitivity scenario",
            "result": (
                f"{care_adjusted['central']} primary sensitivity scenario "
                f"(death-anchored stress central {stress['central']})"
            ),
            "sources": [
                "LOVS care-versus-ascertainment sensitivity scenario; heuristic, not independently calibrated"
            ],
        })
    return convergence


def _gammap(a: float, x: float) -> float:
    """Regularized lower incomplete gamma P(a, x) = Gamma(shape a, rate 1) CDF at x.

    Pure-stdlib Numerical Recipes ``gammp`` (series for x < a+1, continued fraction
    otherwise); matches scipy.stats.gamma.cdf to ~1e-15. Used for the onset-to-death
    CDF in the delay-adjusted CFR so the module stays stdlib-only and deterministic.
    """
    if x <= 0.0:
        return 0.0
    if x < a + 1.0:
        ap, term, total = a, 1.0 / a, 1.0 / a
        for _ in range(2000):
            ap += 1.0
            term *= x / ap
            total += term
            if abs(term) < abs(total) * 1e-15:
                break
        return total * math.exp(-x + a * math.log(x) - math.lgamma(a))
    fpmin = 1e-300
    b, c, d = x + 1.0 - a, 1.0 / fpmin, 1.0 / (x + 1.0 - a)
    h = d
    for i in range(1, 2000):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < fpmin:
            d = fpmin
        c = b + an / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-15:
            break
    q = math.exp(-x + a * math.log(x) - math.lgamma(a)) * h
    return 1.0 - q


def delay_adjusted_cfr(
    confirmed_series: list[dict[str, Any]],
    confirmed_deaths: int,
    *,
    alpha: float,
    beta: float,
    as_of: str,
    mean_band_days: tuple[float, float] = (9.0, 14.0),
) -> dict[str, Any] | None:
    """Nishiura 2009 delay-adjusted confirmed CFR (eventual lethality among confirmed).

    Reweights the confirmed denominator by the fraction of each day's new cases that
    has already had time to die, using the cited onset-to-death gamma CDF:

        cCFR_adj = D / sum_t [ new_confirmed_t * F(T - t) ],  F = Gamma(alpha, beta) CDF

    where ``new_confirmed_t`` is the daily increment of the country-scope confirmed
    series and ``T`` is the snapshot date. This corrects the right-censoring that makes
    the crude deaths/confirmed ratio understate eventual lethality during ongoing
    accrual. A sensitivity band is produced by varying the onset-to-death mean over
    ``mean_band_days`` (a longer mean leaves fewer cases resolved -> higher cCFR).

    Returns None when the series cannot support the estimate (empty / no positive
    accrual), so the caller omits the block rather than fabricating it.
    """
    pts = sorted(
        (p for p in confirmed_series if p.get("date") and isinstance(p.get("value"), int)
         and not isinstance(p.get("value"), bool)),
        key=lambda p: str(p["date"])[:10],
    )
    if not pts:
        return None
    target = date.fromisoformat(as_of[:10])
    increments: list[tuple[int, int]] = []  # (days_before_T, new_confirmed)
    prev = 0
    final_cumulative = 0
    for p in pts:
        cum = int(p["value"])
        new = cum - prev
        prev = cum
        final_cumulative = cum
        if new <= 0:
            continue
        dt = (target - date.fromisoformat(str(p["date"])[:10])).days
        if dt < 0:
            continue
        increments.append((dt, new))
    if final_cumulative <= 0 or not increments:
        return None

    def _adjusted(mean_days: float) -> float:
        rate = alpha / mean_days
        denom = sum(new * _gammap(alpha, rate * dt) for dt, new in increments)
        return (confirmed_deaths / denom) if denom > 0 else 0.0

    mean_central = alpha / beta
    crude = confirmed_deaths / final_cumulative
    adj_central = _adjusted(mean_central)
    lo_mean, hi_mean = mean_band_days
    adj_low = _adjusted(lo_mean)   # shorter mean -> more resolved -> lower cCFR
    adj_high = _adjusted(hi_mean)  # longer mean -> fewer resolved -> higher cCFR
    denom_central = sum(new * _gammap(alpha, beta * dt) for dt, new in increments)

    def _pct(v: float) -> float:
        return round(v * 100.0, 1)

    return {
        "as_of": as_of,
        "scope": "country",
        "confirmed_cfr_crude_pct": _pct(crude),
        "confirmed_cfr_delay_adjusted_pct": {
            "central": _pct(adj_central),
            "low": _pct(adj_low),
            "high": _pct(adj_high),
        },
        "confirmed_deaths": confirmed_deaths,
        "confirmed_cumulative": final_cumulative,
        "resolved_denominator": _round(denom_central),
        "onset_to_death_mean_days": round(mean_central, 1),
        "onset_to_death_band_days": [int(lo_mean), int(hi_mean)],
        "method": (
            "Nishiura 2009 delay-adjusted confirmed CFR: confirmed deaths / "
            "sum_t(new confirmed_t * F(T - t)); F = onset-to-death gamma CDF"
        ),
        "provenance": "lovs",
        "sources": [
            "Nishiura et al. 2009 (early-epidemic CFR bias from onset-to-death/reporting delay)",
            "Rosello 2015 eLife onset-to-death gamma (alpha 4.42, beta 0.388/day, mean 11.4d)",
            "Independent corroboration: Epiforecasts BVDOutbreakSize delay-corrected confirmed CFR 41.3%",
        ],
    }


def ascertainment_confounding(
    testing_series: list[dict[str, Any]] | None,
    as_of: str,
    *,
    window_days: int = 21,
) -> dict[str, Any] | None:
    """Is the confirmed-case growth rate ascertainment-confounded over this window?

    Confirmed cases are an exact product of testing effort and test positivity::

        confirmed = tests x positivity

    so the log-growth rates decompose additively::

        r_confirmed = r_tests + r_positivity

    When testing is FLAT OR FALLING while positivity RISES, the confirmed curve is a
    positivity curve. Positivity is bounded above by 1, so that signal has a hard
    ceiling: at fixed testing, confirmed incidence can grow by at most 1/p before it
    cannot grow at all regardless of true incidence. In that regime the detected
    fraction is falling, so

        r_confirmed = r_true + d(ln a)/dt,  with d(ln a)/dt < 0

    and the confirmed-derived rate UNDERSTATES true growth. The doubling time is then
    an UPPER bound, not a central estimate, and the deaths-back-projection band built
    from it is a FLOOR.

    Returns None when there is not enough testing data to judge, which is itself a
    reason to distrust the rate rather than to trust it.
    """
    if not testing_series:
        return None
    target = date.fromisoformat(as_of[:10])
    pts = []
    for row in testing_series:
        raw = row.get("date")
        tests, pos = row.get("tests"), row.get("positivity_pct")
        if not raw or not isinstance(tests, (int, float)) or isinstance(tests, bool):
            continue
        if not isinstance(pos, (int, float)) or isinstance(pos, bool):
            continue
        d = date.fromisoformat(str(raw)[:10])
        if 0 <= (target - d).days < window_days and tests > 0 and pos > 0:
            pts.append((d, float(tests), float(pos)))
    if len(pts) < 4:
        return None
    pts.sort(key=lambda t: t[0])
    half = len(pts) // 2
    first, second = pts[:half], pts[half:]

    def mean(rows: list[tuple[Any, float, float]], idx: int) -> float:
        return sum(r[idx] for r in rows) / len(rows)

    t1, t2 = mean(first, 1), mean(second, 1)
    p1, p2 = mean(first, 2), mean(second, 2)
    span = window_days / 2.0
    r_tests = math.log(t2 / t1) / span
    r_pos = math.log(p2 / p1) / span
    # RISING POSITIVITY is the confounding signal, whether or not testing is flat.
    # Positivity is a monotone increasing function of (true prevalence / testing
    # intensity), so it rises exactly when infections outpace testing. Requiring flat
    # testing as well would have missed this window: testing GREW 19% over 21 days and
    # positivity still rose 23.5%, i.e. the epidemic outran an expanding testing effort.
    # Falling testing makes the bias worse but is not necessary for it to exist.
    confounded = r_pos > 0.005
    severity = "severe" if r_tests <= 0.0 else "moderate"
    # NO POINT UPLIFT IS EMITTED HERE. This block used to carry
    # `first_order_r_uplift_per_day` = r_pos, the size of the bias under the heuristic that
    # the detected fraction moves inversely with positivity (a ~ 1/p, so
    # r_true ~ r_confirmed + r_pos). It was labeled ILLUSTRATIVE / NOT SERVED, and it was
    # still wrong to publish as a number.
    #
    # Retired 2026-07-27 after the identifiability check in `lovs_ascertainment_validation`
    # measured what that number actually does. It has two free choices, neither of which
    # this outbreak's data identifies:
    #
    #   * the trailing window -- r_positivity runs +0.050/day at 14 days and +0.0045/day at
    #     42 days, so the implied doubling time spans 6.5d to 26.0d (4.0x) at fixed k;
    #   * the exponent k in a ~ p^-k -- k=1 was assumed silently, k=0.5 is equally standard,
    #     which widens the full envelope to 6.5d-29.9d (4.6x).
    #
    # A single number cannot carry that, and a label saying "illustrative" does not stop a
    # reader treating 10.9d as an estimate. The same quantity is now published as an
    # explicit envelope over both axes under
    # `ascertainment_correction_validation.window_stability.exponent_envelope`, alongside the
    # verdict that says it is not identifiable. One correction, disclosed as a range, in the
    # one place that also says not to serve it.
    #
    # The SIGN statement below is unaffected and remains fully supported: rising positivity
    # means the detected fraction is falling, so the doubling time is an upper bound.
    return {
        "confounded": confounded,
        "severity": severity if confounded else None,
        "tests_first_half_per_day": round(t1, 2),
        "tests_second_half_per_day": round(t2, 2),
        "positivity_first_half_pct": round(p1, 2),
        "positivity_second_half_pct": round(p2, 2),
        "r_tests_per_day": round(r_tests, 5),
        "r_positivity_per_day": round(r_pos, 5),
        # Headroom before the positivity ceiling stops confirmed growth entirely: at
        # fixed testing, confirmed can rise by at most 1/p before it cannot rise at all.
        "max_further_growth_at_fixed_testing": round(100.0 / p2, 2) if p2 > 0 else None,
        "first_order_correction_note": (
            "NO POINT CORRECTION IS PUBLISHED. The first-order uplift "
            "(r_true ~ r_confirmed + k * r_positivity) has two free choices this outbreak's "
            "data does not identify -- the trailing window and the exponent k -- and it "
            "spans roughly 6.5d to 30d of implied doubling time across them. It is "
            "published as an explicit envelope, with the verdict that it is not "
            "identifiable, under ascertainment_correction_validation. Use the bound."
            if confounded
            else None
        ),
        "note": (
            "confirmed = tests x positivity, so r_confirmed = r_tests + r_positivity. "
            f"Testing moved {r_tests:+.5f}/day and positivity {r_pos:+.5f}/day over this "
            "window."
            + (
                " Positivity is RISING, so infections are outpacing testing and the "
                "detected fraction is falling. The confirmed-derived growth rate therefore "
                "UNDERSTATES true growth: the doubling time is an UPPER bound and any band "
                "built from it is a FLOOR."
                + (
                    " Testing is flat or falling as well, which makes the bias worse."
                    if severity == "severe"
                    else " Testing is growing but more slowly than positivity, so the "
                    "epidemic is outrunning an expanding testing effort."
                )
                if confounded
                else " Positivity is not materially rising, so the rate is not flagged as "
                "ascertainment-confounded this window. It remains a reported-case rate, "
                "never an infection rate."
            )
        ),
    }


def doubling_sensitivity(
    growth_est: Mapping[str, Any] | None, static_low: float, static_high: float
) -> str:
    """The interval text published beside the doubling time actually used.

    It must contain its own central. The static (5, 7, 11) support is the fallback only
    when nothing was floated: published beside a floated central it advertised a range
    that did not contain the point estimate (floated 16d beside "sensitivity 5-11").
    """
    est = growth_est or {}
    if est.get("estimate_kind") == "upper_bound_on_doubling":
        # Ascertainment-confounded: publish the BOUND, and no interval. Falling back to
        # the static support here would re-introduce a range the bound is not in.
        return "no interval published (ascertainment-confounded; see bound_note)"
    ci = est.get("doubling_time_ci_95") or {}
    ci_lo, ci_hi = ci.get("doubling_low_days"), ci.get("doubling_high_days")
    if ci_lo is not None and ci_hi is not None:
        return f"95% CI {ci_lo:g}-{ci_hi:g}"
    if ci_lo is not None:
        # Slow growth whose lower growth rate reaches zero: the interval is one-sided,
        # with no finite upper doubling time. Say so rather than revert to the static
        # support, which first happened at SitRep 153 (floated 530.6d beside "5-11").
        return f"95% CI from {ci_lo:g}d, no upper bound (the growth-rate interval includes zero)"
    return f"sensitivity {static_low}-{static_high} (static support; no floated interval)"


def estimate_growth_rate(
    confirmed_series: list[dict[str, Any]],
    as_of: str,
    *,
    window_days: int = 21,
    reconciliation: Mapping[str, Mapping[str, Any]] | None = None,
    testing_series: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Trailing-window epidemic growth rate from the confirmed incidence series.

    Replaces the frozen doubling time in the Imperial cross-check with a value
    re-estimated each cycle. Daily incidence (cumulative increments normalized by
    the gap between reports) over the last ``window_days`` is split at the window
    midpoint and the second-half mean is compared to the first-half mean:

        r = ln(inc_2nd_half / inc_1st_half) / (window_days / 2)

    ``r`` is floored at 0 so a plateau or decline yields a growth correction of 1
    rather than inflating the back-projection. The window (default 21 days, the
    operational active-case horizon) smooths single-cycle report-day noise, so the
    estimate is grounded in the live series but not oversensitive to one report.

    ``reconciliation`` (from ``lovs_count_reconciliation.index_by_date``) guards the
    differencing. This estimator derives incidence by subtracting consecutive cumulative
    counts, so it is corrupted whenever a cumulative absorbed records belonging to earlier
    days. Passing the reconciliation index makes a restated boundary contribute its
    NOTIFIED count (the true one-day incidence) instead of the raw jump, and drops the
    increment entirely when the notified value is unknown. Omitting the argument preserves
    the previous raw behavior for callers that have not been migrated.

    This is not hypothetical. At SitRep 69 the raw difference was 369 against 97 notified,
    which inflated the floated doubling time from 23.7 to 11.5 days and flipped the
    published regime from ``slow_growth`` to ``growing``.
    """
    method = (
        "trailing-window incidence growth rate: r = ln(inc2/inc1)/(window/2), floored at 0"
    )
    insufficient = {
        "r_per_day": None,
        "doubling_time_days": None,
        "regime": "insufficient_data",
        "window_days": window_days,
        "incidence_first_half_per_day": None,
        "incidence_second_half_per_day": None,
        "method": method,
    }
    pts = sorted(
        (
            (date.fromisoformat(str(p["date"])[:10]), int(p["value"]))
            for p in confirmed_series
            if p.get("date") and isinstance(p.get("value"), int)
            and not isinstance(p.get("value"), bool)
        ),
        key=lambda t: t[0],
    )
    if len(pts) < 2:
        return insufficient
    target = date.fromisoformat(as_of[:10])
    incidence: list[tuple[int, float]] = []  # (report ordinal, new confirmed per day)
    adjustments: list[dict[str, Any]] = []
    for (d0, v0), (d1, v1) in zip(pts, pts[1:]):
        dt_before = (target - d1).days
        if dt_before < 0 or dt_before > window_days:
            continue
        gap = (d1 - d0).days or 1
        value, basis = lovs_count_reconciliation.correct_incidence_increment(
            end_date=d1.isoformat(),
            raw_increment=float(v1 - v0),
            day_span=gap,
            reconciliation=reconciliation,
        )
        if not basis.startswith("raw"):
            adjustments.append(
                {
                    "date": d1.isoformat(),
                    "raw_increment": v1 - v0,
                    "used_per_day": value,
                    "basis": basis,
                }
            )
        if value is None:
            continue
        incidence.append((d1.toordinal(), value))
    if len(incidence) < 2:
        return {**insufficient, "reconciliation_adjustments": adjustments}
    mid = target.toordinal() - window_days / 2.0
    first = [n for o, n in incidence if o < mid]
    second = [n for o, n in incidence if o >= mid]
    if not first or not second:
        return insufficient
    inc1 = sum(first) / len(first)
    inc2 = sum(second) / len(second)
    if inc1 <= 0 or inc2 <= 0:
        return insufficient
    r = max(0.0, math.log(inc2 / inc1) / (window_days / 2.0))
    doubling = (math.log(2.0) / r) if r > 0 else None
    if r <= 0:
        regime = "plateau"
    elif doubling is not None and doubling <= 14.0:
        regime = "growing"
    else:
        regime = "slow_growth"
    # 95% interval on the floated doubling time. The estimator compares two half-window
    # case totals, so the natural sampling error is Poisson on those totals: for
    # N1, N2 counts, Var(ln(N2/N1)) ~= 1/N1 + 1/N2 (delta method), and r divides that by
    # the half-window length. This REPLACES the frozen (5, 7, 11) support, which was a
    # hand-transcribed CI from a 2026-06-01 regression and no longer contains the floated
    # central. It is a counting-error interval only: it does not model reporting-day
    # effects or overdispersion, so treat it as a lower bound on the true uncertainty.
    confounding = ascertainment_confounding(
        testing_series, as_of, window_days=window_days
    )
    confounded = bool(confounding and confounding.get("confounded"))
    ci = None
    if r > 0 and doubling is not None and not confounded:
        n1 = inc1 * (window_days / 2.0)
        n2 = inc2 * (window_days / 2.0)
        if n1 > 0 and n2 > 0:
            se_r = math.sqrt(1.0 / n1 + 1.0 / n2) / (window_days / 2.0)
            r_hi = r + 1.96 * se_r
            r_lo = r - 1.96 * se_r
            ci = {
                # A faster r gives a SHORTER doubling time, so the bounds invert.
                "doubling_low_days": round(math.log(2.0) / r_hi, 1) if r_hi > 0 else None,
                "doubling_high_days": round(math.log(2.0) / r_lo, 1) if r_lo > 0 else None,
                "r_low_per_day": round(max(0.0, r_lo), 5),
                "r_high_per_day": round(r_hi, 5),
                "basis": (
                    "Poisson counting error on the two half-window case totals "
                    f"(N1~{n1:.0f}, N2~{n2:.0f}); delta method on ln(N2/N1). "
                    "Counting error only: excludes reporting-day effects and "
                    "overdispersion, so it is a lower bound on true uncertainty."
                ),
            }
    return {
        "r_per_day": round(r, 5),
        "doubling_time_days": round(doubling, 1) if doubling is not None else None,
        # A symmetric interval is published ONLY when the estimate is not
        # ascertainment-confounded. When it is, the dominant error is a ONE-SIDED
        # systematic bias that a Poisson counting interval does not contain, and
        # publishing one would assert precision the data cannot support.
        "doubling_time_ci_95": ci,
        "estimate_kind": "upper_bound_on_doubling" if confounded else "central",
        "ascertainment_confounding": confounding,
        "bound_note": (
            "Reported-case growth only. Testing was flat or falling while positivity "
            "rose, so the detected fraction is falling and this rate understates true "
            "growth. Treat the doubling time as an UPPER bound (the epidemic is "
            "doubling at least this fast) and any band derived from it as a FLOOR. No "
            "symmetric confidence interval is published: the dominant error here is a "
            "one-sided ascertainment bias, not counting error."
            if confounded
            else None
        ),
        "regime": regime,
        "window_days": window_days,
        "incidence_first_half_per_day": round(inc1, 2),
        "incidence_second_half_per_day": round(inc2, 2),
        "method": method,
        # Which increments were substituted or dropped because their boundary did not
        # reconcile. Empty on a clean window. Emitted so a published doubling time can
        # always be traced back to whether a restatement was corrected for.
        "reconciliation_adjustments": adjustments,
    }


def build_convergence(
    *,
    as_of: str,
    clock_version: str | None = None,
    confirmed: int,
    confirmed_deaths: int,
    contacts_under_follow_up: int,
    followup_coverage_pct: float,
    methodology_constants: dict[str, Any] | None = None,
    confirmed_series: list[dict[str, Any]] | None = None,
    reconciliation: Mapping[str, Mapping[str, Any]] | None = None,
    testing_series: list[dict[str, Any]] | None = None,
    people_ill: bool | None = None,
) -> dict[str, Any]:
    """Compute the convergent-signal burden nowcast (snake_case, for the website sync).

    Equations:
      true infections  C   = confirmed * M_stock          (HEADLINE, LOVS level model)
      Imperial X-check  C'  = (D / CFR) * (1 + r/beta)^alpha,  r = ln(2)/doubling_central
      ascertainment        = confirmed / C                (from the level central)
      est. deaths          = D / death_ascertainment
      unreported           = C - confirmed                (from the level central)
      Module-D floor       = contacts * SAR               (cumulative floor = confirmed + low)

    The headline true-burden band is confirmed * M_stock over the (2.0, 2.5, 3.6)
    scenario multipliers (provenance 'lovs'); the Imperial Method-2 interval (CFR varied
    over its 95% range at the central doubling time) is carried under
    estimated_total_cases.cross_check as an external independent validator.

    Snapshots dated after PEOPLE_ILL_AFTER estimate people ill instead of infections, see
    FATALITY_IF_ILL; ``people_ill`` forces either model.
    """
    if people_ill is None:
        people_ill = people_ill_applies(as_of)
    # ANALYSIS CLOCK vs PUBLICATION CLOCK (death-anchored-sensitivity/v2).
    #
    # Every estimator below measures the confirmed series against a "now" T. The Nishiura
    # delay-adjusted cCFR reweights each past day by F(T - t), the fraction of that day's
    # cases that has had time to die; estimate_growth_rate reads an incidence window ending
    # at T; ascertainment_confounding reads a testing window ending at T. All three take T
    # from the snapshot's PUBLICATION clock.
    #
    # While the source publishes daily, T and the last data day differ by at most a day and
    # the choice is invisible. It stops being right the moment the publisher goes quiet.
    # With a frozen series, advancing T makes silent days indistinguishable from observed
    # zero-incidence days: F(T - t) rises for every past case, the cCFR denominator grows,
    # eventual lethality falls, and the death-anchored burden is revised DOWN because nobody
    # published. INSP went quiet after SitRep #093 (2026-08-16); at T = 2026-08-19 the
    # published death-anchored central fell from 25942 to 25150 and its upper bound from
    # 28933 to 27193 on identical counts of 4965 confirmed and 2327 deaths.
    #
    # The estimator cannot see past its own data. T is clamped to the last date the confirmed
    # series actually covers, which also keeps D and the case series contemporaneous: the
    # deaths being divided are the deaths reported at that same cut. The clamp is a no-op
    # while the source is publishing; it bites only during a gap.
    version = clock_version or clock_version_for(as_of)
    analysis_as_of = as_of
    if version == "v2" and confirmed_series:
        series_dates = [
            str(point["date"])[:10]
            for point in confirmed_series
            if point.get("date")
            and isinstance(point.get("value"), int)
            and not isinstance(point.get("value"), bool)
        ]
        if series_dates:
            last_series_date = max(series_dates)
            if last_series_date < as_of[:10]:
                analysis_as_of = last_series_date
    clock_lag_days = (
        date.fromisoformat(as_of[:10]) - date.fromisoformat(analysis_as_of[:10])
    ).days

    mc = methodology_constants or DEFAULT_METHODOLOGY_CONSTANTS
    cfr = mc["cfr"]
    cfr_low, cfr_central, cfr_high = cfr["low_95"], cfr["central"], cfr["high_95"]
    gamma = mc["onset_to_death_gamma"]
    alpha, beta = gamma["alpha"], gamma["beta_per_day"]
    doubling = mc["central_doubling_time_days"]
    obs = mc.get("observed_doubling_times_days", [5.0, 7.0, 11.0])
    d_lo, d_hi = int(min(obs)), int(max(obs))
    mean_days = round(gamma.get("mean_days", alpha / beta), 1)

    # (0) Delay-adjusted confirmed CFR (Nishiura 2009) — eventual lethality among confirmed,
    # correcting the right-censoring in the crude deaths/confirmed ratio. Computed only when
    # the confirmed-case time series is supplied (national scope); it drives BOTH the
    # delay-adjusted death-anchor endpoint below and the death-resolution regime signal.
    severity_cfr = (
        delay_adjusted_cfr(
            confirmed_series, confirmed_deaths, alpha=alpha, beta=beta, as_of=analysis_as_of
        )
        if confirmed_series
        else None
    )

    # (1) Imperial Method 2 cross-check. The doubling time is FLOATED from the incidence
    # series each cycle (was frozen at 7d, an explosive-growth assumption); a plateau
    # collapses the growth correction to 1 instead of inflating the back-projection.
    growth_est = (
        estimate_growth_rate(
            confirmed_series, analysis_as_of, reconciliation=reconciliation,
            testing_series=testing_series,
        )
        if confirmed_series
        else None
    )
    if growth_est and growth_est.get("regime") == "plateau":
        doubling_used, growth_regime = float("inf"), "plateau"
    elif growth_est and growth_est.get("doubling_time_days"):
        doubling_used, growth_regime = float(growth_est["doubling_time_days"]), growth_est["regime"]
    else:
        doubling_used = float(doubling)
        growth_regime = "insufficient_data" if growth_est is not None else "assumed_frozen"
    r = 0.0 if math.isinf(doubling_used) else math.log(2.0) / doubling_used
    growth = (1.0 + r / beta) ** alpha

    def _infections(c: float) -> float:
        return (confirmed_deaths / c) * growth

    imperial_central = _round(_infections(cfr_central))
    imperial_low = _round(_infections(cfr_high))  # higher CFR -> fewer infections (band low)
    imperial_high = _round(_infections(cfr_low))  # lower CFR -> more infections (band high)

    # (3) estimated total deaths via death under-ascertainment (THE DEATH ANCHOR).
    # deaths are the well-ascertained, binding signal; this recomputes every cycle.
    # Explicit (low, central, high) band; central 0.667 is not the edge midpoint.
    da_lo, da_central, da_hi = DEATH_ASCERTAINMENT_BAND
    deaths_central = _round(confirmed_deaths / da_central)
    deaths_low = _round(confirmed_deaths / da_hi)   # best ascertainment -> fewest true deaths
    deaths_high = _round(confirmed_deaths / da_lo)  # worst ascertainment -> most true deaths

    # (1b) CRUDE death-anchored level model (LOWER death-timing endpoint): true infections =
    # true deaths / IFR, on OBSERVED cumulative deaths. IFR is anti-correlated with the death
    # undercount (best death-ascertainment pairs with high IFR -> fewest infections).
    ifr_lo, ifr_central, ifr_high = TRUE_IFR_BAND
    crude_low = _round(deaths_low / ifr_high)
    crude_central = _round(deaths_central / ifr_central)
    crude_high = _round(deaths_high / ifr_lo)
    crude_anchor = {"low": crude_low, "central": crude_central, "high": crude_high}

    if severity_cfr is not None:
        # (1b') DELAY-ADJUSTED death-anchored level model (UPPER death-timing endpoint):
        # eventual confirmed deaths = confirmed * delay-adjusted cCFR correct the deaths lag.
        adj_central_pct = severity_cfr["confirmed_cfr_delay_adjusted_pct"]["central"]
        eventual_deaths = _round(confirmed * adj_central_pct / 100.0)
        da_deaths_central = _round(eventual_deaths / da_central)
        da_deaths_low = _round(eventual_deaths / da_hi)
        da_deaths_high = _round(eventual_deaths / da_lo)
        delay_anchor = {
            "low": _round(da_deaths_low / ifr_high),
            "central": _round(da_deaths_central / ifr_central),
            "high": _round(da_deaths_high / ifr_lo),
        }
        # HEADLINE = death-TIMING bracket: crude central (lower, deaths lag) to delay-adjusted
        # central (upper, eventual deaths); geometric-mean central (a stable midpoint, NOT a
        # regime-weighted point, to avoid an oversensitive goalpost).
        cases_low = crude_central
        cases_high = delay_anchor["central"]
        cases_central = _round(math.sqrt(cases_low * cases_high))
        # PUBLISHED death range spans the death-ascertainment band as well as death timing:
        # observed deaths at the best ascertainment (fewest) to eventual deaths at the worst
        # (most). The death-timing endpoints, both at central ascertainment, stay available by
        # name; the infections headline above remains a death-timing bracket only.
        death_timing_bracket = {"low": deaths_central, "high": da_deaths_central}
        deaths_display = {
            "low": deaths_low,                            # observed deaths / band high
            "central": _round(cases_central * ifr_central),  # consistent with infections central
            "high": da_deaths_high,                       # eventual deaths / band low
        }
        # (1b'') National CARE-vs-ASCERTAINMENT scenario. When the delay-adjusted confirmed
        # lethality exceeds the historical BDBV CFR 95% high, the clearly-above-historical excess
        # is a candidate for care-strain (late presentation, CTE saturation): if it is care-driven
        # rather than a missing-mild-case artifact, the effective IFR is higher and the hidden
        # burden is LOWER. This is a bounded, DEAD-BANDED sensitivity SCENARIO, not a measured
        # correction (the excess could equally be an intrinsically more lethal strain or a low
        # historical baseline, n=169). It can only lower, never raise, the burden.
        dacfr = adj_central_pct / 100.0
        excess_cfr = max(0.0, dacfr - cfr_high)  # dead-band at the historical 95% high
        care_factor = min(0.20 / ifr_central, 1.0 + excess_cfr / cfr_central)  # cap eff. IFR <= 0.20
        ifr_care = round(ifr_central * care_factor, 4)
        care_adjusted = {
            "central": _round(deaths_central / ifr_care),
            "effective_ifr": ifr_care,
            "care_factor": round(care_factor, 4),
            "provenance": "lovs",
            "method": CARE_SENSITIVITY_METHOD,
        }
        # (1b''') Position of the delay-adjusted confirmed CFR relative to the historical BDBV CFR
        # band, in death-equivalents. This is NOT a causal decomposition and NOT an ascertainment
        # measurement (poor case-ascertainment shrinks the denominator, it does not produce
        # deaths). Only `beyond_historical_ci_deaths` (above the 95% high) is clearly outside
        # historical variation, and it is the care-SCENARIO candidate, capped consistently with
        # the care_adjusted 0.20 effective-IFR ceiling so the two siblings cannot diverge.
        # `historical_ci_band_width_deaths` is a FIXED reference (confirmed * the width of the
        # historical CFR 95% CI), reported as a constant, never presented as an inference.
        cap_excess = (0.20 / ifr_central - 1.0) * cfr_central  # excess that maps to the eff-IFR 0.20 cap
        excess_fatality_decomposition = {
            "excess_deaths_over_historical_central": _round(confirmed * max(0.0, dacfr - cfr_central)),
            "beyond_historical_ci_deaths": _round(confirmed * min(excess_cfr, cap_excess)),
            "historical_ci_band_width_deaths": _round(confirmed * (cfr_high - cfr_central)),
            "above_historical_high_cfr_points": round(min(excess_cfr, cap_excess) * 100.0, 1),
            "note": (
                "the delay-adjusted confirmed CFR relative to the historical BDBV CFR band, in "
                "death-equivalents; NOT a causal split and NOT an ascertainment measurement. "
                "beyond_historical_ci_deaths (above the 95% high) is the only portion clearly "
                "outside historical variation and is the care-SCENARIO candidate, capped "
                "consistently with the care_adjusted effective-IFR ceiling. "
                "historical_ci_band_width_deaths is the fixed width of the historical CFR 95% CI "
                "(confirmed times high minus central), a reference, not an inference about this outbreak."
            ),
            "provenance": "lovs",
        }
    else:
        delay_anchor = None
        care_adjusted = None
        excess_fatality_decomposition = None
        cases_low, cases_central, cases_high = crude_low, crude_central, crude_high
        death_timing_bracket = None
        deaths_display = {"low": deaths_low, "central": deaths_central, "high": deaths_high}

    if people_ill:
        # Deaths keep both of their ranges. Their central is the midpoint the infection model
        # reached by multiplying and dividing by the same fatality, so it does not move.
        if death_timing_bracket:
            deaths_display["central"] = _round(
                math.sqrt(death_timing_bracket["low"] * death_timing_bracket["high"])
            )
        cases_low, cases_central, cases_high = people_ill_band(confirmed_deaths)
        # Both rested on the retired infection fatality.
        care_adjusted = None
        excess_fatality_decomposition = None

    # (1c) DERIVED level multiplier M_stock = true infections / confirmed (an OUTPUT, not a
    # frozen input) and (2) case ascertainment = confirmed / estimated total infections.
    m_low = round(cases_low / confirmed, 2) if confirmed else 0.0
    m_central = round(cases_central / confirmed, 2) if confirmed else 0.0
    m_high = round(cases_high / confirmed, 2) if confirmed else 0.0
    asc_central = round(confirmed / cases_central, 4) if cases_central else 0.0
    asc_low = round(confirmed / cases_high, 4) if cases_high else 0.0
    asc_high = round(confirmed / cases_low, 4) if cases_low else 0.0

    # (4) estimated unreported cases
    unreported = cases_central - confirmed

    # (5) Module-D known-chain transmission floor
    sar_lo, sar_spine, sar_hi = SECONDARY_ATTACK_RATE
    floor_low = _round(contacts_under_follow_up * sar_lo)
    floor_spine = _round(contacts_under_follow_up * sar_spine)
    floor_high = _round(contacts_under_follow_up * sar_hi)
    cumulative_floor = confirmed + floor_low
    unobserved_pct = round(100.0 - followup_coverage_pct, 1)

    cfr_band = f"{cfr_low}-{cfr_high} (central {cfr_central})"
    # The sensitivity support must bracket the doubling time we ACTUALLY used.
    is_bound = (growth_est or {}).get("estimate_kind") == "upper_bound_on_doubling"
    sensitivity = doubling_sensitivity(growth_est, d_lo, d_hi)
    if math.isinf(doubling_used):
        doubling_band = f"plateau, r=0 (growth correction 1); {sensitivity}"
    elif is_bound:
        doubling_band = (
            f"<= {doubling_used:g}d UPPER BOUND ({growth_regime}); {sensitivity}"
        )
    else:
        doubling_band = f"floated {doubling_used:g}d ({growth_regime}); {sensitivity}"
    gamma_str = f"alpha={alpha}, beta={beta}/day (mean {mean_days}d)"

    # (6) Convergence signals — grounded operational reads that indicate WHICH death-timing
    # endpoint to trust this cycle. These are NOT burden estimates: the reporting-completeness
    # and positivity modules are, by design, not case-count denominators, so no burden number
    # is derived from them here.
    convergence_signals = None
    if severity_cfr is not None:
        crude_pct = severity_cfr["confirmed_cfr_crude_pct"]
        resolving = adj_central_pct > crude_pct
        convergence_signals = {
            "death_resolution": {
                "crude_cfr_pct": crude_pct,
                "delay_adjusted_cfr_pct": adj_central_pct,
                "state": "deaths_still_resolving" if resolving else "resolved",
                "implication": (
                    "delay-adjusted lethality exceeds crude: deaths are still resolving, so "
                    "the crude death anchor understates; weight the delay-adjusted upper endpoint"
                    if resolving
                    else "crude and delay-adjusted lethality agree: the death anchor is at steady state"
                ),
            },
            "growth": growth_est,
            "contact_coverage_pct": followup_coverage_pct,
            "note": (
                "operational regime signals indicating which death-timing endpoint to trust; "
                "NOT burden estimates (reporting-completeness and positivity are, by design, "
                "not case-count denominators)"
            ),
        }

    if math.isinf(doubling_used):
        imp_worked = f"({confirmed_deaths}/{cfr_central}) * 1 (plateau, r=0) = {imperial_central}"
    else:
        imp_worked = (
            f"({confirmed_deaths}/{cfr_central}) * "
            f"(1 + (ln2/{doubling_used:g})/{beta})^{alpha} = {imperial_central}"
        )
    if delay_anchor:
        head_worked = (
            f"crude {crude_central} (={confirmed_deaths}/({da_central:.3f} x {ifr_central})) "
            f"to delay-adjusted {delay_anchor['central']}; geom-mean central {cases_central} "
            f"(implied {m_central}x on {confirmed})"
        )
        head_result = (
            f"{cases_low}-{cases_high} (central {cases_central}; "
            f"crude->delay-adjusted death-timing bracket)"
        )
        # The result line is what the site shows under the range, so it says what each end is
        # (the high end sits near the confirmed-case count while the delay-adjusted fatality is
        # near the band's low edge) and that the range is an estimate, not a count.
        deaths_result = (
            f"{deaths_display['low']}-{deaths_display['high']} (central "
            f"{deaths_display['central']}; from deaths so far if {da_hi:.1%} of deaths are "
            f"recorded to eventual deaths among people infected so far if {da_lo:.1%} are; "
            "an estimate, not a count)"
        )
        deaths_worked = (
            f"crude {deaths_central} to delay-adjusted {da_deaths_central} at death "
            f"ascertainment {da_central:.3f}; across the band {da_lo}-{da_hi}, "
            f"{deaths_display['low']} to {deaths_display['high']}; central "
            f"{deaths_display['central']} (= {cases_central} x {ifr_central})"
        )
    else:
        head_worked = (
            f"{confirmed_deaths} / ({da_central:.3f} x {ifr_central}) = {cases_central}"
            f"  (implied {m_central}x on {confirmed} confirmed)"
        )
        head_result = f"{cases_low}-{cases_high} (central {cases_central})"
        deaths_worked = f"{confirmed_deaths} / {da_central:.3f} = {deaths_display['central']}"
        deaths_result = (
            f"{deaths_display['low']}-{deaths_display['high']} (central "
            f"{deaths_display['central']}; deaths so far if {da_hi:.1%} to {da_lo:.1%} of deaths "
            f"are recorded; an estimate, not a count)"
        )

    fatality_low, fatality_central, fatality_high = FATALITY_IF_ILL
    total_name = "people ill" if people_ill else "total infections"
    if people_ill:
        head_worked = (
            f"{confirmed_deaths} / ({da_central:.3f} x {fatality_central}) = {cases_central} "
            f"({m_central}x the {confirmed} confirmed)"
        )
        head_result = (
            f"{cases_low}-{cases_high} (central {cases_central}; middle 90% of results when "
            "both shares vary over their ranges)"
        )
        if delay_anchor:
            deaths_worked = (
                f"{confirmed_deaths} / {da_central:.3f} = {deaths_central} so far, "
                f"{da_deaths_central} counting deaths still to come; midpoint "
                f"{deaths_display['central']}; across the band {da_lo}-{da_hi}, "
                f"{deaths_display['low']} to {deaths_display['high']}"
            )
    infection_examples = [
        {"without_symptoms": share, "central": _round(cases_central / (1.0 - share))}
        for share in WITHOUT_SYMPTOMS_EXAMPLES
    ]
    level_row = (
        {
            "quantity": "People who may have fallen ill",
            "attribution": "Arcede LOVS",
            "provenance": "lovs",
            "equation": "people ill = confirmed deaths / (share of deaths recorded x share of ill people who die)",
            "inputs": {
                "confirmed_deaths": confirmed_deaths,
                "share_of_deaths_recorded": f"{da_lo}-{da_hi} (central {da_central:.3f})",
                "share_of_ill_people_who_die": f"{fatality_low}-{fatality_high} (central {fatality_central})",
            },
            "worked_central": head_worked,
            "result": head_result,
            "sources": PEOPLE_ILL_SOURCES[:2],
        }
        if people_ill
        else {
            "quantity": "Estimated total infections (death-anchored level model)",
            "attribution": "Arcede LOVS",
            "provenance": "lovs",
            "equation": "true infections = confirmed_deaths / (death_ascertainment x IFR); implied M_stock = true infections / confirmed (derived, floats)",
            "inputs": {
                "confirmed_deaths": confirmed_deaths,
                "death_ascertainment": f"{da_lo}-{da_hi} (central {da_central:.3f})",
                "IFR_true": f"{ifr_lo}-{ifr_high} (central {ifr_central})",
                "derived_M_stock": f"{m_low}-{m_high} (central {m_central})",
            },
            "worked_central": head_worked,
            "result": head_result,
            "sources": [
                "Arcede LOVS true-burden capacity model (validated 2026-06-21; death anchor + anti-correlated IFR band, now recomputed each cycle from the live death:case ratio)",
                "Death anchor: deaths are the well-ascertained binding signal; positivity fell as testing rose (a widening net on a plateau, not hidden growth)",
            ],
        }
    )
    level_rows = [level_row]
    if people_ill:
        level_rows.append({
            "quantity": "Infections with no or mild symptoms (worked examples)",
            "attribution": "Arcede LOVS",
            "provenance": "lovs",
            "equation": "infections = people ill / (1 - share with no or mild symptoms)",
            "inputs": {"people_ill_central": cases_central},
            "worked_central": "; ".join(
                f"{cases_central} / (1 - {row['without_symptoms']}) = {row['central']}"
                for row in infection_examples
            ),
            "result": (
                f"{infection_examples[0]['central']} if a quarter, "
                f"{infection_examples[1]['central']} if a half; not measured in this outbreak"
            ),
            "sources": PEOPLE_ILL_SOURCES[2:],
        })

    result: dict[str, Any] = {
        "as_of": as_of,
        "severity_cfr": severity_cfr,
        "true_burden_nowcast": {
            "estimated_total_cases": {
                "low": cases_low,
                "central": cases_central,
                "high": cases_high,
                "provenance": "lovs",
                **({"population": "people_ill"} if people_ill else {}),
                "method": PEOPLE_ILL_METHOD if people_ill else (
                    "LOVS death-anchored range: crude death anchor (lower, deaths lag) to "
                    "delay-adjusted death anchor (upper, eventual deaths), geometric-mean "
                    "central; recomputed each cycle, multiplier derived"
                    if delay_anchor
                    else "LOVS death-anchored level model (true cases = confirmed_deaths / (death_ascertainment x IFR); recomputed each cycle, multiplier derived)"
                ),
                "multipliers": {"low": m_low, "central": m_central, "high": m_high},
                **(
                    {
                        "fatality_if_ill": list(FATALITY_IF_ILL),
                        "death_ascertainment": list(DEATH_ASCERTAINMENT_BAND),
                    }
                    if people_ill
                    else {
                        "crude_anchor": crude_anchor,
                        **({"delay_adjusted_anchor": delay_anchor} if delay_anchor else {}),
                    }
                ),
                "cross_check": {
                    "low": imperial_low,
                    "central": imperial_central,
                    "high": imperial_high,
                    "provenance": "external",
                    "method": (
                        "Imperial College MRC GIDA, Method 2 (deaths back-projection; total "
                        "symptomatic cases via CFR, a different denominator from the infection "
                        "headline)"
                    ) if not people_ill else (
                        "Imperial College MRC GIDA, Method 2 (deaths back-projection; people ill, "
                        "from recorded deaths only and the fatality of past outbreaks)"
                    ),
                    "doubling_time_days_used": (None if math.isinf(doubling_used) else doubling_used),
                    "growth_regime": growth_regime,
                    # The 95% interval on the floated doubling time, and where the value
                    # came from. Published so a downstream surface can render the SAME
                    # doubling time this band was built from instead of re-deriving it
                    # from a static constant and disagreeing with the band it sits beside.
                    "doubling_time_ci_95": (growth_est or {}).get("doubling_time_ci_95"),
                    "doubling_time_basis": (
                        "floated from the reconciliation-corrected incidence series"
                        if growth_regime not in ("insufficient_data", "assumed_frozen")
                        else f"static fallback {doubling}d ({growth_regime})"
                    ),
                    # When the doubling time is an upper bound, the band it produces is a
                    # FLOOR, not a central range: a faster true epidemic gives a larger
                    # growth correction and a larger band. Say so on the band itself so a
                    # consumer cannot read it as a symmetric estimate.
                    "estimate_kind": (growth_est or {}).get("estimate_kind") or "central",
                    "band_kind": (
                        "floor"
                        if (growth_est or {}).get("estimate_kind")
                        == "upper_bound_on_doubling"
                        else "range"
                    ),
                    "band_note": (
                        "FLOOR. The doubling time behind this band is an upper bound "
                        "(reported-case growth, ascertainment-confounded), so the true "
                        "band is at or above these values, never below."
                        if (growth_est or {}).get("estimate_kind")
                        == "upper_bound_on_doubling"
                        else None
                    ),
                    "ascertainment_confounding": (growth_est or {}).get(
                        "ascertainment_confounding"
                    ),
                },
            },
            "estimated_total_deaths": {
                "low": deaths_display["low"],
                "central": deaths_display["central"],
                "high": deaths_display["high"],
                "death_ascertainment_band": [da_lo, da_hi],
                **({"death_timing_bracket": death_timing_bracket} if death_timing_bracket else {}),
                "external_checks": external_death_checks.assess_against_band(
                    DEATH_ASCERTAINMENT_BAND
                ),
                "provenance": "lovs",
                "method": "LOVS death under-ascertainment correction"
                + (
                    " (range spans the death-ascertainment band and death timing: observed "
                    "deaths at the band's high edge to eventual deaths at its low edge"
                    + (")" if people_ill else "; the infections range spans death timing only)")
                    if delay_anchor
                    else " (range spans the death-ascertainment band)"
                ),
            },
            "ascertainment_gap": {
                "case_ascertainment": asc_central,
                "confirmed_vs_estimated_total_cases": [confirmed, cases_central],
                "estimated_unreported_cases": unreported,
                "provenance": "lovs",
            },
            **({"infection_examples": infection_examples} if people_ill else {}),
            **({"care_adjusted": care_adjusted} if care_adjusted else {}),
            **({"excess_fatality_decomposition": excess_fatality_decomposition} if excess_fatality_decomposition else {}),
            **({"convergence_signals": convergence_signals} if convergence_signals else {}),
        },
        "transmission_floor": {
            "new_cases_from_roster": {
                "low": floor_low,
                "spine": floor_spine,
                "high": floor_high,
            },
            "implied_cumulative_floor": cumulative_floor,
            "coverage_panel": {
                "followup_rate_pct": followup_coverage_pct,
                "unobserved_pct": unobserved_pct,
            },
        },
        "methodology": [
            *level_rows,
            {
                "quantity": (
                    "People who may have fallen ill (Imperial Method 2, cross-check on the same deaths)"
                    if people_ill
                    else "Estimated total infections (Imperial Method 2, external cross-check)"
                ),
                "attribution": (
                    "Imperial College MRC GIDA (external method, applied to the same confirmed deaths)"
                    if people_ill
                    else "Imperial College MRC GIDA (external method, shown as an independent validator)"
                ),
                "provenance": "external",
                "equation": "C = (D / CFR) * (1 + r/beta)^alpha,   r = ln(2) / doubling",
                "inputs": {
                    "D_confirmed_deaths": confirmed_deaths,
                    "CFR": cfr_band,
                    "doubling_days": doubling_band,
                    "onset_to_death_gamma": gamma_str,
                },
                "worked_central": imp_worked,
                "result": f"{imperial_low}-{imperial_high} (central {imperial_central})",
                "sources": [
                    "Imperial College MRC GIDA, Method 2 (deaths back-projection)",
                    "Rosello 2015 eLife onset-to-death gamma",
                    "US CDC outbreak-history CFR 55/169",
                ],
            },
            {
                "quantity": "Case ascertainment (reporting completeness)",
                "attribution": "Arcede LOVS",
                "provenance": "lovs",
                "equation": f"ascertainment = confirmed cases / estimated {total_name}",
                "inputs": {"confirmed": confirmed, "estimated_total_central": cases_central},
                "worked_central": f"{confirmed} / {cases_central} = {asc_central:.3f}",
                "result": f"{asc_central:.3f} [{asc_low:.3f}-{asc_high:.3f}]",
                "sources": ["LOVS deaths-anchored ascertainment (Nishiura 2009; Epiverse-TRACE cfr)"],
            },
            {
                "quantity": "Estimated total deaths (death under-ascertainment)",
                "attribution": "Arcede LOVS",
                "provenance": "lovs",
                "equation": "estimated deaths = confirmed deaths / death-ascertainment",
                "inputs": {
                    "confirmed_deaths": confirmed_deaths,
                    "death_ascertainment": f"{da_lo}-{da_hi}",
                },
                "worked_central": deaths_worked,
                "result": deaths_result,
                "sources": [
                    "LOVS: deaths at least as well ascertained as cases, up to near-complete",
                    *external_death_checks.source_lines(DEATH_ASCERTAINMENT_BAND),
                ],
            },
            {
                "quantity": "Estimated unreported cases (under-ascertainment)",
                "attribution": "Arcede LOVS",
                "provenance": "lovs",
                "equation": f"under-ascertainment = estimated {total_name} - confirmed cases",
                "inputs": {"estimated_total_central": cases_central, "confirmed": confirmed},
                "worked_central": f"{cases_central} - {confirmed} = {unreported}",
                "result": (
                    f"{unreported} people ill and not confirmed (central)"
                    if people_ill
                    else f"{unreported} cases not yet reported (central)"
                ),
                "sources": ["LOVS: tracked across snapshots as the surveillance-response signal"],
            },
            {
                "quantity": "Known-chain transmission floor (Module D)",
                "attribution": "Arcede LOVS",
                "provenance": "lovs",
                "equation": "floor = contacts under follow-up * per-contact secondary attack rate (adds to confirmed)",
                "inputs": {
                    "contacts": contacts_under_follow_up,
                    "secondary_attack_rate": (
                        f"{int(sar_lo * 100)}%-{int(sar_hi * 100)}% (spine {sar_spine * 100:.1f}%)"
                    ),
                },
                "worked_central": (
                    f"{contacts_under_follow_up} * [{sar_lo}, {sar_hi}] = "
                    f"[{floor_low}, {floor_high}]; floor on cumulative confirmed = "
                    f"{confirmed} + {floor_low} = {cumulative_floor}"
                ),
                "result": f"+{floor_low}-{floor_high} expected cases among known contacts (floor {cumulative_floor})",
                "sources": ["LOVS Module D; Mulongo 2025 BMC (3.7% spine); Dean 2016 / Bower 2016 exposure bounds"],
            },
        ],
    }

    # Delay-adjusted confirmed CFR methodology row (only when the series produced one),
    # so the public brief carries the worked, reproducible derivation alongside the rest.
    if severity_cfr is not None:
        adj = severity_cfr["confirmed_cfr_delay_adjusted_pct"]
        result["methodology"].append(
            {
                "quantity": "Delay-adjusted confirmed CFR (eventual lethality among confirmed)",
                "attribution": "Arcede LOVS",
                "provenance": "lovs",
                "equation": (
                    "cCFR_adj = confirmed deaths / sum_t [new confirmed_t * F(T - t)],  "
                    "F = onset-to-death gamma CDF (Nishiura 2009 delay adjustment)"
                ),
                "inputs": {
                    "confirmed_deaths": confirmed_deaths,
                    "confirmed_cumulative": severity_cfr["confirmed_cumulative"],
                    "onset_to_death_gamma": gamma_str,
                    "resolved_denominator": severity_cfr["resolved_denominator"],
                },
                "worked_central": (
                    f"{confirmed_deaths} / {severity_cfr['resolved_denominator']} "
                    f"(delay-resolved denominator) = {adj['central']}%  "
                    f"(crude {severity_cfr['confirmed_cfr_crude_pct']}%)"
                ),
                "result": (
                    f"{adj['central']}% delay-adjusted (band {adj['low']}-{adj['high']}% over "
                    f"a {severity_cfr['onset_to_death_band_days'][0]}-"
                    f"{severity_cfr['onset_to_death_band_days'][1]}d onset-to-death mean); "
                    f"crude {severity_cfr['confirmed_cfr_crude_pct']}%"
                ),
                "sources": severity_cfr["sources"],
            }
        )

    if version == "v2":
        # Disclosed, never silent. When these differ the burden figures are frozen on the
        # last published data day, and the difference is a REPORTING gap, not observed zeroes.
        # v1 snapshots predate the field and are left byte-identical.
        result = {
            "as_of": result["as_of"],
            "analysis_as_of": analysis_as_of,
            "analysis_clock_lag_days": clock_lag_days,
            **{key: value for key, value in result.items() if key != "as_of"},
        }
    return enrich_estimate_contract(result)

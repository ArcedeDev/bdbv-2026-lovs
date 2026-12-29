#!/usr/bin/env python3
"""Write the spillover timing reference and surveillance context.

The headline follows publication order. The chart window spans CDC scenario
medians only. The two cumulative-count fits describe early surveillance.
Neither identifies growth before detection, so neither is inverted to date
the outbreak.

The snapshot updates the burden and mortality layers. Without --snapshot the
writer uses the original SitRep 44 example. See docs/spillover-timing.md.
"""
from __future__ import annotations

import argparse
import json
import math
from datetime import date, timedelta
from pathlib import Path
from statistics import linear_regression

from lovs import lovs_detection_depth_cdc, lovs_priors_bundibugyo

MODEL_VERSION = "lovs_spillover_backprojection-v2.2.0"
T0 = date.fromisoformat(str(lovs_detection_depth_cdc.CDC_MM7522E1["detection_anchor_date"]))
SI_A, SI_B = lovs_priors_bundibugyo.BUNDIBUGYO_PRIORS_STAGE_TWO.serial_interval_gamma
INCUBATION_GAMMA = lovs_priors_bundibugyo.BUNDIBUGYO_PRIORS_STAGE_TWO.incubation_gamma
INCUBATION_DAYS = (2, 21)

CITATIONS = (
    "Wamala JF, et al. EID 2010 (10.3201/eid1607.091525): Bundibugyo incubation median 7 d (range 2-20).",
    "Cori A, et al. AJE 2013 (10.1093/aje/kwt133): renewal-equation Rt.",
    "Wallinga J, Lipsitch M. Proc R Soc B 2007 (10.1098/rspb.2006.3754): R from growth rate r.",
)

# --- SitRep-44 dataset (provenance: INSP SitReps, reconciled LOVS snapshot) ----
CASES = {1: 8, 2: 13, 4: 33, 5: 51, 6: 64, 7: 83, 8: 91, 9: 101, 10: 105, 11: 106, 12: 121,
         13: 125, 14: 210, 15: 263, 16: 282, 17: 321, 18: 344, 19: 363, 20: 381, 21: 452,
         22: 507, 23: 534, 24: 569, 25: 617, 26: 654, 27: 695, 28: 708, 30: 801, 31: 827,
         32: 856, 33: 894, 34: 915, 35: 952, 36: 975, 37: 1023, 38: 1068, 39: 1114, 40: 1138,
         41: 1175, 42: 1223, 44: 1294}
DEATHS = {19: 63, 20: 65, 21: 84, 22: 88, 23: 93, 24: 103, 25: 117, 26: 129, 27: 138, 28: 141,
          30: 183, 31: 194, 32: 198, 33: 204, 34: 234, 35: 247, 36: 249, 37: 256, 38: 269,
          39: 279, 40: 293, 41: 306, 42: 323, 44: 362}  # confirmed-basis deaths, SitRep N
POS = {10: 35.6, 11: 35.6, 14: 27.8, 15: 77.1, 16: 36.5, 17: 66.6, 18: 30.3, 21: 32.6, 22: 30.0,
       23: 27.0, 24: 46.3, 25: 37.2, 26: 54.4, 27: 26.6, 28: 48.6, 30: 40.3, 31: 20.8, 32: 22.3,
       34: 12.7, 35: 34.6, 36: 20.8, 37: 35.2, 38: 13.2, 39: 43.0, 40: 31.1, 41: 25.0, 42: 25.4,
       44: 27.7}


def dt(n: int) -> date:
    return T0 + timedelta(days=n)


def _cumulative_diagnostic(counts: dict[int, int]) -> float:
    """Retain the legacy R fields for comparison with the original early fit only."""
    r = linear_regression(list(counts), [math.log(v) for v in counts.values()]).slope
    return round((1.0 + r / SI_B) ** SI_A, 2)


def _daily_incidence(cum: dict[int, int]) -> list[tuple[int, float]]:
    pts = sorted(cum.items())
    return [(n1, (c1 - c0) / (n1 - n0)) for (n0, c0), (n1, c1) in zip(pts, pts[1:])]


def _si_pmf(max_days: int = 40) -> list[float]:
    """Discretized serial-interval pmf w_s, s = 1..max_days (gamma CDF differences)."""
    def cdf(x: float) -> float:
        # regularized lower incomplete gamma via series (shape SI_A integer-ish)
        if x <= 0:
            return 0.0
        s = 0.0
        term = 1.0 / math.gamma(SI_A)
        # numerical integration of the gamma pdf (rate SI_B) on [0, x]
        n = 200
        h = x / n
        total = 0.0
        for i in range(n + 1):
            t = i * h
            pdf = (SI_B ** SI_A) * (t ** (SI_A - 1)) * math.exp(-SI_B * t) / math.gamma(SI_A) if t > 0 else 0.0
            total += pdf * h * (0.5 if i in (0, n) else 1.0)
        return total
    w = [cdf(s + 0.5) - cdf(s - 0.5) for s in range(1, max_days + 1)]
    z = sum(w)
    return [x / z for x in w]


def _renewal_rt(daily_inc: dict[int, float], window: int = 7) -> list[tuple[int, float]]:
    """Cori-2013 windowed Rt: R_t = sum(I over window) / sum(Lambda over window)."""
    w = _si_pmf()
    days = sorted(daily_inc)
    rt = []
    for t in days:
        if t < days[0] + 10:
            continue
        num = den = 0.0
        for tau in range(t - window + 1, t + 1):
            it = daily_inc.get(tau, 0.0)
            lam = sum(daily_inc.get(tau - s, 0.0) * w[s - 1] for s in range(1, min(len(w), tau - days[0]) + 1))
            num += it
            den += lam
        if den > 0:
            rt.append((t, num / den))
    return rt


def _withheld(r: float, reason: str) -> dict:
    return {
        "status": "withheld",
        "withheldReason": reason,
        "median": None,
        "iqr": None,
        "ci95": None,
        "rUsed": r,
        "note": "Historical cumulative-count diagnostic only. No date is inferred from this R.",
    }


def _day(iso: str, *, year: bool = True) -> str:
    day = date.fromisoformat(iso)
    return f"{day.day} {day:%B}" + (f" {day.year}" if year else "")


def _span(start: str, end: str) -> str:
    return f"{_day(start, year=start[:4] != end[:4])} – {_day(end)}"


def _headline(records: dict, cdc: dict) -> str:
    """Only describe findings available by the snapshot cutoff."""
    depth = records["detectionDepth"]
    findings = [
        f'{_day(depth["recordedOn"])}. Arcede LOVS estimated a {depth["probability"]:.1%} chance of '
        f'at least {depth["minimumGenerations"]} undetected generations and gave no start date.',
        f'{_day(cdc["publishedOn"])}. US CDC’s spillover estimates varied with assumed deaths '
        f'(scenario medians {cdc["window"]}).',
    ]
    if history := records.get("historical"):
        findings.append(
            f'{_day(history["publishedOn"])}. Arcede LOVS estimated a median spillover date of '
            f'{_day(history["median"])} (95% interval {_span(*history["ci95"])}).'
        )
    if genome := records.get("genomic"):
        month = date.fromisoformat(genome["month"] + "-01")
        findings.append(
            f'{_day(genome["publishedOn"])}. A genomic preprint dated the sampled viruses’ common '
            f'ancestor to {genome["period"]} {month:%B %Y} (95% HPDI {_span(*genome["hpdi95"])}). '
            'Spillover may have occurred at a different time.'
        )
    return " ".join(findings)


def _cdc_window(cdc: dict) -> dict:
    """Use the same range of scenario medians as the detection-depth section."""
    band = cdc["spillover_band"]
    start = date.fromisoformat(band["earliest_median"])
    end = date.fromisoformat(band["latest_median"])
    if cdc["detection_anchor_date"] != T0.isoformat():
        raise ValueError("CDC detection anchor disagrees with the surveillance record")
    if not start <= end < T0:
        raise ValueError("CDC scenario medians must be ordered and precede detection")
    return {
        "windowLabel": _span(start.isoformat(), end.isoformat()),
        "windowStart": start.isoformat(),
        "windowEnd": end.isoformat(),
        "basis": f'{cdc["report_id"]} range of median spillover dates across assumed death counts.',
        "modeled": True,
    }


def _published_references(as_of: date) -> dict:
    """Keep source vintages independent of the rolling snapshot and its priors."""
    path = Path(__file__).resolve().parent / "data" / "spillover-references.json"
    records = json.loads(path.read_text(encoding="utf-8"))
    # The May audit is dated by its public Git record, not a website launch.
    return {
        key: record for key, record in records.items()
        if date.fromisoformat(record.get("recordedOn") or record["publishedOn"]) <= as_of
    }


def _ascertainment_gap(snapshot: dict | None) -> dict:
    """Keep the live burden separate from the historical timing reference."""
    if snapshot is None:
        # Standalone SitRep 44 example.
        observed, deaths = CASES[44], DEATHS[44]
        central, estimated_deaths, ascertainment = 3235, 440, 0.40
        multipliers = [2.0, 3.6]
        band = [round(observed * m) for m in multipliers]
        unreported = central - observed
    else:
        observed = int(snapshot["reported_counts"]["confirmed"]["primary"])
        conv = snapshot["convergence"]
        deaths = int(conv["severity_cfr"]["confirmed_deaths"])
        burden = conv["true_burden_nowcast"]
        estimated_deaths = round(burden["estimated_total_deaths"]["central"])
        cases = burden["estimated_total_cases"]
        central = int(cases["central"])
        band = [int(cases[k]) for k in ("low", "high")]
        multipliers = [float(cases["multipliers"][k]) for k in ("low", "high")]
        gap = burden["ascertainment_gap"]
        ascertainment = float(gap["case_ascertainment"])
        unreported = int(gap["estimated_unreported_cases"])
    return {
        "caseAscertainment": ascertainment,
        "hiddenCaseFraction": round(1.0 - ascertainment, 2),
        "confirmedCumulative": observed,
        "trueCumulativeCentral": central,
        "trueCumulativeBand": band,
        "unreportedCases": unreported,
        "confirmedDeaths": deaths,
        "trueDeathsCentral": estimated_deaths,
        "uncountedDeaths": estimated_deaths - deaths,
        "observedWindowMultiplier": round(central / observed, 2),
        "observedWindowMultiplierBand": multipliers,
        "note": "The snapshot estimates the gap in reporting at the cutoff. It cannot date the first infection.",
    }


def analyze(snapshot: dict | None = None) -> dict:
    early_end = dt(max(CASES))
    as_of = date.fromisoformat(snapshot["data_as_of"]) if snapshot is not None else early_end
    if as_of < early_end:
        raise ValueError("The early surveillance record requires a snapshot through SitRep 44")
    gap = _ascertainment_gap(snapshot)
    # The original June snapshot predates the detection_depth_cdc field.
    if snapshot is not None and "detection_depth_cdc" in snapshot:
        cdc = snapshot["detection_depth_cdc"]
    else:
        cdc = lovs_detection_depth_cdc.compute_cdc_detection_depth(SI_A / SI_B, as_of.isoformat())
    window = _cdc_window(cdc)
    middle = str(lovs_detection_depth_cdc.CDC_MM7522E1["spillover_median_100_death"])
    if not window["windowStart"] <= middle <= window["windowEnd"]:
        raise ValueError("CDC 100-death median must lie inside the scenario band")
    records = _published_references(as_of)
    cdc_estimate = {
        "window": window["windowLabel"],
        "mediansByAssumedDeaths": {"50": window["windowEnd"], "100": middle, "200": window["windowStart"]},
        "publishedOn": lovs_detection_depth_cdc.CDC_MM7522E1["published_on"],
        "source": cdc["report_id"],
        "url": cdc["report_url"],
    }

    inc = _daily_incidence(CASES)
    plateau = [v for n, v in inc if n > 28]
    plateau_per_day = round(sum(plateau) / len(plateau), 1)
    pos_early = round(sum(POS[n] for n in POS if n <= 22) / len([n for n in POS if n <= 22]))
    pos_recent = round(sum(POS[n] for n in POS if n >= 30) / len([n for n in POS if n >= 30]))

    case_r = _cumulative_diagnostic({n: v for n, v in CASES.items() if 12 <= n <= 24})
    death_r = _cumulative_diagnostic(DEATHS)

    # daily incidence dict (interpolate cumulative confirmed to per-day, then difference)
    cum_pts = sorted(CASES.items())
    daily = {}
    for (n0, c0), (n1, c1) in zip(cum_pts, cum_pts[1:]):
        per = (c1 - c0) / (n1 - n0)
        for n in range(n0 + 1, n1 + 1):
            daily[n] = per
    rt_series = _renewal_rt(daily)

    return {
        "schemaVersion": 2,
        "modelVersion": MODEL_VERSION,
        "asOf": as_of.isoformat(),
        "detectionAnchor": {"date": T0.isoformat(), "label": "First confirmed case reported", "source": "INSP / WHO"},
        "headline": _headline(records, cdc_estimate),
        "spillover": window,
        "references": records,
        "decomposition": {
            "rBasis": "cumulative",
            "dataAsOf": early_end.isoformat(),
            "confirmedTracksDetection": True,
            "incidencePlateauPerDay": plateau_per_day,
            "positivityEarlyPct": pos_early,
            "positivityRecentPct": pos_recent,
            "caseAscertainment": gap["caseAscertainment"],
            "trueBurden": gap["trueCumulativeCentral"],
            "rCaseConfounded": case_r,
            "rDeathCleaner": death_r,
            "rtNowApprox": round(sum(v for _, v in rt_series[-5:]) / 5, 2) if rt_series else None,
        },
        "ascertainmentGap": gap,
        "timeSemantics": {
            "caseDatesAre": "report / laboratory-confirmation date",
            "incubationDays": list(INCUBATION_DAYS),
            "note": (
                "Reports follow infection. The incubation prior has a mean of about "
                f"{INCUBATION_GAMMA[0] / INCUBATION_GAMMA[1]:.0f} days. "
                "The growth diagnostics and Rt describe the early surveillance series through "
                f"{early_end.isoformat()}. Burden and mortality refer to the snapshot cutoff."
            ),
        },
        "mortality": {
            "confirmedDeaths": gap["confirmedDeaths"],
            "estimatedDeaths": gap["trueDeathsCentral"],
            "note": "The difference reflects estimated underreporting across the outbreak.",
        },
        "estimates": {
            "deathAnchored": _withheld(
                death_r, "Cumulative death reports cannot establish the growth rate before detection."
            ),
            "confirmedCurve": {
                **_withheld(case_r, "Changes in case detection affect the growth of reported counts."),
                "reframe": "Early surveillance context only.",
            },
            "cdcTimeBased": cdc_estimate,
        },
        "series": {
            "incidence": [{"date": dt(n).isoformat(), "perDay": round(v, 1)} for n, v in inc],
            "positivity": [{"date": dt(n).isoformat(), "pct": POS[n]} for n in sorted(POS)],
            "rt": [{"date": dt(n).isoformat(), "rt": round(v, 2)} for n, v in rt_series],
        },
        "caveats": (
            "The window spans CDC scenario medians. It excludes uncertainty within each scenario. "
            "LOVS withholds both cumulative-count dates."
        ),
        "citations": [*CITATIONS, f'{cdc["report_id"]} (external model). {cdc["report_url"]}'],
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--emit", help="write the artifact JSON to this path")
    ap.add_argument("--snapshot", type=Path, help="LOVS snapshot JSON with current burden data")
    args = ap.parse_args()
    art = analyze(json.loads(args.snapshot.read_text(encoding="utf-8")) if args.snapshot else None)
    print(f"{art['modelVersion']}  as of {art['asOf']}")
    print(art["headline"])
    for name in ("deathAnchored", "confirmedCurve"):
        print(f"  {name} withheld. {art['estimates'][name]['withheldReason']}")
    if args.emit:
        with open(args.emit, "w") as fh:
            json.dump(art, fh, indent=2)
        print(f"  wrote {args.emit}")


if __name__ == "__main__":
    main()

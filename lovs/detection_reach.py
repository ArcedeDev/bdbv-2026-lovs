# SPDX-License-Identifier: Apache-2.0
"""Detection-reach indicators from the reviewed SitRep promotions.

Per edition and per month: alerts recorded per day, the share of alerts printed as verified
within 24 hours, the share validated as suspected cases, the share of confirmed deaths outside
treatment centers, and new confirmed cases per day covered. These describe how far the
response's detection reaches; they are not measures of speed, because no edition prints the
time from symptom onset to isolation.

Rules:
  * values are as printed in the reviewed promotion; nothing is imputed;
  * a share is computed only when both of its parts are printed in the same edition, and an
    edition that cannot carry a value records why (never a silent skip);
  * monthly shares are pooled (sum of numerators over sum of denominators), not averaged;
  * a new-confirmed count reconciled from a cumulative difference across a gap is spread over
    the days it covers; only a movement basis that opens with RECONCILED_BASIS does this,
    because bases are free text and some mention the phrase to deny it (SitRep 173);
  * one row per data date: a later SitRep on the same data date wins, as in
    lovs/sitrep_overlays.py, and the row names the earlier edition;
  * an artifact built for a date holds no edition dated after it;
  * laboratory positivity is excluded: the national positive count equals the day's new
    confirmed cases by construction, and its denominator is often unreconciled;
  * only numbers and the fixed text in this module reach the artifact.

The artifact is built up to the released snapshot's data date (data_as_of in
data/live-bdbv-2026-output.json), so it always matches the release it ships with.

    python3 -m lovs.detection_reach --write   # rebuild data/detection-reach.json
    python3 -m lovs.detection_reach           # check: fail if the committed file differs
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import pathlib
import sys
import tempfile
from typing import Any, Iterable, Mapping

from lovs.sitrep_promotions import load_reviewed_promotions

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
ARTIFACT_PATH = REPO_ROOT / "data" / "detection-reach.json"
SNAPSHOT_PATH = REPO_ROOT / "data" / "live-bdbv-2026-output.json"
SCHEMA_VERSION = "detection-reach/v1"

RECONCILED_BASIS = "reconciled from the cumulative difference"
SHARES = ("verified_same_day_share", "validated_suspect_share", "deaths_outside_treatment_centers_share")
EDITION_KEYS = frozenset({
    "sitrep", "data_as_of", "source_id",
    "alerts_reported", "alerts_verified_same_day", "validated_as_suspect",
    "deaths_outside_treatment_centers", "deaths_in_treatment_centers",
    "new_confirmed", "new_confirmed_days_covered",
    *SHARES, "gaps", "same_date_earlier_sitreps",
})
GAP_REASONS = frozenset({
    "alerts_reported not printed",
    "alerts reported is zero",
    "verified count not printed",
    "verified exceeds alerts reported",
    "validated count not printed",
    "validated exceeds alerts reported",
    "death setting not printed",
    "no confirmed deaths printed",
    "new confirmed not printed",
})

DEFINITIONS = {
    "alerts_reported": (
        "Alerts recorded in the edition's alert table for the day. Before SitRep 84 the table "
        "counted alerts of the day including alerts carried from the day before."
    ),
    "verified_same_day_share": (
        "Alerts printed as verified (checked against the case definition) within 24 hours, divided "
        "by alerts recorded; monthly values are pooled over editions that print both."
    ),
    "validated_suspect_share": (
        "Alerts validated as suspected cases, divided by alerts recorded. Printed from SitRep 84; "
        "earlier editions print suspected cases of the day, a different count not combined here."
    ),
    "deaths_outside_treatment_centers_share": (
        "Confirmed deaths of the day outside a treatment or transit center, divided by all confirmed "
        "deaths of the day. Confirmed deaths only; a death outside a treatment center can still be in "
        "an ordinary health facility."
    ),
    "new_confirmed_per_day": (
        "New confirmed cases notified, per day covered; a count reconciled from a cumulative difference "
        "across a gap is spread over the days it covers."
    ),
}
CAVEATS = (
    "These indicators describe how far detection reaches, not how fast it works: no edition prints the "
    "time from symptom onset to isolation.",
    "The alert series is not comparable across all editions: the provinces reporting alerts and the "
    "alert table's definition changed over time.",
    "Laboratory positivity is not included: the national positive count equals the day's new confirmed "
    "cases by construction, and its denominator is often unreconciled.",
    "Values are as printed in the national public health institute's daily situation reports, as "
    "reviewed in this repository; nothing is imputed.",
)


def _count(value: Any, sitrep: int, field: str) -> int | None:
    """A printed count, or None when not printed. Anything else fails loudly."""
    if value is None:
        return None
    if isinstance(value, bool):
        raise ValueError(f"SitRep {sitrep} {field}: boolean {value!r} where a count was expected")
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if not isinstance(value, int) or value < 0:
        raise ValueError(f"SitRep {sitrep} {field}: unexpected value {value!r}")
    return value


def _share(numerator: int | None, denominator: int | None, *, missing_num: str,
           missing_den: str, above: str) -> tuple[float | None, str | None]:
    if denominator is None:
        return None, missing_den
    if numerator is None:
        return None, missing_num
    if denominator == 0:
        return None, "alerts reported is zero"
    if numerator > denominator:
        return None, above
    return round(numerator / denominator, 4), None


def _one_per_data_date(promotions: Iterable[Mapping]) -> list[tuple[Mapping, list[int]]]:
    """(winning promotion, earlier SitRep numbers on the same data date), in date order."""
    by_date: dict[str, list[Mapping]] = {}
    for p in promotions:
        by_date.setdefault(p["data_as_of"], []).append(p)
    out = []
    for date in sorted(by_date):
        same = sorted(by_date[date], key=lambda p: int(p["sitrep_number"]))
        out.append((same[-1], [int(p["sitrep_number"]) for p in same[:-1]]))
    return out


def edition_rows(promotions: Iterable[Mapping]) -> list[dict]:
    """One row per data date (the later SitRep wins), in date order."""
    rows: list[dict] = []
    prev_date: dt.date | None = None
    for p, earlier in _one_per_data_date(promotions):
        sr = int(p["sitrep_number"])
        date = dt.date.fromisoformat(p["data_as_of"])
        figures = p.get("figures") or {}
        alerts = ((figures.get("operational_tables") or {}).get("alerts_total") or {})
        reported = _count(alerts.get("alerts_reported"), sr, "alerts_reported")
        verified = _count(alerts.get("alerts_verified_24h"), sr, "alerts_verified_24h")
        validated = _count(alerts.get("validated_as_suspect"), sr, "validated_as_suspect")
        outside = _count(figures.get("community_deaths_24h"), sr, "community_deaths_24h")
        inside = _count(figures.get("cte_deaths_24h"), sr, "cte_deaths_24h")
        new = _count(figures.get("new_confirmed_24h"), sr, "new_confirmed_24h")

        gap = (date - prev_date).days if prev_date else 1
        spread = (p.get("movement_basis") or "").strip().lower().startswith(RECONCILED_BASIS)
        days_covered = gap if (spread and gap > 1) else 1
        prev_date = date

        gaps: dict[str, str] = {}
        verified_share, why = _share(verified, reported, missing_num="verified count not printed",
                                     missing_den="alerts_reported not printed",
                                     above="verified exceeds alerts reported")
        if why:
            gaps["verified_same_day_share"] = why
        validated_share, why = _share(validated, reported, missing_num="validated count not printed",
                                      missing_den="alerts_reported not printed",
                                      above="validated exceeds alerts reported")
        if why:
            gaps["validated_suspect_share"] = why
        if outside is None or inside is None:
            outside_share = None
            gaps["deaths_outside_treatment_centers_share"] = "death setting not printed"
        elif outside + inside == 0:
            outside_share = None
            gaps["deaths_outside_treatment_centers_share"] = "no confirmed deaths printed"
        else:
            outside_share = round(outside / (outside + inside), 4)
        if new is None:
            gaps["new_confirmed"] = "new confirmed not printed"

        row = {
            "sitrep": sr,
            "data_as_of": p["data_as_of"],
            "source_id": p.get("source_id"),
            "alerts_reported": reported,
            "alerts_verified_same_day": verified,
            "validated_as_suspect": validated,
            "deaths_outside_treatment_centers": outside,
            "deaths_in_treatment_centers": inside,
            "new_confirmed": new,
            "new_confirmed_days_covered": days_covered,
            "verified_same_day_share": verified_share,
            "validated_suspect_share": validated_share,
            "deaths_outside_treatment_centers_share": outside_share,
            "gaps": gaps,
        }
        if earlier:
            row["same_date_earlier_sitreps"] = earlier
        rows.append(row)
    return rows


def _month_end(month: str) -> dt.date:
    year, mon = (int(x) for x in month.split("-"))
    first_next = dt.date(year + (mon == 12), mon % 12 + 1, 1)
    return first_next - dt.timedelta(days=1)


def monthly(rows: list[dict], *, as_of: str) -> list[dict]:
    """Monthly rollups: means of daily counts over printed days, pooled shares."""
    by_month: dict[str, list[dict]] = {}
    for r in rows:
        by_month.setdefault(r["data_as_of"][:7], []).append(r)
    out = []
    for month in sorted(by_month):
        rs = by_month[month]
        alerts = [r["alerts_reported"] for r in rs if r["alerts_reported"] is not None]
        new_rows = [r for r in rs if r["new_confirmed"] is not None]
        new_days = sum(r["new_confirmed_days_covered"] for r in new_rows)

        def pooled(share: str, num: str, den) -> tuple[float | None, int]:
            used = [r for r in rs if r[share] is not None]
            n = sum(r[num] for r in used)
            d = sum(den(r) for r in used)
            return (round(n / d, 4) if d else None), len(used)

        verified, n_verified = pooled("verified_same_day_share", "alerts_verified_same_day",
                                      lambda r: r["alerts_reported"])
        validated, n_validated = pooled("validated_suspect_share", "validated_as_suspect",
                                        lambda r: r["alerts_reported"])
        outside, n_outside = pooled("deaths_outside_treatment_centers_share", "deaths_outside_treatment_centers",
                                    lambda r: r["deaths_outside_treatment_centers"] + r["deaths_in_treatment_centers"])
        closes_on = _month_end(month)
        out.append({
            "month": month,
            "closes_on": closes_on.isoformat(),
            "editions": len(rs),
            "partial": closes_on > dt.date.fromisoformat(as_of),
            "alerts_per_day": round(sum(alerts) / len(alerts), 1) if alerts else None,
            "verified_same_day_share": verified,
            "validated_suspect_share": validated,
            "deaths_outside_treatment_centers_share": outside,
            "new_confirmed_per_day": round(sum(r["new_confirmed"] for r in new_rows) / new_days, 1) if new_days else None,
            "editions_with": {
                "alerts_reported": len(alerts),
                "verified_same_day_share": n_verified,
                "validated_suspect_share": n_validated,
                "deaths_outside_treatment_centers_share": n_outside,
                "new_confirmed": len(new_rows),
            },
        })
    return out


def build_artifact(promotions: Iterable[Mapping], *, as_of: str | None = None) -> dict:
    """The artifact over every promotion, or over those dated on or before ``as_of``.

    The promotions directory holds every reviewed edition on disk, including ones dated after
    a back-dated release; ``as_of`` keeps those out.
    """
    promotions = [p for p in promotions if as_of is None or p["data_as_of"] <= as_of]
    if not promotions:
        raise ValueError(f"no reviewed promotions on or before {as_of}" if as_of else "no reviewed promotions")
    rows = edition_rows(promotions)
    latest = rows[-1]
    return {
        "schema_version": SCHEMA_VERSION,
        "as_of": latest["data_as_of"],
        "latest_sitrep": latest["sitrep"],
        "source": "Reviewed SitRep promotions in data/sitrep_promotions (national public health institute daily situation reports).",
        "definitions": DEFINITIONS,
        "caveats": list(CAVEATS),
        "months": monthly(rows, as_of=latest["data_as_of"]),
        "editions": rows,
    }


def render(artifact: Mapping) -> str:
    return json.dumps(artifact, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def _atomic_write(path: pathlib.Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def snapshot_data_as_of(path: pathlib.Path = SNAPSHOT_PATH) -> str:
    """The released snapshot's data date, which bounds the artifact."""
    value = json.loads(path.read_text(encoding="utf-8")).get("data_as_of")
    if not isinstance(value, str):
        raise ValueError(f"{path.name}: data_as_of missing")
    return dt.date.fromisoformat(value).isoformat()


def current_text() -> str:
    """The artifact bytes for the released snapshot."""
    return render(build_artifact(load_reviewed_promotions(), as_of=snapshot_data_as_of()))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--write", action="store_true", help="rebuild and write the committed artifact")
    args = ap.parse_args(argv)
    text = current_text()
    if args.write:
        _atomic_write(ARTIFACT_PATH, text)
        print(f"wrote {ARTIFACT_PATH.relative_to(REPO_ROOT)}")
        return 0
    if not ARTIFACT_PATH.exists() or ARTIFACT_PATH.read_text(encoding="utf-8") != text:
        print(f"{ARTIFACT_PATH.relative_to(REPO_ROOT)} is stale: run python3 -m lovs.detection_reach --write",
              file=sys.stderr)
        return 1
    print(f"{ARTIFACT_PATH.relative_to(REPO_ROOT)} is current")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

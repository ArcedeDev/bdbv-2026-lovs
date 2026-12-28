# SPDX-License-Identifier: Apache-2.0
"""Detection-reach indicators from the reviewed SitRep promotions.

Per edition and per month: alerts recorded per day, the share of alerts printed as verified
within 24 hours, the share validated as suspected cases, the share of confirmed deaths outside
treatment centers, and new confirmed cases per day covered. These describe how far the
response's detection reaches. None of them measures how long anything took: no edition prints
the time from symptom onset to isolation.

Rules:
  * values are as printed in the reviewed promotion; nothing is imputed;
  * a share is computed only when both of its parts are printed in the same edition, and an
    edition that cannot carry a value records why, from GAP_REASONS (never a silent skip);
  * the alerts recorded are the alert table's `alerts_reported`, or `alerts_received` where an
    edition names the same column that way (SitReps 84 and 85: each edition's own verification
    rate is over that column, 1,070 of 1,141 and 1,318 of 1,318, verified equals validated plus
    invalidated, and the record computes SitRep 82's rate over "alerts received", 876 of 1335,
    with those 1335 stored as `alerts_reported`), or, before the alert table had its own block
    (SitReps 19 to 21), the Total row of `alerts_24h`;
  * an edition whose alert table carries a recorded source conflict is declared in
    ALERT_TABLE_CONFLICTS and carries no alert share;
  * monthly shares are pooled (sum of numerators over sum of denominators), not averaged;
  * one row per data date: a later SitRep on the same data date wins, as in
    lovs/sitrep_overlays.py, and the row names the earlier edition;
  * the days a new-confirmed count covers are declared, never read from prose: an edition that
    follows a gap in data dates must be in REVIEWED_GAP_EDITIONS with the days its count covers,
    or the build stops; more than one day is allowed only for a count whose movement basis says
    it was reconciled from the cumulative difference;
  * an artifact built for a date holds no edition dated after it;
  * laboratory positivity is excluded (see CAVEATS);
  * only numbers, source ids of a fixed form and the fixed text in this module reach the artifact.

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
import re
import sys
import tempfile
from typing import Any, Iterable, Mapping

from lovs.sitrep_promotions import load_reviewed_promotions

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
ARTIFACT_PATH = REPO_ROOT / "data" / "detection-reach.json"
SNAPSHOT_PATH = REPO_ROOT / "data" / "live-bdbv-2026-output.json"
SCHEMA_VERSION = "detection-reach/v1"

RECONCILED_BASIS = "reconciled from the cumulative difference"
SOURCE_ID = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")

# SitReps that follow a gap in data dates, with the days their new-confirmed count covers,
# each read from the edition's movement basis. Gaps at 30, 44, 46 and 77 carry 24-hour counts
# (no basis is promoted); 86's count is reconciled from the cumulative difference across two
# days; 173 says its "daily values are not cumulative differences from SR171".
REVIEWED_GAP_EDITIONS = {30: 1, 44: 1, 46: 1, 77: 1, 86: 2, 173: 1}

# SitReps whose alert table carries a recorded source conflict, so no alert share is formed.
# 84: the Nord-Kivu row prints 585 alerts received, 585 validated as suspect and 120 invalidated,
# so 705 verified out of 585 received; its validated column duplicates the received column. The
# record calls the national totals unaffected, but the national validated share it gives (948 of
# 1,141, 83%) is far above any other edition's (at most 47%), and the verified count (1,070) is
# validated plus invalidated (948 + 122), so it carries the same column; neither share is used.
# 208: the table's validated cells make 654 (482 + 172) and its invalidated cells 5,290, closing on all
# 5,944 alerts; the narrative prints 566 validated, which is the table's investigated column, and 5,856
# verified (566 + 5,290), with a 6.4% validated rate that matches neither count. The record withholds
# both national counts: they are printed, not missing.
ALERT_TABLE_CONFLICTS = {84, 208}
# Alert-table keys that print a verified or validated count on a basis other than the 24-hour
# verified count and the validated-as-suspect count; an edition with only these says so.
OTHER_VERIFIED_KEYS = ("alerts_verified", "alerts_verified_prose")
OTHER_VALIDATED_KEYS = ("alerts_validated", "alerts_validated_living", "alerts_validated_deaths")

SHARES = ("verified_24h_share", "validated_suspect_share", "deaths_outside_treatment_centers_share")
EDITION_KEYS = frozenset({
    "sitrep", "data_as_of", "source_id",
    "alerts_reported", "alerts_verified_24h", "validated_as_suspect",
    "deaths_outside_treatment_centers", "deaths_in_treatment_centers",
    "new_confirmed", "new_confirmed_days_covered",
    *SHARES, "gaps", "same_date_earlier_sitreps",
})
GAP_REASONS = frozenset({
    "alerts reported not printed",
    "alerts reported is zero",
    "alert table carries a recorded source conflict",
    "verified count not printed",
    "verified count withheld for a recorded source conflict",
    "verified printed on another basis",
    "verified exceeds alerts reported",
    "validated count not printed",
    "validated count withheld for a recorded source conflict",
    "validated printed on another basis",
    "validated exceeds alerts reported",
    "death setting not printed",
    "no confirmed deaths printed",
    "new confirmed not printed",
})

DEFINITIONS = {
    "alerts_reported": (
        "Alerts recorded in the edition's national alert table for the day. In July and early "
        "August, and in SitReps 207 to 225 (7 to 25 December), the count included alerts carried "
        "from the day before (SitReps 60, 82 and 207 to 225 print the split; SitRep 207 carries 324 of "
        "its 4,400, SitRep 208 carries 912 of its 5,944, SitRep 209 carries 211 of its 4,955, "
        "SitRep 210 carries 395 of its 4,593, SitRep 211 carries 299 of its 4,849, SitRep 212 "
        "carries 180 of its 4,787, SitRep 213 carries 395 of its 4,298, SitRep 214 "
        "carries 268 of its 4,724, SitRep 215 carries 496 of its 5,793, SitRep 216 "
        "carries 405 of its 4,531, SitRep 217 carries 965 of its 5,533, SitRep 218 carries 186 of its 5,361, SitRep 219 carries 268 of its 5,172, SitRep 220 carries 884 of its 4,553, SitRep 221 carries 419 of its 5,649, SitRep 222 carries 570 of its 5,665, SitRep 223 carries 631 of its 5,949, SitRep 224 carries 423 of its 5,362 and SitRep 225 carries 441 of its 4,150), so a "
        "rise at SitRep 207 is partly a "
        "change of definition; the table's definition "
        "and the provinces in it changed over time."
    ),
    "verified_24h_share": (
        "Alerts printed as verified against the case definition within 24 hours, divided by alerts "
        "recorded in the same edition. Printed from SitRep 84 (6 August); the alert tables of SitReps 84 "
        "and 208 carry recorded source conflicts and are left out, SitRep 212's verified count is withheld "
        "for a conflict between its narrative and a province line, and SitRep 162 prints a verified count "
        "without the 24-hour basis, which is not combined here."
    ),
    "validated_suspect_share": (
        "Alerts validated as suspected cases, divided by alerts recorded in the same edition. Printed "
        "from SitRep 84; SitReps 84 and 208 are left out for the same conflicts; earlier editions print suspected cases of the "
        "day, a different count not combined here."
    ),
    "deaths_outside_treatment_centers_share": (
        "Confirmed deaths of the day outside a treatment or transit center, divided by all confirmed "
        "deaths of the day. Confirmed deaths only; a death outside a treatment center can still be in "
        "an ordinary health facility."
        " SitRep 223 leaves every Ituri zone blank for deaths in treatment while its care section "
        "lists five confirmed there, so its split may be incomplete."
        " SitRep 224's cumulative deaths rise by four more than its day count, and the setting of "
        "those four is not printed."
    ),
    "new_confirmed_per_day": (
        "New confirmed cases summed over the month and divided by the days the counts cover. A count "
        "covers one day unless it was reconciled from the cumulative difference across a gap (SitRep "
        "86, two days). It can differ from the month's change in cumulative confirmed cases."
    ),
}
CAVEATS = (
    "These indicators describe how far detection reaches. None of them measures how long anything "
    "took: no edition prints the time from symptom onset to isolation.",
    "Neither the alert counts nor the shares are trends in transmission: the provinces reporting alerts "
    "and the alert table's definition changed over time, and each edition's figures cover the provinces "
    "in its own table.",
    "Laboratory positivity is not included: its denominator is often unreconciled, and in most editions "
    "that print both, the national positive count is the day's new confirmed cases.",
    "Values are as printed in the national public health institute's daily situation reports, as reviewed "
    "in this repository. Nothing is imputed; a count that covers more than one day is divided over those "
    "days only in the monthly per-day mean.",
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


def _alerts_recorded(tables: Mapping, sr: int) -> int | None:
    alerts = tables.get("alerts_total") or {}
    if alerts.get("alerts_reported") is not None:
        return _count(alerts["alerts_reported"], sr, "alerts_reported")
    if alerts.get("alerts_received") is not None:
        return _count(alerts["alerts_received"], sr, "alerts_received")
    total = (tables.get("alerts_24h") or {}).get("Total")
    if not alerts and isinstance(total, Mapping):
        return _count(total.get("alerts_reported"), sr, "alerts_24h.Total.alerts_reported")
    return None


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


def _days_covered(p: Mapping, sr: int, gap: int) -> int:
    if gap <= 1:
        return 1
    if sr not in REVIEWED_GAP_EDITIONS:
        raise ValueError(
            f"SitRep {sr} follows a gap of {gap} days in data dates: read its movement basis and declare "
            f"the days its new-confirmed count covers in lovs/detection_reach.py REVIEWED_GAP_EDITIONS"
        )
    days = REVIEWED_GAP_EDITIONS[sr]
    basis = (p.get("movement_basis") or "").strip().lower()
    if not 1 <= days <= gap or (days > 1 and not basis.startswith(RECONCILED_BASIS)):
        raise ValueError(f"SitRep {sr}: declared {days} days covered does not fit a gap of {gap} and its basis")
    return days


def edition_rows(promotions: Iterable[Mapping]) -> list[dict]:
    """One row per data date (the later SitRep wins), in date order."""
    rows: list[dict] = []
    prev_date: dt.date | None = None
    for p, earlier in _one_per_data_date(promotions):
        sr = int(p["sitrep_number"])
        date = dt.date.fromisoformat(p["data_as_of"])
        source_id = p.get("source_id")
        if source_id is not None and not SOURCE_ID.fullmatch(str(source_id)):
            raise ValueError(f"SitRep {sr}: source_id {source_id!r} is not a plain identifier")
        figures = p.get("figures") or {}
        tables = figures.get("operational_tables") or {}
        alerts = tables.get("alerts_total") or {}
        total_24h = (tables.get("alerts_24h") or {}).get("Total")
        # The table the gap reasons read: the alert block, or before it the 24-hour table's Total row.
        printed = alerts or (total_24h if isinstance(total_24h, Mapping) else {})
        reported = _alerts_recorded(tables, sr)
        verified = _count(alerts.get("alerts_verified_24h"), sr, "alerts_verified_24h")
        validated = _count(alerts.get("validated_as_suspect"), sr, "validated_as_suspect")
        outside = _count(figures.get("community_deaths_24h"), sr, "community_deaths_24h")
        inside = _count(figures.get("cte_deaths_24h"), sr, "cte_deaths_24h")
        new = _count(figures.get("new_confirmed_24h"), sr, "new_confirmed_24h")

        days_covered = _days_covered(p, sr, (date - prev_date).days if prev_date else 1)
        prev_date = date

        gaps: dict[str, str] = {}
        if sr in ALERT_TABLE_CONFLICTS:
            verified_share = validated_share = None
            gaps["verified_24h_share"] = gaps["validated_suspect_share"] = "alert table carries a recorded source conflict"
        else:
            other = lambda keys: any(printed.get(k) is not None for k in keys)  # noqa: E731
            # A printed count the record withholds for a source conflict is not a missing count.
            withheld = set(figures.get("withheld_source_conflict_fields") or [])
            verified_share, why = _share(
                verified, reported,
                missing_num=("verified count withheld for a recorded source conflict"
                             if "operational_tables.alerts_total.alerts_verified_24h" in withheld
                             else "verified printed on another basis" if other(OTHER_VERIFIED_KEYS)
                             else "verified count not printed"),
                missing_den="alerts reported not printed", above="verified exceeds alerts reported")
            if why:
                gaps["verified_24h_share"] = why
            validated_share, why = _share(
                validated, reported,
                missing_num=("validated count withheld for a recorded source conflict"
                             if "operational_tables.alerts_total.validated_as_suspect" in withheld
                             else "validated printed on another basis" if other(OTHER_VALIDATED_KEYS)
                             else "validated count not printed"),
                missing_den="alerts reported not printed", above="validated exceeds alerts reported")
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
            "source_id": source_id,
            "alerts_reported": reported,
            "alerts_verified_24h": verified,
            "validated_as_suspect": validated,
            "deaths_outside_treatment_centers": outside,
            "deaths_in_treatment_centers": inside,
            "new_confirmed": new,
            "new_confirmed_days_covered": days_covered,
            "verified_24h_share": verified_share,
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

        parts: dict[str, list[int] | None] = {}

        def pooled(share: str, num: str, den) -> tuple[float | None, int]:
            used = [r for r in rs if r[share] is not None]
            n = sum(r[num] for r in used)
            d = sum(den(r) for r in used)
            parts[share] = [n, d] if d else None
            return (round(n / d, 4) if d else None), len(used)

        verified, n_verified = pooled("verified_24h_share", "alerts_verified_24h",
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
            "alerts_per_day": round(sum(alerts) / len(alerts)) if alerts else None,
            "verified_24h_share": verified,
            "validated_suspect_share": validated,
            "deaths_outside_treatment_centers_share": outside,
            "new_confirmed_per_day": round(sum(r["new_confirmed"] for r in new_rows) / new_days, 1) if new_days else None,
            # The pooled [numerator, denominator] behind each share, so a reader can round once.
            "pooled": parts,
            "editions_with": {
                "alerts_reported": len(alerts),
                "verified_24h_share": n_verified,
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

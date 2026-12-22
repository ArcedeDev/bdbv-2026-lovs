# SPDX-License-Identifier: Apache-2.0
"""Confirmed deaths the SitRep counts in a province but in no health zone.

INSP prints these deaths on a row of their own under Ituri. The row grew almost
daily from SitRep 88 (10 August) to 493 deaths in SitRep 128 (19 September) and
has stood at 493 since, apart from one edition that allocated them and was
reversed the next day. It is therefore not a queue that empties after a few
weeks, and every surface that mentions it states what the reviewed editions
show: how many, in which province, and since when the number has not moved.
"""
from __future__ import annotations

import datetime as dt
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from lovs import sitrep_promotions

UNASSIGNED_ROW_TOKEN = "ventil"  # INSP labels the row "A ventiler", with or without accents
CARRIED_FORWARD = "not_published_carry_forward_latest_reviewed"
# Editions that print another number before the run counts as broken.
MAX_EXCEPTIONS = 2


@dataclass(frozen=True)
class UnassignedDeaths:
    data_as_of: str
    count: int
    # Set when one province holds all of them.
    province: str | None
    province_deaths: int | None
    # First data date of the current number, and later editions that printed another.
    unchanged_since: str
    exceptions: int
    previous_count: int | None

    @property
    def share_pct(self) -> float | None:
        return round(100 * self.count / self.province_deaths, 1) if self.province_deaths else None


def _int(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _count(promotion: Mapping[str, Any]) -> int | None:
    """Deaths in no named zone, or None when the edition publishes no zone table."""
    figures = promotion.get("figures") or {}
    table = figures.get("health_zone_table") or {}
    if not table.get("rows") or table.get("zone_attribution_status") == CARRIED_FORWARD:
        return None
    reconciliation = table.get("reconciliation") or {}
    printed = _int(reconciliation.get("unventilated_confirmed_deaths"))
    if printed is not None:
        return printed
    national = _int(reconciliation.get("national_confirmed_deaths_total"))
    named = _int(reconciliation.get("named_zone_confirmed_deaths"))
    return None if national is None or named is None else max(0, national - named)


def _province(promotion: Mapping[str, Any], count: int) -> tuple[str | None, int | None]:
    figures = promotion["figures"]
    table = figures["health_zone_table"]
    totals = figures.get("province_table") or table.get("province_totals") or []
    named: dict[str, int] = {}
    for row in table["rows"]:
        if UNASSIGNED_ROW_TOKEN not in str(row.get("zone") or "").lower():
            named[row.get("province")] = named.get(row.get("province"), 0) + (_int(row.get("confirmed_deaths")) or 0)
    for row in totals if isinstance(totals, list) else []:
        deaths = _int(row.get("confirmed_deaths"))
        if deaths is not None and deaths - named.get(row.get("province"), 0) == count:
            return str(row["province"]), deaths
    return None, None


def from_promotions(promotions: Iterable[Mapping[str, Any]], data_as_of: str) -> UnassignedDeaths | None:
    """The state on one data date, or None when no reviewed edition of that date prints a zone table."""
    series = [
        (str(promotion["data_as_of"])[:10], count, promotion)
        for promotion in sorted(promotions, key=lambda item: item["sitrep_number"])
        if (count := _count(promotion)) is not None and str(promotion["data_as_of"])[:10] <= data_as_of
    ]
    if not series or series[-1][0] != data_as_of:
        return None
    _, count, promotion = series[-1]
    since, exceptions, other = data_as_of, 0, 0
    for day, earlier, _ in reversed(series[:-1]):
        if earlier == count:
            since, exceptions = day, other
        else:
            other += 1
            if other > MAX_EXCEPTIONS:
                break
    province, province_deaths = _province(promotion, count) if count else (None, None)
    return UnassignedDeaths(
        data_as_of=data_as_of, count=count, province=province, province_deaths=province_deaths,
        unchanged_since=since, exceptions=exceptions,
        previous_count=series[-2][1] if len(series) > 1 else None,
    )


def load(data_as_of: str) -> UnassignedDeaths | None:
    return from_promotions(sitrep_promotions.load_reviewed_promotions(), data_as_of)


def _day(value: str) -> str:
    date = dt.date.fromisoformat(value)
    return f"{date.day} {date:%B}"


def count_sentence(count: int, province: str | None = None, share_pct: float | None = None) -> str:
    if not count:
        return "Every confirmed death is assigned to a health zone."
    noun, verb = ("death", "is") if count == 1 else ("deaths", "are")
    where = f" in {province}" if province else ""
    share = f" ({share_pct}% of the province's)" if province and share_pct is not None else ""
    return f"{count:,} confirmed {noun}{where}{share} {verb} not assigned to a health zone."


def effect_sentence(province: str | None = None) -> str:
    zones = f"{province} zones" if province else "the named zones"
    return (f"Death ratios for {zones} taken together are therefore too low; "
            "how much each zone is affected is not known.")


def statement(state: UnassignedDeaths) -> str:
    """What a reader must be told beside any per-zone death figure."""
    parts = [count_sentence(state.count, state.province, state.share_pct)]
    if state.count:
        if state.unchanged_since < state.data_as_of:
            apart = {0: "", 1: ", apart from one edition"}.get(
                state.exceptions, f", apart from {state.exceptions} editions")
            parts.append(f"INSP has printed the same number since {_day(state.unchanged_since)}{apart}.")
        elif state.previous_count:
            parts.append(f"The edition before printed {state.previous_count:,}.")
        parts.append(effect_sentence(state.province))
    return " ".join(parts)

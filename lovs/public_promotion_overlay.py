# SPDX-License-Identifier: Apache-2.0
"""Reviewed SitRep figures for the public dataset's daily and operational series.

The source manifest carries the operational figures of the editions up to
SitRep 117 and only headline fields after it, and some of its values predate a
later review. The dataset takes the figures listed here from the reviewed
promotion, with its corrections applied, and everything else from the manifest.

The list is fixed on purpose. A promotion is not always newer than the manifest:
SitReps 84 to 87 publish no health-zone table and their promotions carry
SitRep 83's, so zone tables stay with the manifest. Printed cells kept beside a
withheld value, prose variants and page numbers are never published as figures.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from lovs.sitrep_corrections import corrections_for

DAILY_FIELDS = ("new_confirmed_24h", "new_confirmed_deaths_24h", "community_deaths_24h", "cte_deaths_24h")
LAB_FIELDS = (
    "samples_collected", "samples_analyzed", "samples_positive", "positivity_percent", "new_confirmations",
    "samples_analyzed_ituri", "positive_results_ituri",
)
CONTACT_FIELDS = ("contacts_under_follow_up", "contacts_seen_24h", "followup_rate_pct")
ALERT_FIELDS = (
    "alerts_reported", "alerts_new", "alerts_report_j_minus_1", "alerts_live", "alerts_deceased",
    "alerts_verified_24h", "verification_rate_pct", "alerts_investigated", "investigation_rate_pct",
    "alerts_validated_living", "alerts_validated_deaths", "suspected_cases_day",
    "validated_as_suspect", "validated_living", "validated_deaths", "invalidated_living", "invalidated_deaths",
    "suspects_investigated", "suspects_not_investigated", "suspects_transferred",
)
PROVINCE_FIELDS = (
    "contactsUnderFollowUp", "contactsSeen", "followUpCoveragePct", "patientsInIsolation",
    "confirmedInIsolation", "suspectsInIsolation", "unclassifiedInIsolation", "bedOccupancyPct",
    "admissions24h", "escapes24h",
)
# Names some editions use for a listed field. Each series is published under one name.
ALIASES = {
    "new_confirmed_deaths_24h": "total_confirmed_deaths_24h",
    "operational_tables.contacts_total.contacts_seen_24h": "operational_tables.contacts_total.contacts_seen",
    "operational_tables.alerts_total.alerts_reported": "operational_tables.alerts_total.alerts_received",
}
# SitReps 84 and 85 of the manifest hold the suspects under the alert fields' names.
SUPERSEDED_BY = {
    "operational_tables.alerts_total.alerts_investigated": "operational_tables.alerts_total.suspects_investigated",
    "operational_tables.alerts_total.alerts_validated_suspects": "operational_tables.alerts_total.validated_as_suspect",
}
# The block's own scope note travels with the values most easily misread: a rate
# over the provinces that reported, and a sample total that may be our sum.
NOTED_FIELDS = {
    "lab_indicators_24h": ("samples_analyzed", "positivity_percent"),
    "operational_tables.contacts_total": ("followup_rate_pct",),
}
# The report prints one figure and the reviewed record holds an adjusted one: keep the printed one.
PRINTED_KEPT = {
    (64, "province_operational.national.suspectsInIsolation"): (
        "Printed value. The report's 252 confirmed and 460 suspected patients sum to 712, against the "
        "722 patients it prints in isolation."),
}
DERIVED_MOVEMENT = "reconciled from the cumulative difference"
_ABSENT = object()


def _get(mapping: Any, path: str) -> Any:
    for key in path.split("."):
        if not isinstance(mapping, Mapping) or key not in mapping:
            return _ABSENT
        mapping = mapping[key]
    return mapping


def _listed_paths(figures: Mapping[str, Any]) -> list[str]:
    provinces = _get(figures, "province_operational.byProvince")
    return [
        *DAILY_FIELDS,
        *(f"lab_indicators_24h.{field}" for field in LAB_FIELDS),
        *(f"operational_tables.contacts_total.{field}" for field in CONTACT_FIELDS),
        *(f"operational_tables.alerts_total.{field}" for field in ALERT_FIELDS),
        *(f"province_operational.national.{field}" for field in PROVINCE_FIELDS),
        *(
            f"province_operational.byProvince.{province}.{field}"
            for province in (provinces if isinstance(provinces, Mapping) else ())
            for field in PROVINCE_FIELDS
        ),
    ]


def _value(promotion: Mapping[str, Any], path: str) -> Any:
    figures = promotion["figures"]
    value = _get(figures, path)
    if value is _ABSENT and path in ALIASES:
        value = _get(figures, ALIASES[path])
    # Some editions state the day's counts only beside `figures`.
    if value in (_ABSENT, None) and path in DAILY_FIELDS and promotion.get(path) is not None:
        value = promotion[path]
    return value


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def overlay(
    manifest_values: Iterable[tuple[str, Any]],
    promotion: Mapping[str, Any],
    corrections: Iterable[Mapping[str, Any]],
) -> list[tuple[str, Any, str]]:
    """(field, value, note) rows for one edition.

    `promotion` is the corrected one. A listed field it holds as null is
    withheld, so the manifest's older value is dropped as well. A listed field
    it does not hold keeps the manifest's value.
    """
    values = dict(manifest_values)
    for name, alias in ALIASES.items():
        if alias in values:
            values = {(name if key == alias else key): value for key, value in values.items() if key != name}
    entries = corrections_for(corrections, promotion["sitrep_number"])
    updates = {path: _value(promotion, path) for path in _listed_paths(promotion["figures"])}
    updates.update({e["path"]: e["corrected"] for e in entries if e["path"] in values and e["path"] not in updates})
    for path, value in updates.items():
        if (promotion["sitrep_number"], path) in PRINTED_KEPT:
            continue
        if _is_number(value):
            if values.get(path) != value:
                values[path] = value
        elif value is not _ABSENT:
            values.pop(path, None)
    for old, new in SUPERSEDED_BY.items():
        if old in values and new in values and updates.get(old, _ABSENT) is _ABSENT:
            del values[old]

    notes = _notes(promotion, entries)
    return [(path, value, notes.get(path, "")) for path, value in values.items()]


def _notes(promotion: Mapping[str, Any], entries: list[Mapping[str, Any]]) -> dict[str, str]:
    """What a reader of a value must be told, by field."""
    figures = promotion["figures"]
    notes: dict[str, str] = {}
    for block, names in NOTED_FIELDS.items():
        found = _get(figures, block)
        text = (found.get("scope_note") or found.get("note")) if isinstance(found, Mapping) else None
        if text:
            notes.update({f"{block}.{name}": str(text) for name in names})
    alerts = _get(figures, "operational_tables.alerts_total")
    if isinstance(alerts, Mapping):
        prefix = "operational_tables.alerts_total."
        if alerts.get("investigation_rate_basis"):
            notes[prefix + "investigation_rate_pct"] = (
                "Share of the validated suspects who were investigated, not of all alerts.")
        if alerts.get("alerts_report_j_minus_1"):
            for field in ("alerts_reported", "alerts_live", "alerts_deceased"):
                notes[prefix + field] = "Includes alerts carried over from the day before."
    if str(promotion.get("movement_basis") or "").startswith(DERIVED_MOVEMENT):
        for field in ("new_confirmed_24h", "new_confirmed_deaths_24h"):
            notes[field] = "Our difference between cumulative totals; no 24-hour count was published for this edition."
    notes.update({path: note for (number, path), note in PRINTED_KEPT.items() if number == promotion["sitrep_number"]})
    # A correction's reason is written for exactly this value, so it replaces the general note.
    notes.update({entry["path"]: entry["reason"] for entry in entries})
    return notes

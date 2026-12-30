# SPDX-License-Identifier: Apache-2.0
"""Build the public-health export contract for the LOVS artifact repo."""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import pathlib
import sys
from collections import Counter
from collections.abc import Iterable, Mapping
from datetime import date, datetime, timedelta
from typing import Any

from lovs import lovs_evidence
from lovs import sitrep_overlays
from lovs import sitrep_promotions
from lovs import snapshot_contract
from lovs.forecast import public_register


REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
PUBLIC_EXPORT_SOURCE_PATH = pathlib.Path("data/public_export_source.json")
SOURCE_MANIFEST_PATH = pathlib.Path("data/public_source_manifest.json")
CALIBRATION_COMMITMENTS_PATH = pathlib.Path("data/public_calibration_commitments.json")

PUBLIC_CALIBRATION_STATUS_PATH = pathlib.Path("data/public_calibration_status.json")
PUBLIC_CALIBRATION_LEDGER_PATH = pathlib.Path("data/public_calibration_ledger.csv")
PUBLIC_PRECOMMITMENT_TARGETS_PATH = pathlib.Path("data/public_precommitment_targets.csv")
PUBLIC_BLINDSPOTS_PATH = pathlib.Path("data/public_blindspots.json")
PUBLIC_LATENCY_OBSERVATORY_PATH = pathlib.Path("data/public_latency_observatory.csv")
PUBLIC_NOWCAST_STATUS_PATH = pathlib.Path("data/public_nowcast_status.json")
PUBLIC_SNAPSHOT_PATH = pathlib.Path("data/public_snapshot.json")
PUBLIC_REPORTED_COUNTS_PATH = pathlib.Path("data/public_reported_counts.csv")
PUBLIC_ZONE_COUNTS_PATH = pathlib.Path("data/public_zone_counts_2026-05-29.csv")
PUBLIC_SOURCE_CONFLICTS_PATH = pathlib.Path("data/public_source_conflicts.json")
PUBLIC_SOURCE_INDEX_PATH = pathlib.Path("data/public_source_index.csv")
RELEASE_MANIFEST_PATH = pathlib.Path("data/release_manifest.json")

PUBLIC_DOC_PATHS = (
    pathlib.Path("METHODOLOGY_PUBLIC.md"),
    pathlib.Path("READONLY_INTERFACE_PUBLIC.md"),
    pathlib.Path("CALIBRATION_LEDGER_PUBLIC.md"),
    pathlib.Path("DATA_DICTIONARY.md"),
    pathlib.Path("LIMITATIONS.md"),
    pathlib.Path("CHANGELOG.md"),
)

SENSITIVE_PUBLIC_SNAPSHOT_KEYS = {
    "analysis_dependency_audit",
    "calibration_blocks",
    "calibration_clock",
    "confirmation_backlog_50",
    "corridors",
    "delay_prior",
    "evidence_chain_id",
    "evidence_chain_ids",
    "gamma_shape_rate",
    "generations",
    "hypothesis_id",
    "mode_b_hypotheses",
    "per_zone_under_ascertainment_bands",
    "publication_latency_50",
    "reporting_completeness_50",
    "risk_adj_lower_50",
    "risk_adj_lower_95",
    "risk_adj_upper_50",
    "risk_adj_upper_95",
    "risk_raw_lower_50",
    "risk_raw_upper_50",
    "sensitivity_delay_priors",
    "transmission",
    "visibility",
}

SOURCE_COUNT_FIELD_LABELS = {
    "cases_confirmed": "confirmed_cases",
    "cases_confirmed_drc": "confirmed_cases_drc",
    "cases_confirmed_uga": "confirmed_cases_uga",
    "cases_suspected": "suspected_cases",
    "cases_suspected_drc": "suspected_cases_drc",
    "cases_suspected_drc_approx": "suspected_cases_drc_approx",
    "cases_suspected_uga": "suspected_cases_uga",
    "deaths": "deaths",
    "deaths_approx": "deaths_approx",
    "deaths_drc": "deaths_drc",
    "deaths_uga": "deaths_uga",
    "officially_reported_at_that_date": "reported_cases_at_source_date",
}

STATIC_PUBLICATION_ARTIFACTS = (
    pathlib.Path("README.md"),
    pathlib.Path("PUBLIC_HEALTH_USE_CASES.md"),
    pathlib.Path("PUBLIC_ADAPTATION_GUIDE.md"),
    pathlib.Path("METHOD_CARDS_PUBLIC.md"),
    pathlib.Path("WORKED_SNAPSHOT_REVIEW.md"),
    pathlib.Path("CALIBRATION_RESOLUTION_PUBLIC.md"),
    pathlib.Path("CITATIONS.md"),
    pathlib.Path("CITATION.cff"),
    pathlib.Path("GLOSSARY.md"),
    pathlib.Path("LICENSE"),
    pathlib.Path("LICENSES.md"),
    pathlib.Path("NOTICE"),
    pathlib.Path("brief/brief.html"),
    pathlib.Path("brief/visuals/ascertainment_band_per_zone.png"),
    pathlib.Path("brief/visuals/ascertainment_band_per_zone.svg"),
    pathlib.Path("brief/visuals/corridor_risk.png"),
    pathlib.Path("brief/visuals/corridor_risk.svg"),
    pathlib.Path("brief/visuals/per_zone_snapshot.png"),
    pathlib.Path("brief/visuals/per_zone_snapshot.svg"),
    pathlib.Path("brief/visuals/pre_registration_timeline.png"),
    pathlib.Path("brief/visuals/pre_registration_timeline.svg"),
    pathlib.Path("brief/visuals/visibility_gap.png"),
    pathlib.Path("brief/visuals/visibility_gap.svg"),
    pathlib.Path("deliverables/brief.pdf"),
    pathlib.Path("deliverables/public-health-dataset/analysis_dependency_audit.csv"),
    pathlib.Path("deliverables/public-health-dataset/attribution_lag_disclosure.csv"),
    pathlib.Path("deliverables/public-health-dataset/calibration_ledger.csv"),
    pathlib.Path("deliverables/public-health-dataset/corrections_gaps.csv"),
    pathlib.Path("deliverables/public-health-dataset/corridors.csv"),
    pathlib.Path("deliverables/public-health-dataset/data_dictionary.csv"),
    pathlib.Path("deliverables/public-health-dataset/lovs-public-health-dataset.manifest.json"),
    pathlib.Path("deliverables/public-health-dataset/lovs-public-health-dataset.schema.json"),
    pathlib.Path("deliverables/public-health-dataset/lovs-public-health-dataset.xlsx"),
    pathlib.Path("deliverables/public-health-dataset/model_outputs.csv"),
    pathlib.Path("deliverables/public-health-dataset/per-zone_snapshot.csv"),
    pathlib.Path("deliverables/public-health-dataset/public_claim_audit.csv"),
    pathlib.Path("deliverables/public-health-dataset/reconciliation_residuals.csv"),
    pathlib.Path("deliverables/public-health-dataset/reported_counts.csv"),
    pathlib.Path("deliverables/public-health-dataset/snapshot_clocks.csv"),
    pathlib.Path("deliverables/public-health-dataset/sources.csv"),
    pathlib.Path("deliverables/public-health-dataset/staged_observations.csv"),
    pathlib.Path("deliverables/public-health-dataset/timeline.csv"),
    pathlib.Path("deliverables/public-health-dataset/zones.csv"),
    pathlib.Path("data/public_export_source.json"),
    pathlib.Path("data/public_source_manifest.json"),
    pathlib.Path("data/public_calibration_commitments.json"),
    pathlib.Path("data/natural_earth_outlines.json"),
    pathlib.Path("data/zones.json"),
    pathlib.Path("examples/README.md"),
    pathlib.Path("examples/local_aggregate_input.example.json"),
    pathlib.Path("examples/source_manifest_minimal.example.json"),
    pathlib.Path("examples/public_calibration_commitments.example.csv"),
    pathlib.Path("examples/review_public_methodology.py"),
    pathlib.Path("examples/review_local_aggregate.py"),
    pathlib.Path("examples/show_calibration_record.py"),
    pathlib.Path("examples/summarize_public_package.py"),
    pathlib.Path("schemas/README.md"),
    pathlib.Path("schemas/public_snapshot.schema.json"),
    pathlib.Path("schemas/public_source_manifest.schema.json"),
    pathlib.Path("schemas/public_calibration_status.schema.json"),
    pathlib.Path("schemas/public_blindspots.schema.json"),
    pathlib.Path("schemas/public_nowcast_status.schema.json"),
    pathlib.Path("schemas/local_aggregate_input.schema.json"),
)


def _read_json(relpath: pathlib.Path) -> Any:
    return json.loads((REPO_ROOT / relpath).read_text(encoding="utf-8"))


def _json_text(value: Any) -> str:
    return json.dumps(value, indent=2, sort_keys=True, ensure_ascii=True) + "\n"


def _csv_text(fieldnames: list[str], rows: Iterable[Mapping[str, Any]]) -> str:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=fieldnames, extrasaction="ignore", lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({key: _cell(row.get(key, "")) for key in fieldnames})
    return buffer.getvalue()


def _cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        return "|".join(str(item) for item in value)
    return str(value)


def _source_entries(manifest: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    entries = manifest.get("entries", [])
    if not isinstance(entries, list):
        return []
    return [entry for entry in entries if isinstance(entry, dict)]


# Operational suspected axis (point-prevalence, national-only, NEVER summed
# into confirmed). The cumulative suspected tier was retired 2026-06-02; these
# three keys carry the operational caseload split INRB publishes at the latest
# SitRep. They are routed out of the cumulative reported_counts surface into a
# distinct operational_status block.
_OPERATIONAL_SUSPECTED_KEYS: tuple[str, ...] = (
    "suspected_under_investigation",
    "suspected_in_isolation",
    "suspected_active",
)
# Retired cumulative suspected keys: stripped from the cumulative reported_counts
# surface entirely (no headline cumulative-suspected number is published).
_RETIRED_CUMULATIVE_SUSPECTED_KEYS: tuple[str, ...] = (
    "suspected",
    "suspected_cumulative",
)
# Snapshot date that anchors the operational caseload (the latest SitRep cutoff).
_OPERATIONAL_AS_OF = "2026-05-31"


def _reviewed_promotion_data_as_of(source_id: str) -> str:
    try:
        rows = sitrep_promotions.load_reviewed_promotions()
    except sitrep_promotions.SitRepPromotionError:
        return ""
    for row in rows:
        if row.get("source_id") == source_id:
            return str(row.get("data_as_of") or "")
    return ""


def _reviewed_promotion_by_number(number: int) -> dict[str, Any] | None:
    """Return the reviewed SitRep promotion payload for ``number``, or None.

    Source-of-truth for the province-burden overlay (SitRep #019 Table 1). Reads
    the same reviewed promotion store the refresh pipeline uses; degrades to None
    (overlay omitted) if no reviewed promotions exist rather than failing the
    whole public export.
    """
    try:
        by_number = sitrep_promotions.reviewed_promotions_by_number()
    except sitrep_promotions.SitRepPromotionError:
        return None
    return by_number.get(number)


def _reviewed_promotion_by_source_id(source_id: str | None) -> dict[str, Any] | None:
    if not source_id:
        return None
    try:
        rows = sitrep_promotions.load_reviewed_promotions()
    except sitrep_promotions.SitRepPromotionError:
        return None
    for row in rows:
        if row.get("source_id") == source_id:
            return row
    return None


def _operational_as_of(*rows: Mapping[str, Any] | None) -> str:
    for row in rows:
        if not isinstance(row, Mapping):
            continue
        source_id = str(row.get("primary_source_id") or "")
        data_as_of = _reviewed_promotion_data_as_of(source_id)
        if data_as_of:
            return data_as_of
    return _OPERATIONAL_AS_OF


def _reported_count_subobject(row: Mapping[str, Any]) -> dict[str, Any]:
    """Project a reported-count row to the public min/max/primary sub-object shape."""
    return {
        "primary": row.get("primary"),
        "min": row.get("min"),
        "max": row.get("max"),
        "primary_source_id": row.get("primary_source_id"),
        "conflicting_source_ids": list(row.get("conflicting_source_ids") or []),
    }


# Operational queue-field publication status (spec 2026-06-02 carry-forward):
#   - published       : the latest SitRep published this field fresh.
#   - carried_forward : the latest SitRep omitted the field, so the value is
#                       carried forward from a prior snapshot (its CountRange
#                       carries carried_forward_from / carried_forward_reason).
#   - omitted         : the field is not present at all (no value to surface).
# The `omitted` value is part of the published contract for completeness; a
# field with no value is dropped from the block entirely (never emitted with a
# null primary), so a surfaced sub-object is always either published or
# carried_forward.
_OPERATIONAL_STATUS_PUBLISHED = "published"
_OPERATIONAL_STATUS_CARRIED_FORWARD = "carried_forward"
_OPERATIONAL_STATUS_OMITTED = "omitted"


def _operational_subobject(row: Mapping[str, Any]) -> dict[str, Any]:
    """Project an operational queue-field row, carrying its publication status.

    Extends the reported-count sub-object shape with a publication `status` enum
    and, when the underlying CountRange carries forward from a prior snapshot,
    explicit `carriedForwardFrom` (ISO date, truncated to YYYY-MM-DD) and
    `carriedForwardReason` provenance. `_response_state()` copies these
    sub-objects verbatim, so the carry-forward provenance mirrors onto the
    national response axis without recomputation.
    """
    sub = _reported_count_subobject(row)
    carried_from = row.get("carried_forward_from")
    if carried_from:
        sub["status"] = _OPERATIONAL_STATUS_CARRIED_FORWARD
        sub["carriedForwardFrom"] = str(carried_from)[:10]
        reason = row.get("carried_forward_reason")
        if reason:
            sub["carriedForwardReason"] = str(reason)
    else:
        sub["status"] = _OPERATIONAL_STATUS_PUBLISHED
    return sub


def _operational_status(reported_counts: Mapping[str, Any]) -> dict[str, Any] | None:
    """Build the point-prevalence operational-status block (spec 2026-06-02).

    Sourced from the three operational suspected reported_counts keys. The block
    is explicitly non-cumulative, national-only, and never summed into confirmed.
    Returns None when none of the operational keys are present.
    """
    under_investigation = reported_counts.get("suspected_under_investigation")
    in_isolation = reported_counts.get("suspected_in_isolation")
    active_total = reported_counts.get("suspected_active")
    if under_investigation is None and in_isolation is None and active_total is None:
        return None
    block: dict[str, Any] = {
        "as_of": _operational_as_of(active_total, under_investigation, in_isolation),
        "basis": "point_prevalence_not_cumulative",
        "summable_into_confirmed": False,
        "note": (
            "Suspected cases pending classification at the latest SitRep, by "
            "published response-pipeline status. Some SitReps publish only part "
            "of the split; omitted subfields are not inferred. A point-in-time "
            "operational caseload, national-only, not a cumulative case count, "
            "and never added to confirmed."
        ),
    }
    if under_investigation is not None:
        block["suspected_under_investigation"] = _operational_subobject(
            under_investigation
        )
    if in_isolation is not None:
        block["suspected_in_isolation"] = _operational_subobject(in_isolation)
    if active_total is not None:
        block["active_suspected_total"] = _operational_subobject(active_total)
    return block


# ---------------------------------------------------------------------------
# Response-state surfacing (2026-06-02): per-zone contact follow-up, care, and
# escapes plus the consumed national operational axis.
# ---------------------------------------------------------------------------
#
# The national fields CONSUME the operational_status block built above (the
# suspected-retirement's single source of truth) and are NEVER recomputed here:
# responseState references that axis by value with an explicit
# `national_axis_source: "operational_status"` provenance tag. The per-zone
# figures are the ND-aware response-operations counts surfaced from the
# INRB-UMIE per-zone tables (loader: lovs.insp_per_zone_loader.load_response_state),
# carried into the source as `response_state_block`. Province roll-ups are
# aggregations OF the per-zone source via the zone->province map below, labelled
# province scope; they are never painted back onto individual zones, and a zone
# the source marks ND renders null ("not reported"), never zero, never
# backfilled.

# LOVS zone_id -> canonical province label. Derived from data/zones.json (COD
# health zones), normalised to the French INRB province labels used by the
# SitRep source (zones.json carries both "North Kivu" and "Nord-Kivu" for the
# same province; this map collapses that inconsistency). Only zones that can
# carry response data (the INRB-bridge COD zones) need an entry; an unmapped
# zone aggregates under province `null` rather than being invented into a
# province.
_ZONE_PROVINCE: Mapping[str, str] = {
    # Adja: SitRep #066 new affected health zone (Aru Territory, northern Ituri), with its
    # own GRID3 v8.0 polygon; never collapsed into a neighbouring zone.
    "adja": "Ituri",
    "ariwara": "Ituri",
    "aru": "Ituri",
    "kabondo": "Tshopo",
    "lubunga": "Tshopo",
    "makiso-kisangani-cod": "Tshopo",
    "mangobo": "Tshopo",
    # Wanie-Rukula: first confirmed 29 July, carried as a pending non-integrated row
    # through SitRep #079 and officially integrated by SitRep #080's 51-zone footprint.
    "wanie-rukula": "Tshopo",
    # (lubunga/mangobo now distinct GRID3 v8.0 display zones, no longer collapsed)
    "wamba": "Haut-Uele",
    "pawa": "Haut-Uele",
    "isiro": "Haut-Uele",
    "boma-mangbetu": "Haut-Uele",
    "rungu": "Haut-Uele",
    "aungba": "Ituri",
    "bambu": "Ituri",
    "boga": "Ituri",
    "bunia": "Ituri",
    "damas": "Ituri",
    "drodro": "Ituri",
    "fataki": "Ituri",
    "gety": "Ituri",
    "kilo": "Ituri",
    "kambala": "Ituri",
    "komanda": "Ituri",
    "lita": "Ituri",
    "logo": "Ituri",
    "lolwa": "Ituri",
    "mahagi-cod": "Ituri",
    "mambasa": "Ituri",
    "mandima": "Ituri",
    "mangala": "Ituri",
    "mongbwalu": "Ituri",
    "nia-nia": "Ituri",
    "nizi": "Ituri",
    "nyankunde": "Ituri",
    "rimba": "Ituri",
    "rwampara": "Ituri",
    "tchomia": "Ituri",
    "beni-cod": "Nord-Kivu",
    # Biena and Manguredjipa: SitRep #104's two new affected health zones, the
    # step from 58 to 60. Each keeps its own GRID3 v8.0 polygon and polygon
    # centroid; neither is collapsed into Lubero, Butembo, or another neighbour.
    "biena": "Nord-Kivu",
    "butembo": "Nord-Kivu",
    "goma-cod": "Nord-Kivu",
    "karisimbi-cod": "Nord-Kivu",
    "katwa": "Nord-Kivu",
    "kalunguta": "Nord-Kivu",
    # Kayna: SitRep #113 newly affected health zone (Nord-Kivu). Served on its
    # own GRID3 v8.0 polygon with a WorldPop in-polygon density-peak marker;
    # never collapsed into Lubero, Kirotshe or another neighbour.
    "kayna": "Nord-Kivu",
    "kyondo": "Nord-Kivu",
    # Lubero: SitRep #080 new affected health zone (first confirmed case, a death),
    # with its own GRID3 v8.0 polygon; never collapsed into a neighbouring zone.
    "lubero": "Nord-Kivu",
    "mabalako": "Nord-Kivu",
    "manguredjipa": "Nord-Kivu",
    "masereka": "Nord-Kivu",
    "musienene": "Nord-Kivu",
    # Mutwanga: SitRep #099 new affected health zone (Nord-Kivu), mapped to its
    # own GRID3 v8.0 polygon and WorldPop density-peak marker; never collapsed
    # into Beni, Oicha, or another neighbour.
    "mutwanga": "Nord-Kivu",
    "oicha": "Nord-Kivu",
    "vuhovi": "Nord-Kivu",
    "miti-murhesa": "Sud-Kivu",
    # SitRep #083 first-confirmed zones. The later compact editions retain the
    # 53-zone footprint but omit zone rows, so these labels must remain on the
    # carried response surface even when all zone-level operational metrics are
    # null.
    "gombari": "Haut-Uele",
    "bafwasende": "Tshopo",
    # SitRep #090 and #091 registered Buta (Bas-Uele) and the Tshopo health zone
    # into data/zones.json and the alias bridge but never here, so both zones
    # exported with a null province from 2026-08-12 onward. Backfilled with the
    # Viadana registration rather than left to drift further.
    "buta": "Bas-Uele",
    # Bulu: SitRep #119 opens Sud-Ubangi as the seventh affected province. It
    # carries its own GRID3 v8.0 polygon and a WorldPop in-polygon density-peak
    # marker; never collapse it into a neighbouring health zone.
    "bulu": "Sud-Ubangi",
    "tshopo-cod": "Tshopo",
    # Viadana: SitRep #096 new affected health zone (Bas-Uele), with its own GRID3
    # v8.0 polygon on the Haut-Uele frontier; never collapsed into Buta, which it
    # does not border.
    "viadana": "Bas-Uele",
    "ganga": "Bas-Uele",
    "dakwa": "Bas-Uele",
    # Dungu (Haut-Uele) and Alimbongo (Nord-Kivu, SitRep #141) were registered in
    # data/zones.json and the alias bridge but never here, so they exported a null
    # province. Backfilled with the Wapinda registration.
    "dungu": "Haut-Uele",
    "alimbongo": "Nord-Kivu",
    # Wapinda: SitRep #155 opens Nord-Ubangi as the eighth affected province. It
    # carries its own GRID3 v8.0 polygon and a WorldPop in-polygon density-peak
    # marker; never collapse it into a neighbouring health zone.
    "wapinda": "Nord-Ubangi",
    "yakoma": "Nord-Ubangi",
    # SitRep #181 (data 2026-11-11) newly lists Watsa in Haut-Uele. It keeps its
    # own registry marker; never collapse it into a neighbouring health zone.
    "watsa": "Haut-Uele",
    # SitRep #192 (data 2026-11-22) newly lists Kibirizi in Nord-Kivu. It keeps its
    # own registry marker; never collapse it into a neighbouring health zone.
    "kibirizi": "Nord-Kivu",
    "kamango": "Nord-Kivu",
}

# Contact follow-up coverage bands (spec): >=0.90 strong, 0.70-0.89 partial,
# <0.70 weak, and unknown when the ratio is not computable (either count ND).
_COVERAGE_STRONG = 0.90
_COVERAGE_PARTIAL = 0.70


def _coverage_band(coverage: float | None) -> str:
    if coverage is None:
        return "unknown"
    if coverage >= _COVERAGE_STRONG:
        return "strong"
    if coverage >= _COVERAGE_PARTIAL:
        return "partial"
    return "weak"


def _follow_up_coverage(
    contacts_seen: int | None, contacts_under_follow_up: int | None
) -> float | None:
    """seen / under-follow-up, or None when not computable (ND or zero base).

    A zero contacts-under-follow-up base yields None (no coverage is defined),
    never a divide-by-zero or a fabricated 0.0/1.0.
    """
    if (
        contacts_seen is None
        or contacts_under_follow_up is None
        or contacts_under_follow_up <= 0
    ):
        return None
    return round(contacts_seen / contacts_under_follow_up, 4)


def _response_zone_row(zone_id: str, raw: Mapping[str, Any]) -> dict[str, Any]:
    """Project one ND-aware per-zone response row for the public surface.

    `None` is preserved as JSON null ("not reported"); a real reported zero
    stays 0. `patients_in_care` is a care/isolation census and is never
    relabelled as a suspected case count.
    """
    traced = raw.get("contacts_under_follow_up")
    seen = raw.get("contacts_seen")
    care = raw.get("patients_in_care")
    escapes = raw.get("hospital_escapes")
    coverage = _follow_up_coverage(seen, traced)
    return {
        "province": _ZONE_PROVINCE.get(zone_id),
        "contacts_under_follow_up": traced,
        "contacts_seen": seen,
        "contact_follow_up_coverage": coverage,
        "coverage_band": _coverage_band(coverage),
        "patients_in_care": care,
        "hospital_escapes": escapes,
    }


def _sum_present(values: Iterable[int | None]) -> int | None:
    """Sum the non-null entries; None when every entry is null (all-ND province)."""
    present = [v for v in values if v is not None]
    return sum(present) if present else None


def _response_province_rollup(
    by_zone: Mapping[str, Mapping[str, Any]],
) -> dict[str, dict[str, Any]]:
    """Aggregate per-zone response figures up to province scope.

    Each province figure is the sum of the non-null per-zone values (None when
    every contributing zone is null for that metric). Coverage is recomputed
    from the province-summed seen/under-follow-up so it stays an aggregation of
    the source, never a per-zone value smeared across the province.
    """
    grouped: dict[str, list[Mapping[str, Any]]] = {}
    for zone_id, row in by_zone.items():
        province = _ZONE_PROVINCE.get(zone_id)
        if province is None:
            continue
        grouped.setdefault(province, []).append(row)
    out: dict[str, dict[str, Any]] = {}
    for province, rows in grouped.items():
        traced = _sum_present(r.get("contacts_under_follow_up") for r in rows)
        seen = _sum_present(r.get("contacts_seen") for r in rows)
        care = _sum_present(r.get("patients_in_care") for r in rows)
        escapes = _sum_present(r.get("hospital_escapes") for r in rows)
        coverage = _follow_up_coverage(seen, traced)
        out[province] = {
            "scope": "province",
            "zone_count": len(rows),
            "contacts_under_follow_up": traced,
            "contacts_seen": seen,
            "contact_follow_up_coverage": coverage,
            "coverage_band": _coverage_band(coverage),
            "patients_in_care": care,
            "hospital_escapes": escapes,
        }
    return out


def _response_state(
    source: Mapping[str, Any], operational_status: Mapping[str, Any] | None
) -> dict[str, Any] | None:
    """Assemble the responseState block (spec 2026-06-02).

    National fields CONSUME `operational_status` (built once by the suspected
    retirement) and are never recomputed; per-zone contacts/care/escapes are
    added from the source `response_state_block`; province roll-ups aggregate
    the per-zone source. Returns None when neither the national axis nor any
    per-zone response data is present.
    """
    block = source.get("response_state_block") or {}
    source_response_state = source.get("responseState") or {}
    province_current = (
        source_response_state.get("provinceCurrent")
        if isinstance(source_response_state, Mapping)
        else None
    )
    raw_by_zone = block.get("by_lovs_zone") or {}
    has_zone_data = isinstance(raw_by_zone, dict) and len(raw_by_zone) > 0
    if operational_status is None and not has_zone_data and not isinstance(province_current, Mapping):
        return None

    by_zone: dict[str, dict[str, Any]] = {}
    if has_zone_data:
        for zone_id, raw in sorted(raw_by_zone.items()):
            if isinstance(raw, dict):
                by_zone[zone_id] = _response_zone_row(zone_id, raw)

    out: dict[str, Any] = {
        "as_of": (operational_status or {}).get("as_of") or block.get("as_of"),
        "scope_note": (
            "Per-zone contact follow-up, care/isolation census, and hospital "
            "escapes from the INRB-UMIE per-health-zone response tables. Province "
            "figures are aggregations of the per-zone source, labelled province "
            "scope, never painted onto individual zones. A zone the source marks "
            "ND is reported as null (not reported), never zero. patients_in_care "
            "is a care/isolation census, never a case count and never a suspected "
            "case count."
        ),
    }
    if operational_status is not None:
        # CONSUME the national operational axis by value; never recompute it.
        national: dict[str, Any] = {
            "national_axis_source": "operational_status",
            "basis": operational_status.get("basis"),
            "summable_into_confirmed": operational_status.get(
                "summable_into_confirmed", False
            ),
        }
        for key in (
            "suspected_under_investigation",
            "suspected_in_isolation",
            "active_suspected_total",
        ):
            if key in operational_status:
                national[key] = operational_status[key]
        out["national"] = national
    if by_zone:
        # CLOCK HONESTY: the per-zone response tables stop earlier than the
        # headline (they trail to the latest non-ND response date, e.g.
        # 2026-05-30 against a 2026-05-31 headline). Surface that response-data
        # date as a DISTINCT `data_as_of` on the block, sourced from the per-zone
        # block, never the headline `as_of` and never differenced against it, so
        # the per-zone layer never claims to be as current as the headline.
        out["data_as_of"] = block.get("data_as_of")
        out["source_id"] = block.get("source_id")
        out["method_basis"] = block.get("method_basis")
        out["by_zone"] = by_zone
        out["by_province"] = _response_province_rollup(by_zone)
    if isinstance(province_current, Mapping) and province_current:
        province_current_date = province_current.get("dataAsOf") or province_current.get(
            "data_as_of"
        )
        if province_current_date:
            prior_data_as_of = out.get("data_as_of")
            if prior_data_as_of and prior_data_as_of != province_current_date:
                out.setdefault("per_zone_data_as_of", prior_data_as_of)
            out["data_as_of"] = province_current_date
        if province_current.get("sourceId") and not out.get("source_id"):
            out["source_id"] = province_current.get("sourceId")
        out["provinceCurrent"] = dict(province_current)
    return out


def _headline_evidence_chain_ids(
    reported_counts: Mapping[str, Any],
    reported_deaths: Mapping[str, Any],
    registry: Mapping[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Headline evidence-chain provenance for the public snapshot (redacted).

    Resolves, from each headline metric's ``primary_source_id``, the reviewed
    evidence chain that BACKS it (via ``lovs_evidence`` locator binding) and
    emits a per-metric entry. The public projection WITHHOLDS the raw
    ``ec:lovs:`` chain id (the sensitive needle the export scrubs) and instead
    publishes the chain's anchored source (``chain_source``, which the publish
    gate matches against the metric's ``primary_source_id``), the chain's review
    date, and a ``backed`` boolean. This makes the embedded chain a GENERATED
    consequence of the source: change the source and the backing chain changes.
    """
    reg = registry if registry is not None else lovs_evidence.load_registry()
    confirmed = reported_counts.get("confirmed") if isinstance(reported_counts, Mapping) else None
    deaths_confirmed = reported_deaths.get("confirmed") if isinstance(reported_deaths, Mapping) else None
    entries = lovs_evidence.headline_evidence_provenance(
        reg,
        confirmed_primary_source_id=(
            confirmed.get("primary_source_id") if isinstance(confirmed, Mapping) else None
        ),
        confirmed_deaths_primary_source_id=(
            deaths_confirmed.get("primary_source_id")
            if isinstance(deaths_confirmed, Mapping)
            else None
        ),
    )
    public_entries: list[dict[str, Any]] = []
    for entry in entries:
        chain_id = entry.get("evidence_chain_id")
        # Chain identifiers carry the source data date; review can happen later.
        chain = lovs_evidence.chain_by_id(reg, chain_id) if isinstance(chain_id, str) else None
        reviewed_at = chain.get("reviewed_at") if chain else None
        chain_date = reviewed_at[:10] if isinstance(reviewed_at, str) else None
        public_entries.append(
            {
                "metric": entry["metric"],
                "primary_source_id": entry["primary_source_id"],
                "chain_source": entry["chain_source"],
                "chain_reviewed_date": chain_date,
                "backed": entry["backed"],
            }
        )
    return public_entries


def _public_snapshot(
    source: Mapping[str, Any],
    manifest: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    attribution = source.get("attribution_lag_disclosure", {})
    zone_attributed_counts = {}
    for zone_id, row in sorted(source.get("zone_attributed_counts", {}).items()):
        zone_attributed_counts[zone_id] = {
            "confirmed": row.get("confirmed"),
            "source_id": row.get("source_id"),
            "source_published_at": row.get("source_published_at"),
            "province": row.get("province") or None,
        }

    source_review_geographies = []
    for row in source.get("source_review_geographies", []):
        source_review_geographies.append(
            {
                "zone_id": row.get("zone_id"),
                "zone_name": row.get("zone_name"),
                "province": row.get("province"),
                "confirmed": row.get("confirmed"),
                "suspected": row.get("suspected"),
                "deaths": row.get("deaths"),
                "source_id": row.get("source_id"),
                "source_published_at": row.get("source_published_at"),
                "report_date": row.get("report_date"),
                "publication_date": row.get("publication_date"),
                "review_status": "source_review",
            }
        )

    # Cumulative reported-counts surface: laboratory-confirmed cases are the only
    # cumulative case metric. The operational suspected caseload is routed to a
    # separate point-prevalence operational_status block and the retired
    # cumulative suspected tier is dropped entirely (2026-06-02 retirement). No
    # public surface sums confirmed and suspected.
    raw_reported_counts = source.get("reported_counts", {}) or {}
    cumulative_reported_counts = {
        key: value
        for key, value in raw_reported_counts.items()
        if key not in _OPERATIONAL_SUSPECTED_KEYS
        and key not in _RETIRED_CUMULATIVE_SUSPECTED_KEYS
    }
    operational_status = _operational_status(raw_reported_counts)

    # Confirmed deaths are a cumulative epidemiological metric on the headline
    # surface (the laboratory-anchored death tier, parallel to confirmed cases).
    # Today only the 'confirmed' death class is published; the schema guards the
    # absence of any class so a future suspected/probable death class flows
    # through automatically. Each class is projected to the same public
    # min/max/primary sub-object shape used by reported_counts.
    raw_reported_deaths = source.get("reported_deaths", {}) or {}
    reported_deaths = {
        death_class: _reported_count_subobject(row)
        for death_class, row in raw_reported_deaths.items()
        if isinstance(row, Mapping)
    }

    snapshot: dict[str, Any] = {
        "schema_version": "1.1",
        "snapshot_role": "public_source_snapshot",
        "outbreak_id": source.get("outbreak_id"),
        "as_of": source.get("as_of"),
        "data_as_of": source.get("data_as_of"),
        "scope": {
            "pathogen": "Bundibugyo virus",
            "countries": ["COD", "UGA"],
            "use": "Public-source situational awareness and source reconciliation.",
            "authority_notice": "Not an official dashboard, case-management system, forecast, travel advisory, or deployment recommendation.",
        },
        "reported_counts": cumulative_reported_counts,
        "affected_zones": source.get("affected_zones", []),
        "zone_attributed_counts": zone_attributed_counts,
        "source_review_geographies": source_review_geographies,
        "source_ids": source.get("sources", []),
        "source_conflict_note_count": len(source.get("source_conflict_notes", [])),
        "reporting_context": {
            "public_reporting_visibility": "limited",
            "zone_attribution_lag": attribution.get("narrative"),
            "machine_readable_model_outputs": "Excluded from this public export contract.",
        },
        "limitations": [
            "Public sources can disagree on confirmed, suspected, and death counts.",
            "National totals may be timelier than health-zone attribution.",
            "Source-review rows are descriptive public-source records, not new official classifications.",
            "Laboratory-confirmed cases and confirmed deaths are the only cumulative epidemiological counts; suspected counts are an operational point-prevalence snapshot, national-only, and never summed into confirmed.",
            "Quantitative model, calibration, and corridor-probability internals are not part of this public data contract.",
        ],
    }
    if reported_deaths:
        snapshot["reported_deaths"] = reported_deaths
    # Headline evidence-chain provenance: bind each headline metric's
    # primary_source_id to the reviewed chain that backs it (derived, never
    # hardcoded). Placed beside reported_counts/reported_deaths so a consumer can
    # see, on the headline surface, which chain stands behind 370/63.
    headline_chain_ids = _headline_evidence_chain_ids(
        cumulative_reported_counts, reported_deaths
    )
    if headline_chain_ids:
        snapshot["headline_evidence_chain_ids"] = headline_chain_ids

    # SitRep generation surfaces (the website renderer mirrors each into
    # its own camelCased key). All three are DERIVED from reviewed source-of-truth
    # so the published surface can never go stale against the headline source.
    #
    #  * confirmedDeathSeries -> timeline[].deathsConfirmed / deathsBasis: the
    #    apples-to-apples country-scope confirmed-death history. The broad
    #    register (timeline[].deaths) stays a separate suspected-basis series.
    #  * provinceBurden: the province confirmed/death floor from the same reviewed
    #    SitRep promotion as the headline count.
    #  * dateSemantics.sourceClocks[headline_count_endpoint]: the headline clock,
    #    derived from reported_counts.confirmed.primary_source_id; the generation
    #    invariant FAILs if a hand-edited clock ever drifts from that source.
    confirmed_primary_source_id = (
        (cumulative_reported_counts.get("confirmed") or {}).get("primary_source_id")
    )
    source_clocks = sitrep_overlays.headline_source_clock(confirmed_primary_source_id)
    sitrep_overlays.assert_headline_clock_matches_source(
        source_clocks, confirmed_primary_source_id
    )
    if source_clocks:
        snapshot.setdefault("date_semantics", {})["source_clocks"] = source_clocks

    death_series = sitrep_overlays.confirmed_death_series(manifest or {})
    if death_series:
        snapshot["confirmed_death_series"] = death_series

    burden_promotion = _reviewed_promotion_by_source_id(confirmed_primary_source_id)
    if burden_promotion is None:
        burden_promotion = _reviewed_promotion_by_number(19)
    if burden_promotion is not None:
        burden = sitrep_overlays.province_burden(burden_promotion)
        if burden:
            snapshot["province_burden"] = burden

    if operational_status is not None:
        snapshot["operational_status"] = operational_status
    response_state = _response_state(source, operational_status)
    if response_state is not None:
        snapshot["responseState"] = response_state
    return snapshot


def _public_source_conflicts(source: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "schema_version": "1.0",
        "outbreak_id": source.get("outbreak_id"),
        "as_of": source.get("as_of"),
        "data_as_of": source.get("data_as_of"),
        "notes": [
            {"note_id": f"conflict-{index:02d}", "text": _sanitize_conflict_note(note)}
            for index, note in enumerate(source.get("source_conflict_notes", []), start=1)
        ],
        "interpretation": "These notes document public-source disagreements and dating issues; they are not an official correction to authority reporting.",
    }


def _sanitize_conflict_note(note: str) -> str:
    if note.startswith("Spatial model source zones use"):
        return (
            "Health-zone source counts use the INRB-UMIE/INSP per-health-zone series "
            "(consortium build-2026-05-28-bb8b7d5, data as of 26 May 2026), which attributes "
            "109 confirmed cases across 18 monitored health zones. The DRC national and DRC + Uganda "
            "confirmed totals are higher; the difference is reported as unallocated and "
            "cross-border attribution-lag context rather than assigned to every health zone."
        )
    if note.startswith("CDC 24 May reports five Uganda cases"):
        return (
            "CDC 24 May reports five Uganda cases, but does not publish a zone-attributed count table. "
            "The DRC MoH dashboard exposes all-published-bulletins aggregate cards and sparse SitRep 009 rows; "
            "the aggregate is carried as official count evidence, while the latest sparse rows remain source-review "
            "pending cumulative PDF/table-label verification. One American national was evacuated from DRC to Germany "
            "and confirmed positive; a high-risk contact was reportedly transferred to Czechia. The reported Kinshasa "
            "case was deconfirmed by INRB and is not counted as confirmed."
        )
    return note


def _reported_count_rows(manifest: Mapping[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for entry in _source_entries(manifest):
        observations = entry.get("reported_count_observations", [])
        if isinstance(observations, list):
            for observation in observations:
                if not isinstance(observation, dict):
                    continue
                rows.append(
                    {
                        "source_id": entry.get("source_id"),
                        "publisher": entry.get("publisher"),
                        "published_at": entry.get("published_at"),
                        "retrieved_at": entry.get("retrieved_at"),
                        "source_tier": entry.get("source_tier"),
                        "country_scope": entry.get("country_scope", []),
                        "metric": observation.get("metric"),
                        "source_field": observation.get("source_field"),
                        "value": observation.get("value"),
                    }
                )
            continue
        normalized = entry.get("normalized_content", {})
        if not isinstance(normalized, dict):
            continue
        for path, key, value in _walk_count_fields(normalized):
            rows.append(
                {
                    "source_id": entry.get("source_id"),
                    "publisher": entry.get("publisher"),
                    "published_at": entry.get("published_at"),
                    "retrieved_at": entry.get("retrieved_at"),
                    "source_tier": entry.get("source_tier"),
                    "country_scope": entry.get("country_scope", []),
                    "metric": SOURCE_COUNT_FIELD_LABELS[key],
                    "source_field": ".".join(path),
                    "value": value,
                }
            )
    return sorted(
        rows,
        key=lambda row: (
            row.get("published_at") or "",
            row.get("source_id") or "",
            row.get("metric") or "",
        ),
    )


def _walk_count_fields(value: Any, prefix: tuple[str, ...] = ()) -> Iterable[tuple[tuple[str, ...], str, Any]]:
    if isinstance(value, dict):
        for key, item in value.items():
            path = (*prefix, key)
            if key in SOURCE_COUNT_FIELD_LABELS and not isinstance(item, (dict, list)):
                yield path, key, item
            if isinstance(item, dict):
                yield from _walk_count_fields(item, path)


def _zone_count_rows(source: Mapping[str, Any]) -> list[dict[str, Any]]:
    # Cumulative suspected tier retired 2026-06-02: the per-zone table carries
    # only the laboratory-confirmed cumulative metrics. The revision-cap kludge
    # (which zeroed and flagged per-zone suspected when the revised national
    # over-summed the stale per-zone table) is removed with it.
    block = source.get("insp_per_zone_block", {})
    rows: list[dict[str, Any]] = []
    for zone_id, row in sorted(block.get("by_lovs_zone", {}).items()):
        rows.append(
            {
                "zone_id": zone_id,
                "source_id": block.get("source_id"),
                "source_data_date": block.get("as_of_data_date"),
                "confirmed": row.get("confirmed"),
                "confirmed_deaths": row.get("confirmed_deaths"),
                "source_row_status": row.get("present_in_insp_classification"),
            }
        )
    return rows


def _source_index_rows(manifest: Mapping[str, Any]) -> list[dict[str, Any]]:
    rows = []
    for entry in _source_entries(manifest):
        rows.append(
            {
                "source_id": entry.get("source_id"),
                "publisher": entry.get("publisher"),
                "source_tier": entry.get("source_tier"),
                "published_at": entry.get("published_at"),
                "retrieved_at": entry.get("retrieved_at"),
                "data_as_of": entry.get("data_as_of"),
                "data_as_of_basis": entry.get("data_as_of_basis"),
                "country_scope": entry.get("country_scope", []),
                "license": entry.get("license"),
                "raw_archive_status": entry.get("raw_archive_status"),
                "content_hash": entry.get("content_hash"),
                "url": entry.get("url"),
            }
        )
    return sorted(rows, key=lambda row: (row.get("published_at") or "", row.get("source_id") or ""))


PUBLIC_CALIBRATION_LEDGER_FIELDS = [
    "ledger_id",
    "registered_at",
    "outbreak_id",
    "public_question",
    "source_geography",
    "target_geography",
    "horizon_days",
    "resolution_date",
    "resolution_source_policy",
    "geography_class",
    "forecast_type",
    "public_value_or_tier",
    "control_role",
    "status",
    "resolved_value",
    "score_after_resolution",
    "notes",
    "commitment_hash",
]


def _commitment_hash(row: Mapping[str, Any]) -> str:
    payload = {key: _cell(row.get(key, "")) for key in PUBLIC_CALIBRATION_LEDGER_FIELDS if key != "commitment_hash"}
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
    return _sha256_bytes(encoded)


def _public_calibration_rows(commitments: Mapping[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for item in commitments.get("commitments", []):
        if not isinstance(item, dict):
            continue
        row = {key: item.get(key, "") for key in PUBLIC_CALIBRATION_LEDGER_FIELDS if key != "commitment_hash"}
        row["commitment_hash"] = _commitment_hash(row)
        rows.append(row)
    return sorted(rows, key=lambda row: (row["registered_at"], row["ledger_id"]))


PUBLIC_PRECOMMITMENT_TARGET_FIELDS = [
    "target_id",
    "registered_at",
    "source_geography",
    "target_geography",
    "geography_class",
    "target_set_role",
    "public_value_or_tier",
    "inclusion_rationale",
    "horizon_days",
    "resolution_date",
    "status",
    "resolution_source_policy",
]


def _target_set_role(control_role: str) -> str:
    if "negative" in control_role:
        return "likely_negative_control"
    if "positive" in control_role:
        return "likely_positive_control"
    if "blindspot" in control_role:
        return "blindspot_watch"
    if "watchlist" in control_role or "watch" in control_role:
        return "watch_target"
    return "registered_target"


def _public_precommitment_target_rows(commitments: Mapping[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for row in _public_calibration_rows(commitments):
        rows.append(
            {
                "target_id": row["ledger_id"],
                "registered_at": row["registered_at"],
                "source_geography": row["source_geography"],
                "target_geography": row["target_geography"],
                "geography_class": row["geography_class"],
                "target_set_role": _target_set_role(row["control_role"]),
                "public_value_or_tier": row["public_value_or_tier"],
                "inclusion_rationale": row["notes"],
                "horizon_days": row["horizon_days"],
                "resolution_date": row["resolution_date"],
                "status": row["status"],
                "resolution_source_policy": row["resolution_source_policy"],
            }
        )
    return rows


def _parse_date(value: Any) -> date | None:
    if not isinstance(value, str) or not value:
        return None
    text = value[:10]
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def _days_between(start: Any, end: Any) -> int | str:
    start_date = _parse_date(start)
    end_date = _parse_date(end)
    if start_date is None or end_date is None:
        return ""
    return (end_date - start_date).days


def _snapshot_date(source: Mapping[str, Any]) -> str:
    as_of = source.get("as_of")
    if isinstance(as_of, str) and as_of:
        return as_of[:10]
    today = datetime.utcnow().date()
    return today.isoformat()


def overdue_open_commitments(
    commitments: Mapping[str, Any], as_of: Any, grace_days_by_pin_id: Mapping[str, int]
) -> list[dict[str, Any]]:
    """Open commitments whose resolution date plus evidence grace is before ``as_of``.

    ``as_of`` is the snapshot as_of of the release being built, never the wall clock, so
    a rebuild of one snapshot lists the same rows. The grace is the one the commitment's
    block registers (``grace_days_by_pin_id``); a row without a pin id has none.
    """
    as_of_day = _parse_date(as_of)
    if as_of_day is None:
        raise ValueError(f"overdue commitments are dated from the snapshot as_of, and {as_of!r} is not a date")
    overdue: list[dict[str, Any]] = []
    for item in commitments.get("commitments", []):
        if not isinstance(item, dict) or item.get("status") != "open":
            continue
        resolves = _parse_date(item.get("resolution_date"))
        if resolves is None:
            raise ValueError(f"open commitment {item.get('ledger_id')} has no resolution date")
        pin_id = item.get("pin_id")
        if pin_id and pin_id not in grace_days_by_pin_id:
            raise ValueError(
                f"open commitment {item.get('ledger_id')} names pin {pin_id}, which no operational ledger block registers"
            )
        grace = grace_days_by_pin_id[pin_id] if pin_id else 0
        if resolves + timedelta(days=grace) < as_of_day:
            overdue.append(
                {"ledger_id": item["ledger_id"], "resolution_date": resolves.isoformat(), "evidence_grace_days": grace}
            )
    return sorted(overdue, key=lambda row: (row["resolution_date"], row["ledger_id"]))


def _public_calibration_status(
    source: Mapping[str, Any], commitments: Mapping[str, Any], grace_days_by_pin_id: Mapping[str, int]
) -> dict[str, Any]:
    rows = _public_calibration_rows(commitments)
    snapshot_date = _snapshot_date(source)
    first_published = {
        item.get("ledger_id"): item.get("first_published_at")
        for item in commitments.get("commitments", [])
        if isinstance(item, dict) and item.get("first_published_at")
    }
    blocks: dict[tuple[str, str], dict[str, Any]] = {}
    for row in rows:
        key = (row["registered_at"], row["resolution_date"])
        block = blocks.setdefault(
            key,
            {
                "public_group_id": f"bdbv-2026-public-calibration-{row['registered_at']}",
                "registered_at": row["registered_at"],
                "resolution_date": row["resolution_date"],
                "horizon_days": row["horizon_days"],
                "commitment_count": 0,
                "open_count": 0,
                "resolved_count": 0,
                "remaining_days_from_snapshot_as_of": _days_between(snapshot_date, row["resolution_date"]),
                "status": "awaiting_resolution",
                "control_roles": {},
                "public_value_tiers": {},
            },
        )
        block["commitment_count"] += 1
        # A block pinned before it was public states the date it became verifiable.
        if row["ledger_id"] in first_published:
            block["first_published_at"] = max(
                block.get("first_published_at", ""), first_published[row["ledger_id"]]
            )
        if row["status"] == "open":
            block["open_count"] += 1
        elif row["status"] == "resolved":
            block["resolved_count"] += 1
        elif row["status"] == "not_evaluable":
            # A pin whose conditional antecedent never fired. It is neither open
            # (the horizon has closed) nor resolved (there is no YES/NO to score).
            # Counting it as either would misstate the register, so it is carried
            # as its own bucket and excluded from the scored denominator.
            block["not_evaluable_count"] = block.get("not_evaluable_count", 0) + 1
        block["control_roles"][row["control_role"]] = block["control_roles"].get(row["control_role"], 0) + 1
        block["public_value_tiers"][row["public_value_or_tier"]] = (
            block["public_value_tiers"].get(row["public_value_or_tier"], 0) + 1
        )

    # Block status reflects its own resolution progress: a block whose rows have
    # all resolved is "resolved"; a mix is "partially_resolved"; none-resolved
    # stays "awaiting_resolution" (the registration-time default).
    # Groups are keyed by registration date; two blocks registered on one day with different
    # resolution dates (Blocks 12 and 13) each name their resolution date, so no id repeats.
    per_day = Counter(block["registered_at"] for block in blocks.values())
    for block in blocks.values():
        if per_day[block["registered_at"]] > 1:
            block["public_group_id"] += f"-to-{block['resolution_date']}"
    for block in blocks.values():
        block.setdefault("not_evaluable_count", 0)
        if block["resolved_count"] and block["open_count"] == 0:
            block["status"] = "resolved"
        elif block["resolved_count"]:
            block["status"] = "partially_resolved"

    open_total = sum(1 for row in rows if row["status"] == "open")
    resolved_total = sum(1 for row in rows if row["status"] == "resolved")
    not_evaluable_total = sum(1 for row in rows if row["status"] == "not_evaluable")
    # Derive the top-level status from the counts. Hard-coding it here has twice
    # left the public surface claiming open commitments after every row resolved.
    if open_total == 0 and resolved_total:
        top_status = "all_commitments_resolved"
    elif resolved_total:
        top_status = "partially_resolved"
    else:
        top_status = "open_commitments_awaiting_public_resolution"

    next_resolution_dates = sorted({row["resolution_date"] for row in rows if row["status"] == "open"})
    return {
        "schema_version": "1.0",
        "outbreak_id": source.get("outbreak_id"),
        "as_of": source.get("as_of"),
        "snapshot_date": snapshot_date,
        "status": top_status,
        "ledger_rows": len(rows),
        "open_commitments": open_total,
        "resolved_commitments": resolved_total,
        "not_evaluable_commitments": not_evaluable_total,
        "next_resolution_date": next_resolution_dates[0] if next_resolution_dates else None,
        "overdue_open_commitments": overdue_open_commitments(commitments, source.get("as_of"), grace_days_by_pin_id),
        "blocks": sorted(blocks.values(), key=lambda item: item["registered_at"]),
        "resolver_caveats": [
            "Rows resolve only from public MOH, WHO, Africa CDC, CDC, ECDC, INRB, or cited public authority reporting.",
            "Ambiguous or unavailable public evidence remains open until documented review.",
            "This public status surface is read-only; it does not mutate ledger rows or resolution outcomes.",
        ],
    }


PUBLIC_LATENCY_OBSERVATORY_FIELDS = [
    "source_id",
    "publisher",
    "source_tier",
    "data_as_of",
    "data_as_of_basis",
    "published_at",
    "retrieved_at",
    "publication_lag_days",
    "archival_lag_days",
    "total_visibility_lag_days",
    "raw_archive_status",
    "latency_status",
]


def _public_latency_rows(manifest: Mapping[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for entry in _source_entries(manifest):
        data_as_of = entry.get("data_as_of") or ""
        published_at = entry.get("published_at") or ""
        retrieved_at = entry.get("retrieved_at") or ""
        has_lag = bool(data_as_of and published_at and retrieved_at)
        rows.append(
            {
                "source_id": entry.get("source_id"),
                "publisher": entry.get("publisher"),
                "source_tier": entry.get("source_tier"),
                "data_as_of": data_as_of,
                "data_as_of_basis": entry.get("data_as_of_basis") or "",
                "published_at": published_at,
                "retrieved_at": retrieved_at,
                "publication_lag_days": _days_between(data_as_of, published_at) if has_lag else "",
                "archival_lag_days": _days_between(published_at, retrieved_at) if has_lag else "",
                "total_visibility_lag_days": _days_between(data_as_of, retrieved_at) if has_lag else "",
                "raw_archive_status": entry.get("raw_archive_status"),
                "latency_status": "measured" if has_lag else "missing_data_as_of",
            }
        )
    return sorted(rows, key=lambda row: (row["published_at"], row["source_id"]))


def _public_blindspots(
    source: Mapping[str, Any],
    manifest: Mapping[str, Any],
    commitments: Mapping[str, Any],
    latency_rows: list[dict[str, Any]],
) -> dict[str, Any]:
    restricted_sources = [
        entry for entry in _source_entries(manifest) if entry.get("raw_archive_status") != "public_bytes"
    ]
    missing_latency = [row for row in latency_rows if row["latency_status"] != "measured"]
    source_review_count = len(source.get("source_review_geographies", []))
    open_commitments = [row for row in _public_calibration_rows(commitments) if row["status"] == "open"]
    return {
        "schema_version": "1.0",
        "outbreak_id": source.get("outbreak_id"),
        "as_of": source.get("as_of"),
        "blindspots": [
            {
                "blindspot_id": "restricted-publisher-bytes",
                "status": "tracked",
                "affected_count": len(restricted_sources),
                "public_effect": "Some source rows expose URL, timestamp, archive status, and hash but not raw publisher bytes.",
                "mitigation": "Use public source index metadata and publisher URLs; do not redistribute restricted bytes.",
            },
            {
                "blindspot_id": "missing-data-as-of-for-latency",
                "status": "tracked",
                "affected_count": len(missing_latency),
                "public_effect": "Latency cannot be measured when a source lacks a public data-as-of date.",
                "mitigation": "Rows remain in the source index; latency status is marked missing_data_as_of.",
            },
            {
                "blindspot_id": "health-zone-attribution-lag",
                "status": "tracked",
                "affected_count": source_review_count,
                "public_effect": "National totals may be timelier than health-zone attribution.",
                "mitigation": source.get("attribution_lag_disclosure", {}).get("narrative") or "Disclose lag context.",
            },
            {
                "blindspot_id": "open-calibration-resolution",
                "status": "awaiting_resolution",
                "affected_count": len(open_commitments),
                "public_effect": "Open commitments are not scored until their public resolution dates.",
                "mitigation": "Keep rows open until public authority evidence is available and reviewed.",
            },
        ],
    }


def _public_nowcast_status(
    source: Mapping[str, Any],
    latency_rows: list[dict[str, Any]],
    commitments: Mapping[str, Any],
) -> dict[str, Any]:
    measured_latency = sum(1 for row in latency_rows if row["latency_status"] == "measured")
    open_commitments = sum(1 for row in _public_calibration_rows(commitments) if row["status"] == "open")
    return {
        "schema_version": "1.0",
        "outbreak_id": source.get("outbreak_id"),
        "as_of": source.get("as_of"),
        "status": "interface_defined_not_issued_for_this_snapshot",
        "public_role": "Document the standing scored-nowcast shape without publishing model internals.",
        "readiness": {
            "measured_latency_rows": measured_latency,
            "open_calibration_commitments": open_commitments,
            "headline_data_as_of": source.get("data_as_of"),
        },
        "candidate_quantities": [
            "confirmed_cases",
        ],
        "future_public_fields": [
            "nowcast_id",
            "quantity",
            "issued_at",
            "resolution_date",
            "status",
            "resolved_value",
            "score_after_resolution",
            "commitment_hash",
        ],
        "excluded_fields": [
            "point_estimate",
            "predictive_intervals",
            "model_parameters",
            "calculation_components",
            "private_source_inputs",
        ],
    }


def public_snapshot_findings(public_snapshot: Mapping[str, Any]) -> list[str]:
    findings = []
    for key in _walk_keys(public_snapshot):
        if key in SENSITIVE_PUBLIC_SNAPSHOT_KEYS:
            findings.append(f"{key}: sensitive public snapshot field")
    return sorted(set(findings))


def _walk_keys(value: Any) -> Iterable[str]:
    if isinstance(value, dict):
        for key, item in value.items():
            yield key
            yield from _walk_keys(item)
    elif isinstance(value, list):
        for item in value:
            yield from _walk_keys(item)


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _file_bytes(relpath: pathlib.Path, generated: Mapping[pathlib.Path, str]) -> bytes:
    if relpath in generated:
        return generated[relpath].encode("utf-8")
    return (REPO_ROOT / relpath).read_bytes()


def _release_manifest(source: Mapping[str, Any], generated: Mapping[pathlib.Path, str]) -> dict[str, Any]:
    artifact_paths = sorted(set((*STATIC_PUBLICATION_ARTIFACTS, *PUBLIC_DOC_PATHS, *generated.keys())))
    artifact_rows = []
    for relpath in artifact_paths:
        path = REPO_ROOT / relpath
        if relpath not in generated and not path.exists():
            continue
        data = _file_bytes(relpath, generated)
        artifact_rows.append(
            {
                "path": relpath.as_posix(),
                "sha256": _sha256_bytes(data),
                "size_bytes": len(data),
            }
        )
    return {
        "schema_version": "1.0",
        "outbreak_id": source.get("outbreak_id"),
        "as_of": source.get("as_of"),
        "data_as_of": source.get("data_as_of"),
        "source_inputs": [
            {
                "path": PUBLIC_EXPORT_SOURCE_PATH.as_posix(),
                "sha256": _sha256_bytes((REPO_ROOT / PUBLIC_EXPORT_SOURCE_PATH).read_bytes()),
            },
            {
                "path": SOURCE_MANIFEST_PATH.as_posix(),
                "sha256": _sha256_bytes((REPO_ROOT / SOURCE_MANIFEST_PATH).read_bytes()),
            },
            {
                "path": CALIBRATION_COMMITMENTS_PATH.as_posix(),
                "sha256": _sha256_bytes((REPO_ROOT / CALIBRATION_COMMITMENTS_PATH).read_bytes()),
            },
        ],
        "artifacts": artifact_rows,
    }


LIVE_OUTPUT_PATH = pathlib.Path("data/live-bdbv-2026-output.json")

# Fields copied verbatim from live-bdbv-2026-output.json into
# data/public_export_source.json by sanitize_public_export_source().
# Excludes model internals (transmission, mode_b_hypotheses, calibration_blocks,
# corridors, visibility, per_zone_under_ascertainment_bands, analysis_dependency_audit)
# and other non-public fields. Keep this list in sync with the curated source
# file shape; the export tests assert on the surface of the sanitized object.
_PUBLIC_EXPORT_SOURCE_FIELDS: tuple[str, ...] = (
    "affected_zones",
    "as_of",
    "attribution_lag_disclosure",
    "data_as_of",
    "insp_per_zone_block",
    "outbreak_id",
    "reported_counts",
    "reported_deaths",
    "responseState",
    "response_state_block",
    "source_conflict_notes",
    "source_review_geographies",
    "sources",
    "zone_attributed_counts",
    "zone_attributed_counts_source_ids",
)


def sanitize_public_export_source(live: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Project live-bdbv-2026-output.json down to the public-safe fields.

    The result is written to data/public_export_source.json by
    write_public_export_source() and is the upstream input to
    build_public_artifacts(). Model internals (transmission, calibration,
    visibility, per-zone ascertainment) are intentionally excluded.

    The carried_forward_from / carried_forward_reason fields surface through
    reported_counts naturally because they're already inside the sub-objects
    that live-bdbv-2026-output.json emits.
    """
    if live is None:
        live = _read_json(LIVE_OUTPUT_PATH)
    out: dict[str, Any] = {
        "schema_version": "1.0",
        "snapshot_role": "public_source_snapshot",
    }
    for key in _PUBLIC_EXPORT_SOURCE_FIELDS:
        if key in live:
            out[key] = live[key]
    return out


def write_public_export_source() -> None:
    """Regenerate data/public_export_source.json from the live snapshot output."""
    sanitized = sanitize_public_export_source()
    (REPO_ROOT / PUBLIC_EXPORT_SOURCE_PATH).write_text(
        _json_text(sanitized), encoding="utf-8", newline=""
    )


def build_public_artifacts() -> dict[pathlib.Path, str]:
    source = _read_json(PUBLIC_EXPORT_SOURCE_PATH)
    manifest = _read_json(SOURCE_MANIFEST_PATH)
    commitments = _read_json(CALIBRATION_COMMITMENTS_PATH)
    public_snapshot = _public_snapshot(source, manifest)
    findings = public_snapshot_findings(public_snapshot)
    if findings:
        joined = "; ".join(findings)
        raise ValueError(f"public snapshot includes sensitive fields: {joined}")
    latency_rows = _public_latency_rows(manifest)

    artifacts: dict[pathlib.Path, str] = {
        PUBLIC_CALIBRATION_STATUS_PATH: _json_text(
            _public_calibration_status(source, commitments, public_register.evidence_grace_days_by_pin_id())
        ),
        PUBLIC_CALIBRATION_LEDGER_PATH: _csv_text(
            PUBLIC_CALIBRATION_LEDGER_FIELDS,
            _public_calibration_rows(commitments),
        ),
        PUBLIC_PRECOMMITMENT_TARGETS_PATH: _csv_text(
            PUBLIC_PRECOMMITMENT_TARGET_FIELDS,
            _public_precommitment_target_rows(commitments),
        ),
        PUBLIC_BLINDSPOTS_PATH: _json_text(_public_blindspots(source, manifest, commitments, latency_rows)),
        PUBLIC_LATENCY_OBSERVATORY_PATH: _csv_text(PUBLIC_LATENCY_OBSERVATORY_FIELDS, latency_rows),
        PUBLIC_NOWCAST_STATUS_PATH: _json_text(_public_nowcast_status(source, latency_rows, commitments)),
        PUBLIC_SNAPSHOT_PATH: _json_text(public_snapshot),
        PUBLIC_SOURCE_CONFLICTS_PATH: _json_text(_public_source_conflicts(source)),
        PUBLIC_REPORTED_COUNTS_PATH: _csv_text(
            [
                "source_id",
                "publisher",
                "published_at",
                "retrieved_at",
                "source_tier",
                "country_scope",
                "metric",
                "source_field",
                "value",
            ],
            _reported_count_rows(manifest),
        ),
        PUBLIC_ZONE_COUNTS_PATH: _csv_text(
            [
                "zone_id",
                "source_id",
                "source_data_date",
                "confirmed",
                "confirmed_deaths",
                "source_row_status",
            ],
            _zone_count_rows(source),
        ),
        PUBLIC_SOURCE_INDEX_PATH: _csv_text(
            [
                "source_id",
                "publisher",
                "source_tier",
                "published_at",
                "retrieved_at",
                "data_as_of",
                "data_as_of_basis",
                "country_scope",
                "license",
                "raw_archive_status",
                "content_hash",
                "url",
            ],
            _source_index_rows(manifest),
        ),
        pathlib.Path("METHODOLOGY_PUBLIC.md"): METHODOLOGY_PUBLIC_MD,
        pathlib.Path("READONLY_INTERFACE_PUBLIC.md"): READONLY_INTERFACE_PUBLIC_MD,
        pathlib.Path("CALIBRATION_LEDGER_PUBLIC.md"): CALIBRATION_LEDGER_PUBLIC_MD,
        pathlib.Path("DATA_DICTIONARY.md"): DATA_DICTIONARY_MD,
        pathlib.Path("LIMITATIONS.md"): LIMITATIONS_MD,
        pathlib.Path("CHANGELOG.md"): CHANGELOG_MD,
    }
    artifacts[RELEASE_MANIFEST_PATH] = _json_text(_release_manifest(source, artifacts))
    return artifacts


def write_public_artifacts() -> None:
    for relpath, text in build_public_artifacts().items():
        path = REPO_ROOT / relpath
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="")


def check_public_artifacts() -> list[str]:
    mismatches = []
    for relpath, expected in build_public_artifacts().items():
        path = REPO_ROOT / relpath
        if not path.exists():
            mismatches.append(f"{relpath.as_posix()}: missing")
            continue
        # Bytes, not decoded text: the release manifest publishes a hash of the expected bytes,
        # and text mode would let a line-ending rewrite through.
        if path.read_bytes() != expected.encode("utf-8"):
            mismatches.append(f"{relpath.as_posix()}: stale")
    # Those artifacts are rebuilt from the export source, so a hand-edited source would rebuild
    # them consistently; the source must be exactly what --sanitize-source writes.
    if (REPO_ROOT / PUBLIC_EXPORT_SOURCE_PATH).read_bytes() != _json_text(sanitize_public_export_source()).encode("utf-8"):
        mismatches.append(
            f"{PUBLIC_EXPORT_SOURCE_PATH.as_posix()}: differs from what --sanitize-source writes from the snapshot"
        )
    # The release manifest re-hashes whatever is on disk, so a dataset file edited by hand
    # must also match the sha256 the export recorded for it.
    mismatches.extend(snapshot_contract.package_output_mismatches(snapshot_contract.DEFAULT_DATASET_DIR))
    return mismatches


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Fail if public artifacts are stale.")
    parser.add_argument(
        "--sanitize-source",
        action="store_true",
        help=(
            "Regenerate data/public_export_source.json from data/live-bdbv-2026-output.json "
            "(strips model internals; preserves carried_forward_from on reported_counts)."
        ),
    )
    args = parser.parse_args(argv)

    if args.sanitize_source:
        write_public_export_source()
        print("public export source sanitized from live output")
        return 0

    if args.check:
        mismatches = check_public_artifacts()
        if mismatches:
            sys.stderr.write("[FAIL] public export artifacts are stale:\n")
            for mismatch in mismatches:
                sys.stderr.write(f"    {mismatch}\n")
            return 1
        print("public export artifacts current")
        return 0

    write_public_artifacts()
    print("public export artifacts written")
    return 0


METHODOLOGY_PUBLIC_MD = """# Public Methodology

This repository publishes a dated public-source evidence snapshot for the 2026 Bundibugyo virus disease outbreak in the DRC, with separately dated international case reports. It is designed to help MOH, INSP, INRB, CDC, WHO, Africa CDC, ECDC, and peer analysts inspect the public evidence trail without needing to run the code that builds it.

The public methodology is deliberately useful but bounded. It sets out the reasoning discipline, artifact shapes, and review steps that make the public package auditable. The code that implements them, including source collection, the models, and their parameters, is in this repository. Private-data adapters, private source captures, and the optional external extraction backends some sources are pulled through are not. Calibration probabilities and the resolvers that score them are described in `CALIBRATION_LEDGER_PUBLIC.md`.

## Public-Source Scope

The public artifacts use only source-attributed public facts and public-source review metadata. Operational partners may hold line lists, laboratory timestamps, genomic data, contact-tracing records, field investigation notes, or non-public dashboards that are more complete than this package.

Public claims should remain traceable to:

- a source ID;
- publisher;
- source tier;
- publication date;
- retrieval date;
- source-use status;
- and, where available, a source data date.

## Snapshot Dating

`as_of` is the publication snapshot timestamp. `data_as_of` is the latest data date represented by the headline snapshot. Source rows may have earlier `published_at`, `retrieved_at`, `report_date`, or `publication_date` values because public outbreak reporting is asynchronous.

The method keeps these clocks separate:

- `data_as_of`: what date the source says the data represents.
- `published_at`: when the source made the report available.
- `retrieved_at`: when this repository captured or reviewed the source.

This prevents false disagreements when two sources are actually describing different data dates.

## Count Handling

The public snapshot preserves the headline reported-count range, primary source ID, and conflict-anchor source IDs for confirmed cases and confirmed deaths, which are the only cumulative metrics (see Cumulative Metrics And The Operational Axis below). It does not assert that every public source agrees. Source disagreement is documented in `data/public_source_conflicts.json`.

Counts are interpreted as public claims tied to sources, not as private surveillance records. When public sources disagree, this package preserves the disagreement instead of forcing a single blended value.

## Cumulative Metrics And The Operational Axis

Laboratory-confirmed cases and confirmed deaths are the only cumulative epidemiological metrics on the headline surface. The confirmed tier is the laboratory-anchored rung of the WHO suspected, probable, confirmed classification ladder, and a cumulative confirmed count behaves like a running incidence total that does not decrease as the event progresses.

The suspected counts INRB now publishes (cases under investigation and cases in isolation) are an operational caseload: a point-in-time count of who is currently in the response pipeline at the latest SitRep (116 under investigation plus 173 in isolation, 289 active, as of 2026-06-01). They live on a separate, clearly labeled operational axis (`operational_status` in `data/public_snapshot.json`), are national-only, are not cumulative, and are never added into the confirmed count.

This package deliberately does not reproduce a composite "total" that sums confirmed cases with the active suspected caseload. Confirmed is a cumulative incidence quantity and the active suspected caseload is a point prevalence; summing a running total with a current-state count mixes a stock with a flow, and it also conflates the diagnostic-certainty classification axis with the operational-status axis. The upstream cumulative-suspected series is additionally unreliable as a cumulative quantity because investigation re-bases it downward (the national cumulative-suspected figure fell from 1077 to 906 to 349 across consecutive reporting days), and the event has no published probable tier, so cumulative reduces to confirmed only under the standard WHO-AFRO convention.

The cumulative suspected tier (both suspected cases and suspected deaths) is paused and archived, not deleted: prior suspected figures and their source conflict trails are retained as dated provenance, and the tier can be reactivated in a future snapshot if a sound cumulative suspected or probable series becomes available upstream. The grounding references for this section are listed in `CITATIONS.md` under "Case classification and the cumulative-versus-operational distinction."

Counts are interpreted as public claims tied to sources, not as private surveillance records. When public sources disagree, this package preserves the disagreement instead of forcing a single blended value.

## Health-Zone Tables

`data/public_zone_counts_2026-05-29.csv` exposes source-attributed health-zone counts for public-health review. The table is a public evidence artifact, not a replacement for official health-zone reporting or case management.

Health-zone rows can lag the DRC national or DRC + Uganda totals. The method records the gap as attribution lag unless a later public source assigns the cases. It does not scale all zones upward to make a public map match a newer national count.

## Public Method Cards

`METHOD_CARDS_PUBLIC.md` breaks the public method into reusable cards:

- source reconciliation;
- source clocks;
- health-zone attribution lag;
- blindspot register;
- calibration accountability;
- nowcast boundary.

These cards are the safest place to reuse the method in another public or partner-local aggregate workflow.

## Worked Snapshot Review

`WORKED_SNAPSHOT_REVIEW.md` applies the public method to the current real snapshot. It shows how to:

- identify the snapshot clock;
- read headline counts as public claims;
- compare health-zone attribution with headline totals;
- review source-clock coverage;
- interpret blindspots;
- inspect calibration-accountability status.

The same review can be run locally with:

```bash
python3 examples/review_public_methodology.py
```

## Calibration Accountability

The public calibration files expose pre-registered public questions, target roles, status summaries, resolution dates, public resolution policy, and commitment hashes. The pinned probabilities and the resolvers that score them are published alongside them; `CALIBRATION_LEDGER_PUBLIC.md` lists which file holds what.

The public rule is simple: keep rows open until citable public authority evidence supports resolution under `CALIBRATION_RESOLUTION_PUBLIC.md`.

## Blindspots And Latency

`data/public_blindspots.json` tracks evidence states that public sources cannot fully answer. `data/public_latency_observatory.csv` measures reporting latency only where source clocks allow it. Rows with missing source dates remain visible because missingness is part of the public evidence state.

Health-zone rows can lag the DRC national or DRC + Uganda totals. The method records the gap as attribution lag unless a later public source assigns the cases. It does not scale all zones upward to make a public map match a newer national count.

## Public Method Cards

`METHOD_CARDS_PUBLIC.md` breaks the public method into reusable cards:

- source reconciliation;
- source clocks;
- health-zone attribution lag;
- blindspot register;
- calibration accountability;
- nowcast boundary.

These cards are the safest place to reuse the method in another public or partner-local aggregate workflow.

## Worked Snapshot Review

`WORKED_SNAPSHOT_REVIEW.md` applies the public method to the current real snapshot. It shows how to:

- identify the snapshot clock;
- read headline counts as public claims;
- compare health-zone attribution with headline totals;
- review source-clock coverage;
- interpret blindspots;
- inspect calibration-accountability status.

The same review can be run locally with:

```bash
python3 examples/review_public_methodology.py
```

## Calibration Accountability

The public calibration files expose pre-registered public questions, target roles, status summaries, resolution dates, public resolution policy, and commitment hashes. The pinned probabilities and the resolvers that score them are published alongside them; `CALIBRATION_LEDGER_PUBLIC.md` lists which file holds what.

The public rule is simple: keep rows open until citable public authority evidence supports resolution under `CALIBRATION_RESOLUTION_PUBLIC.md`.

## Blindspots And Latency

`data/public_blindspots.json` tracks evidence states that public sources cannot fully answer. `data/public_latency_observatory.csv` measures reporting latency only where source clocks allow it. Rows with missing source dates remain visible because missingness is part of the public evidence state.

## What Is Not In The Public Methodology

The public repo does not publish private-data adaptation workflows, private source captures, restricted publisher bytes, weekly forecast quantiles (each registered week publishes its commitment hash), or the optional external extraction backends some sources are pulled through. The derived machine-readable exports leave out calibration blocks, Mode B hypotheses, audit dependencies, and under-ascertainment bands; those are in the full snapshot output, `data/live-bdbv-2026-output.json`. Pre-registered calibration commitments are published with their pinned probabilities so they can be scored by anyone.
"""


READONLY_INTERFACE_PUBLIC_MD = """# Read-Only Public Interface

This document defines the current public, read-only LOVS interface. It exposes stable files, not write tools. It is an artifact map so public-health partners and technical users can answer bounded questions without bypassing the immutable public record.

## Interface Map

| Question | Artifact |
|---|---|
| What is the current public snapshot? | `data/public_snapshot.json` |
| Which public sources support the snapshot? | `data/public_source_manifest.json`, `data/public_source_index.csv` |
| What counts did public sources report, to date? | `deliverables/public-health-dataset/timeline.csv` |
| What counts did public sources report in May 2026? | `data/public_reported_counts.csv` |
| What health-zone counts are available? | `data/public_zone_counts_2026-05-29.csv` |
| What public source conflicts are documented? | `data/public_source_conflicts.json` |
| What calibration commitments are open? | `data/public_calibration_ledger.csv` |
| What is the block-level calibration status? | `data/public_calibration_status.json` |
| What target set was precommitted? | `data/public_precommitment_targets.csv` |
| What evidence gaps or unscoreable states remain? | `data/public_blindspots.json` |
| What reporting latency can be measured from public source dates? | `data/public_latency_observatory.csv` |
| Is a standing scored nowcast issued in this snapshot? | `data/public_nowcast_status.json` |
| What public method cards can partners reuse? | `METHOD_CARDS_PUBLIC.md` |
| How does the method apply to the current real snapshot? | `WORKED_SNAPSHOT_REVIEW.md`, `examples/review_public_methodology.py` |
| How might MOH, CDC, WHO, INRB, or peer analysts use the public package? | `PUBLIC_HEALTH_USE_CASES.md` |
| How can a partner adapt the public package to aggregate local data? | `PUBLIC_ADAPTATION_GUIDE.md`, `examples/` |
| What machine-readable shapes should public JSON artifacts follow? | `schemas/` |
| How can a reader summarize the public package locally? | `examples/summarize_public_package.py` |
| How should open calibration rows be reviewed after resolution dates? | `CALIBRATION_RESOLUTION_PUBLIC.md` |
| How can I inspect and hash-verify the pre-registered calibration record? | `examples/show_calibration_record.py`, `data/public_calibration_ledger.csv` |
| What do the core public terms mean? | `GLOSSARY.md` |
| How can a partner review their own aggregate file? | `examples/review_local_aggregate.py`, `schemas/local_aggregate_input.schema.json` |
| How should this package be cited? | `CITATIONS.md`, `CITATION.cff` |
| Which artifact hashes belong to the same release? | `data/release_manifest.json` |

## Integrity Boundary

The public interface is read-only. It does not mutate snapshots, source manifests, publication state, calibration ledgers, resolution outcomes, or precommitment target sets.

## Controlled Surfaces

The public interface does not serve private-data adapters or private source captures. Adapters can be built through partner-specific agreements when appropriate; restricted publisher material is not redistributed. The code behind the interface, including source collection and model parameters, is in this repository under Apache 2.0. Calibration probabilities and resolvers are published separately; see `CALIBRATION_LEDGER_PUBLIC.md`.
"""


CALIBRATION_LEDGER_PUBLIC_MD = """# Public Calibration Ledger

The public calibration ledger is an accountability artifact. It records pre-registered public questions, registration dates, horizons, resolution dates, public resolution policy, status, and commitment hashes for the 2026 BDBV calibration commitments.

## What The Ledger Supports

- MOH, CDC, WHO, Africa CDC, ECDC, INRB, and peer analysts can see what was registered before outcomes resolved.
- Public readers can inspect the resolution policy and later compare open commitments with resolved public evidence.
- Each row has a `commitment_hash` so the public row payload can be checked for stability across releases.

## Where Each Part Of The Record Lives

| File | What it holds |
|---|---|
| `data/public_calibration_ledger.csv` | One row per public commitment: the question, registration date, horizon, resolution date, source policy, public tier or threshold, status, resolved value, and commitment hash. |
| `data/calibration-ledger.json` | The corridor calibration blocks, with each point's pinned probability interval (`risk_adj_50`) and, once resolved, its outcome, outcome evidence, and resolution provenance. |
| `data/operational-calibration-ledger.json` | The operational blocks pinned on 2026-09-01, with each pin's generated probability, the generator that produced it, and the block's registration note. |
| `data/calibration-ledger.pinned-block-hashes.json` | Hashes of each pinned block, so a later change to a pinned block is detectable, plus a log of authorized outcome appends. |
| `calibration_resolver.py`, `lovs/forecast/opsresolver.py` | The resolvers that turn recorded outcomes into Brier scores. |
| Zenodo, concept DOI [10.5281/zenodo.21233091](https://doi.org/10.5281/zenodo.21233091) | The pre-registration of the 41-commitment block registered on 2026-07-05, including the tier-to-probability mapping (its Section 5.3) under which that block's tier-valued rows are scored. |

Two groups were pinned before they were public, and their rows in `data/public_calibration_commitments.json` say so in `first_published_at`: the 2026-06-04 corridor block, first published in this repository on 2026-06-12, and the 2026-09-01 blocks, first published on 2026-09-17. The earliest date anyone outside can verify a pin from a public record is its first-published date.

A resolved outcome changes only under a founder ruling, recorded as a dated amendment that states what changed and how the record moves. The evidence entry behind it is superseded rather than edited, the ledger point keeps its earlier outcome fields in `superseded_outcomes`, and the block hash is re-pinned. The one correction so far (2026-09-26) moved the two kisangani-cod pins of the 2026-06-04 block from YES to NO; the `resolution_note` of their rows in `data/public_calibration_commitments.json` also states the reading on which the YES could stand.

The `score_after_resolution` column in the CSV is not populated. Scores for the corridor and operational blocks are computed from their pinned probabilities and recorded outcomes by the resolvers above. The 2026-07-05 block's rows are tier-valued and are scored under the mapping fixed in its Zenodo pre-registration.

## What Is Not Redistributed

Restricted publisher bytes and private-data inputs are not redistributed. `data/bundibugyo-2026/manifest.json` keeps the URL, timestamp, and hash of each withheld source, so a claim that depends on one can still be checked against the publisher.

## Resolution

Open commitments should be resolved from public MOH, WHO, Africa CDC, CDC, ECDC, INRB, or other cited public authority reporting available by the row's `resolution_date`. Ambiguous or unavailable public evidence should remain open until a documented review is added.
"""


DATA_DICTIONARY_MD = """# Data Dictionary

## `data/public_calibration_status.json`

Block-level public calibration status for open commitments: registration dates, resolution dates, commitment counts, open/resolved counts, remaining days from the snapshot date, public tier/control-role counts, and resolver caveats.

`overdue_open_commitments` lists each open commitment whose resolution date plus the evidence grace its block registers is before the snapshot `as_of` date, with its `ledger_id`, `resolution_date` and `evidence_grace_days`. It is dated from the snapshot, never from the day the export runs, and is empty when no commitment is overdue for resolution.

## `data/public_calibration_ledger.csv`

Public accountability table for pre-registered calibration commitments.

| Column | Meaning |
|---|---|
| `ledger_id` | Stable public row identifier. |
| `registered_at` | Date the commitment was registered. |
| `outbreak_id` | Stable outbreak identifier used by this repository. |
| `public_question` | Public-facing resolution question. |
| `source_geography` | Source geography named in the commitment. |
| `target_geography` | Target geography named in the commitment. |
| `horizon_days` | Commitment horizon in days. |
| `resolution_date` | Date after which the public evidence can be reviewed for resolution. |
| `resolution_source_policy` | Public source policy used to resolve the row. |
| `geography_class` | Public geography class such as cross-border, in-country, or unspecified. |
| `forecast_type` | Public commitment type. |
| `public_value_or_tier` | Public tier label, not a probability. |
| `control_role` | Public accountability role. |
| `status` | Open, resolved, or retired. |
| `resolved_value` | Resolution value once reviewed. Blank while open. |
| `score_after_resolution` | Public score after resolution if a public scoring rule is later selected. Blank while open. |
| `notes` | Public context for the row. |
| `commitment_hash` | SHA-256 hash over the public row payload excluding this hash column. |

## `data/public_precommitment_targets.csv`

Public target-set table derived from the calibration ledger. It explains the registered source geography, target geography, public role, inclusion rationale, horizon, status, and resolution policy for each target without publishing probabilities or model components.

## `data/public_blindspots.json`

Public evidence-gap register. Blindspots include restricted publisher bytes, missing `data_as_of` values for latency measurement, health-zone attribution lag, and open calibration rows awaiting resolution.

## `data/detection-reach.json`

Detection-reach indicators, one row per data date (`editions`) and one per month (`months`), built by `lovs/detection_reach.py` from the reviewed SitRep promotions up to the released snapshot's data date. They describe how far detection reaches; none measures how long anything took, because no edition prints the time from symptom onset to isolation. Laboratory positivity is not included: its denominator is often unreconciled, and in most editions that print both, the national positive count is the day's new confirmed cases.

| Field | Meaning |
| --- | --- |
| `editions[].alerts_reported`, `alerts_verified_24h`, `validated_as_suspect` | The edition's national alert-table counts as printed (alerts recorded, verified within 24 hours, validated as suspected cases); `null` when not printed or withheld as a recorded source conflict |
| `editions[].deaths_outside_treatment_centers`, `deaths_in_treatment_centers` | Confirmed deaths of the day outside and inside treatment or transit centers |
| `editions[].new_confirmed`, `new_confirmed_days_covered` | New confirmed cases and the days they cover, declared for every edition that follows a gap (more than one only for a count reconciled from a cumulative difference) |
| `editions[].*_share` | A share, to four decimals, only when both parts are printed in the same edition; otherwise `null` with the reason in `gaps` (the alert tables of SitReps 84 and 208 carry recorded source conflicts; SitRep 162 prints verified alerts without the 24-hour basis) |
| `editions[].same_date_earlier_sitreps` | Earlier SitReps on the same data date; the later SitRep is the row |
| `months[].*_share`, `months[].pooled` | Pooled: the sum of numerators over the sum of denominators across editions that print both, to four decimals; `pooled` gives each share's `[numerator, denominator]` so it can be rounded once |
| `months[].alerts_per_day`, `new_confirmed_per_day` | Mean alerts over editions that print them, to a whole number; new confirmed cases over the days they cover, to one decimal |
| `months[].closes_on`, `partial` | The month's last day, and whether the artifact's data date falls before it |
| `months[].editions_with` | How many editions carry each indicator in the month |

## `data/public_latency_observatory.csv`

Per-source public latency table. Where `data_as_of`, `published_at`, and `retrieved_at` are available, it reports publication lag, archival lag, and total visibility lag in days. Rows without a usable `data_as_of` remain in the table with `latency_status=missing_data_as_of`.

## `data/public_nowcast_status.json`

Read-only nowcast status for this snapshot. It defines whether a standing scored nowcast has been issued, summarizes readiness inputs, and records which fields are intentionally excluded from the public snapshot when no nowcast is issued.

## `data/public_snapshot.json`

| Field | Meaning |
|---|---|
| `schema_version` | Public export schema version. |
| `snapshot_role` | Identifies this as the sanitized public-source snapshot. |
| `outbreak_id` | Stable outbreak identifier used by this repository. |
| `as_of` | Snapshot publication timestamp. |
| `data_as_of` | Latest data date represented by the headline snapshot. |
| `scope` | Public-use notice, country scope, and authority disclaimer. |
| `reported_counts` | Headline cumulative count ranges with source IDs. Laboratory-confirmed cases are the only cumulative case metric; the cumulative suspected tier is paused and archived (retained as dated provenance, and reactivatable in a future snapshot). |
| `reported_deaths` | Headline cumulative confirmed deaths, keyed by death class (only `confirmed` is published today), each with the same `primary`, `min`, `max`, `primary_source_id`, and `conflicting_source_ids` sub-object shape as `reported_counts`. Omitted when no death class is present. |
| `operational_status` | Point-prevalence operational suspected caseload (under investigation, in isolation, and the active total) at the latest SitRep. Non-cumulative, national-only, and never summed into confirmed. Present only when the operational split is published. |
| `affected_zones` | Health-zone identifiers represented in the snapshot. |
| `zone_attributed_counts` | Confirmed counts attributed to zones with source IDs and source dates. |
| `source_review_geographies` | Public-source health-zone rows kept for source review. |
| `source_ids` | Source IDs used or cross-checked in the snapshot. |
| `source_conflict_note_count` | Number of conflict notes published separately. |
| `reporting_context` | Qualitative context about public reporting visibility and attribution lag. |
| `limitations` | Public-source limitations relevant to interpretation. |

## `data/public_reported_counts.csv`

May 2026 only: one row per count reported by the sources published from 15 to 28 May 2026.
The file is not extended. Counts to date are in
`deliverables/public-health-dataset/timeline.csv` and `reported_counts.csv`.

| Column | Meaning |
|---|---|
| `source_id` | Repository source identifier. |
| `publisher` | Publishing organization or aggregator. |
| `published_at` | Source publication date or timestamp. |
| `retrieved_at` | Retrieval timestamp used by the snapshot. |
| `source_tier` | Source category used for public review. |
| `country_scope` | Countries covered by the source row. |
| `metric` | Normalized count type. |
| `source_field` | Manifest field path from which the value was extracted. |
| `value` | Source-reported value. |

## `data/public_zone_counts_2026-05-29.csv`

One row per health zone in the source-attributed zone table.

| Column | Meaning |
|---|---|
| `zone_id` | Repository health-zone identifier. |
| `source_id` | Source ID for the zone table. |
| `source_data_date` | Data date represented by the source table. |
| `confirmed` | Confirmed cases in the source row. |
| `confirmed_deaths` | Confirmed deaths in the source row. |
| `source_row_status` | Whether the zone appears with data in the source classification. |

## `data/public_source_index.csv`

Public source metadata: source ID, publisher, tier, data-as-of date where available, publication date, retrieval date, license, archive status, content hash, and URL.

## `data/public_source_conflicts.json`

Human-readable conflict notes documenting how public counts differ by source and date.

## `data/release_manifest.json`

Release-level artifact inventory with SHA-256 checksums and byte sizes.

## `schemas/`

Public JSON Schemas for reusable JSON artifacts and aggregate examples. CSV artifacts are documented in this data dictionary.
"""


LIMITATIONS_MD = """# Limitations

This repository is a public evidence package, not an official outbreak dashboard.

- It does not replace MOH, WHO, CDC, Africa CDC, ECDC, INRB, or field-response reporting.
- It does not contain line lists, contact-tracing records, laboratory timestamps, genomic data, or private operational dashboards.
- Public sources may disagree because they publish on different dates, use different inclusion rules, or mix confirmed, suspected, and death-status classes differently.
- Health-zone attribution can lag national totals.
- Public-source visibility is limited during fast-moving viral hemorrhagic fever events.
- Quantitative model outputs, private calibration workbench details, private-data adaptation, and source collection mechanics are outside the public export contract. Calibration probabilities, scoring rules, and resolvers are published; see `CALIBRATION_LEDGER_PUBLIC.md`.

Use the public artifacts for source review, situational awareness, citation, and cross-checking. Do not use them as deployment orders, travel advice, clinical guidance, or case-management records.
"""


CHANGELOG_MD = """# Changelog

## 2026-12-29

- **When the outbreak began.** From July through December, each release recalculated the
  estimate Arcede LOVS published on 29 June. The median drifted from 2 February 2026 to
  22 April 2025. The 27 December release stopped the calculation and put only the US CDC
  range in the headline, without a changelog entry. The [dated record](docs/spillover-timing.md)
  now puts our 21 May finding of undetected spread and our 29 June estimate alongside
  CDC’s 5 June scenarios and the 9 October genomic finding. Both rolling dates remain withdrawn.

## 2026-12-26

- **INSP SitRep 224 (data of 24 December) reviewed and added.** The report prints 43 deaths for the
  day while its cumulative count rises by 47. The other four are one each in Bunia, Komanda, Nizi and
  Rwampara, and the report does not explain them. Both figures are kept as printed. The national care
  census of 874 is withheld because the provincial censuses make 880.

## 2026-12-24

- **INSP SitReps 222 and 223 (data of 22 and 23 December) reviewed and added.** This is the first
  snapshot to carry the people-ill estimate described under 2026-12-23. The lower modelled total
  is a change of method, not a fall in the outbreak.
- **Confirmed patients in treatment beds, by province.** From this snapshot, each row of
  `responseState.provinceCurrent.byProvince` splits its patients into `confirmedInIsolation` and
  `suspectsInIsolation` where the province prints a split that adds up to its own total. SitRep 223
  gives 284 confirmed patients across seven provinces. That is a minimum, because care data for
  Beni and Oicha are missing. Earlier snapshots do not change.

## 2026-12-23

- **Method change with a series discontinuity, effective from the first snapshot dated after
  2026-12-21: the estimate is now of people who fell ill, not of infections.**
  `people-ill/v1` supersedes `care-vs-ascertainment-sensitivity/v1`, and
  `infections-with-few-symptoms/v1` supersedes `death-anchored-sensitivity/v2`.
  - **Why.** The two infection scenarios assumed that 15% and 20% of infected people die. The
    15% was a judgement of 21 June with no cited evidence, made when 25% of confirmed patients
    had died. It was never revisited while that share rose to 50%. The 20% was the same value
    raised to a fixed cap, not a second estimate. With the fatality held still, every rise
    in deaths per confirmed case was read as more hidden infections, so the higher total rose
    from 2.5 to 5.2 times the confirmed count and the main one reached 3.8 times.
  - **What replaces them.** People ill = confirmed deaths / (share of deaths recorded x share
    of ill people who die). The share recorded is unchanged (52.6% to 83.3%, central 66.7%). The
    share of ill people who die is 40%, as among the 56 laboratory-confirmed patients of the 2007
    outbreak (MacNeil 2010, doi:10.3201/eid1612.100627), within a band from 25% to 55%. The band
    runs from below the pooled record of past outbreaks (33%) to above this outbreak's confirmed
    patients (50%). The published range is the middle 90% of results when both shares vary over
    their bands.
  - **Effect.** On the 21 December counts the method gives about 26,000 people ill (20,000 to
    36,000), where the released snapshot gives about 52,000 and 69,000 to 73,000 infections. The lower
    number is a change of method, not a fall in the outbreak.
  - **Infections with no or mild symptoms** are shown as two worked examples, about 35,000
    infections in all if they are a quarter and about 52,000 if they are half. No blood survey
    has measured that share in this outbreak.
  - **Comparability.** Released snapshots are immutable: every snapshot dated on or before
    2026-12-21 keeps its figures. The two methods count different people, so a series across
    the change is not comparable. Estimated deaths, confirmed counts and forecasts do not change.
  - **Fields.** From the change, `estimated_total_cases.population` is `people_ill`,
    `infection_examples` is added, and `care_adjusted`, `excess_fatality_decomposition` and the
    infection anchors are no longer written.

## 2026-12-22

- **Corrections file for reviewed SitRep figures.** `data/sitrep_promotion_corrections.json`
  lists figures in the reviewed editions that a check against the published reports found
  wrong, or that repeat an earlier edition. Each entry gives the stored value, the corrected
  value (or none, when the figure is withheld), the page and the reason. The promotions
  themselves keep their bytes, because frozen forecast rounds bind them. The main entries are
  SitRep 60 contacts and Ituri control points (copied from SitRep 59 by mistake), SitReps 112
  and 113 travellers (copied from SitRep 111), SitRep 117 Tshopo new cases (2, not 0), the
  Ituri contact rows of SitReps 171, 175, 181 and 199 (repeats of earlier editions), and the
  control-point tables of SitReps 176 and 177 (repeats of SitRep 175). No national case or
  death total, forecast or dated snapshot changes.
- **Details of individual people removed.** Four reviewed editions (SitReps 33, 47, 144 and
  150), the source manifest and one resolution note described one identifiable person each. Those sentences now give only what the record needs. No figure, date, outcome
  or status changes. `data/public_text_redactions.json` records each change to a file that a
  frozen forecast round binds, with a hash showing that everything else in the file is the
  same; the resolver accepts only those changes. A test refuses such details from now on.
- **How response staff and sites are protected is no longer described.** Lines on guards,
  escorts, security cover and the protection of staff payments are removed from 27 reviewed
  editions (SitReps 90 to 217) and their copies in the source manifest and evidence chains.
  SitRep 115 also loses one family's private details. Published attacks, closures and threats
  stay, because they explain gaps in the response. No figure, date or status changes; files
  bound by a forecast round are recorded as above, and a test refuses such lines from now on.
- **SitRep 219 alerts for Sud-Ubangi withheld.** The row repeats the one SitRep 210 printed
  for 10 December, and SitRep 219 says that the Sud-Ubangi tables were not updated to the
  day. The national alert total stays as printed.
- **Daily and operational series in the public dataset run to the current edition.** In
  `timeline.csv` and `reported_counts.csv`, daily cases and deaths, contacts, alerts,
  laboratory and province operational figures stopped at SitRep 117 (8 September). For every
  reviewed SitRep they now come from the reviewed edition with its corrections applied; other
  figures still come from the source manifest. `timeline.csv` goes from 8,817 to 14,126 rows,
  and 44 values change:
  - SitReps 51 and 52: new confirmed deaths are 14 and 15, not 6 and 8.
  - SitRep 60: laboratory, alert, contact, isolation and control-point figures are that
    edition's own, not SitRep 59's (for example, 8,382 of 12,430 contacts seen, 67.4%). The
    source manifest's entry is corrected in the same way. Nine patient-movement counts that
    belonged to SitRep 59 are removed.
  - SitRep 89: 118 positive samples, not 139. SitReps 112 and 113: travellers 255,169 and
    267,016, not 252,527.
  - Contacts seen is one series, `operational_tables_contacts_total_contacts_seen_24h`. It was
    split over two names from SitRep 72. New confirmed deaths is one row per edition; SitReps
    106 to 117 gave it twice.
  - SitRep 84's positivity rate is removed because the report prints none. In SitReps 84 and
    85, suspects are no longer filed under the alert field names.
  - Notes now travel with the values: SitRep 86's 172 cases and 95 deaths cover two days, the
    investigation rate from SitRep 84 is a share of validated suspects and not of all alerts,
    and alert totals from SitRep 207 include alerts carried over from the day before.
- **PDF brief, from the next edition: the estimate of silent transmission before detection.**
  Section 2 gave a 100.0% probability of three or more generations before detection. That
  figure used the current case count, so it measured the depth reached since, not the depth
  at detection. The section now gives the estimate made from the 10 cases confirmed at
  detection (median 5 generations, 50% interval 3 to 7, 95% interval 2 to 24 or more), and the
  chart `detection_depth` is removed. The brief for SitRep 219 is not reissued.
- **Deaths without a health zone are no longer explained as a review delay.** The snapshot,
  the brief and the dataset said that zone deaths trail the national total by 1 to 3 weeks
  while a review queue clears. INSP has printed the same 493 unassigned deaths in Ituri
  since 19 September, apart from one edition. The text now gives the count, its share of the
  province's deaths and the date since which it is unchanged, all computed from the reviewed
  editions, and says that death ratios for Ituri zones taken together are too low. The
  release check requires these facts and refuses the old explanation for any data date after
  19 December. The SitRep 219 snapshot and brief keep the text they were published with.
- **Headline ranges no longer run from one day's total to the next.** Each edition's headline
  carried the previous edition's total as its minimum (for SitRep 219, 13,586 to 13,657
  confirmed cases), which read as a disagreement between sources. From the next edition, a
  figure that one reviewed SitRep supplies has no range. Earlier editions stay listed as the
  audit trail, and a cumulative total that falls still stops the release for review. In the
  dataset, the SitRep 219 ranges now say what they are, in place of a note about a Kinshasa
  case that had nothing to do with them.
- **`data/public_reported_counts.csv` is labelled as May 2026 only.** It holds sources
  published from 15 to 28 May 2026. For counts to date, use `timeline.csv` or
  `reported_counts.csv` in `deliverables/public-health-dataset/`.

## 2026-12-21

- **SitRep 219 scope clarification (data 19 December).** The six current care counts add to
  the printed 909, but Bas-Uele's movements do not reconcile and Sud-Ubangi reports an older
  period. The national census remains withheld. Nord-Ubangi reports no new suspect admissions
  and separately mentions a frontline admission. The overall admissions count remains unknown.
  The vaccination notes identify the groups and locations reported and flag the absence of a
  Tshopo vaccination line. No counts, forecasts or resolution dates changed.

## 2026-12-17

- **Calibration Blocks 16 and 17 registered.** They are rows `bdbv-2026-cal-353` to `-436`,
  derived from `data/operational-calibration-ledger.json` by
  `lovs/forecast/public_register.py` with no model probability. Both resolve 2027-01-14 and
  read only data days from 2026-12-18. They are priced from a new frozen extract,
  `data/operational-series-2026-12-14.json` (SitRep 214, data 2026-12-14), which keeps every
  row of the 2026-12-10 extract unchanged; for SitReps 186 to 214 the values of every series
  these blocks use match the reviewed promotions.
  - Block 16 (`lovs/forecast/pins_block16.py`, 38 pins) repeats Block 13 on the four
    cumulative series. Block 13's rule made the 28-day drift method's adoption permanent, so
    it is the forecaster of record and the level bootstrap is priced beside it at the same
    thresholds. If the level bootstrap now does better by the rule the drift method met (a
    negative mean difference, level bootstrap minus drift method, and wins on at least 3 of 4
    metrics), the drift method returns to provisional status and the next trajectory block
    decides. Blocks 8 and 13 reported the difference with the opposite sign.
  - Block 17 (46 pins) repeats Block 14's comparison of the level bootstrap (incumbent) and
    the 21-day levels challenger, in Block 14's roles because Block 14, whose window ends on
    2026-12-16, has not resolved. It carries five of Block 14's seven metrics: national lab
    positivity is not printed from SitRep 206, and from SitRep 207 the national alert total
    counts alerts carried over from the day before, which the editions from SitRep 84 to 206
    did not. Block 9's rule scaled to five metrics asks for wins on 4 of 5. What a win means depends on Block 14's decision. If
    Block 14 keeps the incumbent or is inconclusive, a win is a provisional adoption of the
    challenger and no win keeps the incumbent. If Block 14 adopts the challenger, a win makes
    that adoption permanent and no win leaves the level bootstrap as the forecaster of record.
  - Every question names the value it resolves on: the value in the reviewed record of the
    SitRep, the DRC national count for case and death series, the total Nord-Kivu census, the
    contact follow-up rate over the provinces that report, and the UTC date of the first
    insp.cd post for the publication lag.
  - Block 15's low-count and feed questions are not repeated. They repeat only when a data day
    in the month to the cutoff reports 30 or fewer new confirmed cases; from 2026-11-15 to
    2026-12-14 the daily count stayed between 39 and 109.
- **Nord-Kivu care occupancy wording (data 14 December 2026).** The reviewed note said the
  edition printed no occupancy percentage and then cited the withheld rate as printed 76.3%.
  The edition prints only the ratio, 429 of 562 beds; 76.3% is our division of it. The note now
  cites the rate as derived. No figure changed. Reviewed promotions are now refused when a note
  marks a rate as not printed and also cites the same rate as printed.

## 2026-12-15

- **Vaccine, treatment and study names.** Public text no longer names a vaccine, a treatment
  product or a study. The NUMBERS_AUDIT notes, the source manifest's figure notes, the evidence
  chains, the vaccine field-effectiveness inputs and the method text of every vaccine scenario
  describe them without the name (for example "a study not named here"), and the manifest's
  vaccination rows no longer carry a study-name field. No figure changed. The
  reviewed SitRep promotions up to SitRep 212 keep their reviewer's wording, because the frozen
  tournament rounds bind those files byte for byte.
- **Spacing in public text.** Numbers that ran into the neighbouring words in the NUMBERS_AUDIT
  contract paragraphs and in the descriptive method chain (for example "retains69zones") are now
  spaced. Only spaces were inserted, plus one list comma in the Uganda anchor note; no figure or
  wording changed.

## 2026-12-14

- **Tournament round 003 frozen.** Round 003 is frozen from the candidate approved by pull
  request 200 (merged 2026-12-14T05:25:25Z), built from the reviewed SitRep 212 release (data
  date 12 December). It holds 109 target health zones in the eight affected provinces (every
  zone in those provinces that had no confirmed case by the data date) and the same two models
  as round 002, so 218 predictions, under resolution policy v2. Its window runs from 15 December
  2026 to 13 January 2027 inclusive. Round 002, whose window closed on 12 December, stays frozen
  and is resolved against the first certain table dated after its window.

## 2026-12-10

- **Detection-reach indicators.** SitRep 208's alert table prints verified and validated counts
  that do not reconcile with its own narrative and rate, so the reviewed record withholds them and
  the edition gives no alert share, as for SitRep 84. Alerts recorded in SitReps 207 and 208 include
  alerts carried from the day before.

## 2026-12-05

- **Detection-reach indicators.** `data/detection-reach.json`, built by `lovs/detection_reach.py`
  in every release from the reviewed SitRep promotions up to the snapshot's data date. Per data
  date and per month: alerts recorded, the share printed as verified within 24 hours, the share
  validated as suspected cases, the share of confirmed deaths outside treatment centers, and new
  confirmed cases per day covered. Monthly shares are pooled. A share needs both of its parts in
  the same edition; otherwise the edition records why. Alerts recorded are read from the alert
  table, from the same column where an edition prints it as alerts received (SitReps 84 and 85,
  whose own verification rates are over it: 1,070 of 1,141 and 1,318 of 1,318),
  and from the national row of the 24-hour alert table before the table had its own block
  (SitReps 19 to 21). SitRep 84's alert table carries a recorded source conflict and gives no
  share; SitRep 162 prints verified alerts without the 24-hour basis, which is not combined.
  The days a new-confirmed count covers are declared for every edition after a gap: SitRep 86's
  count, reconciled from the cumulative difference, covers two days, and an undeclared gap stops
  the release. SitReps 87 and 88 share the data date 10 August, and SitRep 88 is the row.
  Laboratory positivity is left out: its denominator is often unreconciled, and in most editions
  the positive count is the day's new confirmed cases. None of this measures how long anything
  took: no edition prints the time from symptom onset to isolation.

## 2026-11-24

- **The estimate of total deaths now spans the death-ascertainment band.** Its range was a
  death-timing bracket: observed deaths so far to the eventual deaths of people already
  confirmed, both at the central death ascertainment 0.667. The band 0.526 to 0.833 was
  printed beside the range but not applied to it. The range now runs from observed deaths at
  the band's high edge to eventual deaths at its low edge. On the SitRep 189 inputs that is
  6,908 to 11,743 instead of 8,627 to 9,261. The high end equals that day's confirmed-case
  count because the delay-adjusted fatality (52.6%) equals the band's low edge (0.526), and it
  stays near the confirmed-case count while that fatality stays near 52.6% (it was 52.4 to
  52.6% from 12 to 19 November).
  The central estimate, 8,938, does not change, and neither do the band, the
  infection-fatality ratio or the estimate of total infections. The old endpoints stay in
  `estimated_total_deaths.death_timing_bracket`. The infections range is still a death-timing
  bracket; its band-wide endpoints are in `crude_anchor` and `delay_adjusted_anchor`. The next
  SitRep release is the first to carry the new range. The served result line now says the
  range runs from deaths so far to the eventual deaths among people infected so far, across
  the band, and that it is an estimate, not a count.
- **Outside checks on the death estimate.** `estimated_total_deaths.external_checks` reports,
  every cycle, where outside estimates of deaths in one place sit against the band. They are
  never fitted, and a test holds every other number unchanged whether they are present or
  not. Each compares an official range (the zone row alone, up to the row plus the deaths
  the zone gained when SitRep 169 assigned Ituri deaths that had no zone, net of the deaths
  SitRep 169 reported that day) with an outside range (excess deaths counted against a
  baseline, up to that plus what the source reports without one). A test rebuilds every
  official range from the reviewed SitRep records by one rule, from the zone, province and
  date alone, using a declared one-day harmonised table only for the dates it resolved, so a
  check cannot pick its own SitReps. The first two come from Reuters'
  satellite grave counts, published 23 November 2026:
  - Bunia to early November: 0.71 to 0.95 or lower, partly above the band. Where it falls inside that
    range depends on how many unassigned deaths are Bunia's: with none it is at most 0.71,
    and with all 246 deaths Bunia gained in SitRep 169's one-day harmonised table (252, less
    the 6 that SitRep reported that day) at most 0.95. That gain also held retrospective
    adjustments SitRep 170 withdrew and records moved between zones, so it is likely an upper
    figure. Both ends are upper readings, because Reuters reports more than 1,000 excess
    deaths, and the served line says "or lower" and "at these upper readings"; Reuters' other
    figure, more than 50% above the official 707, would give 0.67 to 0.90, and a smaller
    share of the unassigned deaths would bring it inside the band.
  - Mongbwalu to August: 0.38 to 0.86, wider than the band on both sides. On the cemetery
    Reuters counted alone it is 0.80 to 0.86, partly above the band. If the several hundred
    graves that workers and officials described at seven other burial grounds (read here as
    200 to 400) were all excess deaths, it would be 0.38 to 0.55, mostly below the band. The
    cemetery figure is derived from a ratio Reuters gives to the official toll by August,
    taken as the 31 August row (286), the same row as the official figure; the August
    SitReps print 261 to 286, and an earlier toll would raise the implied range. Reuters'
    "over 350" is the toll at publication, not in August.
  Both are local values, not the national blend. Excess deaths include deaths that were not
  Ebola deaths, and a town's cemeteries can hold people from neighbouring zones, which would
  raise each range; burial sites Reuters did not count would lower it. The methodology row for
  deaths lists each check as a source line that names the source and its publication date
  and says it is a media estimate of excess deaths (for Mongbwalu, up to graves described but
  not counted, and derived in part from the official toll), not all from Ebola, for one place
  and not the national value. PIPELINE.md's
  runbook adds new ones when sources are ingested, before the release command runs.

## 2026-11-18

- **Calibration Blocks 14 and 15 registered.** They are rows `bdbv-2026-cal-280` to `-352`,
  derived from `data/operational-calibration-ledger.json` by
  `lovs/forecast/public_register.py` with no model probability. Both resolve 2026-12-16 and
  read only data days from 2026-11-19. They are priced from a new frozen extract,
  `data/operational-series-2026-11-15.json` (SitRep 185, data 2026-11-15), which keeps every
  row of the 2026-11-07 extract unchanged and does not fill SitRep 172.
  - Block 14 (`lovs/forecast/pins_block14.py`, 66 pins) is a second prospective test of
    Block 9's comparison: each question is priced by the incumbent level bootstrap and by the
    21-day levels challenger at the same threshold, with Block 9's threshold rule, steps,
    paths and horizon. It carries 7 of Block 9's 9 metrics: national hospital isolation is
    withheld by the source from SitRep 179, and samples analysed is left out because its
    national count moves mostly with what it includes (follow-up re-samples, samples awaiting
    analysis, provinces left out) and positivity is computed on the same count. Block 9's
    decision rule applies unchanged, so the challenger needs a negative mean difference and
    wins on at least 5 of the 7 metrics, by Block 9's scaling ceil(6 x 7 / 9).
  - Every question resolves on the value in this repository's reviewed record of the SitRep
    (`data/sitrep_promotions`); a value the review withholds as a source conflict does not
    count. Lab positivity resolves on the record's national rate, whose sample count includes
    follow-up re-samples from SitRep 179; alerts resolve on the
    national total of the provinces that report; Nord-Kivu isolation resolves on the total
    census the record carries (when the table prints a total and a CTE/CT subtotal, the
    total), which counts patients cared for outside CTE/CT in some editions and not in
    others. Publication lag counts to the UTC date the SitRep was first posted on insp.cd.
    Each question names its basis, and `docs/operational-forecaster-validation.md` lists
    every break.
  - Block 15 (7 pins) carries Block 10's low-count ladder and two feed questions forward
    unchanged, priced by the forecaster of record. The daily count has stayed in the range
    it held when Block 10 was registered, so the rungs still ask Block 10's question.

## 2026-11-17

- **The recalibration gate counts independent outcomes, not rows.** Threshold rungs on
  one series in one window resolve on one realised value, and corridors from several
  sources into one target in one window resolve on one event. Each row of the pooled
  record (`lovs/forecast/record.py`) now names the outcome it resolves on, and
  `lovs/forecast/recalibration.py` counts those outcomes towards the floor of 100 and
  towards each decile, and cross-validates by leaving out every row of an outcome
  together. The floor keeps its value; it was chosen in outcomes. Counting rows let one
  realised value priced at 100 thresholds clear every check, and the rung prices of a
  ladder sit at quantiles the forecaster chose, so the deciles a ladder fills are not
  observed. The research store's four questions from the first corridor block, held
  under their own ids, now share the corridor outcomes they duplicate. On this
  repository's sources the 183 rows of record are 99 outcomes, so the gate now refuses
  a map: 27 outcomes for the 100 operational rows, 18 for the 25 corridor rows and 54
  for the 58 research-store rows. Nothing applies the map.
- **The pooled record admits named roles only.** `of_record` kept every role except
  `challenger`, so a later baseline or candidate role would have counted as the
  programme's own forecast. It now keeps `record` and `incumbent` only
  (`ROLES_OF_RECORD`). The live record is unchanged: those are its only roles besides
  `challenger`.

## 2026-11-12

- **Tournament resolution policy v2, and the round 002 candidate.** From round 002, a
  round reads both outcomes from the same zone table. Each province is accounted by its
  earliest reviewed end-of-window table that allocates every confirmed case to a named
  zone and prints the province's affected-zone count equal to its named zones. Only
  targets in an accounted province are scored, whether the outcome is yes or no, and a
  resolution draft waits up to 14 days after the window end for that table and for a
  reviewed table dated after the window end. A target no reviewed edition lists resolves
  no once such a table omits it. A listed target's first listing is bounded by the table date of the latest
  reviewed edition that omits it, among those dated up to its first listing, and the
  publication of the earliest reviewed edition that lists it, so missing or late-posted
  editions only widen that interval; a target whose interval crosses a window boundary
  is not scored. Round 001 keeps policy v1. The round 002 candidate,
  `data/model-tournament/candidates/bdbv-2026-tournament-round-002.json`, is built from
  SitRep 178 (data 2026-11-08): 111 target health zones in eight provinces, including
  Nord-Ubangi, and the two registered models. It was frozen on 2026-11-12 as
  `data/model-tournament/rounds/bdbv-2026-tournament-round-002.json`, after its approval
  pull request merged, and its window runs from 2026-11-13 to 2026-12-12.
  `docs/tournament-resolution.md` describes the rule and its known limitations.
- **Calibration Blocks 12 and 13 registered.** They are rows `bdbv-2026-cal-234` to `-279`,
  derived from `data/operational-calibration-ledger.json` by
  `lovs/forecast/public_register.py` with no model probability.
  - Block 12 (`lovs/forecast/pins_block12.py`, resolving 2026-12-10) is the second block of
    the monthly international series Block 11 began. It repeats Block 11's four hazard
    questions (a new country, a new DRC land neighbour, a new non-neighbour, a new Uganda
    case) with the same two methods, priced from `data/international-events.json` through
    2026-11-10 and frozen by report id. Nigeria joins the affected set; Switzerland and the
    United Kingdom join the evacuation-only set. When it resolves, the series will hold 8 of
    the 12 method pairs its pooled decision rule needs. Block 11's window closed 2026-11-04,
    so the series asks nothing about reports first published from 2026-11-05 to 2026-11-12
    beyond Block 11's evidence grace.
  - Block 13 (`lovs/forecast/pins_block13.py`, resolving 2026-12-08) is the second
    prospective test Block 8's rule requires. The 28-day drift method, adopted
    provisionally for cumulative series when Block 8 resolved, is the forecaster of record
    for confirmed cases, confirmed deaths, recovered and affected health zones, and the
    level bootstrap is priced beside it at the same thresholds. Priced from
    `data/operational-series-2026-11-07.json` (SitRep 177, data 2026-11-07). If this block
    does not agree with Block 8 under the same rule, the level bootstrap returns as the
    forecaster of record for cumulative series.
  - Neither registered rule asks for a repeat of Block 9 or Block 10, so neither is carried.
  - `data/public_calibration_status.json` names the resolution date in a group id when two
    blocks registered on one day resolve on different dates.
- **Tournament round 001 resolved under its frozen policy.** Ango resolves yes:
  SitRep 147 (published 11 October) adds a Dakwa health zone, which
  `data/model-tournament/zone-attributions.json` counts in the frozen GRID3 v8.0 zone
  Ango, with its basis and its limitation. The other 102 targets are unscoreable: the
  frozen policy accepts a negative only with evidence of surveillance in the target zone
  itself, and the authority publishes alerts and laboratory activity by province. One
  resolved target leaves ROC AUC and Brier skill undefined, so the round cannot compare
  its two models. The 103 reviewed outcome chains are in `data/evidence-chains.json`, and
  `docs/tournament-rounds.md` records what the round can and cannot say. No forecast or
  frozen round changed.

## 2026-11-11

- **Overdue commitments are listed.** `data/public_calibration_status.json` adds
  `overdue_open_commitments`: every open commitment whose resolution date plus the evidence
  grace its block registers is before the snapshot `as_of` date, with its resolution date
  and grace. It is dated from the snapshot, so rebuilding a release lists the same rows, and
  it is empty when none is overdue. The release review prints one line when the list is not
  empty. At the 8 November snapshot the list is empty, because every commitment is
  resolved. No commitment, pin or resolution changes.

## 2026-10-21

- **Kenya incubation evidence, version 2, run once.** The housing trigger of the method
  registered on 20 October was met by a ministry statement that day, and its evidence froze
  at 15:20 UTC on 21 October. `data/case-conditioned/kenya-2026-10-21-incubation-v2.json`,
  generated by `lovs/forecast/kenya_incubation_v2.py`, lets each of the eight linked cases
  have been infected by the first case or by an earlier case it was quarantined with: weight
  0.5 for the four relatives, whose housing together or apart is not stated, and 0 for the
  three health workers and the patient attendant. The Kenya-only posterior mean incubation
  is 13.3 days (11.9 with every weight 1, 13.6 with every weight 0), and P(incubation over
  21 days) is 0.12. Combined with the earlier Bundibugyo evidence the mean is 7.9 days, with
  1.2% over 21 days. By the reading stated before the run, the Kenya data still argue for a
  heavier tail than the decided prior gamma(3.0, 0.406): evidence for a review of the prior,
  not a change to it. The first version, the escape forecast, the 9 and 14 October forecasts
  and Block 11 are unchanged. See `docs/international-forecast-validation.md`.

## 2026-10-20

- **Kenya's ninth case recorded.** `data/international-events.json` adds `ken-2026-10-20`
  (the Director-General for Health, 20 October: one new case, a close family member of the
  first case who fell ill while already in quarantine as a known contact and tested positive
  on 19 October; nine confirmed in all, one death, all in one cluster; 134 of 135 contacts
  traced and in quarantine), relayed by Reuters, AP, KBC and Citizen Digital. The ministry
  does not state where the case was infected or when symptoms began, so no local
  acquisition or onset is recorded. The case was under follow-up when it fell ill, so it
  does not meet the question of the Kenya escape forecast, which stays as registered. The
  further-linked-case forecast was already resolved by the third case, and the Block 11
  Kenya pin by the second; neither changes. A ministry statement of 20 October on where
  quarantined contacts are housed meets the housing trigger of the registered Kenya incubation
  method: its evidence freezes on 21 October at 15:20 UTC and the method runs once after that,
  as registered. The 9 and 14 October forecasts and the calibration blocks are unchanged.
- **Nigeria's first case recorded.** `data/international-events.json` adds `nga-2026-10-20`
  (the Coordinating Minister of Health and Social Welfare, 20 October: one imported case
  confirmed by laboratory tests in the Federal Capital Territory, in a traveller from
  Uganda who fell ill on 7 October; 44 contacts listed), carried by Voice of Nigeria and
  the national press the same day, and adds Nigeria to the registry's country names. WHO's
  Regional Office for Africa reported the case the same day and states that a laboratory
  test confirmed Bundibugyo virus. Uganda's Ministry of Health states, as preliminary
  information, that the traveller had been in the eastern DRC and transited Uganda without
  symptoms; the location of exposure is under investigation. Nigeria
  is neither a DRC land neighbour nor in Block 11's baseline, so the report is resolution
  evidence for Block 11's new-country and new-non-neighbour questions. Those questions are
  scored only at the registered coverage review after 7 November, and a retraction before
  then would change the outcome. No forecast is edited; the Kenya forecasts ask about Kenya
  only and are unchanged.
- **Nigeria case-conditioned forecast registered.** A new, additive forecast asks whether
  Nigeria reports a further laboratory-confirmed case, beyond the first, that is not a new
  importation, confirmed 21 October to 17 November and reported by 20 November. Its
  question, priors and sensitivity list were fixed in a plan before any model code existed
  (sha256 in `docs/international-forecast-validation.md`). It imports the 9 October Kenya
  model unchanged and is reweighted by the 13 reference importations plus Kenya 2026
  (`data/case-conditioned/nigeria-reference-episodes.json`). Registered value 0.326 (80%
  interval 0.208 to 0.458) given no further case reported by the end of 20 October, falling
  each day with no report; benchmarks 0.433 (pooled) and 0.833 (closest analogue, two
  episodes). Generated by `lovs/forecast/nigeria_conditioned.py` into
  `data/case-conditioned/nigeria-2026-10-20-forecast.json`. Block 11 and every Kenya
  forecast stay as registered.
- **Nigeria nowcast of infections probably already caused.** A descriptive nowcast,
  separate from the forecast and changing nothing in it, counts infections the first case
  has probably already caused by exposure group and attack rate: household and community
  before care, health workers, the case's own caregivers, and other patients and visitors.
  Its rules were fixed in a plan before any code or run, and the first run's numbers were
  recorded by hash before anyone saw them (both in `docs/international-forecast-validation.md`).
  Under this model about 1.9 people were probably already infected by the end of 20
  October (80% band 0 to 4), most likely health workers (at least one, 61%); expected
  cumulative further confirmed cases reported are 0.38 by 21 October and 1.72 by 17
  November (0 to 4). Its probability of at least one such report by 17 November, 0.786,
  is shown beside the forecast's 0.326 and is not averaged with it; the definitions differ.
  The attack rates are Zaire-species values transferred to Bundibugyo virus. Generated by
  `lovs/forecast/nigeria_nowcast.py` into `data/case-conditioned/nigeria-2026-10-20-nowcast.json`.
  Not a calibration row.
- **Nigeria v2 and v3 from this outbreak's facility evidence.** Two further records answer
  the Nigeria forecast's question beside the v1 forecast and nowcast, generated by
  `lovs/forecast/nigeria_v2.py`. v2 follows the founder's ruling that this outbreak's own
  data should lead: its facility rate comes from the seeding events in Uganda and Kenya
  and from Tshopo's health workers per confirmed case. v3 corrects the v2 rules after a
  review written before any v2 output existed: health-worker infections only, the two
  events as two observations, a lower q range, stronger heterogeneity, the funeral pathway
  restored and contact listing from midday on 20 October. Each set of rules was hashed
  before any code, and each first run's numbers were recorded by hash before anyone read
  them (all in `docs/international-forecast-validation.md`). Under v3 the registered
  probability, for the end of 20 October, is 0.295 (v2 0.566), falling with each day
  without a report: 0.226 if nothing is reported by the end of 21 October and 0.163 by the
  end of 22 October. About 0.9 people were probably already infected by the end of 20
  October (v2 1.8 given no report by 20 October, 2.3 without). v3 is the headline: an
  independent review of its code found no error that changes a number. Every record, v1,
  v2 and v3, stays as registered and is assessed as registered (the v1 nowcast is
  descriptive, never Brier-scored), and none is averaged with another. Artifacts
  `data/case-conditioned/nigeria-2026-10-21-v2.json` and
  `data/case-conditioned/nigeria-2026-10-21-v3.json`. Not a calibration row. In
  `nga-2026-10-20` the Associated Press source's headline and article address are withheld
  because they identify the patient; its publisher, date, summary and captured hash stay,
  and one source summary drops a travel detail.
- **Nigeria v4: a contact model from first principles.** A fifth record answers the
  Nigeria forecast's question, generated by `lovs/forecast/nigeria_v4.py` into
  `data/case-conditioned/nigeria-2026-10-21-v4.json`. It models the first case's contacts
  one by one (listed health workers, bedside caregivers, other patients and caregivers,
  unlisted staff and other unlisted contacts; travel contacts carry no hazard) over about
  9 days of unsuspected facility care, with per-day hazards from this outbreak's Kenya and
  Uganda seeding events kept as two branches, and a per-case infectiousness multiplier.
  Its rules were hashed after a blind review and before any code, and the first run's
  numbers were recorded by hash before anyone read them (both in
  `docs/international-forecast-validation.md`). Registered probability 0.455 (80% interval
  across parameter draws 0.06 to 0.98), given no ill contact reported at the registration
  check; it falls fast without a report: 0.406 if nothing is reported by the end of 21
  October, 0.296 by the end of 22 October and 0.237 by the end of 23 October. v4 is the
  headline after an independent code review; v1, v2 and v3 stay as registered and none is
  averaged with another. The docs correct two statements in the v3 rules (the Senegal 2014
  care duration and the Kenya hospital's precautions statement); the v3 records are not
  edited. Not a calibration row.
- **Bundibugyo incubation prior v0.2.0.** `lovs/lovs_priors_bundibugyo.py` moves the Stage
  Two incubation prior from gamma(4.0, 0.6) (mean 6.67 days, 0.14% beyond 21 days) to
  gamma(3.0, 0.406) (mean 7.39 days, 0.91% beyond 21 days), fitted to the three published
  Bundibugyo incubation sources (MacNeil 2010, Wamala 2010, Kratz 2015); the evidence is
  thin. The value now lives in one place, and the spillover back-calculation reads it from
  there (`data/spillover-analysis.json` regenerated; its dates move by one or two days).
  A new evidence chain records the fit, and the Albariño 2013 DOI is corrected. The
  registered Kenya forecasts keep their frozen copy of the old value.
- **Kenya incubation evidence, version 2 registered.** Before any further onset date or
  housing statement for the Kenya cases was published, the programme registered a second
  method for the Kenya incubation evidence that lets each later case have been infected
  either by the first case or by an earlier case it was quarantined with, weighted by what
  the authorities state about housing. It runs once, when onset dates or housing are
  published or at the escape-forecast review. The plan is not published because it names
  cluster details; its sha256 is in `docs/international-forecast-validation.md`. The first
  version and every forecast stay as registered.

## 2026-10-19

- **Kenya's eighth case recorded.** `data/international-events.json` adds `ken-2026-10-18`
  (the Ministry of Health, 18 October: one new case, a listed contact of the first case
  already in quarantine; eight confirmed in all, one death), carried by
  the Kenya News Agency on 19 October. The ministry does not state where the case was
  infected, so no local acquisition is recorded. The case was under follow-up when it was
  found, so it does not meet the question of the Kenya escape forecast, which stays as
  registered. The 9 and 14 October forecasts and the calibration blocks are unchanged.
- **The 9 October Kenya forecast has a resolving report.** The second case (14 October),
  counted as acquired in Kenya under the registered ambiguity rule, resolves it, and
  `docs/international-forecast-validation.md` now states the values that will be reported
  once the registered coverage review is made after 2026-11-07: the scored value 0.163
  beside the 13 October curve value 0.081 and the two benchmarks. Nothing is scored yet,
  and the forecast and Block 11 are unchanged.
- **Kenya's own statements recorded.** `data/international-events.json` adds one dated note
  each to `ken-2026-10-14`, `ken-2026-10-16`, `ken-2026-10-17` and `ken-2026-10-18`, citing
  the Kenya Ministry of Health's statements of those days (and, for the eighth case, the
  ECDC daily update). The reports were entered from secondary sources; the notes change no
  count, date or fact.

## 2026-10-17

- **Kenya's third to seventh cases recorded; the further-linked-case forecast awaits its
  registered review.** `data/international-events.json` adds `ken-2026-10-16` (WHO AFRO: a
  third case confirmed 16 October, a close family member of the first case, linked to it)
  and `ken-2026-10-17` (the Ministry of Health, reported the same day by Africa CDC: four
  more, a close relative and three health workers who managed the first case on 3 and 4
  October; seven confirmed in all, one death). Neither authority states where the cases
  were infected, so no local acquisition is recorded. The third case meets the question of
  the 14 October further-linked-case forecast. It is scored at the coverage review
  registered for on or after 2026-11-14: 0.277 (Brier 0.523) beside 0.267 (Brier 0.537),
  with 0.241, the value standing on 15 October, the last whole day before the report
  (Brier 0.576). See `docs/international-forecast-validation.md`.
- **Kenya escape forecast and incubation evidence registered.** All six linked cases were
  in quarantine when their symptoms began, so the risk that matters next is a case outside
  follow-up. `data/case-conditioned/kenya-2026-10-18-escape-forecast-v3.json`, generated by
  `lovs/forecast/kenya_escape_v3.py`, forecasts whether Kenya reports a laboratory-confirmed
  case, confirmed 2026-10-18 to 2026-11-14 and reported by 2026-11-17, that was not under
  follow-up as a known contact when its symptoms began and is not a new importation: 0.166
  on 17 October (80% interval 0.058 to 0.313, parameter uncertainty only; 0.13 to 0.28 across
  the judgement rows; the model is not calibrated). It combines two independent estimates of
  transmission to people never listed: the Kenya cluster as a natural experiment (six cases
  among about 31 close contacts, none among about 99 without close contact) and past
  recognised importations. New importations are not forecast. A YES is not an outbreak.
  `data/case-conditioned/kenya-2026-10-17-incubation.json`, generated by
  `lovs/forecast/kenya_incubation.py`, reads the cluster's exposure windows and onsets:
  they favour a longer Bundibugyo incubation than the programme prior, with a mean near 8
  days. The plan that fixed the rules was registered before its evidence was read (sha256
  `7dba114db2d27baf9ded47de77efe8eaf1a2ada7af4f8a412b57efefbfef0fd7`).
  Payload sha256: `6afadead5efe2dff7e9abead16491028fc2f6531237951fb8d16733b965f7327` and `fa3cbf4aef33f5b3ae8d249faa39a5d6f2a2df3f7c45db4b957bd811bcc794d5`. Two earlier versions,
  replaced before publication, stay in the repository unchanged. The 9 and 14 October
  forecasts and the calibration blocks are unchanged. See `docs/international-forecast-validation.md`.

## 2026-10-14

- **Kenya further-linked-case forecast registered after Kenya's second case.** Kenya
  reported a second confirmed case on 14 October, linked to the first. The artifact
  `data/case-conditioned/kenya-2026-10-14-forecast.json`, generated by
  `lovs/forecast/kenya_second_case.py`, forecasts whether Kenya reports at least one further
  laboratory-confirmed case that the reporting authority links to the first two, confirmed
  2026-10-15 to 2026-11-10 and reported by 2026-11-13. Its priors, scenarios, window and
  sensitivity list were fixed in a plan before the first run (sha256
  `9e75e7f14796a6cc1f9a79343589071a3dbc69c81fd987b4c8b485a1cf535cd3`, recorded
  2026-10-14T18:54:20Z).
  - Version 1.1.0, published 2026-10-14 at 22:49Z: 0.267, 80% interval 0.143 to 0.398.
    Later the same day, before the window opened and with no new case evidence, the
    judgement weight on the second case being infected by the first case in Kenya rose
    from 0.90 to 0.98. Version 1.2.0: 0.277, 80% interval 0.159 to 0.403. Both versions
    stay in the public history, and both 14 October values are reported at scoring.
  - The curve gives the probability if no further linked case is reported by each date:
    0.241 on 15 October, 0.110 on 22 October, 0.038 on 29 October. The incubation period
    is the largest driver; with a mean of 10 days instead of about 7 the forecast is about 41%.
  - It is additive. Block 11 and the 9 October case-conditioned forecast ask a different
    question, acquisition in Kenya, and stay frozen and scored as registered. It is not a
    calibration row. See `docs/international-forecast-validation.md`.

## 2026-10-09

- **Case-conditioned Kenya forecast registered as a Block 11 addendum.** The artifact
  `data/case-conditioned/kenya-2026-10-09-forecast.json` (sha256
  `d5d2da9fdd5e41e8182c73d610375a641c3276234463cb28133a67400a90adf3`, recorded
  2026-10-09T12:01:31Z) forecasts the Block 11 Kenya question, a laboratory-confirmed case
  stated as acquired in Kenya, confirmed 2026-10-08 to 2026-11-04. It is generated by
  `lovs/forecast/kenya_conditioned.py` from the case evidence WHO and Kenya's Ministry of
  Health published through 2026-10-09T11:30Z and the episode features in
  `data/case-conditioned/reference-episode-features.json`.
  - The scored value is the curve value for 2026-10-09, the day the forecast was first
    shown publicly: 0.163, 80% interval 0.094 to 0.244. It is scored after 2026-11-07
    against the Block 11 pooled benchmark (0.393) and the traveller subgroup (0.55).
  - The curve gives the probability if nothing is reported by each date: 0.119 on
    11 October, 0.054 on 15 October, 0.020 on 22 October.
  - It is additive. Block 11, the calibration ledger and both reference-class files are
    unchanged, and it is not a calibration row. See
    `docs/international-forecast-validation.md`.

## 2026-10-04

- **Calibration Blocks 8, 9 and 10 registered, resolving 2026-11-01.** They are rows
  `bdbv-2026-cal-092` to `-224`, derived from `data/operational-calibration-ledger.json`
  by `lovs/forecast/public_register.py` with no model probability. All three are
  generated by `lovs/forecast/pins_block8.py` from the frozen extract
  `data/operational-series-2026-10-01.json` (SitRep 140, data 2026-10-01), whose sha256
  every block records.
  - Block 8 (trajectory: confirmed cases, deaths, recovered, affected health zones) and
    Block 9 (nine response-system series) price every question twice, once by the
    incumbent level bootstrap and once by a challenger: a 28-day drift bootstrap for
    cumulative series, a 21-day levels model for the rest. The decision rule for
    adopting a challenger is written into each block before any outcome is known.
    Challenger rows are comparisons, not the programme's forecast of record, and stay
    out of the headline record.
  - Block 10 carries the termination and gap methods forward: a low-count ladder on
    daily new confirmations and two feed-continuity questions, counting only data days
    from 2026-10-06, the day after the registration deadline. A low or zero report is
    read as a reporting outcome, not as evidence the outbreak is ending.
  - `lovs/forecast/backtest.py` is the committed walk-forward backtest behind the
    challenger choice. It truncates history by publication day and is a retrospective
    test on the corrected extract, not a replay of figures as they stood in real time.

## 2026-09-26

- **The 2026-06-04 corridor block joins the public calibration record.** Its four
  pins (bunia and aru to yei-ssd, bunia and mongbwalu to kisangani-cod) are rows
  `bdbv-2026-cal-088` to `-091`, derived from `data/calibration-ledger.json` by
  `lovs/forecast/public_register.py` with no model probability and no registered
  side, as for the Blocks 1-3 corridor rows. The block was pinned on 2026-06-04 and
  first published in this repository on 2026-06-12: commit 571ab58 carries it in the
  brief and the corridor ledger, and the GitHub activity log records its first push
  at 2026-06-12T22:20:12Z, when branch `bdbv-sitrep25-build` was created at 770327d
  (the branch stands restored at 4e489e7). arcede.com showed the pins earlier, but
  that site's source is not public. Each row, and the block in
  `data/public_calibration_status.json`, carries `first_published_at: 2026-06-12`.
- **Two published outcomes corrected, by a dated review.** The block's two
  kisangani-cod pins were recorded YES on 2026-09-01 (first published 2026-09-17) from
  a secondary source. Under the founder's ruling of 2026-09-26 they resolve NO. The
  evidence feed resolves DRC targets on promoted DRC MoH zone-attributed counts,
  reading a case in the zone, and from the data date, of the first promoted SitRep
  that counts it there. INSP counted the sample that tested positive in Kisangani on
  29-30 June in Nia-Nia health zone (SitRep 47) and first counted the Kisangani health
  zones on 11 July (SitRep 58), after the window. That is the date public row
  `bdbv-2026-cal-019` already gives. SitRep 58 also folds the Kisangani rows into the
  national total, so later tables place in Kisangani zones detections earlier tables
  counted in Nia-Nia; on that later attribution the YES could stand, and the ruling
  takes the first-count basis instead. The two rows state that reading beside the
  correction.
  - The new evidence entry `insp-zone-attribution-kisangani-2026-09-26` supersedes
    `kisangani-first-confirmation-2026-06-30`, which stays in the feed as written.
    `calibration_resolver.py` now reads only entries no other entry supersedes, and
    fails on two live entries for one target or on a target left with none.
  - Each ledger point keeps its 2026-09-01 outcome fields verbatim in
    `superseded_outcomes`. The block hash is re-pinned, with a dated amendment in
    `data/calibration-ledger.pinned-block-hashes.json`.
  - The correction favours the model: the corridor record moves from 7 YES / 12 NO
    (mean Brier 0.211167) to 5 YES / 14 NO (0.202446). The rule, not the score,
    decides it.
  - `tests/test_ledger_outcome_monotonic.py` still refuses any change to a published
    outcome, except one that keeps the earlier fields in `superseded_outcomes`, carries
    an ISO date after any earlier correction of the point and not in the future, and is
    named in an amendment of that date appended since origin/main. The amendments log
    is append-only and in date order. The guard refuses duplicate block or point ids,
    and the block-hash gate and the public rows refuse duplicate block ids. A feed
    entry on origin/main may be superseded but never edited or removed, the feed's
    purpose is fixed, and its retrieval note and both doctrines only grow. A changed
    pinned block hash needs an amendment, appended since origin/main, that names the
    block id, and the block may change only in its outcome fields; the next
    resolution append names its block the same way.
  - The resolver keeps one live entry, with one first-confirmation date, per target.
    Recording a later block's confirmation by superseding is safe only where the
    superseded entry dates none; on a target whose entry already dates one, the
    resolver must first read evidence by window.

## 2026-09-25

- **Two May source values corrected from their archived pages.**
  - WHO DON602 (published 16 May, figures as of 15 May) was recorded with 4 confirmed
    cases. The page reports that "eight samples analysed were confirmed" and "80 deaths
    (four deaths among confirmed cases)": the 4 was its confirmed-death count. It now
    records 8 confirmed cases and 4 confirmed deaths, both DRC figures; the four deaths
    are included in the 80.
  - ECDC's 22 May update was recorded with 60 confirmed cases at the two-country scope,
    dated 22 May; 60 is Ituri's figure. The page says "The number of confirmed cases in
    DRC is 64 and it includes six deaths", citing the DRC Ministry of Health. It now
    records 64 confirmed cases and 6 confirmed deaths for DRC, and its excerpt keeps the
    province split (Ituri 60 confirmed, 4 deaths; North Kivu 4 confirmed, 2 deaths).
    These counts are dated 20 May: the page cites the Ministry's update of 20 May for the
    13 cases confirmed since 19 May, and 64 is those 13 plus the 51 confirmed at WHO's
    20 May briefing, which ECDC's 21 May update reports. Its suspected cases ("over 650")
    and suspected deaths are also DRC figures dated 20 May.
  - Public health dataset: both confirmed-case rows now sit in `confirmed_cases` at
    `COD`, without the correction notes added on 2026-09-24, and two new `deaths` rows
    at `COD` carry the confirmed deaths. The three ECDC staged observations are DRC
    figures dated 20 May: the confirmed one is now 64, and the suspected one is a lower
    bound. Corrections Gaps records both corrections, and its ECDC row names the dated
    Public Claim Audit row that still quotes the 60. `data/public_reported_counts.csv`
    shows the two corrected values.
  - The WHO DON parser no longer reads "N deaths among confirmed cases" as a
    confirmed-case count. It records that figure as `deaths_confirmed` when every such
    figure on the page is the same. That phrase and the "of which N samples were
    confirmed" fallback (samples, specimens, cases or tests) read counts in digits or in
    words up to ninety-nine. They refuse a count they cannot read unambiguously, such as a
    larger number in words or two numbers separated only by a space, and the
    confirmed-case fallbacks refuse a count in a sentence that mentions deaths.
- **The Public Claim Audit row that still quotes ECDC's 22 May figures now points to their
  corrections.** BDBV-CLAIM-007, reviewed on 23 May, keeps its value ("ECDC cross-check: 60
  confirmed, 650 suspected, 160 deaths") and its `supported` status as stated.
  - Corrections Gaps gains `correction:ecdc-suspected:2026-05-22`: DRC over 650 suspected
    cases, a lower bound, and 160 suspected deaths, dated 20 May. Its ECDC confirmed row now
    reads DRC 64 confirmed cases and 6 confirmed deaths, dated 20 May.
  - The claim row's `public_note` quotes the words it keeps, names both Corrections Gaps rows
    and gives each corrected reading. The Data Dictionary now defines `public_note`.
  - `python3 -m lovs.public_exports --check` now also fails when a dataset file's bytes
    differ from the sha256 its dataset manifest records.

## 2026-09-24

- **Public health dataset: each value now says what kind of figure it is and which
  country it covers.** Counts below compare `reported_counts.csv` with the previous
  release, at the SitRep 130 cut (data date 2026-09-21).
  - **What was wrong.**
    - Every value a source reported was labelled with that source's
      `country_scope`. An INSP SitRep's scope is COD, yet each SitRep also prints the
      country-scope total (DRC plus the Uganda anchor) and the Uganda anchor itself,
      so SitRep 130's 7793 (7773 DRC plus 20 Uganda) and its 20 were exported as
      `confirmed_cases` at `COD`, and its deaths terms the same way. SitReps 112 to
      118, recorded with a two-country scope, labelled their DRC figures `COD; UGA`.
    - Source fields were named by keyword: any field containing "confirmed",
      "death" or "suspected" became `confirmed_cases`, `deaths` or
      `suspected_cases`. Those metrics also carried 24-hour increments, per-zone
      counts, zone-table bookkeeping, isolation censuses, active caseload,
      health-worker infections, percentages, suspected and probable deaths and
      death alerts. Percentages and SitRep numbers had unit `count`, and most
      suspected and probable death rows had a `confirmed_only` basis.
  - **Geography.** A `source_extracted_metric` row takes its location from its own
    source field: `COD` for DRC terms and DRC provinces, `UGA` for Uganda terms,
    `COD; UGA` for country-scope totals, and otherwise the geography the source
    reports on. Every case or death count from a source covering both countries whose
    field names no country, 64 May rows from WHO, WHO AFRO, Africa CDC, ECDC, CDC,
    Imperial College and Wikipedia, carries a reviewed reading of the source's own
    words or arithmetic: 35 are DRC figures and sit at `COD` (for example WHO AFRO
    SitRep 01's 33 confirmed cases, which with Uganda's 2 make its total of 35, and
    WHO's 246 suspected cases "in Ituri Province" on 17 May), and 29 are figures the
    source gives for both countries, or for the outbreak without naming a country,
    and sit at `COD; UGA`. Five DRC death counts that the sources give beside their
    suspected cases move to `suspected_deaths`, and Imperial College's 18 May 336,
    extracted under a field that names no case class, joins
    `suspected_cases`. Two extracted values match no count
    for their geography: WHO DON602's 4 is its confirmed-death count, not a
    confirmed-case count, and ECDC's 22 May 60 is Ituri's figure. They keep their
    field name, `cases_confirmed`, as their metric, stay out of `confirmed_cases`,
    and carry a correction note; their values await a separate correction. Six more
    rows carry a note: Africa CDC's 106, where the reading is close; four two-country
    figures that another source gives for DRC; and Imperial's 336, which the source
    dates two days before the page that published it. The reconciled headline rows,
    which had an empty location, are `COD; UGA`. `timeline.csv` gains a `location`
    column after `basis`.
  - **Metric names.** A source field joins a named series only when it is listed as
    that kind of figure; nothing is matched by keyword. Cumulative counts:
    `confirmed_cases`, `deaths`, `suspected_cases`, `suspected_deaths`,
    `probable_cases`, `probable_deaths`, and the country-scope totals
    `country_scope_confirmed_cases`, `country_scope_deaths`,
    `country_scope_probable_cases` and `country_scope_probable_deaths`. INSP's
    French DRC fields `cumul_cas_confirmes_drc` and `cumul_deces_parmi_confirmes_drc`
    join `confirmed_cases` and `deaths`. 24-hour counts: `new_confirmed_cases_24h`,
    `new_confirmed_deaths_24h` (with `community_deaths_24h` and `cte_deaths_24h`),
    `new_suspected_cases_24h` and `new_suspected_deaths_24h`. Per-zone counts:
    `health_zone_confirmed_cases`, `health_zone_deaths` and
    `health_zone_suspected_cases`, all at `COD`. Caseload on the report date:
    `active_confirmed_cases`, `country_scope_active_confirmed_cases` and
    `active_suspected_cases`. Every other field keeps its own name with dots as
    underscores. In May every Uganda case was imported, so the May fields for
    Uganda's imported cases and deaths join `confirmed_cases` and `deaths` at `UGA`.
    The country-scope probable death moves from `deaths` to
    `country_scope_probable_deaths`. `unit` is `percent`, `proportion`, `days`,
    `bytes`, `GBP` or `identifier` where a value is not a count. `basis` is empty
    for death metrics whose name says suspected, probable or alert (for example
    `suspected_deaths`, `new_suspected_deaths_24h` and the probable and alert death
    metrics).
  - **Comparability.** Row ids, values and row counts do not change. In
    `reported_counts.csv`, 2077 metric labels, 1298 locations, 1281 units and 295
    basis labels change. `confirmed_cases` falls from 1067 rows to 304, `deaths`
    from 1008 to 279 and `suspected_cases` from 164 to 32, and `suspected_deaths`
    has 30. `timeline.csv` changes the same source rows. A consumer that read
    country-scope totals, 24-hour, per-zone or caseload figures from those metrics
    should switch to the new names.
  - **Gate.** `python3 -m lovs.snapshot_contract --check-dataset` fails when a
    cumulative metric takes a nested field, a field whose name marks an increment,
    caseload or rate, or a field of another case classification; when one source
    gives a cumulative or 24-hour series two values at one location (a cumulative
    metric at `COD; UGA` is the same series as its `country_scope_` metric); when a
    `country_scope_` metric is not at `COD; UGA`; when a reviewed label is not
    applied, or a count on a source row at a multi-country location whose field name
    names a case class (confirmed, death, suspected, probable or cases, or the French
    deces or cas) but no country, and is not a country-scope total, has no reviewed
    label; when a country-scope row has the
    wrong location, or the
    latest SitRep's total, DRC and Uganda terms disagree with the snapshot contract;
    when a death field is exported under a case metric or a percentage field is not
    unit `percent`; when a `timeline.csv` row disagrees with its `reported_counts.csv`
    row; and when the package manifest records an input hash that matches no file.
    The exporter stops on a new top-level field that names a case class until it is
    classified.
  - **Version.** `lovs-public-health-dataset.schema.json` moves to `schema_version` 2,
    so a consumer that pins the dataset schema sees that the metric vocabulary changed.

## 2026-09-17

- **Method change with a series discontinuity, effective from the first snapshot
  dated after 2026-09-15: `death-anchored-sensitivity/v1` is superseded by
  `death-anchored-sensitivity/v2`.**
  - **What changes.** The estimator's clock is clamped to the last published data day.
    v1 measures the confirmed series against the snapshot's publication clock, so the
    delay-adjusted cCFR reweights each past day by `F(T - t)` using a `T` that can run
    past the data. When the publisher goes quiet, silent days read as observed zero
    incidence and the death-anchored burden is revised down on no new data. At the
    19 August 2026 cut, v1 returned a central of 25150 and an upper bound of 27193, down
    from 25942 and 28933, on identical counts of 4965 confirmed cases and 2327 deaths.
  - **Comparability.** Released snapshots are immutable: every snapshot dated on or before
    2026-09-15 keeps its v1 figures and is not restated. A series spanning the changeover
    should treat the death-anchored estimate as discontinuous there.
  - **Scope.** Only the death-anchored estimate changes. `care-vs-ascertainment-sensitivity/v1`
    and `imperial-method-2-cross-check/v1` keep their identifiers.
  - **Disclosure.** From v2 the convergence block publishes `analysis_as_of` and
    `analysis_clock_lag_days` beside `as_of`. When they differ, the burden figures are
    frozen on the last published data day and the difference is a reporting gap.
- Published calibration Blocks 5, 6 and 7 (31 pins, all resolving
  2026-10-01T23:59:59Z):
  - Block 5, six corridor pins in `data/calibration-ledger.json`, a falsification
    test of the corridor model's saturated hazard.
  - Blocks 6 and 7, 25 operational and structural pins in
    `data/operational-calibration-ledger.json`, generated from the frozen extract
    `data/operational-series-2026-09-01.json`.
- **Publication date.** These blocks were pinned in a local commit on 2026-09-01
  and first published here on 2026-09-17. The public, verifiable pre-registration
  date is 2026-09-17. The operational pins regenerate exactly from the frozen
  extract (last data day 2026-08-28), which `tests/test_operational_ledger.py`
  enforces, so their values cannot carry later information.
- Interim Block 5 evidence recheck through 2026-09-15 in
  `data/calibration-resolution-evidence.json`. No point is resolved.
- The isolation audit in `lovs/forecast/isolationevents.py` now reads SitRep
  packets only through the extract's last data day.
- Added Blocks 5, 6 and 7 to the public calibration record: 31 commitments,
  `bdbv-2026-cal-057` to `bdbv-2026-cal-087`, derived from the pinned ledgers by
  `lovs/forecast/public_register.py` with no model probability. Each row, and the
  2026-09-01 group in `data/public_calibration_status.json`, carries
  `first_published_at: 2026-09-17`.

## 2026-06-02

- Bumped the public snapshot `schema_version` to `1.1`.
- Added `reported_deaths` to `data/public_snapshot.json`: cumulative confirmed
  deaths as a headline metric, projected to the same min/max/primary sub-object
  shape as `reported_counts` (primary, min, max, primary_source_id,
  conflicting_source_ids). Only the `confirmed` death class is published today;
  the field is omitted entirely when no death class is present.

## 2026-05-30

- Added a public calibration ledger lite for pre-registered accountability commitments:
  - `data/public_calibration_commitments.json`
  - `data/public_calibration_ledger.csv`
  - `data/public_calibration_status.json`
  - `data/public_precommitment_targets.csv`
  - `data/public_blindspots.json`
  - `data/public_latency_observatory.csv`
  - `data/public_nowcast_status.json`
  - `READONLY_INTERFACE_PUBLIC.md`
  - `CALIBRATION_LEDGER_PUBLIC.md`
- Added sanitized public-health exports for partner review:
  - `data/public_snapshot.json`
  - `data/public_reported_counts.csv`
  - `data/public_zone_counts_2026-05-29.csv`
  - `data/public_source_conflicts.json`
  - `data/public_source_index.csv`
  - `data/release_manifest.json`
- Added public methodology, data dictionary, and limitations documents.
- Added a public adaptation guide and grounded public aggregate examples for self-serve partner review.
- Added public-health use cases, a calibration-resolution protocol, public JSON schemas, and a read-only public package summary script.
- Added public method cards, a worked real-snapshot review, and a read-only methodology review script.
- Added CI checks that the public export artifacts are current and do not include sensitive model-internal fields.
"""


if __name__ == "__main__":
    raise SystemExit(main())

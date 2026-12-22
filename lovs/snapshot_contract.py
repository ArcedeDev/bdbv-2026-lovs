"""Canonical snapshot contract and release gates.

The contract is the narrow, generated truth every public surface must agree
with: headline counts, zone-attributed model inputs, unallocated counts, and
current corridor-watchlist ranges.  It is derived from the pinned snapshot JSON;
operators should not hand-edit it.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import pathlib
import re
import sys
from typing import Any

from lovs import sitrep_promotions
from lovs import unassigned_deaths
from lovs.source_ids import source_ids_match


SCHEMA_VERSION = 1

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
DEFAULT_SNAPSHOT_PATH = REPO_ROOT / "data" / "live-bdbv-2026-output.json"
DEFAULT_CONTRACT_PATH = REPO_ROOT / "data" / "snapshot_contract.json"
DEFAULT_DATASET_DIR = REPO_ROOT / "deliverables" / "public-health-dataset"


# ---------------------------------------------------------------------------
# INSP per-zone / PCR modulator / attribution lag / scale resilience vocabulary
# (Plan A landing 2026-05-28; spec §5.1, §5.2, §6.7)
# ---------------------------------------------------------------------------

INSP_METRICS: tuple[str, ...] = (
    "confirmed",
    "confirmed_deaths",
)

# Enum of permissible `data_scale_used` values declared on every snapshot
# carrying any of the new INSP fields (spec §6.7 scale-resilience invariant).
VALID_DATA_SCALES: tuple[str, ...] = (
    "per_zone",
    "partial_per_zone",
    "national",
    "mixed_with_metric_floor",
)

# Scales that REQUIRE an `insp_per_zone_block` (spec §6.7).
SCALES_REQUIRING_PER_ZONE_BLOCK: tuple[str, ...] = (
    "per_zone",
    "partial_per_zone",
    "mixed_with_metric_floor",
)

# Enum for `per_zone_under_ascertainment_bands.surface_role` (spec §5.2).
VALID_PER_ZONE_SURFACE_ROLES: tuple[str, ...] = (
    "primary",
    "corroborating",
    "shadow_in_v1",
    "disclosure",
)

# R3 belt-and-suspenders (Rec J): until Plan C parallel-scoring promotes the
# PCR modulator surface, the only legal `surface_role` on
# `per_zone_under_ascertainment_bands` is `shadow_in_v1`. Any other value MUST
# be refused by the contract before it reaches a release branch.
ALLOWED_PER_ZONE_BANDS_SURFACE_ROLE_THIS_CYCLE = "shadow_in_v1"

# Method-basis vocabulary additions for the new surfaces (spec §5.1, §5.2).
INSP_PER_ZONE_METHOD_BASIS = "INRB_UMIE_INSP_per_zone_v1"
REVIEWED_INSP_SITREP_METHOD_BASIS_PREFIX = "reviewed_INSP_SitRep_"
REVIEWED_INSP_SITREP_METHOD_BASIS_SUFFIX = "_Table_1_per_health_zone_v1"
PCR_MODULATED_BANDS_METHOD_BASIS = "africa_cdc_pcr_capacity_modulated_v1"


def is_valid_insp_per_zone_method_basis(value: Any) -> bool:
    method = str(value or "")
    return method == INSP_PER_ZONE_METHOD_BASIS or (
        method.startswith(REVIEWED_INSP_SITREP_METHOD_BASIS_PREFIX)
        and method.endswith(REVIEWED_INSP_SITREP_METHOD_BASIS_SUFFIX)
    )


def insp_per_zone_method_basis_source_label() -> str:
    return (
        f"{INSP_PER_ZONE_METHOD_BASIS!r} or "
        f"{REVIEWED_INSP_SITREP_METHOD_BASIS_PREFIX}###"
        f"{REVIEWED_INSP_SITREP_METHOD_BASIS_SUFFIX!r}"
    )

COUNTRY_SCOPE_COMPOSITION_METRICS: dict[str, dict[str, str]] = {
    "confirmed": {
        "snapshot_block": "reported_counts",
        "snapshot_key": "confirmed",
        "total_key": "country_scope_confirmed_total",
        "drc_key": "cumul_cas_confirmes_drc",
        "uganda_key": "country_scope_confirmed_uganda_anchor",
    },
    "confirmed_deaths": {
        "snapshot_block": "reported_deaths",
        "snapshot_key": "confirmed",
        "total_key": "country_scope_confirmed_deaths",
        "drc_key": "cumul_deces_parmi_confirmes_drc",
        "uganda_key": "country_scope_confirmed_deaths_uganda_anchor",
    },
    "recovered": {
        "snapshot_block": "reported_counts",
        "snapshot_key": "recovered",
        "total_key": "country_scope_recovered_total",
        "drc_key": "gueris",
        "uganda_key": "country_scope_recovered_uganda_anchor",
    },
}

# The public dataset's cumulative series on source rows. A filter on one of these
# metrics and a location must return one cumulative count per source, so each is
# fed only by top-level count fields whose own names mark no increment, caseload
# or rate, and whose case classification (confirmed, suspected, probable) matches.
CUMULATIVE_SOURCE_METRICS = frozenset({
    "confirmed_cases",
    "deaths",
    "suspected_cases",
    "suspected_deaths",
    "probable_cases",
    "probable_deaths",
    "country_scope_confirmed_cases",
    "country_scope_deaths",
    "country_scope_probable_cases",
    "country_scope_probable_deaths",
})
_NON_CUMULATIVE_FIELD_TOKENS = frozenset({
    "24h", "day", "new", "delta", "active", "actifs", "isolation", "isolement",
    "investigation", "pct", "percent", "rate",
})

# The public dataset's 24-hour series on source rows. Like a cumulative series,
# each holds one value per source and location.
DAILY_SOURCE_METRICS = frozenset({
    "new_confirmed_cases_24h",
    "new_confirmed_deaths_24h",
    "community_deaths_24h",
    "cte_deaths_24h",
    "new_suspected_cases_24h",
    "new_suspected_deaths_24h",
})

# A cumulative metric at the country-scope location is the same series as its
# country_scope_ metric: an unqualified total from a two-country source and the
# source's own country-scope total must agree.
_COUNTRY_SCOPE_SERIES = {
    "confirmed_cases": "country_scope_confirmed_cases",
    "deaths": "country_scope_deaths",
    "probable_cases": "country_scope_probable_cases",
    "probable_deaths": "country_scope_probable_deaths",
}
_COUNTRY_SCOPE_LOCATION = "COD; UGA"
# The named two-country metrics; each sits only at the country-scope location.
_COUNTRY_SCOPE_METRICS = frozenset(_COUNTRY_SCOPE_SERIES.values()) | {"country_scope_active_confirmed_cases"}
# A field name that names a case class. Shared by the exporter, which stops on an
# unclassified one, and the gate, which requires a reviewed geography for one at a
# multi-country location.
CASE_FIELD_RE = re.compile(r"confirm|death|deces|suspect|probable|(?:^|_)cas(?:es)?(?:_|$)", re.IGNORECASE)
# The country a token in a source field's name gives. DRC provinces (Ituri, the
# Kivus) and health zones are DRC units. Shared by the exporter's location rule and
# the dataset gate.
_COUNTRY_BY_FIELD_TOKEN = {
    "drc": "COD",
    "rdc": "COD",
    "ituri": "COD",
    "kivu": "COD",
    "uganda": "UGA",
    "uga": "UGA",
    "ouganda": "UGA",
    "italy": "ITA",
    "united_states": "USA",
}
_FIELD_TOKEN_RE = re.compile(r"united_states|[a-z]+")

# Reviewed geography (and, where the field name misstates it, the series) of source
# fields, keyed by (manifest source_id, field). Values and row ids never change here.
# Every case or death count whose field names no country, from a source covering both
# countries, is decided here from the source's own words or arithmetic; the dataset gate
# fails an undecided one and a label the export did not apply. "note" becomes the row's
# correction_note. Shared by the exporter and the gate.
_DRC = {"location": "COD"}
_TWO_COUNTRY = {"location": "COD; UGA"}
_DRC_SUSPECTED_DEATHS = {"metric": "suspected_deaths", "location": "COD"}
REVIEWED_SOURCE_FIELD_LABELS: dict[tuple[str, str], dict[str, str]] = {
    # WHO DON602, 15 May: "eight samples analysed were confirmed"; "a total of 246
    # suspected cases and 80 deaths (four deaths among confirmed cases) have been
    # reported from three HZ: Rwampara ..., Mongbwalu ..., and Bunia". Uganda's two
    # imported cases (confirmed 15 and 16 May) are reported separately.
    ("who-don602-2026-05-15-live", "cases_confirmed"): _DRC,
    ("who-don602-2026-05-15-live", "deaths_confirmed"): {
        "location": "COD",
        "note": "These four deaths among confirmed cases are included in the source's 80 deaths.",
    },
    ("who-don602-2026-05-15-live", "cases_suspected"): _DRC,
    ("who-don602-2026-05-15-live", "deaths"): _DRC_SUSPECTED_DEATHS,
    # WHO PHEIC statement, 17 May: "eight laboratory-confirmed cases, 246 suspected cases
    # and 80 suspected deaths have been reported in Ituri Province of the Democratic
    # Republic of the Congo ... In addition, two laboratory confirmed cases" in Uganda.
    ("who-pheic-2026-05-17-live", "cases_confirmed"): _TWO_COUNTRY,
    ("who-pheic-2026-05-17-live", "cases_suspected"): _DRC,
    ("who-pheic-2026-05-17-live", "deaths"): _DRC_SUSPECTED_DEATHS,
    # WHO AFRO SitRep 01, 18 May: "the DRC has reported 516 suspected cases, including 131
    # deaths ... Of these, 33 cases with four deaths have so far been confirmed"; Grand
    # Total 35 confirmed and 5 deaths, Uganda 2 and 1.
    ("afro-sitrep-01-pdf-2026-05-18-live", "cases_confirmed"): _DRC,
    ("afro-sitrep-01-pdf-2026-05-18-live", "deaths_confirmed"): _DRC,
    ("afro-sitrep-01-pdf-2026-05-18-live", "cases_suspected"): _DRC,
    ("afro-sitrep-01-pdf-2026-05-18-live", "deaths_suspected"): _DRC,
    # Africa CDC, 18 May: "about 395 suspected cases and 106 associated deaths have been
    # reported in the DRC (mainly in the Mongwalu, Rwampara, and Bunia Health Zones) and in
    # Kampala, Uganda, where two cases and one death have been reported so far". Uganda's
    # two were confirmed cases with their own death (deaths_uga), so the 106 accompanying
    # the 395 suspected cases are read as DRC deaths among suspected cases; the note says so.
    ("africa-cdc-phecs-2026-05-18-live", "deaths_approx"): {
        "metric": "suspected_deaths",
        "location": "COD",
        "note": "The source's sentence covers the DRC and Kampala; Kampala's two cases and one death are given in their own clause (other sources confirm both cases), so these deaths among the 395 suspected cases are read as the DRC figure.",
    },
    # ECDC, 19 May: "over 500 suspected cases and 130 deaths ... have been reported in the
    # country and 30 cases have been laboratory-confirmed"; Uganda's imported cases follow
    # separately.
    ("ecdc-bdbv-drc-uga-2026-05-19-live", "cases_confirmed"): _DRC,
    ("ecdc-bdbv-drc-uga-2026-05-19-live", "cases_suspected_min"): _DRC,
    ("ecdc-bdbv-drc-uga-2026-05-19-live", "deaths"): _DRC_SUSPECTED_DEATHS,
    # Imperial College MRC GIDA: "As of 16 May 2026, a total of 336 suspected cases of
    # Bundibugyo virus disease ... had been reported in the Democratic Republic of the Congo
    # including 88 deaths" (18 May page and report), and "As of 20 May 2026, a total of 516
    # suspected cases ... had been reported in the Democratic Republic" (20 May report).
    ("imperial-mrc-gida-bdbv-2026-05-18", "officially_reported_at_that_date"): {
        "metric": "suspected_cases",
        "location": "COD",
        "note": "The source gives this count as of 16 May 2026; the row is dated by the page's publication on 18 May.",
    },
    ("imperial-mrc-gida-bdbv-2026-05-18-pdf-live", "deaths_used"): _DRC,
    ("imperial-mrc-gida-bdbv-2026-05-20-live", "suspected_cases_reported"): _DRC,
    ("imperial-mrc-gida-bdbv-2026-05-20-live", "deaths_used"): _DRC,
    # Wikipedia infobox, 20 May: the epidemic's figures with location "Democratic Republic
    # of the Congo and Uganda" (51 equals WHO's DRC count that day; the page gives it for
    # the epidemic).
    ("wikipedia-2026-ituri-epidemic-2026-05-20-live", "cases_confirmed"): {
        "location": "COD; UGA",
        "note": "The page gives 51 for the epidemic in both countries; WHO's count for 20 May is 51 in DRC and 53 with Uganda.",
    },
    ("wikipedia-2026-ituri-epidemic-2026-05-20-live", "cases_suspected"): _TWO_COUNTRY,
    ("wikipedia-2026-ituri-epidemic-2026-05-20-live", "deaths"): _TWO_COUNTRY,
    # "As of 19 May 2026, 543 suspected cases and at least 131 deaths have been reported",
    # for the outbreak, no country named (its cited source for the 131 reports them for
    # DR Congo).
    ("wikipedia-2026-ituri-epidemic-2026-05-20-live", "earlier_figures_19_may.cases_suspected"): _TWO_COUNTRY,
    ("wikipedia-2026-ituri-epidemic-2026-05-20-live", "earlier_figures_19_may.deaths_at_least"): {
        "location": "COD; UGA",
        "note": "The page gives this for the outbreak without naming a country; its cited source reports the 131 deaths for DR Congo.",
    },
    # WHO DG remarks, 20 May: 53 confirmed = cases_confirmed_drc 51 + cases_confirmed_uganda
    # 2; "there are almost 600 suspected cases and 139 suspected deaths", no country given.
    ("who-dg-remarks-bdbv-2026-05-20", "cases_confirmed"): _TWO_COUNTRY,
    ("who-dg-remarks-bdbv-2026-05-20", "cases_suspected_approx"): _TWO_COUNTRY,
    ("who-dg-remarks-bdbv-2026-05-20", "deaths_suspected"): _TWO_COUNTRY,
    # CDC, 20 to 22 May: "the DRC and Uganda Ministries of Health report the following: A
    # total of ... These numbers include 2 confirmed cases including 1 death in Uganda".
    ("cdc-current-situation-2026-05-20", "cases_confirmed"): _TWO_COUNTRY,
    ("cdc-current-situation-2026-05-20", "cases_probable"): _TWO_COUNTRY,
    ("cdc-current-situation-2026-05-20", "cases_suspected"): _TWO_COUNTRY,
    ("cdc-current-situation-2026-05-20", "deaths_suspected"): _TWO_COUNTRY,
    # "In the last 24 to 48 hours, 26 new confirmed cases and 143 new suspected cases were
    # identified. These numbers include ... Uganda".
    ("cdc-current-situation-2026-05-20", "new_confirmed_cases_24_to_48h"): _TWO_COUNTRY,
    ("cdc-current-situation-2026-05-20", "new_suspected_cases_24_to_48h"): _TWO_COUNTRY,
    ("cdc-current-situation-2026-05-21", "cases_confirmed"): {
        "location": "COD; UGA",
        "note": "CDC gives 51 as the total including Uganda's 2; WHO's count for 20 May is 51 in DRC and 53 with Uganda.",
    },
    ("cdc-current-situation-2026-05-21", "cases_suspected"): _TWO_COUNTRY,
    ("cdc-current-situation-2026-05-21", "deaths_suspected"): _TWO_COUNTRY,
    ("cdc-current-situation-2026-05-22", "cases_confirmed"): {
        "location": "COD; UGA",
        "note": "CDC gives 83 as the total including Uganda's 2; WHO DON603 gives 83 in DRC and 85 with Uganda for 21 May.",
    },
    ("cdc-current-situation-2026-05-22", "cases_suspected"): _TWO_COUNTRY,
    ("cdc-current-situation-2026-05-22", "deaths_suspected"): _TWO_COUNTRY,
    # ECDC, 21 May (page and threat assessment): "According to the World Health
    # Organisation as of 20 May 2026, approximately 600 suspected cases had been reported,
    # including 139 deaths among suspected cases", no country given.
    ("ecdc-bdbv-drc-uga-2026-05-21-live", "cases_suspected_approx"): _TWO_COUNTRY,
    ("ecdc-bdbv-drc-uga-2026-05-21-live", "deaths_suspected"): _TWO_COUNTRY,
    ("ecdc-threat-assessment-bdbv-2026-05-21-pdf", "cases_suspected_approx"): _TWO_COUNTRY,
    ("ecdc-threat-assessment-bdbv-2026-05-21-pdf", "deaths_suspected"): _TWO_COUNTRY,
    # WHO DON603, 21 May: "a total of 83 confirmed cases including nine deaths (CFR 11%);
    # and 746 suspected cases including 176 deaths have been reported from 15 health zones
    # (HZ) in Ituri, North Kivu and South Kivu Provinces, DRC"; its total is "85 confirmed
    # cases" with Uganda's two.
    ("who-don603-2026-05-21-live", "cases_confirmed"): _TWO_COUNTRY,
    ("who-don603-2026-05-21-live", "deaths"): _DRC_SUSPECTED_DEATHS,
    ("who-don603-2026-05-21-live", "deaths_suspected"): _DRC,
    ("who-don603-2026-05-21-live", "cases_suspected"): _DRC,
    # "... from 15 health zones (HZ) in Ituri, North Kivu and South Kivu Provinces, DRC.
    # Four health worker deaths have been reported to date."
    ("who-don603-2026-05-21-live", "health_worker_deaths"): _DRC,
    # WHO DON615, 14 Aug: "As of 9 August, infections among health workers continue, with
    # at least 155 confirmed cases, including 45 deaths (CFR: 29%) and 68 recoveries since
    # beginning of the outbreak", in its Democratic Republic of the Congo section.
    ("who-don615-2026-08-14", "health_worker_cases_confirmed"): _DRC,
    ("who-don615-2026-08-14", "health_worker_deaths"): _DRC,
    ("who-don615-2026-08-14", "health_worker_recovered"): _DRC,
    # WHO DG remarks, 22 May: "the epidemic in DRC is much larger. There are now almost 750
    # suspected cases and 177 suspected deaths. In Uganda, two cases have been confirmed".
    ("who-dg-remarks-bdbv-2026-05-22", "cases_suspected_approx"): _DRC,
    ("who-dg-remarks-bdbv-2026-05-22", "deaths_suspected"): _DRC,
    # ECDC, 22 May: "according to the Ministry of Health of DRC, there are over 650
    # suspected cases including 160 deaths. The number of confirmed cases in DRC is 64 and
    # it includes six deaths. The confirmed cases have been reported from Ituri (60
    # confirmed cases; 4 deaths) and from North Kivu (4 confirmed cases; 2 deaths)".
    ("ecdc-bdbv-drc-uga-2026-05-22-live", "cases_confirmed"): _DRC,
    ("ecdc-bdbv-drc-uga-2026-05-22-live", "deaths_confirmed"): _DRC,
    ("ecdc-bdbv-drc-uga-2026-05-22-live", "cases_suspected"): _DRC,
    ("ecdc-bdbv-drc-uga-2026-05-22-live", "deaths_suspected"): _DRC,
    # ECDC, 25 May: "According to the Ministry of Health of DRC ... 904 suspected cases,
    # including 119 suspected deaths and 101 confirmed cases"; the Uganda paragraph "is not
    # collapsed into the DRC tuple" (data_as_of_note).
    ("ecdc-bdbv-drc-uga-2026-05-25-live", "cases_confirmed"): _DRC,
    ("ecdc-bdbv-drc-uga-2026-05-25-live", "cases_suspected"): _DRC,
    ("ecdc-bdbv-drc-uga-2026-05-25-live", "deaths_suspected"): _DRC,
    # CDC, 23 to 25 May: cases_confirmed equals cases_confirmed_total (DRC plus Uganda:
    # 83 + 5, 101 + 5, 105 + 7), and the bare suspected fields copy the DRC terms
    # (lovs/lovs_live_ingest.py, cases_suspected = cases_suspected_drc).
    ("cdc-current-situation-2026-05-23", "cases_confirmed"): _TWO_COUNTRY,
    ("cdc-current-situation-2026-05-23", "cases_suspected"): _DRC,
    ("cdc-current-situation-2026-05-23", "deaths_suspected"): _DRC,
    ("cdc-current-situation-2026-05-24", "cases_confirmed"): _TWO_COUNTRY,
    ("cdc-current-situation-2026-05-24", "cases_suspected"): _DRC,
    ("cdc-current-situation-2026-05-24", "deaths_suspected"): _DRC,
    ("cdc-current-situation-2026-05-25", "cases_confirmed"): _TWO_COUNTRY,
    ("cdc-current-situation-2026-05-25", "cases_suspected"): _DRC,
    ("cdc-current-situation-2026-05-25", "deaths_suspected"): _DRC,
}


def _check_reviewed_labels(labels: dict[tuple[str, str], dict[str, str]]) -> None:
    """A reviewed label names its location, and may name a metric and a note."""
    for key, label in labels.items():
        if set(label) - {"location", "metric", "note"} or label.get("location") not in (
            "COD", "UGA", "COD; UGA"
        ):
            raise ValueError(
                f"reviewed label {key!r} must give location 'COD', 'UGA' or 'COD; UGA', "
                f"and may give only a metric and a note besides: {label!r}"
            )


_check_reviewed_labels(REVIEWED_SOURCE_FIELD_LABELS)

# The package manifest records these inputs under a public alias. The gate maps the
# alias back to the file to check its hash.
PACKAGE_INPUT_ALIASES = {"data/evidence-chains.json": "restricted/public-claim-audit-source"}


def countries_named_by_field(field: str) -> set[str]:
    """Countries a source field's own name gives (its last path part)."""
    leaf = field.rsplit(".", 1)[-1].lower()
    return {
        _COUNTRY_BY_FIELD_TOKEN[token]
        for token in _FIELD_TOKEN_RE.findall(leaf)
        if token in _COUNTRY_BY_FIELD_TOKEN
    }

# Required `attribution_lag_disclosure` keys (spec §2.3, §5.1).
REQUIRED_ATTRIBUTION_LAG_METRIC_FIELDS: tuple[str, ...] = (
    "metric",
    "timeliness",
    "share_attributed_to_zones",
)
ATTRIBUTION_LAG_TIMELINESS_VOCABULARY: tuple[str, ...] = (
    "timely",
    "near_timely",
    "trailing",
)
# Deaths counted in a province but in no health zone were explained as a review
# queue that clears in 1 to 3 weeks. INSP has printed the same number since
# SitRep 128 (19 September 2026), so the explanation was wrong. Snapshots published
# with it keep their text; a later one may not repeat it.
LAST_DATA_DATE_WITH_REVIEW_DELAY_TEXT = "2026-12-19"
REVIEW_DELAY_CLAIM_RE = re.compile(r"\b1\s*(?:-|to)\s*3[\s-]weeks?\b|\bclinical review queue\b", re.IGNORECASE)


class SnapshotContractError(ValueError):
    """Raised when a snapshot or public artifact violates the contract."""


def load_json(path: pathlib.Path) -> dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SnapshotContractError(f"{path}: invalid JSON: {exc}") from exc


CARRIED_FORWARD_REASONS: frozenset[str] = frozenset({
    "source_schema_evolved",
    "awaiting_next_publication",
})


def _reported_count_contract(metric: str, row: dict[str, Any]) -> dict[str, Any]:
    out = {
        "primary": _required_int(row, "primary", f"reported_counts.{metric}"),
        "min": _optional_int(row, "min"),
        "max": _optional_int(row, "max"),
        "primary_source_id": str(row.get("primary_source_id", "")),
        "conflicting_source_ids": list(row.get("conflicting_source_ids") or []),
    }
    carried_from = str(row.get("carried_forward_from") or "")
    carried_reason = str(row.get("carried_forward_reason") or "")
    if carried_from:
        if carried_reason not in CARRIED_FORWARD_REASONS:
            raise SnapshotContractError(
                f"reported_counts.{metric}: carried_forward_from={carried_from!r} "
                f"requires carried_forward_reason in {sorted(CARRIED_FORWARD_REASONS)}; "
                f"got {carried_reason!r}"
            )
        out["carried_forward_from"] = carried_from
        out["carried_forward_reason"] = carried_reason
    elif carried_reason:
        raise SnapshotContractError(
            f"reported_counts.{metric}: carried_forward_reason set without "
            f"carried_forward_from"
        )
    return out


def build_contract(snapshot: dict[str, Any]) -> dict[str, Any]:
    reported = snapshot.get("reported_counts") or {}
    reported_contract = {
        metric: _reported_count_contract(metric, row)
        for metric, row in reported.items()
        if isinstance(row, dict)
    }
    if "confirmed" not in reported_contract:
        raise SnapshotContractError("reported_counts.confirmed is required")

    zone_counts = snapshot.get("zone_attributed_counts") or {}
    if not isinstance(zone_counts, dict):
        raise SnapshotContractError("zone_attributed_counts must be an object")
    zone_rows: dict[str, dict[str, Any]] = {}
    for zone_id, row in sorted(zone_counts.items()):
        if not isinstance(row, dict):
            raise SnapshotContractError(f"zone_attributed_counts.{zone_id} must be an object")
        zone_rows[zone_id] = {
            "confirmed": _required_int(row, "confirmed", f"zone_attributed_counts.{zone_id}"),
            "source_id": _required_str(row, "source_id", f"zone_attributed_counts.{zone_id}"),
            "source_published_at": _required_str(
                row, "source_published_at", f"zone_attributed_counts.{zone_id}"
            ),
            "province": row.get("province", ""),
            "original_zone_id": row.get("original_zone_id", zone_id),
        }

    confirmed_headline = reported_contract["confirmed"]["primary"]
    country_scope = _project_country_scope_composition(snapshot)
    drc_confirmed = _drc_confirmed_denominator(snapshot, confirmed_headline, country_scope)
    zone_confirmed = sum(row["confirmed"] for row in zone_rows.values())
    unallocated = drc_confirmed - zone_confirmed

    corridors = snapshot.get("corridors") or []
    if not isinstance(corridors, list) or not corridors:
        raise SnapshotContractError("corridors must be a non-empty list")
    lower_bounds = [_required_number(c, "risk_adj_lower_50", f"corridors[{idx}]") for idx, c in enumerate(corridors)]
    upper_bounds = [_required_number(c, "risk_adj_upper_50", f"corridors[{idx}]") for idx, c in enumerate(corridors)]
    corridor_sources = sorted({str(c.get("source", "")) for c in corridors})
    corridor_targets = sorted({str(c.get("target", "")) for c in corridors})

    zone_source_ids = sorted({row["source_id"] for row in zone_rows.values()})
    source_zone_label = _source_zone_label(zone_source_ids)
    contract = {
        "schema_version": SCHEMA_VERSION,
        "as_of": str(snapshot.get("as_of", ""))[:10],
        "outbreak_id": snapshot.get("outbreak_id"),
        "reported_counts": reported_contract,
        "confirmed_case_partition": {
            "headline_confirmed_total": confirmed_headline,
            "drc_confirmed_total": drc_confirmed,
            "zone_attributed_confirmed_total": zone_confirmed,
            "unallocated_confirmed_total": unallocated,
            "zone_attribution_basis": "official per-health-zone source table"
            if zone_rows
            else "no official per-zone table in snapshot",
            "zone_attribution_source_ids": zone_source_ids,
        },
        "zone_attributed_counts": zone_rows,
        "corridor_watchlist": {
            "corridor_count": len(corridors),
            "source_zone_count": len(corridor_sources),
            "target_zone_count": len(corridor_targets),
            "source_zones": corridor_sources,
            "target_zones": corridor_targets,
            "adjusted_50_lower_range_pct": [_pct(min(lower_bounds)), _pct(max(lower_bounds))],
            "adjusted_50_upper_range_pct": [_pct(min(upper_bounds)), _pct(max(upper_bounds))],
            "top_corridor": {
                "source": str(corridors[0].get("source", "")),
                "target": str(corridors[0].get("target", "")),
                "adjusted_50_lower_pct": _pct(float(corridors[0]["risk_adj_lower_50"])),
                "adjusted_50_upper_pct": _pct(float(corridors[0]["risk_adj_upper_50"])),
            },
        },
        "method_status": {
            "corridor_interpretation": "descriptive_watchlist_not_forecast",
            "source_load_policy": (
                "use newest officially zone-attributed per-health-zone table; "
                "treat headline-vs-zone-table differences as source-attribution lag; "
                "do not scale or smear headline aggregate counts across source zones"
            ),
            "calibration_policy": (
                "active calibration points are immutable pre-commitments and are "
                "not re-derived from later current-watchlist rankings"
            ),
            "known_limitations": [
                "current-outbreak corridor constants are transparent engineering heuristics, not fitted BDBV estimates",
                "current-outbreak corridor intervals are not deployment recommendations",
            ],
        },
        "visibility_method": _visibility_method_contract(snapshot),
        "narrative_required_fragments": {
            "headline_zone_unallocated": narrative_required_fragments_from_values(
                confirmed_headline=confirmed_headline,
                zone_confirmed=zone_confirmed,
                unallocated=unallocated,
                source_zone_count=len(zone_rows),
                source_zone_label=source_zone_label,
                corridor_count=len(corridors),
                lower_range_pct=(_pct(min(lower_bounds)), _pct(max(lower_bounds))),
                upper_range_pct=(_pct(min(upper_bounds)), _pct(max(upper_bounds))),
            )
            # A multi-country headline must name the DRC denominator the residual
            # is taken against, so prose cannot pass the combined total off as DRC.
            + (
                [f"DRC national count is {drc_confirmed} confirmed cases"]
                if drc_confirmed != confirmed_headline
                else []
            )
        },
    }
    if country_scope:
        contract["country_scope_composition"] = country_scope
    semantic_delta = _project_inrb_semantic_delta(snapshot)
    if semantic_delta:
        contract["inrb_semantic_delta"] = semantic_delta
    # Plan A 2026-05-28 additive fields (spec §5.1, §5.2, §6.7). Each field is
    # optional in the snapshot; absent fields produce no contract entry and the
    # scale-resilience invariant in validate_contract handles the cross-field
    # rule (scales requiring an INSP block must carry one).
    data_scale_used = snapshot.get("data_scale_used")
    if data_scale_used is not None:
        contract["data_scale_used"] = data_scale_used
    insp_block = snapshot.get("insp_per_zone_block")
    if insp_block is not None:
        contract["insp_per_zone_block"] = _project_insp_per_zone_block(insp_block)
    per_zone_bands = snapshot.get("per_zone_under_ascertainment_bands")
    if per_zone_bands is not None:
        contract["per_zone_under_ascertainment_bands"] = _project_per_zone_bands(
            per_zone_bands
        )
    attribution_lag = snapshot.get("attribution_lag_disclosure")
    if attribution_lag is not None:
        contract["attribution_lag_disclosure"] = _project_attribution_lag(
            attribution_lag
        )
    # Response-state surfacing (2026-06-02): optional, permissive. The per-zone
    # response tables carry no national rollup or reconciliation residual (the
    # national operational axis is owned by the suspected retirement and
    # consumed by the public assembler, never recomputed). The contract records
    # only the presence and ND-aware per-zone shape so a stale-contract gate can
    # catch silent drops; it imposes no reconciliation cross-field rule.
    response_state = snapshot.get("response_state_block")
    if response_state is not None:
        contract["response_state_block"] = _project_response_state_block(
            response_state
        )
    validate_contract(contract)
    return contract


def validate_contract(contract: dict[str, Any]) -> None:
    if contract.get("schema_version") != SCHEMA_VERSION:
        raise SnapshotContractError(
            f"schema_version must be {SCHEMA_VERSION}, got {contract.get('schema_version')!r}"
        )
    partition = contract.get("confirmed_case_partition") or {}
    headline = _required_int(partition, "headline_confirmed_total", "confirmed_case_partition")
    drc_confirmed = _required_int(partition, "drc_confirmed_total", "confirmed_case_partition")
    zone_total = _required_int(partition, "zone_attributed_confirmed_total", "confirmed_case_partition")
    unallocated = _required_int(partition, "unallocated_confirmed_total", "confirmed_case_partition")
    if drc_confirmed > headline or drc_confirmed < zone_total:
        raise SnapshotContractError(
            f"DRC confirmed {drc_confirmed} must lie between zone-attributed {zone_total} "
            f"and country-scope headline {headline}"
        )
    if drc_confirmed - zone_total != unallocated:
        raise SnapshotContractError(
            "confirmed partition mismatch: DRC national - DRC zone-attributed != unallocated"
        )

    corridors = contract.get("corridor_watchlist") or {}
    corridor_count = _required_int(corridors, "corridor_count", "corridor_watchlist")
    source_count = _required_int(corridors, "source_zone_count", "corridor_watchlist")
    target_count = _required_int(corridors, "target_zone_count", "corridor_watchlist")
    if source_count and target_count:
        # A zone that appears in BOTH the source and target lists has its self-edge
        # (e.g. goma-cod -> goma-cod) excluded from the corridor set, because a
        # spillover risk from a zone to itself is not a meaningful watch corridor.
        # The expected corridor count is therefore sources * targets minus the
        # intersection count. Added 2026-05-26 when goma-cod was graduated to a
        # pinned target while remaining a confirmed source zone.
        source_zones = set(corridors.get("source_zones") or [])
        target_zones = set(corridors.get("target_zones") or [])
        self_edge_count = len(source_zones & target_zones)
        expected = source_count * target_count - self_edge_count
        if corridor_count != expected:
            raise SnapshotContractError(
                f"corridor count {corridor_count} does not equal "
                f"source zones {source_count} * target zones {target_count} "
                f"minus {self_edge_count} self-edge(s) for zones in both lists"
            )
    _range_pair(corridors, "adjusted_50_lower_range_pct")
    _range_pair(corridors, "adjusted_50_upper_range_pct")
    method_status = contract.get("method_status") or {}
    if method_status.get("corridor_interpretation") != "descriptive_watchlist_not_forecast":
        raise SnapshotContractError(
            "method_status.corridor_interpretation must be descriptive_watchlist_not_forecast"
        )
    source_load_policy = str(method_status.get("source_load_policy", "")).lower()
    for required in (
        "officially zone-attributed",
        "source-attribution lag",
        "do not scale",
        "headline aggregate",
    ):
        if required not in source_load_policy:
            raise SnapshotContractError(
                "method_status.source_load_policy does not state the source-load guardrail"
            )
    country_scope = contract.get("country_scope_composition")
    if country_scope is not None:
        _validate_country_scope_composition(country_scope)
        confirmed_scope = country_scope.get("confirmed")
        if confirmed_scope and (
            confirmed_scope["total"] != headline
            or confirmed_scope["drc"] != drc_confirmed
        ):
            raise SnapshotContractError(
                "confirmed partition does not match country-scope composition"
            )
    semantic_delta = contract.get("inrb_semantic_delta")
    if semantic_delta is not None:
        _validate_inrb_semantic_delta(semantic_delta)
    visibility_method = contract.get("visibility_method") or {}
    history_count = _required_int(visibility_method, "history_snapshot_count", "visibility_method")
    method_basis = str(visibility_method.get("method_basis", "")).lower()
    method_caveat = str(visibility_method.get("method_caveat", "")).lower()
    if history_count == 0:
        for required in ("single", "prior", "proxy"):
            if required not in method_basis and required not in method_caveat:
                raise SnapshotContractError(
                    "visibility_method must disclose single-snapshot prior/proxy basis"
                )
    if "bdbv_specific" in method_basis:
        delay_prior = visibility_method.get("delay_prior") or {}
        delay_label = str(delay_prior.get("label", "")).lower()
        delay_evidence = str(delay_prior.get("evidence_chain_id", "")).lower()
        delay_gamma = delay_prior.get("gamma_shape_rate") or []
        for required in ("rosello", "bdbv", "onset-to-notification"):
            if required not in delay_label:
                raise SnapshotContractError(
                    "visibility_method.delay_prior must name the BDBV Rosello onset-to-notification prior"
                )
        if delay_evidence != "ec:lovs:grepi:reporting-delay-update:2026-05-23":
            raise SnapshotContractError(
                "visibility_method.delay_prior must carry the grEPI/Rosello evidence-chain id"
            )
        if len(delay_gamma) != 2 or abs(delay_gamma[0] - 1.1345) > 1e-6 or abs(delay_gamma[1] - 0.1285) > 1e-6:
            raise SnapshotContractError(
                "visibility_method.delay_prior gamma must match the Rosello BDBV shape-rate prior"
            )
        if "not a fitted 2026" not in method_caveat:
            raise SnapshotContractError(
                "visibility_method must caveat the Rosello prior as historical, not fitted to 2026"
            )
        sensitivity_text = " ".join(
            str(item.get("label", ""))
            for item in visibility_method.get("sensitivity_delay_priors") or []
            if isinstance(item, dict)
        ).lower()
        if "camacho" not in sensitivity_text or "sensitivity" not in sensitivity_text:
            raise SnapshotContractError(
                "visibility_method must retain Camacho as a named sensitivity comparator"
            )

    # Plan A 2026-05-28: scale-resilience and INSP-per-zone surface contracts
    # (spec §6.7, §5.1, §5.2). All four are optional; cross-field rules below.
    data_scale_used = contract.get("data_scale_used")
    if data_scale_used is not None:
        _validate_data_scale_used(data_scale_used)
    insp_block = contract.get("insp_per_zone_block")
    if insp_block is not None:
        _validate_insp_per_zone_block(insp_block)
    per_zone_bands = contract.get("per_zone_under_ascertainment_bands")
    if per_zone_bands is not None:
        _validate_per_zone_bands(per_zone_bands)
    attribution_lag = contract.get("attribution_lag_disclosure")
    if attribution_lag is not None:
        _validate_attribution_lag(attribution_lag, contract.get("insp_per_zone_block"))
    # Cross-field: scales that require an INSP block must carry one.
    if (
        data_scale_used in SCALES_REQUIRING_PER_ZONE_BLOCK
        and insp_block is None
    ):
        raise SnapshotContractError(
            f"data_scale_used={data_scale_used!r} requires an insp_per_zone_block "
            "to be present (spec §6.7 scale-resilience invariant)"
        )
    # Cross-field: if both surfaces are present, the bands surface must declare
    # the PCR modulator method_basis (no quiet method-basis substitution).
    if (
        insp_block is not None
        and per_zone_bands is not None
        and per_zone_bands.get("method_basis") != PCR_MODULATED_BANDS_METHOD_BASIS
    ):
        raise SnapshotContractError(
            "per_zone_under_ascertainment_bands.method_basis must be "
            f"{PCR_MODULATED_BANDS_METHOD_BASIS!r} when the modulator surface is "
            "present"
        )


def _snapshot_metric_row(
    snapshot: dict[str, Any],
    block_key: str,
    row_key: str,
) -> dict[str, Any] | None:
    block = snapshot.get(block_key)
    if not isinstance(block, dict):
        return None
    row = block.get(row_key)
    if not isinstance(row, dict):
        return None
    return row


# Every channel a reviewed SitRep primary can arrive on. Add to this when the
# publisher changes delivery, or the guards below quietly stop applying.
SITREP_PRIMARY_SOURCE_PREFIXES = ("inrb-sitrep-", "insp-linkedin-sitrep-")


def _reviewed_sitrep_promotion_for_source(
    source_id: str,
    context: str,
) -> dict[str, Any] | None:
    """Return the reviewed promotion for an INRB SitRep primary source.

    Non-SitRep primary sources do not carry the reviewed SitRep promotion shape
    and are outside this gate. SitRep primaries must resolve to a reviewed local
    promotion payload so country-scope and isolation semantics stay source-tied.

    The prefix list has to track every channel a SitRep can arrive on. When INSP
    moved from PDFs to LinkedIn image packets the new ids stopped matching, and
    an unmatched id returns None here, which the caller treats as "not in scope"
    and skips -- silently switching the country-scope composition guard off for
    exactly the editions that had just changed format.
    """
    if not source_id.startswith(SITREP_PRIMARY_SOURCE_PREFIXES):
        return None
    try:
        promotions = sitrep_promotions.load_reviewed_promotions()
    except sitrep_promotions.SitRepPromotionError as exc:
        raise SnapshotContractError(
            f"{context}: cannot load reviewed SitRep promotions for {source_id!r}: {exc}"
        ) from exc
    for promotion in promotions:
        if promotion.get("source_id") == source_id:
            return promotion
    raise SnapshotContractError(
        f"{context}: primary_source_id {source_id!r} has no reviewed SitRep "
        "promotion payload"
    )


def _project_country_scope_composition(snapshot: dict[str, Any]) -> dict[str, Any]:
    composition: dict[str, Any] = {}
    for metric, spec in COUNTRY_SCOPE_COMPOSITION_METRICS.items():
        row = _snapshot_metric_row(
            snapshot,
            spec["snapshot_block"],
            spec["snapshot_key"],
        )
        if row is None:
            continue
        source_id = str(row.get("primary_source_id") or "")
        promotion = _reviewed_sitrep_promotion_for_source(
            source_id,
            f"{spec['snapshot_block']}.{spec['snapshot_key']}",
        )
        if promotion is None:
            continue
        figures = promotion.get("figures") or {}
        path = f"{source_id}.figures"
        composition[metric] = {
            "source_id": source_id,
            "country_scope": ["COD", "UGA"],
            "reported_primary": _required_int(
                row,
                "primary",
                f"{spec['snapshot_block']}.{spec['snapshot_key']}",
            ),
            "total": _required_int(figures, spec["total_key"], path),
            "drc": _required_int(figures, spec["drc_key"], path),
            "uganda": _required_int(figures, spec["uganda_key"], path),
        }
    return composition


def _drc_confirmed_denominator(
    snapshot: dict[str, Any],
    confirmed_headline: int,
    country_scope: dict[str, Any],
) -> int:
    """DRC national confirmed: the only valid denominator for DRC zone attribution.

    A SitRep primary carries the reviewed DRC/Uganda split. Without it (a
    non-SitRep headline source) the headline may be country-scope, and
    subtracting DRC zones from it would report the other country's cases as a
    DRC attribution residual. That fallback is allowed only for a cut that no
    reviewed SitRep at or before its data date shows as multi-country; every
    later cut fails closed instead.
    """
    if "confirmed" in country_scope:
        return country_scope["confirmed"]["drc"]
    data_as_of = str(snapshot.get("data_as_of") or "")
    if not data_as_of:
        raise SnapshotContractError(
            "confirmed_case_partition: snapshot has no data_as_of, so a combined "
            "headline cannot be shown to be DRC-only"
        )
    try:
        promotions = sitrep_promotions.load_reviewed_promotions()
    except sitrep_promotions.SitRepPromotionError as exc:
        raise SnapshotContractError(
            f"confirmed_case_partition: cannot load reviewed SitRep promotions: {exc}"
        ) from exc
    for promotion in promotions:
        if str(promotion.get("data_as_of") or "") > data_as_of:
            continue
        figures = promotion.get("figures") or {}
        total = figures.get(COUNTRY_SCOPE_COMPOSITION_METRICS["confirmed"]["total_key"])
        drc = figures.get(COUNTRY_SCOPE_COMPOSITION_METRICS["confirmed"]["drc_key"])
        if isinstance(total, int) and isinstance(drc, int) and total > drc:
            raise SnapshotContractError(
                "confirmed_case_partition: the confirmed headline has no reviewed "
                f"country-scope composition, but reviewed {promotion.get('source_id')} "
                f"({promotion.get('data_as_of')}) already shows a multi-country outbreak; "
                "a combined headline is not a DRC zone-attribution denominator"
            )
    return confirmed_headline


def _analysis_dependency_surface(
    snapshot: dict[str, Any],
    surface_name: str,
) -> dict[str, Any] | None:
    audit = snapshot.get("analysis_dependency_audit")
    if not isinstance(audit, list):
        return None
    for row in audit:
        if isinstance(row, dict) and row.get("surface") == surface_name:
            return row
    return None


def _optional_int_value(value: Any, path: str) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        raise SnapshotContractError(f"{path} must be an integer or null, got {value!r}")
    return value


def _project_inrb_semantic_delta(snapshot: dict[str, Any]) -> dict[str, Any]:
    row = _snapshot_metric_row(snapshot, "reported_counts", "suspected_in_isolation")
    if row is None:
        return {}
    source_id = str(row.get("primary_source_id") or "")
    promotion = _reviewed_sitrep_promotion_for_source(
        source_id,
        "reported_counts.suspected_in_isolation",
    )
    if promotion is None:
        return {}
    figures = promotion.get("figures") or {}
    path = f"{source_id}.figures"
    c2_surface = _analysis_dependency_surface(snapshot, "active_queue_projection_c2") or {}
    c2_inputs = c2_surface.get("inputs") or {}
    if not isinstance(c2_inputs, dict):
        raise SnapshotContractError("active_queue_projection_c2.inputs must be an object")
    c2_provenance = c2_surface.get("inputs_provenance") or {}
    if not isinstance(c2_provenance, dict):
        raise SnapshotContractError(
            "active_queue_projection_c2.inputs_provenance must be an object"
        )
    unclassified = _optional_int_value(
        figures.get("cas_non_ventiles_en_isolement", 0),
        f"{path}.cas_non_ventiles_en_isolement",
    )
    if unclassified is None:
        unclassified = 0
    delta = {
        "source_id": source_id,
        "semantic_basis": (
            "The SitRep isolation census is partitioned only to the granularity "
            "published by the source; suspected_in_isolation is the published "
            "suspected-only subtotal and any unclassified remainder is not inferred."
        ),
        "national_isolation_census": _required_int(
            figures,
            "patients_en_isolement_hospitalisation",
            path,
        ),
        "confirmed_in_isolation": _required_int(
            figures,
            "cas_confirmes_en_isolement",
            path,
        ),
        "suspected_in_isolation": _required_int(
            figures,
            "cas_suspects_en_isolement",
            path,
        ),
        "reported_suspected_in_isolation": _required_int(
            row,
            "primary",
            "reported_counts.suspected_in_isolation",
        ),
        "active_queue_basis": str(c2_provenance.get("active_queue_basis") or ""),
        "active_queue_suspected_total": _optional_int_value(
            c2_inputs.get("active_suspected_total"),
            "active_queue_projection_c2.inputs.active_suspected_total",
        ),
    }
    if unclassified:
        delta["unclassified_in_isolation"] = unclassified
    return delta


def _validate_country_scope_composition(composition: Any) -> None:
    if not isinstance(composition, dict):
        raise SnapshotContractError("country_scope_composition must be an object")
    for metric, row in composition.items():
        if metric not in COUNTRY_SCOPE_COMPOSITION_METRICS:
            raise SnapshotContractError(
                f"country_scope_composition has unexpected metric {metric!r}"
            )
        if not isinstance(row, dict):
            raise SnapshotContractError(
                f"country_scope_composition.{metric} must be an object"
            )
        source_id = _required_str(row, "source_id", f"country_scope_composition.{metric}")
        reported_primary = _required_int(
            row,
            "reported_primary",
            f"country_scope_composition.{metric}",
        )
        total = _required_int(row, "total", f"country_scope_composition.{metric}")
        drc = _required_int(row, "drc", f"country_scope_composition.{metric}")
        uganda = _required_int(row, "uganda", f"country_scope_composition.{metric}")
        if drc + uganda != total:
            raise SnapshotContractError(
                f"country_scope_composition.{metric}: {total} total from {source_id} "
                f"does not equal DRC {drc} + Uganda {uganda}"
            )
        if reported_primary != total:
            raise SnapshotContractError(
                f"country_scope_composition.{metric}: reported primary "
                f"{reported_primary} does not equal country-scope total {total}"
            )


def _validate_inrb_semantic_delta(delta: Any) -> None:
    if not isinstance(delta, dict):
        raise SnapshotContractError("inrb_semantic_delta must be an object")
    source_id = _required_str(delta, "source_id", "inrb_semantic_delta")
    census = _required_int(delta, "national_isolation_census", "inrb_semantic_delta")
    confirmed = _required_int(delta, "confirmed_in_isolation", "inrb_semantic_delta")
    suspected = _required_int(delta, "suspected_in_isolation", "inrb_semantic_delta")
    reported_suspected = _required_int(
        delta,
        "reported_suspected_in_isolation",
        "inrb_semantic_delta",
    )
    unclassified = _optional_int(delta, "unclassified_in_isolation") or 0
    if confirmed + suspected + unclassified != census:
        raise SnapshotContractError(
            f"inrb_semantic_delta: {source_id} isolation census {census} must equal "
            f"confirmed_in_isolation {confirmed} + suspected_in_isolation {suspected} "
            f"+ unclassified_in_isolation {unclassified}"
        )
    if reported_suspected != suspected:
        raise SnapshotContractError(
            "reported_counts.suspected_in_isolation must equal the SitRep Table 4 "
            f"suspected-only split {suspected}, not the combined isolation census "
            f"{census}; got {reported_suspected}"
        )
    active_queue_total = _optional_int(delta, "active_queue_suspected_total")
    active_queue_basis = str(delta.get("active_queue_basis") or "")
    if (
        active_queue_basis == "suspected_in_isolation"
        and active_queue_total is not None
        and active_queue_total != suspected
    ):
        raise SnapshotContractError(
            "active_queue_projection_c2 must use the SitRep Table 4 suspected-only "
            f"split {suspected} when basis is suspected_in_isolation; got "
            f"{active_queue_total}"
        )


def _validate_data_scale_used(value: Any) -> None:
    if value not in VALID_DATA_SCALES:
        raise SnapshotContractError(
            f"data_scale_used must be one of {VALID_DATA_SCALES!r}, got {value!r}"
        )


def _validate_insp_per_zone_block(block: dict[str, Any]) -> None:
    method_basis = str(block.get("method_basis", ""))
    if not is_valid_insp_per_zone_method_basis(method_basis):
        raise SnapshotContractError(
            "insp_per_zone_block.method_basis must be "
            f"{insp_per_zone_method_basis_source_label()}"
        )
    as_of = str(block.get("as_of_data_date", ""))
    if len(as_of) != 10 or as_of[4] != "-" or as_of[7] != "-":
        raise SnapshotContractError(
            "insp_per_zone_block.as_of_data_date must be an ISO YYYY-MM-DD date"
        )
    source_id = str(block.get("source_id", ""))
    source_id_lower = source_id.lower()
    is_reviewed_sitrep_method = (
        method_basis.startswith(REVIEWED_INSP_SITREP_METHOD_BASIS_PREFIX)
        and method_basis.endswith(REVIEWED_INSP_SITREP_METHOD_BASIS_SUFFIX)
    )
    if is_reviewed_sitrep_method:
        valid_source = source_id_lower.startswith("inrb-sitrep-")
        expected_source = "a reviewed INSP SitRep source id"
    else:
        valid_source = "inrb-umie" in source_id_lower
        expected_source = "an INRB-UMIE consortium release"
    if not valid_source:
        raise SnapshotContractError(
            f"insp_per_zone_block.source_id must reference {expected_source}; "
            f"got {source_id!r}"
        )
    # Reconciliation: sum(by_lovs_zone[metric]) + unallocated_residual[metric]
    # must equal national_at_data_date[metric] for every metric (spec §5.1).
    by_lovs_zone = block.get("by_lovs_zone") or {}
    national = block.get("national_at_data_date") or {}
    residual = block.get("unallocated_residual") or {}
    # When the source over-attributes, the identity carries a third term. The excess
    # is disclosed on the block rather than netted into the residual, so it has to be
    # subtracted here or a published defect would read as a broken contract.
    over_attribution = (block.get("source_over_attribution") or {}).get("by_metric") or {}
    for metric in INSP_METRICS:
        zone_sum = sum(row.get(metric, 0) for row in by_lovs_zone.values())
        nat = national.get(metric, 0)
        res = residual.get(metric, 0)
        excess = over_attribution.get(metric, 0)
        if zone_sum + res + excess != nat:
            raise SnapshotContractError(
                f"insp_per_zone_block reconciliation violated for metric {metric!r}: "
                f"sum(by_lovs_zone)={zone_sum} + residual={res} + over_attribution={excess} "
                f"!= national={nat}"
            )
        if res < 0:
            raise SnapshotContractError(
                f"insp_per_zone_block.unallocated_residual.{metric}={res} must be >= 0"
            )


def _validate_per_zone_bands(bands: dict[str, Any]) -> None:
    if bands.get("method_basis") != PCR_MODULATED_BANDS_METHOD_BASIS:
        raise SnapshotContractError(
            "per_zone_under_ascertainment_bands.method_basis must be "
            f"{PCR_MODULATED_BANDS_METHOD_BASIS!r}"
        )
    surface_role = bands.get("surface_role")
    if surface_role not in VALID_PER_ZONE_SURFACE_ROLES:
        raise SnapshotContractError(
            f"per_zone_under_ascertainment_bands.surface_role must be one of "
            f"{VALID_PER_ZONE_SURFACE_ROLES!r}, got {surface_role!r}"
        )
    # R3 belt-and-suspenders (Rec J): until Plan C parallel-scoring landing,
    # only `shadow_in_v1` is permitted on a release branch. This duplicates the
    # `pcr_modulator_shadow_gate` so that a release attempt that bypasses the
    # gate still cannot mint a primary modulator surface via the contract.
    if surface_role != ALLOWED_PER_ZONE_BANDS_SURFACE_ROLE_THIS_CYCLE:
        raise SnapshotContractError(
            "per_zone_under_ascertainment_bands.surface_role must be "
            f"{ALLOWED_PER_ZONE_BANDS_SURFACE_ROLE_THIS_CYCLE!r} until Plan C "
            f"parallel-scoring landing; got {surface_role!r}"
        )
    default = bands.get("species_default_band") or {}
    lo = float(default.get("lo", 0.0))
    hi = float(default.get("hi", 0.0))
    if not (0.0 <= lo < hi <= 1.0):
        raise SnapshotContractError(
            "per_zone_under_ascertainment_bands.species_default_band must satisfy "
            f"0 <= lo < hi <= 1; got lo={lo}, hi={hi}"
        )
    for zone_id, row in (bands.get("by_lovs_zone") or {}).items():
        zone_lo = row.get("lo")
        zone_hi = row.get("hi")
        if zone_lo is None and zone_hi is None:
            continue  # species-default fallback
        if zone_lo is None or zone_hi is None:
            raise SnapshotContractError(
                f"per_zone_under_ascertainment_bands.by_lovs_zone.{zone_id}: "
                "lo and hi must be both null or both numeric"
            )
        if not (lo <= zone_lo < zone_hi <= hi):
            raise SnapshotContractError(
                f"per_zone_under_ascertainment_bands.by_lovs_zone.{zone_id} band "
                f"({zone_lo}, {zone_hi}) must satisfy "
                f"species_lo={lo} <= lo < hi <= species_hi={hi}"
            )


def _keeps_published_delay_text(text: str, block: dict[str, Any] | None) -> bool:
    data_date = str((block or {}).get("as_of_data_date") or "")[:10]
    return bool(
        data_date
        and data_date <= LAST_DATA_DATE_WITH_REVIEW_DELAY_TEXT
        and REVIEW_DELAY_CLAIM_RE.search(text)
    )


def _validate_unassigned_deaths_narrative(narrative: str, block: dict[str, Any] | None) -> None:
    """The narrative must state how many deaths have no zone, and since when.

    The count is the block's own residual. When the block is a reviewed SitRep,
    both the count and the date come from the promotions, so the text cannot
    drift from the editions or be carried into one where the number moved.
    """
    label = "attribution_lag_disclosure.narrative"
    if _keeps_published_delay_text(narrative, block):
        return
    if REVIEW_DELAY_CLAIM_RE.search(narrative):
        raise SnapshotContractError(
            f"{label} explains deaths without a health zone as a review delay; the number has "
            "not moved for months, so state the count and since when it is unchanged"
        )
    if not isinstance(block, dict):
        return
    count = int((block.get("unallocated_residual") or {}).get("confirmed_deaths") or 0)
    data_date = str(block.get("as_of_data_date") or "")[:10]
    promotions = sitrep_promotions.load_reviewed_promotions()
    state = None
    if any(promotion["source_id"] == block.get("source_id") for promotion in promotions):
        state = unassigned_deaths.from_promotions(promotions, data_date)
    if state is None:
        expected = [f"{count:,} confirmed death", "not assigned to a health zone"] if count else [
            unassigned_deaths.count_sentence(0)]
    else:
        if state.count != count:
            raise SnapshotContractError(
                f"insp_per_zone_block has {count} confirmed deaths without a health zone, "
                f"the reviewed edition of {data_date} has {state.count}"
            )
        expected = [unassigned_deaths.statement(state)]
    for text in expected:
        if text not in narrative:
            raise SnapshotContractError(f"{label} must include {text!r}")


def _validate_attribution_lag(lag: dict[str, Any], block: dict[str, Any] | None) -> None:
    per_metric = lag.get("per_metric") or []
    metrics_seen: set[str] = set()
    for idx, row in enumerate(per_metric):
        for required in REQUIRED_ATTRIBUTION_LAG_METRIC_FIELDS:
            if required not in row:
                raise SnapshotContractError(
                    f"attribution_lag_disclosure.per_metric[{idx}] missing {required!r}"
                )
        metric = str(row.get("metric", ""))
        timeliness = str(row.get("timeliness", ""))
        if timeliness not in ATTRIBUTION_LAG_TIMELINESS_VOCABULARY:
            raise SnapshotContractError(
                f"attribution_lag_disclosure.per_metric[{idx}].timeliness must be "
                f"one of {ATTRIBUTION_LAG_TIMELINESS_VOCABULARY!r}, got {timeliness!r}"
            )
        share = float(row.get("share_attributed_to_zones", 0.0))
        if not (0.0 <= share <= 1.0):
            raise SnapshotContractError(
                f"attribution_lag_disclosure.per_metric[{idx}].share_attributed_to_zones "
                f"must be in [0, 1]; got {share}"
            )
        metrics_seen.add(metric)
    # All four INSP metrics must be disclosed when the attribution-lag surface
    # is present (no silent metric omissions).
    missing = sorted(set(INSP_METRICS) - metrics_seen)
    if missing:
        raise SnapshotContractError(
            f"attribution_lag_disclosure.per_metric is missing metrics {missing!r}"
        )
    _validate_unassigned_deaths_narrative(str(lag.get("narrative", "")), block)


def _project_insp_per_zone_block(block: Any) -> dict[str, Any]:
    """Capture only the fields the contract validates (spec §5.1)."""
    if not isinstance(block, dict):
        raise SnapshotContractError("insp_per_zone_block must be an object")
    by_lovs_zone_raw = block.get("by_lovs_zone") or {}
    if not isinstance(by_lovs_zone_raw, dict):
        raise SnapshotContractError("insp_per_zone_block.by_lovs_zone must be an object")
    by_lovs_zone: dict[str, dict[str, Any]] = {}
    for zone_id, row in sorted(by_lovs_zone_raw.items()):
        if not isinstance(row, dict):
            raise SnapshotContractError(
                f"insp_per_zone_block.by_lovs_zone.{zone_id} must be an object"
            )
        by_lovs_zone[zone_id] = {
            metric: _required_int(
                row, metric, f"insp_per_zone_block.by_lovs_zone.{zone_id}"
            )
            for metric in INSP_METRICS
        } | {
            "inrb_collapsed_from": list(row.get("inrb_collapsed_from") or []),
            "present_in_insp_classification": str(
                row.get("present_in_insp_classification", "")
            ),
        }
    national_raw = block.get("national_at_data_date") or {}
    if not isinstance(national_raw, dict):
        raise SnapshotContractError(
            "insp_per_zone_block.national_at_data_date must be an object"
        )
    national_at_data_date = {
        metric: _required_int(
            national_raw, metric, "insp_per_zone_block.national_at_data_date"
        )
        for metric in INSP_METRICS
    }
    residual_raw = block.get("unallocated_residual") or {}
    if not isinstance(residual_raw, dict):
        raise SnapshotContractError(
            "insp_per_zone_block.unallocated_residual must be an object"
        )
    unallocated_residual = {
        metric: _required_int(
            residual_raw, metric, "insp_per_zone_block.unallocated_residual"
        )
        for metric in INSP_METRICS
    }
    coverage_raw = block.get("coverage_audit") or {}
    if not isinstance(coverage_raw, dict):
        raise SnapshotContractError(
            "insp_per_zone_block.coverage_audit must be an object"
        )
    coverage_audit = {
        category: sorted(coverage_raw.get(category) or [])
        for category in ("present_with_data", "present_but_zero", "structurally_absent")
    }
    # The over-attribution disclosure is part of the reconciliation identity, so it
    # has to survive projection. Dropping it here would leave the contract asserting
    # an identity that the block it came from does not satisfy.
    over_attribution_raw = block.get("source_over_attribution")
    over_attribution = None
    if isinstance(over_attribution_raw, dict):
        by_metric_raw = over_attribution_raw.get("by_metric") or {}
        over_attribution = {
            "by_metric": {
                metric: int(by_metric_raw[metric])
                for metric in INSP_METRICS
                if metric in by_metric_raw
            },
            "note": str(over_attribution_raw.get("note", "")),
        }
    return {
        "as_of_data_date": str(block.get("as_of_data_date", ""))[:10],
        "source_id": _required_str(block, "source_id", "insp_per_zone_block"),
        "method_basis": str(block.get("method_basis", "")),
        "by_lovs_zone": by_lovs_zone,
        "national_at_data_date": national_at_data_date,
        "unallocated_residual": unallocated_residual,
        "coverage_audit": coverage_audit,
        **({"source_over_attribution": over_attribution} if over_attribution else {}),
    }


def _project_per_zone_bands(bands: Any) -> dict[str, Any]:
    """Capture per-zone ascertainment bands plus surface_role (spec §5.2)."""
    if not isinstance(bands, dict):
        raise SnapshotContractError(
            "per_zone_under_ascertainment_bands must be an object"
        )
    by_zone_raw = bands.get("by_lovs_zone") or {}
    if not isinstance(by_zone_raw, dict):
        raise SnapshotContractError(
            "per_zone_under_ascertainment_bands.by_lovs_zone must be an object"
        )
    by_zone: dict[str, dict[str, Any]] = {}
    for zone_id, row in sorted(by_zone_raw.items()):
        if not isinstance(row, dict):
            raise SnapshotContractError(
                f"per_zone_under_ascertainment_bands.by_lovs_zone.{zone_id} must be an object"
            )
        lo = row.get("lo")
        hi = row.get("hi")
        if lo is None or hi is None:
            # `None` represents species-default fallback; both must be None.
            if lo is not None or hi is not None:
                raise SnapshotContractError(
                    f"per_zone_under_ascertainment_bands.by_lovs_zone.{zone_id}: "
                    "lo and hi must be both null (species fallback) or both numeric"
                )
            by_zone[zone_id] = {"lo": None, "hi": None, "fallback": "species_default"}
            continue
        if not isinstance(lo, (int, float)) or not isinstance(hi, (int, float)):
            raise SnapshotContractError(
                f"per_zone_under_ascertainment_bands.by_lovs_zone.{zone_id}: "
                "lo and hi must be numeric or both null"
            )
        by_zone[zone_id] = {
            "lo": float(lo),
            "hi": float(hi),
            "fallback": "modulated",
        }
    return {
        "method_basis": str(bands.get("method_basis", "")),
        "surface_role": str(bands.get("surface_role", "")),
        "species_default_band": {
            "lo": float((bands.get("species_default_band") or {}).get("lo", 0.0)),
            "hi": float((bands.get("species_default_band") or {}).get("hi", 0.0)),
        },
        "by_lovs_zone": by_zone,
        "coverage_stats": {
            key: int((bands.get("coverage_stats") or {}).get(key, 0))
            for key in (
                "modulated_zones",
                "species_default_fallback_zones",
                "total_zones",
            )
        },
    }


def _project_attribution_lag(lag: Any) -> dict[str, Any]:
    """Capture per-metric attribution-lag disclosure (spec §2.3, §5.1)."""
    if not isinstance(lag, dict):
        raise SnapshotContractError("attribution_lag_disclosure must be an object")
    metrics_raw = lag.get("per_metric") or []
    if not isinstance(metrics_raw, list):
        raise SnapshotContractError(
            "attribution_lag_disclosure.per_metric must be a list"
        )
    per_metric: list[dict[str, Any]] = []
    for idx, row in enumerate(metrics_raw):
        if not isinstance(row, dict):
            raise SnapshotContractError(
                f"attribution_lag_disclosure.per_metric[{idx}] must be an object"
            )
        per_metric.append(
            {
                "metric": _required_str(
                    row, "metric", f"attribution_lag_disclosure.per_metric[{idx}]"
                ),
                "timeliness": _required_str(
                    row,
                    "timeliness",
                    f"attribution_lag_disclosure.per_metric[{idx}]",
                ),
                "share_attributed_to_zones": _required_number(
                    row,
                    "share_attributed_to_zones",
                    f"attribution_lag_disclosure.per_metric[{idx}]",
                ),
            }
        )
    return {
        "per_metric": per_metric,
        "narrative": str(lag.get("narrative", "")),
    }


# Per-zone response-operations metrics surfaced 2026-06-02 (ND-aware, integer
# or null). `patients_in_care` is a care/isolation census; it is never a case
# count and must never be labelled "suspected".
RESPONSE_ZONE_METRICS: tuple[str, ...] = (
    "contacts_under_follow_up",
    "contacts_seen",
    "patients_in_care",
    "hospital_escapes",
)


def _optional_int_or_null(row: dict[str, Any], key: str, path: str) -> int | None:
    """ND-aware: a present value must be an int; absent/None projects to None.

    This is the response-table contract for "not reported" (null) versus a real
    reported zero (0): None is preserved, never coerced to 0.
    """
    value = row.get(key)
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        raise SnapshotContractError(
            f"{path}.{key} must be an integer or null (ND-aware), got {value!r}"
        )
    return value


def _project_response_state_block(block: Any) -> dict[str, Any]:
    """Permissive ND-aware projection of the per-zone response-state block.

    Captures the per-zone response metrics (int-or-null) so a stale-contract
    gate catches a silent drop, and enforces the one hard semantic rule on this
    surface: a per-zone response row must NOT carry a `suspected` key
    (patients_in_care is a care census, never relabelled as suspected). No
    national rollup, residual, or reconciliation rule is imposed (the national
    operational axis is owned by the suspected retirement and consumed by the
    public assembler, never recomputed).
    """
    if not isinstance(block, dict):
        raise SnapshotContractError("response_state_block must be an object")
    by_zone_raw = block.get("by_lovs_zone") or {}
    if not isinstance(by_zone_raw, dict):
        raise SnapshotContractError(
            "response_state_block.by_lovs_zone must be an object"
        )
    by_zone: dict[str, dict[str, Any]] = {}
    for zone_id, row in sorted(by_zone_raw.items()):
        if not isinstance(row, dict):
            raise SnapshotContractError(
                f"response_state_block.by_lovs_zone.{zone_id} must be an object"
            )
        if "suspected" in row:
            raise SnapshotContractError(
                f"response_state_block.by_lovs_zone.{zone_id} carries a 'suspected' "
                "key; the per-zone care census is never labelled suspected"
            )
        by_zone[zone_id] = {
            metric: _optional_int_or_null(
                row, metric, f"response_state_block.by_lovs_zone.{zone_id}"
            )
            for metric in RESPONSE_ZONE_METRICS
        }
    return {
        "as_of_data_date": str(block.get("as_of", ""))[:10],
        "source_id": str(block.get("source_id", "")),
        "method_basis": str(block.get("method_basis", "")),
        "by_lovs_zone": by_zone,
    }


def validate_snapshot(snapshot: dict[str, Any], contract: dict[str, Any] | None = None) -> None:
    generated = build_contract(snapshot)
    if contract is not None and contract != generated:
        raise SnapshotContractError("data/snapshot_contract.json is stale relative to live snapshot")
    validate_contract(generated)

    zone_counts = generated["zone_attributed_counts"]
    corridor_sources = set(generated["corridor_watchlist"]["source_zones"])
    zone_ids = set(zone_counts)
    # A zone generates corridors iff it carries confirmed cases. Zero-confirmed
    # zones have no observed transmission source, so they are retained in the
    # attribution table (and on the map) for surveillance presence but emit no
    # corridor. Corridor sources must therefore equal exactly the
    # confirmed-carrying subset of the attribution table: never a non-attributed
    # zone (extra), never a confirmed-carrying zone that failed to emit (missing).
    confirmed_sources = {
        zone_id
        for zone_id in zone_ids
        if int(zone_counts[zone_id].get("confirmed", 0)) > 0
    }
    if zone_ids and corridor_sources != confirmed_sources:
        raise SnapshotContractError(
            "corridor source zones must equal the confirmed-carrying zones in "
            "zone_attributed_counts: "
            f"missing={sorted(confirmed_sources - corridor_sources)}, "
            f"extra={sorted(corridor_sources - confirmed_sources)}"
        )
    affected = set(snapshot.get("affected_zones") or [])
    if zone_ids and affected != zone_ids:
        raise SnapshotContractError(
            "affected_zones must equal zone_attributed_counts when a per-zone table is present"
        )

    targets = set(generated["corridor_watchlist"]["target_zones"])
    by_source: dict[str, set[str]] = {zone_id: set() for zone_id in zone_ids}
    for idx, corridor in enumerate(snapshot.get("corridors") or []):
        source = str(corridor.get("source", ""))
        target = str(corridor.get("target", ""))
        if source in by_source:
            by_source[source].add(target)
            expected = f"zone-attributed confirmed count {zone_counts[source]['confirmed']}"
            drivers = " ".join(str(d) for d in corridor.get("drivers") or [])
            if expected not in drivers:
                raise SnapshotContractError(
                    f"corridors[{idx}] {source}->{target} lacks source-load driver {expected!r}"
                )
            if "headline confirmed" in drivers.lower():
                raise SnapshotContractError(
                    f"corridors[{idx}] {source}->{target} appears to use headline aggregate"
                )
    for source, seen_targets in sorted(by_source.items()):
        # Zero-confirmed zones emit no corridor (no observed transmission source).
        if source not in confirmed_sources:
            if seen_targets:
                raise SnapshotContractError(
                    f"zero-confirmed zone {source} must emit no corridor, "
                    f"got targets {sorted(seen_targets)}"
                )
            continue
        expected_targets = targets - {source} if source in targets else targets
        if seen_targets != expected_targets:
            raise SnapshotContractError(
                f"source zone {source} has target set {sorted(seen_targets)}, expected {sorted(expected_targets)}"
            )


def _visibility_method_contract(snapshot: dict[str, Any]) -> dict[str, Any]:
    visibility = snapshot.get("visibility") or {}
    if not isinstance(visibility, dict):
        raise SnapshotContractError("visibility must be an object")
    delay_prior = visibility.get("delay_prior") or {}
    sensitivity_priors = visibility.get("sensitivity_delay_priors") or []
    return {
        "history_snapshot_count": _optional_int(visibility, "history_snapshot_count") or 0,
        "method_basis": str(visibility.get("method_basis", "")),
        "method_caveat": str(visibility.get("method_caveat", "")),
        "delay_prior": {
            "label": str(delay_prior.get("label", "")),
            "gamma_shape_rate": list(delay_prior.get("gamma_shape_rate") or []),
            "evidence_chain_id": str(delay_prior.get("evidence_chain_id", "")),
        },
        "sensitivity_delay_priors": [
            {
                "label": str(item.get("label", "")),
                "gamma_shape_rate": list(item.get("gamma_shape_rate") or []),
                "evidence_chain_id": str(item.get("evidence_chain_id", "")),
            }
            for item in sensitivity_priors
            if isinstance(item, dict)
        ],
    }


def narrative_fragment_present(text: str, fragment: str) -> bool:
    """Case-insensitive fragment match that respects number boundaries.

    A plain substring test lets "0 confirmed cases" pass on "20 confirmed
    cases" and "7773" pass on "77730", so a stale residual could satisfy the
    gate. A fragment that starts or ends with a digit must not touch another
    digit (or a digit-group separator) on that side.
    """
    pattern = re.escape(fragment.lower())
    if fragment[:1].isdigit():
        pattern = r"(?<![\d.,])" + pattern
    if fragment[-1:].isdigit():
        pattern = pattern + r"(?![\d]|[.,]\d)"
    return re.search(pattern, text.lower()) is not None


def validate_narrative(text: str, contract: dict[str, Any], label: str = "narrative") -> None:
    required = contract["narrative_required_fragments"]["headline_zone_unallocated"]
    missing = [fragment for fragment in required if not narrative_fragment_present(text, fragment)]
    if missing:
        raise SnapshotContractError(f"{label} is stale or incomplete; missing {missing}")

    upper_max = contract["corridor_watchlist"]["adjusted_50_upper_range_pct"][1]
    if upper_max < 60.0:
        stale_needles = ("69.5%", "69.2%", "68.4%", "67.6%", "65.2%", "64.7% to 69.5%")
        present = [needle for needle in stale_needles if needle in text]
        if present:
            raise SnapshotContractError(f"{label} contains stale high-corridor values: {present}")
    disallowed_claims = (
        "corridor deployment ranking",
        "deployment ranking",
        "predicts where the outbreak will spread",
    )
    lower_text = text.lower()
    for claim in disallowed_claims:
        if claim in lower_text and "not " + claim not in lower_text:
            raise SnapshotContractError(
                f"{label} contains overclaiming corridor language: {claim!r}"
            )


def validate_visibility_prior_attribution(
    text: str, contract: dict[str, Any], label: str = "narrative"
) -> None:
    """Guard the reporting-delay prior attribution in human-facing prose.

    When the snapshot runs a BDBV-specific default (Rosello), any narrative that
    discusses the reporting delay must name that default and must not present a
    sensitivity comparator (Camacho) or a superseded historical distribution as
    the default.  This is the class that the numeric narrative gate misses: the
    completeness *number* is correct but its *attribution* is stale.
    """
    visibility = contract.get("visibility_method") or {}
    if "bdbv_specific" not in str(visibility.get("method_basis", "")).lower():
        return

    lower_text = text.lower()
    delay_terms = (
        "onset-to-notification",
        "reporting delay",
        "reporting-delay",
        "reporting completeness",
        "reporting-completeness",
        "delay distribution",
    )
    if not any(term in lower_text for term in delay_terms):
        return

    default_label = str((visibility.get("delay_prior") or {}).get("label", ""))
    default_name = default_label.split()[0] if default_label else ""
    if default_name and default_name.lower() not in lower_text:
        raise SnapshotContractError(
            f"{label} discusses the reporting delay but does not name the current "
            f"default prior ({default_name})"
        )

    for prior in visibility.get("sensitivity_delay_priors") or []:
        sens_label = str(prior.get("label", "")) if isinstance(prior, dict) else ""
        sens_name = sens_label.split()[0] if sens_label else ""
        if sens_name and f"delay ({sens_name.lower()}" in lower_text:
            raise SnapshotContractError(
                f"{label} frames the sensitivity comparator {sens_name} as the "
                f"reporting-delay default"
            )

    stale_attributions = (
        "assumed 2014 west-africa delay",
        "2014 west-africa delay distribution",
        "delay distribution drawn from 2014 west africa",
    )
    present = [phrase for phrase in stale_attributions if phrase in lower_text]
    if present:
        raise SnapshotContractError(
            f"{label} carries stale reporting-delay attribution: {present}"
        )


def validate_text_artifacts(contract: dict[str, Any], repo_root: pathlib.Path = REPO_ROOT) -> None:
    """Gate the primary human-facing narrative surfaces.

    This is intentionally narrower than a full editorial pass.  It catches the
    dangerous contradiction class: public prose omitting the headline-vs-zone
    count partition, carrying stale corridor ranges, or attributing the
    reporting-delay prior to a superseded default.
    """
    paths = (
        repo_root / "README.md",
        repo_root / "NUMBERS_AUDIT.md",
        repo_root / "brief" / "brief.html",
    )
    for path in paths:
        if path.exists():
            content = path.read_text(encoding="utf-8", errors="ignore")
            validate_narrative(content, contract, str(path))
            validate_visibility_prior_attribution(content, contract, str(path))
            validate_insp_per_zone_narrative(content, contract, str(path))


def validate_insp_per_zone_narrative(
    text: str, contract: dict[str, Any], label: str = "narrative"
) -> None:
    """Plan A 2026-05-28: enforce INSP per-zone narrative coverage when the
    surface is present in the contract.

    Required fragments on every narrative surface (README, NUMBERS_AUDIT,
    brief) once the INSP per-zone surface is in the contract:

    - The phrase 'INSP per-health-zone' (or 'INRB-UMIE INSP') anchoring the
      source vector.
    - The number of confirmed deaths without a health zone, when there are any,
      and no claim that they wait in a review queue.

    This complements `_validate_attribution_lag` (which checks the snapshot
    JSON) by enforcing the same disclosure on public prose.
    """
    if "insp_per_zone_block" not in contract:
        return
    lower = text.lower()
    insp_anchors = ("insp per-health-zone", "inrb-umie insp", "insp per-zone")
    if not any(anchor in lower for anchor in insp_anchors):
        raise SnapshotContractError(
            f"{label} carries an INSP per-zone surface in the contract but does "
            f"not anchor it with one of {insp_anchors!r}"
        )
    block = contract["insp_per_zone_block"]
    if "attribution_lag_disclosure" not in contract or _keeps_published_delay_text(text, block):
        return
    if REVIEW_DELAY_CLAIM_RE.search(text):
        raise SnapshotContractError(
            f"{label} explains deaths without a health zone as a review delay"
        )
    count = int((block.get("unallocated_residual") or {}).get("confirmed_deaths") or 0)
    if count and not any(narrative_fragment_present(text, shown) for shown in (str(count), f"{count:,}")):
        raise SnapshotContractError(
            f"{label} does not state the {count} confirmed deaths without a health zone"
        )


def _case_classification(name: str) -> str:
    if "probable" in name:
        return "probable"
    if "suspect" in name:
        return "suspected"
    return "confirmed"


def _validate_source_metric_rows(
    label: str,
    row_id_prefix: str,
    rows: list[dict[str, str]],
) -> None:
    """Keep each source row's metric and unit true to its source field.

    A field named as a percentage must carry unit "percent", and a death field
    must export under a death metric. A cumulative series (CUMULATIVE_SOURCE_METRICS)
    takes only top-level count fields that mark no increment, caseload or rate
    and share its case classification, unless REVIEWED_SOURCE_FIELD_LABELS names
    the field's metric. Each cumulative and 24-hour series holds one value per
    source and location, and at the country-scope location a cumulative metric is
    the same series as its country_scope_ metric; a country_scope_ metric sits only
    at the country-scope location. Every reviewed label must be applied, and every
    case or death count at a multi-country location whose field names no country
    needs one.
    """
    series_values: dict[tuple[str, str, str], tuple[str, str]] = {}
    for row in rows:
        row_id = row.get("row_id", "")
        parts = row_id.split(":", 2)
        if not row_id.startswith(row_id_prefix) or len(parts) != 3:
            continue
        _, source_id, field = parts
        leaf = field.rsplit(".", 1)[-1]
        metric = row.get("metric", "")
        unit = row.get("unit", "")
        location = row.get("location", "")
        value = row.get("value", "")
        reviewed = REVIEWED_SOURCE_FIELD_LABELS.get((source_id, field))
        if reviewed is not None and (
            metric != reviewed.get("metric", metric) or location != reviewed["location"]
        ):
            raise SnapshotContractError(
                f"{label} {row_id} is {metric!r} at {location!r} but its reviewed label in "
                f"REVIEWED_SOURCE_FIELD_LABELS is {reviewed!r}"
            )
        if metric in _COUNTRY_SCOPE_METRICS and location != _COUNTRY_SCOPE_LOCATION:
            raise SnapshotContractError(
                f"{label} {row_id} is the two-country metric {metric!r} at {location!r}; "
                f"it must sit at {_COUNTRY_SCOPE_LOCATION!r}"
            )
        if leaf.lower().endswith(("pct", "percent")) and unit != "percent":
            raise SnapshotContractError(
                f"{label} {row_id} is a percentage field but has unit {unit!r}"
            )
        if any(token in leaf for token in ("death", "deces")) and not any(
            token in metric for token in ("death", "deces")
        ):
            raise SnapshotContractError(
                f"{label} {row_id} is a death source metric but exported as {metric!r}"
            )
        # Source rows only: reported_counts.csv carries them, and timeline.csv must mirror
        # them (_validate_timeline_mirrors_reported_counts); timeline-only rows are models.
        if (
            row.get("row_type") == "source_extracted_metric"
            and reviewed is None
            and ";" in location
            and unit == "count"
            and CASE_FIELD_RE.search(leaf)
            and not field.startswith("country_scope_")
            and metric not in _COUNTRY_SCOPE_METRICS
            and not countries_named_by_field(field)
        ):
            raise SnapshotContractError(
                f"{label} {row_id} is an unqualified {metric} from a source covering more than "
                f"one country; read the source and record whether it is the DRC figure ('COD') "
                f"or the two-country figure ('COD; UGA') in REVIEWED_SOURCE_FIELD_LABELS, "
                f"quoting the source"
            )
        if metric in DAILY_SOURCE_METRICS:
            _record_series_value(label, series_values, (source_id, metric, location), value, row_id, "24-hour")
            continue
        if metric not in CUMULATIVE_SOURCE_METRICS:
            continue
        reviewed_metric = (reviewed or {}).get("metric")
        tokens = set(re.split(r"[^a-z0-9]+", field.lower()))
        if (
            "." in field
            or unit != "count"
            or tokens & _NON_CUMULATIVE_FIELD_TOKENS
            or (metric != reviewed_metric and _case_classification(field) != _case_classification(metric))
        ):
            raise SnapshotContractError(
                f"{label} {row_id} is exported as the cumulative {metric!r}, but a "
                f"cumulative series takes only a top-level {_case_classification(metric)} "
                f"count field with no increment, caseload or rate in its name"
            )
        series = metric
        if location == _COUNTRY_SCOPE_LOCATION:
            series = _COUNTRY_SCOPE_SERIES.get(metric, metric)
        _record_series_value(label, series_values, (source_id, series, location), value, row_id, "cumulative")


def _record_series_value(
    label: str,
    series_values: dict[tuple[str, str, str], tuple[str, str]],
    key: tuple[str, str, str],
    value: str,
    row_id: str,
    kind: str,
) -> None:
    first_value, first_row_id = series_values.setdefault(key, (value, row_id))
    if value != first_value:
        _, series, location = key
        raise SnapshotContractError(
            f"{label} {row_id} gives {series} at {location!r} the value {value!r}, "
            f"but {first_row_id} gives {first_value!r}; a source gives each "
            f"{kind} series one value"
        )


def _validate_timeline_mirrors_reported_counts(
    reported_rows: list[dict[str, str]],
    timeline_rows: list[dict[str, str]],
) -> None:
    reported = {
        row["row_id"].replace("source:", "timeline:", 1): row
        for row in reported_rows
        if row.get("row_type") == "source_extracted_metric"
    }
    for row in timeline_rows:
        source_row = reported.get(row.get("row_id", ""))
        if source_row is None:
            continue
        for column in ("metric", "location", "value", "unit"):
            if row.get(column) != source_row.get(column):
                raise SnapshotContractError(
                    f"timeline.csv {row['row_id']} has {column}={row.get(column)!r} but "
                    f"reported_counts.csv has {source_row.get(column)!r}"
                )


def _validate_country_scope_dataset_rows(
    contract: dict[str, Any],
    label: str,
    row_id_prefix: str,
    rows: list[dict[str, str]],
) -> None:
    """Keep the country-scope composition out of the DRC series.

    Every SitRep's country-scope rows must carry location "COD; UGA" unless the
    field names one country (the Uganda anchor is "UGA"). For the contract's
    primary SitRep, the total, DRC and
    Uganda terms must also carry the contract values at their own locations.
    """
    terms_by_key: dict[str, tuple[str, str]] = {}
    for metric, spec in COUNTRY_SCOPE_COMPOSITION_METRICS.items():
        terms_by_key[spec["total_key"]] = (metric, "total")
        terms_by_key[spec["drc_key"]] = (metric, "drc")
        terms_by_key[spec["uganda_key"]] = (metric, "uganda")
    term_locations = {"total": "COD; UGA", "drc": "COD", "uganda": "UGA"}
    composition = contract.get("country_scope_composition") or {}
    seen: set[tuple[str, str]] = set()
    for row in rows:
        row_id = row.get("row_id", "")
        if not row_id.startswith(row_id_prefix):
            continue
        parts = row_id.split(":", 2)
        if len(parts) != 3:
            continue
        _, source_id, key = parts
        location = row.get("location", "")
        if key.startswith("country_scope_"):
            named = countries_named_by_field(key)
            expected = named.pop() if len(named) == 1 else _COUNTRY_SCOPE_LOCATION
            if location != expected:
                raise SnapshotContractError(
                    f"{label} {row_id} location={location!r}; a country-scope "
                    f"row must be {expected!r}"
                )
        metric_term = terms_by_key.get(key)
        if metric_term is None or metric_term[0] not in composition:
            continue
        metric, term = metric_term
        expected_row = composition[metric]
        if not source_ids_match(source_id, expected_row.get("source_id")):
            continue
        if location != term_locations[term] or int(float(row["value"])) != int(expected_row[term]):
            raise SnapshotContractError(
                f"{label} {row_id} is {row.get('value')!r} at {location!r} but the "
                f"contract's {metric} {term} term is {expected_row[term]!r} at "
                f"{term_locations[term]!r}"
            )
        seen.add((metric, term))
    missing = sorted(
        f"{metric}.{term}"
        for metric in composition
        for term in term_locations
        if (metric, term) not in seen
    )
    if missing:
        raise SnapshotContractError(
            f"{label} lacks the contract's country-scope composition rows: {missing}"
        )


def _validate_package_inputs(dataset_dir: pathlib.Path) -> None:
    """Each public input the package manifest records must hash to the file in the repo.

    The manifest is the dataset's provenance record, so a hash that matches no
    committed file (an input regenerated after the export, or left out of the
    commit) makes it unverifiable. An input recorded under a public alias
    (PACKAGE_INPUT_ALIASES) is checked against its file.
    """
    manifest_path = dataset_dir / "lovs-public-health-dataset.manifest.json"
    if not manifest_path.exists():
        raise SnapshotContractError(f"{manifest_path} is missing")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    files_by_alias = {alias: path for path, alias in PACKAGE_INPUT_ALIASES.items()}
    for entry in manifest.get("inputs", []):
        path = str(entry.get("path", ""))
        path = files_by_alias.get(path, path)
        input_path = REPO_ROOT / path
        if not input_path.is_file():
            raise SnapshotContractError(f"package manifest input {path} is not in the repo")
        actual = hashlib.sha256(input_path.read_bytes()).hexdigest()
        if actual != entry.get("sha256"):
            raise SnapshotContractError(
                f"package manifest records {path} as sha256 {str(entry.get('sha256'))[:16]}... "
                f"but the file is {actual[:16]}...; regenerate the dataset from the committed inputs"
            )


def package_output_mismatches(dataset_dir: pathlib.Path) -> list[str]:
    """Each output the package manifest records must have the bytes it was hashed with."""
    manifest_path = dataset_dir / "lovs-public-health-dataset.manifest.json"
    if not manifest_path.exists():
        return [f"{dataset_dir.name}/{manifest_path.name}: missing"]
    mismatches = []
    for entry in json.loads(manifest_path.read_text(encoding="utf-8")).get("outputs", []):
        path = dataset_dir / str(entry.get("path", ""))
        if not path.is_file():
            mismatches.append(f"{dataset_dir.name}/{entry.get('path')}: missing, but listed in {manifest_path.name}")
        elif hashlib.sha256(path.read_bytes()).hexdigest() != entry.get("sha256"):
            mismatches.append(f"{dataset_dir.name}/{entry.get('path')}: differs from the sha256 {manifest_path.name} records")
    return mismatches


def validate_dataset_exports(
    contract: dict[str, Any],
    dataset_dir: pathlib.Path = DEFAULT_DATASET_DIR,
) -> None:
    reported_rows = _read_csv(dataset_dir / "reported_counts.csv")
    snapshot_rows = {
        row["row_id"].rsplit(":", 1)[-1]: row
        for row in reported_rows
        if row.get("row_id", "").startswith("snapshot:reported_counts:")
    }
    for metric, expected in contract["reported_counts"].items():
        row = snapshot_rows.get(metric)
        if not row:
            raise SnapshotContractError(f"reported_counts.csv lacks snapshot row for {metric}")
        if int(float(row["value"])) != int(expected["primary"]):
            raise SnapshotContractError(
                f"reported_counts.csv {metric}={row['value']} but contract has {expected['primary']}"
            )
        # The CSV stores manifest source_id verbatim (some carry a "-live"
        # suffix for live captures); the contract carries the canonical id
        # because the snapshot pipeline canonicalizes. The canonicalisation
        # lives in lovs.source_ids so this gate stays in sync with the
        # manifest-lookup rule in publication_clock_contract.
        if not source_ids_match(row.get("source_id"), expected.get("primary_source_id")):
            raise SnapshotContractError(
                f"reported_counts.csv {metric} source_id={row.get('source_id')!r} "
                f"but contract has {expected.get('primary_source_id')!r}"
            )

    timeline_rows = _read_csv(dataset_dir / "timeline.csv")
    _validate_package_inputs(dataset_dir)
    _validate_source_metric_rows("reported_counts.csv", "source:", reported_rows)
    _validate_source_metric_rows("timeline.csv", "timeline:", timeline_rows)
    _validate_country_scope_dataset_rows(contract, "reported_counts.csv", "source:", reported_rows)
    _validate_country_scope_dataset_rows(contract, "timeline.csv", "timeline:", timeline_rows)
    _validate_timeline_mirrors_reported_counts(reported_rows, timeline_rows)

    corridor_rows = _read_csv(dataset_dir / "corridors.csv")
    watch = contract["corridor_watchlist"]
    if len(corridor_rows) != watch["corridor_count"]:
        raise SnapshotContractError(
            f"corridors.csv has {len(corridor_rows)} rows but contract has {watch['corridor_count']}"
        )
    lower = [float(row["risk_adj_lower_50"]) * 100 for row in corridor_rows]
    upper = [float(row["risk_adj_upper_50"]) * 100 for row in corridor_rows]
    if [_pct(min(lower) / 100), _pct(max(lower) / 100)] != watch["adjusted_50_lower_range_pct"]:
        raise SnapshotContractError("corridors.csv lower 50% range disagrees with contract")
    if [_pct(min(upper) / 100), _pct(max(upper) / 100)] != watch["adjusted_50_upper_range_pct"]:
        raise SnapshotContractError("corridors.csv upper 50% range disagrees with contract")
    for row in corridor_rows:
        source = row.get("source", "")
        zone = contract["zone_attributed_counts"].get(source)
        if zone:
            expected_driver = f"zone-attributed confirmed count {zone['confirmed']}"
            if expected_driver not in row.get("drivers", ""):
                raise SnapshotContractError(
                    f"corridors.csv {source}->{row.get('target')} lacks {expected_driver!r}"
                )
        note = row.get("correction_note", "").lower()
        if "not a forecast" not in note or "not a forecast or response recommendation" not in note:
            raise SnapshotContractError(
                f"corridors.csv {source}->{row.get('target')} does not disclose watchlist limits"
            )

    claim_rows = _read_csv(dataset_dir / "public_claim_audit.csv")
    claim_by_id = {row.get("public_claim_id"): row for row in claim_rows}
    zone_claim = claim_by_id.get("BDBV-CLAIM-018")
    if zone_claim:
        legacy_text = " ".join(
            zone_claim.get(key, "")
            for key in ("claim", "value", "public_action", "public_note")
        ).lower()
        if "corridor" not in legacy_text or "zone-attributed" not in legacy_text:
            zone_claim = None
    if not zone_claim:
        for row in claim_rows:
            text = " ".join(
                row.get(key, "")
                for key in ("claim", "value", "public_action", "public_note")
            ).lower()
            if (
                "corridor" in text
                and "zone-attributed" in text
                and "not the current headline confirmed aggregate" in text
            ):
                zone_claim = row
                break
    if not zone_claim:
        raise SnapshotContractError(
            "public_claim_audit.csv lacks the zone-attributed corridor source-load claim"
        )
    zone_claim_text = " ".join(
        zone_claim.get(key, "")
        for key in ("claim", "value", "public_action", "public_note")
    ).lower()
    zone_partition = contract["confirmed_case_partition"]
    corridor_watchlist = contract["corridor_watchlist"]
    required_terms = {
        str(zone_partition["headline_confirmed_total"]),
        str(zone_partition["zone_attributed_confirmed_total"]),
        f"DRC national {zone_partition['drc_confirmed_total']}",
        f"{zone_partition['unallocated_confirmed_total']} DRC confirmed",
        "unallocated",
        "not the current headline confirmed aggregate",
        str(corridor_watchlist["corridor_count"]),
        "corridor",
    }
    for required_term in required_terms:
        if not narrative_fragment_present(zone_claim_text, required_term):
            raise SnapshotContractError(
                f"BDBV-CLAIM-018 does not preserve source-load partition term {required_term!r}"
            )

    gap_rows = _read_csv(dataset_dir / "corrections_gaps.csv")
    gaps_by_id = {row.get("gap_id"): row for row in gap_rows}
    exponent_gap = gaps_by_id.get("BDBV-CLAIM-005")
    if exponent_gap:
        legacy_gap_text = " ".join(
            exponent_gap.get(key, "")
            for key in ("status", "public_action", "note", "topic")
        ).lower()
        if "gravity" not in legacy_gap_text or "exponent" not in legacy_gap_text:
            exponent_gap = None
    if not exponent_gap:
        for row in gap_rows:
            text = " ".join(
                row.get(key, "")
                for key in ("status", "public_action", "note", "topic")
            ).lower()
            if "corridor" in text and "gravity" in text and "exponent" in text:
                exponent_gap = row
                break
    if not exponent_gap:
        raise SnapshotContractError(
            "corrections_gaps.csv lacks the corridor-gravity exponent limitation"
        )
    gap_text = " ".join(
        exponent_gap.get(key, "")
        for key in ("status", "public_action", "note", "topic")
    ).lower()
    for required in ("unsupported attribution", "not fitted", "heuristic"):
        if required not in gap_text:
            raise SnapshotContractError(
                f"corridor-gravity limitation does not disclose {required!r}"
            )

    # Plan A 2026-05-28: when the INSP per-zone surface is present in the
    # contract, the public dataset must carry the three new CSVs (spec §4.3).
    if "insp_per_zone_block" in contract:
        _validate_insp_per_zone_dataset_csvs(contract, dataset_dir)


def _validate_insp_per_zone_dataset_csvs(
    contract: dict[str, Any], dataset_dir: pathlib.Path
) -> None:
    """Plan A 2026-05-28: contract on the 3 new public CSVs (spec §4.3).

    `per-zone_snapshot.csv`: one row per LOVS zone with the 4 INSP metrics +
    INRB canonical Nom + `present_in_insp_classification` + `inrb_collapsed_from`.

    `reconciliation_residuals.csv`: one row per metric with national,
    sum-of-per-zone-attributed, and unallocated_residual.

    `attribution_lag_disclosure.csv`: one row per metric with timeliness and
    share_attributed_to_zones.
    """
    insp_block = contract["insp_per_zone_block"]
    per_zone_rows = _read_csv(dataset_dir / "per-zone_snapshot.csv")
    per_zone_by_zone = {row.get("lovs_zone_id", ""): row for row in per_zone_rows}
    expected_zones = set(insp_block["by_lovs_zone"])
    seen_zones = set(per_zone_by_zone) - {""}
    if seen_zones != expected_zones:
        raise SnapshotContractError(
            "per-zone_snapshot.csv zone set does not match contract: "
            f"missing={sorted(expected_zones - seen_zones)}, "
            f"extra={sorted(seen_zones - expected_zones)}"
        )
    for zone_id, expected in insp_block["by_lovs_zone"].items():
        row = per_zone_by_zone[zone_id]
        for metric in INSP_METRICS:
            csv_value = row.get(metric, "")
            try:
                csv_int = int(float(csv_value))
            except ValueError as exc:
                raise SnapshotContractError(
                    f"per-zone_snapshot.csv {zone_id}.{metric}={csv_value!r} not an int"
                ) from exc
            if csv_int != expected[metric]:
                raise SnapshotContractError(
                    f"per-zone_snapshot.csv {zone_id}.{metric}={csv_int} disagrees "
                    f"with contract {expected[metric]}"
                )

    residual_rows = _read_csv(dataset_dir / "reconciliation_residuals.csv")
    residual_by_metric = {row.get("metric", ""): row for row in residual_rows}
    for metric in INSP_METRICS:
        row = residual_by_metric.get(metric)
        if not row:
            raise SnapshotContractError(
                f"reconciliation_residuals.csv missing metric {metric!r}"
            )
        for field, value_source in (
            (
                "national_at_data_date",
                insp_block["national_at_data_date"][metric],
            ),
            (
                "unallocated_residual",
                insp_block["unallocated_residual"][metric],
            ),
        ):
            csv_value = row.get(field, "")
            try:
                csv_int = int(float(csv_value))
            except ValueError as exc:
                raise SnapshotContractError(
                    f"reconciliation_residuals.csv {metric}.{field}={csv_value!r} not an int"
                ) from exc
            if csv_int != value_source:
                raise SnapshotContractError(
                    f"reconciliation_residuals.csv {metric}.{field}={csv_int} "
                    f"disagrees with contract {value_source}"
                )

    if "attribution_lag_disclosure" in contract:
        lag_rows = _read_csv(dataset_dir / "attribution_lag_disclosure.csv")
        lag_by_metric = {row.get("metric", ""): row for row in lag_rows}
        for entry in contract["attribution_lag_disclosure"]["per_metric"]:
            metric = entry["metric"]
            row = lag_by_metric.get(metric)
            if not row:
                raise SnapshotContractError(
                    f"attribution_lag_disclosure.csv missing metric {metric!r}"
                )
            if row.get("timeliness") != entry["timeliness"]:
                raise SnapshotContractError(
                    f"attribution_lag_disclosure.csv {metric}.timeliness="
                    f"{row.get('timeliness')!r} disagrees with contract "
                    f"{entry['timeliness']!r}"
                )


def narrative_required_fragments_from_values(
    *,
    confirmed_headline: int,
    zone_confirmed: int,
    unallocated: int,
    source_zone_count: int,
    source_zone_label: str = "official source zones",
    corridor_count: int,
    lower_range_pct: tuple[float, float],
    upper_range_pct: tuple[float, float],
) -> list[str]:
    return [
        f"{confirmed_headline} confirmed cases",
        f"{zone_confirmed} confirmed cases",
        f"{unallocated} confirmed cases",
        "officially zone-attributed",
        "source-attribution lag",
        "unallocated",
        f"{source_zone_count} {source_zone_label}",
        f"{corridor_count}-corridor watchlist",
        f"{lower_range_pct[0]:.1f}-{lower_range_pct[1]:.1f}% lower",
        f"{upper_range_pct[0]:.1f}-{upper_range_pct[1]:.1f}% upper",
    ]


def _source_zone_label(source_ids: list[str]) -> str:
    if source_ids and all(
        source_id.startswith("drc-moh-epidemie-dashboard") for source_id in source_ids
    ):
        return "DRC MoH source zones"
    if source_ids and all(source_id.startswith("afro-sitrep") for source_id in source_ids):
        return "WHO AFRO source zones"
    if source_ids and all(source_id.startswith("inrb-umie") for source_id in source_ids):
        return "INSP per-zone source zones"
    return "official source zones"


def _read_csv(path: pathlib.Path) -> list[dict[str, str]]:
    if not path.exists():
        raise SnapshotContractError(f"{path} is missing")
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _pct(value: float) -> float:
    return round(float(value) * 100.0, 1)


def _required_int(row: dict[str, Any], key: str, path: str) -> int:
    value = row.get(key)
    if not isinstance(value, int):
        raise SnapshotContractError(f"{path}.{key} must be an int, got {value!r}")
    return value


def _optional_int(row: dict[str, Any], key: str) -> int | None:
    value = row.get(key)
    if value is None:
        return None
    if not isinstance(value, int):
        raise SnapshotContractError(f"{key} must be an int when present, got {value!r}")
    return value


def _required_number(row: dict[str, Any], key: str, path: str) -> float:
    value = row.get(key)
    if not isinstance(value, (int, float)):
        raise SnapshotContractError(f"{path}.{key} must be numeric, got {value!r}")
    return float(value)


def _required_str(row: dict[str, Any], key: str, path: str) -> str:
    value = row.get(key)
    if not isinstance(value, str) or not value.strip():
        raise SnapshotContractError(f"{path}.{key} must be a non-empty string")
    return value


def _range_pair(row: dict[str, Any], key: str) -> tuple[float, float]:
    value = row.get(key)
    if (
        not isinstance(value, list)
        or len(value) != 2
        or not all(isinstance(v, (int, float)) for v in value)
        or value[0] > value[1]
    ):
        raise SnapshotContractError(f"{key} must be a numeric [min, max] pair")
    return float(value[0]), float(value[1])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=pathlib.Path, default=DEFAULT_SNAPSHOT_PATH)
    parser.add_argument("--contract", type=pathlib.Path, default=DEFAULT_CONTRACT_PATH)
    parser.add_argument("--dataset-dir", type=pathlib.Path, default=DEFAULT_DATASET_DIR)
    parser.add_argument("--write", action="store_true", help="Write the generated contract JSON.")
    parser.add_argument("--check-text", action="store_true", help="Validate README, NUMBERS_AUDIT, and brief narrative.")
    parser.add_argument("--check-dataset", action="store_true", help="Validate public dataset CSVs against the contract.")
    args = parser.parse_args(argv)

    snapshot = load_json(args.snapshot)
    contract = build_contract(snapshot)
    if args.write:
        args.contract.write_text(json.dumps(contract, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print(f"snapshot_contract={args.contract}")
    elif args.contract.exists():
        validate_snapshot(snapshot, load_json(args.contract))
    else:
        validate_snapshot(snapshot)

    if args.check_text:
        validate_text_artifacts(contract)
    if args.check_dataset:
        validate_dataset_exports(contract, args.dataset_dir)
    print("snapshot contract ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

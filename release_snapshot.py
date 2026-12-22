#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Release orchestrator for a LOVS outbreak snapshot.

Runs the full snapshot pipeline end to end, proves it is byte-deterministic,
surfaces the pre-commitment-critical facts for human review, and (only behind an
explicit go-ahead) commits the regenerated public artifacts.

Usage
-----
  python3 release_snapshot.py                     # --check (default): regenerate + verify, no commit
  python3 release_snapshot.py --as-of 2026-05-20  # also assert the built snapshot date
  python3 release_snapshot.py --with-website       # also check website bundle parity
  python3 release_snapshot.py --with-website --website-root /path/to/apps/site
  python3 release_snapshot.py --commit             # check, show review gate, confirm, commit
  python3 release_snapshot.py --commit --yes       # non-interactive confirm (CI)

Pipeline stages (in order)
  1. refresh_pipeline.py             -> data/live-bdbv-2026-output.json
  2. make_brief.py --require-pdf     -> brief/brief.html, brief/visuals/*, deliverables/brief.pdf
  3. export_public_health_dataset.py -> deliverables/public-health-dataset/*
  4. tools/run_tests.py (every test file, several at a time)

Brief PDF gate: straight after the stages, before the test suite, the PDF's own page 1
must print this snapshot's date and headline (lovs/brief_pdf.py), so a stale or missing
PDF stops the check in seconds.

Byte-determinism: every generated artifact, including deliverables/brief.pdf,
must be identical when the generators run twice. This proves the shipped
deliverables are exactly what the pipeline produces, with no hand drift.

Human-review gate: --commit prints the snapshot date, reconciled counts, the
carried-forward calibration points, and the resolution date, then requires the
operator to type "release" (or pass --yes) before anything is committed. This is
the pre-commitment checkpoint: once a snapshot is released it is immutable, so a
later correction must become a new dated snapshot, not an edit of this one.

Stdlib only, except the brief PDF gate, which reads the PDF with pypdf
(``requirements.txt``).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import time
import zipfile
from datetime import date, datetime, timedelta, timezone

from lovs import brief_pdf
from lovs import cdc_date_fidelity
from lovs import cross_surface_parity
from lovs import model_tournament
from lovs import process_health
from lovs import publication_clock_contract
from lovs import public_repo_hygiene
from lovs import semantic_freshness_gate
from lovs import source_dates
from lovs import consistency_gate
from lovs import sitrep_promotion_gate
from lovs import sitrep_promotions
from lovs import website_bundle_parity


REPO_ROOT = pathlib.Path(__file__).parent.resolve()
PY = sys.executable
OUT_PATH = REPO_ROOT / "data" / "live-bdbv-2026-output.json"
README_PATH = REPO_ROOT / "README.md"
CALIBRATION_STATUS_PATH = REPO_ROOT / "data" / "public_calibration_status.json"

# README phrases of the form "<DD Month YYYY> snapshot"; each must name the built as_of.
_README_SNAPSHOT_PHRASE = re.compile(r"(\d{1,2}\s+[A-Z][a-z]+\s+\d{4})\s+snapshot\b")
_MONTH_NAMES = (
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)


def _format_snapshot_date(as_of: str) -> str:
    """Format a YYYY-MM-DD as_of as the README's 'DD Month YYYY' form (no leading zero).

    Uses an explicit English month table rather than strftime('%B') so the gate is
    locale-independent (a future setlocale must not change the formatted month).
    """
    dt = datetime.strptime(as_of[:10], "%Y-%m-%d")
    return f"{dt.day} {_MONTH_NAMES[dt.month - 1]} {dt.year}"


def find_stale_readme_snapshot_dates(readme_text: str, as_of: str) -> list[str]:
    """Return README '<date> snapshot' phrases whose date is not the built as_of."""
    expected = _format_snapshot_date(as_of)
    return [
        match.group(1)
        for match in _README_SNAPSHOT_PHRASE.finditer(readme_text)
        if match.group(1) != expected
    ]


def _needle(*parts: str) -> str:
    return "".join(parts)

# Generated artifacts that MUST be byte-deterministic across runs. brief.pdf is
# included now that make_brief.py normalizes Chrome's embedded render timestamp.
DETERMINISTIC_GLOBS = (
    "data/live-bdbv-2026-output.json",
    "data/spillover-analysis.json",
    "data/detection-reach.json",
    "data/snapshot_contract.json",
    "brief/brief.html",
    "brief/visuals/*.svg",
    "deliverables/brief.pdf",
    "deliverables/public-health-dataset/*",
)

PIPELINE_STAGES = (
    ("refresh pipeline", [PY, "refresh_pipeline.py"]),
    ("sanitize public export source", [PY, "-m", "lovs.public_exports", "--sanitize-source"]),
    ("write public artifacts", [PY, "-m", "lovs.public_exports"]),
    ("refresh local aggregate example", [PY, "tools/refresh_local_aggregate_example.py"]),
    ("write snapshot contract", [PY, "-m", "lovs.snapshot_contract", "--write"]),
    ("write spillover analysis", [PY, "lovs_spillover_backprojection.py",
                                  "--snapshot", "data/live-bdbv-2026-output.json",
                                  "--emit", "data/spillover-analysis.json"]),
    ("write detection-reach indicators", [PY, "-m", "lovs.detection_reach", "--write"]),
    ("render brief", [PY, "make_brief.py", "--require-pdf"]),
    (
        "export dataset",
        [PY, "export_public_health_dataset.py",
         "--output-dir", "deliverables/public-health-dataset"],
    ),
    ("finalize public release manifest", [PY, "-m", "lovs.public_exports"]),
)

# Public artifacts staged by --commit. Raw archive bytes and the private store
# (data/bundibugyo-2026/private/) are never auto-staged. Bytes whose license
# allows redistribution are committed by hand at raw/<sha256> under a
# public_bytes manifest entry. The public-tree tests refuse anything else there,
# any path under private/ and, under any name, restricted bytes the manifest
# records, but they run before --commit stages, so read the staged list before
# pushing.
PUBLIC_RELEASE_PATHS = (
    ".gitignore",
    "README.md",
    "CITATIONS.md",
    "NUMBERS_AUDIT.md",
    "PIPELINE.md",
    "refresh_pipeline.py",
    "daily_snapshot_prep.py",
    "make_brief.py",
    "export_public_health_dataset.py",
    "snapshot_preflight.py",
    "source_ingest.py",
    "sitrep_promotion_extract.py",
    "release_snapshot.py",
    "lovs_spillover_backprojection.py",
    "tools/bdbv_daily_prep_cron.sh",
    "tools/refresh_local_aggregate_example.py",
    "lovs",
    "tests",
    "data/live-bdbv-2026-output.json",
    "data/spillover-analysis.json",
    "data/detection-reach.json",
    "data/snapshot_contract.json",
    "data/release_manifest.json",
    "data/calibration-ledger.json",
    "data/pcr_ascertainment_parallel_scoring.json",
    "data/bundibugyo-2026/manifest.json",
    "data/external_sources/source_registry.json",
    "data/sitrep_promotions",
    "data/lovs_zone_alias_bridge.json",
    "data/public_blindspots.json",
    "data/public_calibration_status.json",
    "data/public_export_source.json",
    "data/public_nowcast_status.json",
    "data/public_snapshot.json",
    "data/public_source_conflicts.json",
    "data/public_zone_counts_2026-05-29.csv",
    "data/zones.json",
    "data/natural_earth_outlines.json",
    "data/evidence-chains.json",
    "examples/local_aggregate_input.example.json",
    "brief/brief.html",
    "brief/visuals",
    "deliverables/brief.pdf",
    "deliverables/public-health-dataset",
)
FORCE_ADD_PUBLIC_RELEASE_PATHS = (
    "data/external_sources/source_registry.json",
    "deliverables/public-health-dataset",
)

# Website assets the live site serves, paired with their repo source. The
# website bundle gate proves the snapshot JSON plus these public assets match
# the regenerated canonical LOVS release bundle.
def _default_website_public() -> pathlib.Path:
    """Return the website public mirror used by release gates.

    Worktree-based release prep should not be forced through the founder's
    default checkout. Keep the historical sibling checkout as the fallback, but
    allow the release runner to target the intended website worktree explicitly.
    """
    explicit_public = os.environ.get("BDBV_WEBSITE_PUBLIC")
    if explicit_public:
        return pathlib.Path(explicit_public).expanduser().resolve()
    explicit_root = os.environ.get("BDBV_WEBSITE_ROOT")
    if explicit_root:
        return (
            pathlib.Path(explicit_root).expanduser().resolve()
            / "public"
            / "bdbv-2026"
        )
    return (
        REPO_ROOT.parent.parent
        / "website"
        / "arcede-site"
        / "apps"
        / "site"
        / "public"
        / "bdbv-2026"
    ).resolve()


DEFAULT_WEBSITE_PUBLIC = _default_website_public()
DEFAULT_WEBSITE_ROOT = DEFAULT_WEBSITE_PUBLIC.parent.parent
WEBSITE_ASSETS = (
    ("brief/visuals/ascertainment_band_per_zone.svg", "visuals/ascertainment_band_per_zone.svg"),
    ("brief/visuals/corridor_risk.svg", "visuals/corridor_risk.svg"),
    ("brief/visuals/detection_depth.svg", "visuals/detection_depth.svg"),
    ("brief/visuals/per_zone_snapshot.svg", "visuals/per_zone_snapshot.svg"),
    ("brief/visuals/pre_registration_timeline.svg", "visuals/pre_registration_timeline.svg"),
    ("brief/visuals/visibility_gap.svg", "visuals/visibility_gap.svg"),
    ("deliverables/brief.pdf", "brief.pdf"),
    ("deliverables/public-health-dataset/lovs-public-health-dataset.xlsx", "lovs-public-health-dataset.xlsx"),
    ("deliverables/public-health-dataset/lovs-public-health-dataset.schema.json", "lovs-public-health-dataset.schema.json"),
    ("deliverables/public-health-dataset/lovs-public-health-dataset.manifest.json", "lovs-public-health-dataset.manifest.json"),
)

PUBLIC_TEXT_ARTIFACTS = (
    "README.md",
    "NUMBERS_AUDIT.md",
    "CITATIONS.md",
    "brief/brief.html",
    "data/live-bdbv-2026-output.json",
    "data/detection-reach.json",
    "data/snapshot_contract.json",
    "data/evidence-chains.json",
    "data/external_sources/*.json",
    "data/external_sources/README.md",
    "deliverables/public-health-dataset/*.csv",
    "deliverables/public-health-dataset/*.json",
    "deliverables/public-health-dataset/*.xlsx",
    "deliverables/brief.pdf",
)
INTERNAL_LEAK_NEEDLES = (
    _needle("Clau", "de"),
    _needle("Anth", "ropic"),
    _needle("Co", "dex"),
    _needle(".co", "dex"),
    str(pathlib.Path.home()),
    _needle("agent_", "workspace"),
    _needle("read_", "handoffs"),
    _needle("runtime", ".env"),
)
# Lab-boundary needles for DIIS Report 2026:07. The report's licence allows private
# study only, so the map-derived roadblock layers (digitized and reconstructed
# points, per-zone counts) stay in a gitignored lab folder outside this repository
# and never ship; the report's text facts may be cited. These tokens name that
# folder, the report PDF, its download host and the layers' file stems and columns.
# They mirror LAB_SOURCE_NEEDLES in the evidence MCP (src/public/redact.ts), split
# with _needle so this file does not match itself. The landing host www.diis.dk
# stays allowed, so a citation of the report's landing page passes.
LAB_SOURCE_NEEDLES = tuple(
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        # The roadblock lab folder, the report PDF's filename and its download host.
        r"roadblock[-_]circulation",
        r"roadblock[-_]heterarchy[-_]diis",
        r"pure\.diis\.dk",
        # Lab file stems and column tokens that only the map-derived layers carry.
        r"digitized_fig\d",
        _needle("reconstructed", "_barriers"),
        _needle("barriers", "_per_zone"),
        _needle("_expected", r"_mc\b"),
        _needle("under_legend", "_faint"),
        _needle("best_lower", "_bound"),
        # Georeferencing and join columns, and the stems of the other lab tables.
        "|".join(_needle(*parts) for parts in (
            ("_geo", "ref"), ("loo_rms", "_km"), ("km_per", "_px"),
            ("rms_residual", "_km"), ("n_control", "_points"), ("control_points", "_all"),
        )),
        "|".join(_needle(*parts) for parts in (
            ("crossing", "_ids"), ("source_page", "_printed"), ("bdbv", "_relevance"),
            ("in_lovs", "_universe"), ("frame", "_coverage"), ("legend", "_coverage"),
        )),
        "|".join(_needle(*parts) for parts in (
            ("annex2_armed", "_groups"), ("actor_presence_share", "_2017_2025"),
            ("actor_presence_by", "_road_type"), ("crosscheck", "_summary"), ("qa_fig", r"\d"),
        )),
        # A direct report download on the landing host.
        r"diis\.dk/\S*\.pdf",
    )
)
# Snapshot-readiness cadence. A new snapshot is due only when the manifest holds
# data dated after the last snapshot AND that reporting day is complete: the
# outbreak-local clock (Ituri Province, eastern DRC, CAT = UTC+2) has passed the
# evening hour, so the day's figures are no longer being revised.
MANIFEST_PATH = REPO_ROOT / "data" / "bundibugyo-2026" / "manifest.json"
OUTBREAK_UTC_OFFSET_HOURS = 2
EVENING_HOUR_LOCAL = 18


# Free space the release check needs on the volume that holds the repository.
# Basis, measured on the 2026-11-12 check (sampled every four seconds): the two
# pipeline passes rewrite about 20 MiB of generated outputs in place, the working
# tree grows by about 2 MiB, and temporary files (the dataset exports the tests
# write, the brief render) peak near 150 MiB. That is under 0.2 GiB in all; 1 GiB
# leaves a fivefold margin. The temporary files land on this volume when TMPDIR
# points there, as it does under the storage guard, which keeps its own floor.
RELEASE_CHECK_REQUIRED_FREE_BYTES = 1 * 1024**3


def _format_gib(size_bytes: int) -> str:
    return f"{size_bytes / 1024**3:.1f} GiB"


def free_space_preflight(
    path: pathlib.Path = REPO_ROOT,
    required_bytes: int = RELEASE_CHECK_REQUIRED_FREE_BYTES,
    disk_usage=shutil.disk_usage,
) -> tuple[bool, str]:
    """Compare free space on the repository's volume with what the check writes."""
    free = disk_usage(path).free
    if free < required_bytes:
        return False, (
            f"free space on the volume holding {path} is {_format_gib(free)}; the release check "
            f"needs {_format_gib(required_bytes)}. Free space on that volume and run the check again."
        )
    return True, (
        f"Free space on the volume holding {path}: {_format_gib(free)} "
        f"(the release check needs {_format_gib(required_bytes)})"
    )


# The model-tournament section is stamped with the UTC day the pipeline ran on, and
# the release gate requires that stamp to equal the UTC day of the check. A check
# that starts late in the UTC day can finish, or be committed, after 00:00Z, and
# every stamped artifact must then be regenerated. A full check takes about ten
# minutes and a release usually needs more than one, hence the three-hour margin.
UTC_DAY_WARNING_HOURS = 3


def utc_day_stamp_lines(now_utc: datetime) -> list[str]:
    """The same-UTC-day stamp this run will carry and the hours left before it rolls."""
    now_utc = now_utc.astimezone(timezone.utc)
    day = now_utc.date()
    next_day = day + timedelta(days=1)
    midnight = datetime(next_day.year, next_day.month, next_day.day, tzinfo=timezone.utc)
    hours_left = (midnight - now_utc).total_seconds() / 3600
    lines = [
        f"UTC day stamp for this run: {day.isoformat()} "
        f"({hours_left:.1f} hours left in the UTC day; now {now_utc:%H:%M}Z)"
    ]
    if hours_left < UTC_DAY_WARNING_HOURS:
        lines.append(
            f"[WARN] under {UTC_DAY_WARNING_HOURS} hours remain in the UTC day. A check or commit that "
            f"finishes after 00:00Z is refused against the {next_day.isoformat()} stamp, and the artifacts "
            f"stamped {day.isoformat()} must be regenerated."
        )
    return lines


def _run(label: str, cmd: list[str]) -> bool:
    """Run a subprocess in the repo root; print a short failure tail on error."""
    result = subprocess.run(cmd, cwd=REPO_ROOT, text=True, capture_output=True)
    if result.returncode != 0:
        sys.stderr.write(f"\n[FAIL] {label} (exit {result.returncode})\n")
        tail = (result.stdout or "") + (result.stderr or "")
        sys.stderr.write("\n".join(tail.splitlines()[-25:]) + "\n")
        return False
    return True


def _hash_artifacts() -> dict[str, str]:
    digests: dict[str, str] = {}
    for pattern in DETERMINISTIC_GLOBS:
        for path in sorted(REPO_ROOT.glob(pattern)):
            if path.is_file():
                rel = str(path.relative_to(REPO_ROOT))
                digests[rel] = hashlib.sha256(path.read_bytes()).hexdigest()
    return digests


def run_pipeline(refresh_extra_args: tuple[str, ...] = ()) -> bool:
    """Run every pipeline stage. ``refresh_extra_args`` is appended to the
    refresh_pipeline.py invocation (e.g. ``--as-of 2026-05-29`` to emit a
    carried-forward snapshot for a later cycle).
    """
    for label, cmd in PIPELINE_STAGES:
        full_cmd = list(cmd)
        if label == "refresh pipeline" and refresh_extra_args:
            full_cmd = full_cmd + list(refresh_extra_args)
        print(f"  - {label} ...", end="", flush=True)
        started = time.monotonic()
        if not _run(label, full_cmd):
            return False
        print(f" {time.monotonic() - started:.1f} s", flush=True)
    return True


def check_brief_pdf() -> bool:
    """The brief PDF gate: deliverables/brief.pdf must be this snapshot's brief.

    Its page 1 must print the snapshot date and the headline (DRC, Uganda and
    DRC + Uganda confirmed cases, confirmed deaths) of data/live-bdbv-2026-output.json
    and data/snapshot_contract.json. Runs straight after the pipeline stages so a
    stale or missing PDF stops the check before the test suite.
    """
    started = time.monotonic()
    problems, expected = brief_pdf.release_problems(
        REPO_ROOT / "deliverables" / "brief.pdf",
        OUT_PATH,
        REPO_ROOT / "data" / "snapshot_contract.json",
    )
    if problems:
        sys.stderr.write("[FAIL] brief PDF gate (deliverables/brief.pdf against the snapshot):\n")
        for problem in problems:
            sys.stderr.write(f"    {problem}\n")
        return False
    print(
        f"  brief PDF gate OK: page 1 prints {expected.as_of}, DRC {expected.drc_confirmed}, "
        f"Uganda {expected.uganda_confirmed}, DRC + Uganda {expected.total_confirmed}, "
        f"confirmed deaths {expected.confirmed_deaths} ({time.monotonic() - started:.1f} s)",
        flush=True,
    )
    return True


# unittest names each failing test once, as "FAIL: test_x (module.Class.test_x)" or
# "ERROR: ...", and closes with "FAILED (failures=N, errors=M)".
# A subtest appends its parameters after the id, and each one counts separately.
_UNITTEST_RESULT_HEADER = re.compile(r"^(FAIL|ERROR): (?:\S+ \(([^)]+)\)(.*)|(.+))$", re.MULTILINE)
_UNITTEST_FAILED_COUNT = re.compile(r"\b(failures|errors)=(\d+)")


def summarize_unittest_failures(output: str) -> dict:
    """Every failing and erroring test id in a unittest run, with the suite's own counts.

    ``complete`` is false when the ids found do not add up to the counts the suite
    printed, so a truncated or reshaped log is never read as the whole list.
    """
    found: dict[str, list[str]] = {"FAIL": [], "ERROR": []}
    for kind, qualified, subtest, unparsed in _UNITTEST_RESULT_HEADER.findall(output):
        found[kind].append(f"{qualified}{subtest}" if qualified else unparsed)
    reported = {"failures": 0, "errors": 0}
    for line in output.splitlines():  # one summary for each test file that failed
        if line.startswith("FAILED ("):
            for key, value in _UNITTEST_FAILED_COUNT.findall(line):
                reported[key] += int(value)
    return {
        "failures": found["FAIL"],
        "errors": found["ERROR"],
        "reported": reported,
        "complete": len(found["FAIL"]) == reported["failures"] and len(found["ERROR"]) == reported["errors"],
    }


def failing_test_report(output: str) -> list[str]:
    """Lines naming every failing and erroring test; empty when the run was clean."""
    summary = summarize_unittest_failures(output)
    failures, errors = summary["failures"], summary["errors"]
    if not failures and not errors and summary["complete"]:
        return []
    header = f"{len(failures)} failing, {len(errors)} erroring test(s):"
    if not summary["complete"]:
        header += (
            f" the suite reported {summary['reported']['failures']} failures and "
            f"{summary['reported']['errors']} errors, so this list is incomplete"
        )
    return [header, *(f"    FAIL  {test_id}" for test_id in failures), *(f"    ERROR {test_id}" for test_id in errors)]


def run_tests() -> bool:
    print("  - tests ...", flush=True)
    result = subprocess.run(
        [PY, "tools/run_tests.py"], cwd=REPO_ROOT, text=True, capture_output=True
    )
    if result.returncode == 0:
        print(f"    {result.stdout.strip().splitlines()[-1]}", flush=True)
        return True
    output = (result.stdout or "") + (result.stderr or "")
    sys.stderr.write(f"\n[FAIL] tests (exit {result.returncode})\n")
    sys.stderr.write("\n".join(output.splitlines()[-25:]) + "\n")
    report = failing_test_report(output)
    if report:
        sys.stderr.write("\n" + "\n".join(report) + "\n")
    return False


def _artifact_text_chunks(path: pathlib.Path) -> list[str]:
    if path.suffix == ".xlsx":
        chunks: list[str] = []
        with zipfile.ZipFile(path) as workbook:
            for name in workbook.namelist():
                if name.endswith((".xml", ".rels")):
                    chunks.append(workbook.read(name).decode("utf-8", "ignore"))
        return chunks
    return [path.read_bytes().decode("utf-8", "ignore")]


def scan_public_artifacts_for_leaks() -> list[str]:
    """Return public artifact leak findings; empty means the hard scan is clean."""
    findings: list[str] = []
    paths: list[pathlib.Path] = []
    for pattern in PUBLIC_TEXT_ARTIFACTS:
        paths.extend(path for path in sorted(REPO_ROOT.glob(pattern)) if path.is_file())
    for path in paths:
        rel = path.relative_to(REPO_ROOT)
        for chunk in _artifact_text_chunks(path):
            for needle in INTERNAL_LEAK_NEEDLES:
                if needle in chunk:
                    findings.append(f"{rel}: contains {needle!r}")
            findings.extend(f"{rel}: contains lab marker {token!r}" for token in find_lab_markers(chunk))
    return sorted(set(findings) | set(scan_tracked_files_for_lab_markers()))


def find_lab_markers(text: str) -> list[str]:
    """Return the DIIS lab-layer markers in ``text``; empty means clean."""
    return [match.group(0) for needle in LAB_SOURCE_NEEDLES if (match := needle.search(text))]


def scan_tracked_files_for_lab_markers() -> list[str]:
    """Scan every tracked text file, not only the release artifacts, for lab markers.

    A lab layer copied by hand would most likely land under data/ as a CSV, JSON
    or GeoJSON file that no release artifact pattern names.
    """
    findings: list[str] = []
    for path in public_repo_hygiene._tracked_files():
        if not path.is_file():
            continue
        text = path.read_bytes().decode("utf-8", "ignore")
        rel = path.relative_to(REPO_ROOT)
        findings.extend(f"{rel}: contains lab marker {token!r}" for token in find_lab_markers(text))
    return findings


def scan_website_source_for_release_hazards(
    website_root: pathlib.Path = DEFAULT_WEBSITE_ROOT,
) -> list[str]:
    """Return website-source hazards that can desync the release surface.

    The website may still copy brief.pdf for direct URLs, but the sidebar and
    page chrome should not promote it while the workbook is the canonical public
    appendix. This catches reintroduced PDF download links in source before a
    daily snapshot goes live.
    """
    app_root = website_root / "app" / "bdbv-2026"
    if not app_root.exists():
        return []
    findings: list[str] = []
    for path in sorted(app_root.rglob("*")):
        if path.suffix not in {".ts", ".tsx"} or not path.is_file():
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        if "brief.pdf" in text and ("href=" in text or "BRIEF_URL" in text or "PDF_URL" in text):
            findings.append(f"{path.relative_to(website_root)}: links or promotes brief.pdf")
    return findings


def _manifest_validity() -> dict:
    """Map canonical source_id -> count-eligibility status from the manifest.

    Used by the reconciliation-invariant guard to tell a valid primary from a
    source_review source. A source may keep health-zone table semantics under
    review while still exposing national headline counts that are explicitly
    reviewed for model use; INRB/INSP/UMIE May-27 is that edge case. Indexed by
    the suffix-stripped (canonical) id so it matches the ids the reconciler
    writes into reported_counts.
    """
    manifest_path = REPO_ROOT / "data" / "bundibugyo-2026" / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    out: dict[str, str | None] = {}
    for entry in manifest.get("entries", []):
        source_id = str(entry.get("source_id", ""))
        canonical = source_id[:-5] if source_id.endswith("-live") else source_id
        normalized = entry.get("normalized_content", {})
        out[canonical] = {
            "table_semantics_status": normalized.get("table_semantics_status"),
            "headline_count_status": normalized.get("headline_count_status"),
        }
    return out


def check_reconciliation_invariants(summary: dict) -> list[str]:
    """Enforce the higher-of-valid-primaries reconciliation doctrine structurally.

    The doctrine is otherwise carried only in prose and code comments, which no
    gate keys off; this is the structural seam for the multi-primary,
    data-latency, irregular-cadence edges the snapshot reconciles. For each
    reported_counts metric it asserts:

      - the promoted primary lies within its reconciled [min, max] band;
      - the promoted primary equals the band maximum, so the endpoint is the
        ceiling of the reconciled band and never a lower in-band figure;
      - the primary source is a VALID primary, not a source_review source; a
        higher source_review figure must be held as a dated conflict anchor, not
        promoted (this is the exact defect that once shipped 179 over 177);
      - the primary source does not also appear in its own conflict trail;
      - the conflict trail is preserved (non-empty) so demoted and lower figures
        stay auditable.

    Returns a list of human-readable violations; empty means the snapshot is
    clean.
    """
    validity = _manifest_validity()
    problems: list[str] = []
    # Stock metrics are point-in-time operational censuses that legitimately
    # rise and fall day to day; the higher-of-valid-primaries CEILING applies
    # only to cumulative incidence (confirmed/probable/recovered), where the
    # latest valid figure is necessarily the highest. suspected_in_isolation is
    # the daily isolation-ward census and can decrease (193 on SitRep24 -> 184
    # on SitRep25); its promoted endpoint is the latest reading, not the
    # recent-window maximum. It can also be absent for several editions and then
    # return as a fresh point-prevalence reading, so an empty conflict trail is
    # acceptable for stock metrics when there is no demoted cumulative endpoint
    # to preserve. The remaining doctrine checks still apply.
    stock_metrics = {"suspected_in_isolation"}
    reported = summary.get("reported_counts", {})
    if not reported:
        return ["reported_counts missing from snapshot summary"]
    for metric, rc in reported.items():
        primary = rc.get("primary")
        low, high = rc.get("min"), rc.get("max")
        primary_source_id = str(rc.get("primary_source_id", ""))
        trail = rc.get("conflicting_source_ids", []) or []
        if primary is None or low is None or high is None:
            problems.append(f"{metric}: incomplete reconciled band (min/max/primary)")
            continue
        if not (low <= primary <= high):
            problems.append(f"{metric}: primary {primary} outside reconciled band [{low}, {high}]")
        if metric not in stock_metrics and primary != high:
            problems.append(
                f"{metric}: primary {primary} is not the band ceiling {high}; "
                "higher-of-valid-primaries requires the endpoint to be the highest in-band figure"
            )
        if primary_source_id and primary_source_id in trail:
            problems.append(
                f"{metric}: primary source {primary_source_id} also appears in its own conflict trail"
            )
        if not trail and metric not in stock_metrics:
            problems.append(f"{metric}: empty conflict trail; demoted and lower figures must stay auditable")
        primary_status = validity.get(primary_source_id) or {}
        table_status = primary_status.get("table_semantics_status")
        headline_status = primary_status.get("headline_count_status")
        if (
            table_status == "source_review"
            and headline_status != "national_counts_promoted_health_zones_source_review"
        ):
            problems.append(
                f"{metric}: primary source {primary_source_id} is source_review; a source_review "
                "figure must be held as a dated conflict anchor, never promoted to the endpoint"
            )
    return problems


def _tournament_mismatch_path(actual: object, expected: object, path: str) -> str | None:
    """Name the first differing field without dumping a public status payload."""
    if type(actual) is not type(expected):
        return path
    if isinstance(expected, dict):
        for key in sorted(actual.keys() | expected.keys()):
            child = f"{path}.{key}"
            if key not in actual or key not in expected:
                return child
            mismatch = _tournament_mismatch_path(actual[key], expected[key], child)
            if mismatch:
                return mismatch
        return None
    if isinstance(expected, list):
        if len(actual) != len(expected):
            return f"{path}.length"
        for index, (actual_item, expected_item) in enumerate(zip(actual, expected)):
            mismatch = _tournament_mismatch_path(actual_item, expected_item, f"{path}[{index}]")
            if mismatch:
                return mismatch
        return None
    return path if actual != expected else None


def _tournament_diagnostics(section: dict) -> list[str]:
    rows = section.get("diagnostics")
    if rows is None:
        return ["no diagnostic recorded"]
    if not isinstance(rows, list):
        return ["diagnostics are malformed"]
    messages = [
        f"diagnostic {row.get('code')}: {row.get('message')}"
        for row in rows if isinstance(row, dict)
    ]
    return messages or ["no diagnostic recorded"]


def check_frozen_round_history(
    rounds_dir: pathlib.Path, repo_root: pathlib.Path = REPO_ROOT
) -> list[str]:
    """Require every historically committed round to retain its first bytes."""
    def git(*args: str) -> str:
        return subprocess.run(
            ["git", *args], cwd=repo_root, capture_output=True,
            text=True, check=True, timeout=20,
            env={**os.environ, "GIT_NO_REPLACE_OBJECTS": "1"},
        ).stdout.strip()

    try:
        relative_dir = rounds_dir.relative_to(repo_root)
        if git("for-each-ref", "--format=%(refname)", "refs/replace"):
            return ["local Git replacement references cannot verify tournament source or history"]
        grafts = pathlib.Path(git("rev-parse", "--git-path", "info/grafts"))
        if not grafts.is_absolute():
            grafts = repo_root / grafts
        if grafts.is_file() and grafts.read_bytes().strip():
            return ["local Git grafts cannot be used to verify frozen tournament history"]
        if git("rev-parse", "--is-shallow-repository") != "false":
            return ["full Git history is required to verify frozen tournament rounds"]
        history = git(
            "log", "-m", "--diff-filter=A",
            "--format=commit:%H", "--name-only", "HEAD", "--", str(relative_dir),
        )
        commit = ""
        anchored_paths: set[str] = set()
        for line in history.splitlines():
            if line.startswith("commit:"):
                commit = line.removeprefix("commit:")
            elif line.endswith(".json") and commit:
                anchored_paths.add(line)
                path = repo_root / line
                if not path.is_file() or path.is_symlink():
                    return [f"historically frozen tournament round is missing: {line}"]
                committed = subprocess.run(
                    ["git", "show", f"{commit}:{line}"], cwd=repo_root,
                    capture_output=True, check=True, timeout=20,
                    env={**os.environ, "GIT_NO_REPLACE_OBJECTS": "1"},
                ).stdout
                if path.read_bytes() != committed:
                    return [f"historically frozen tournament round has changed: {line}"]
        if not anchored_paths:
            return ["no committed frozen-round history found in full Git history"]
        current_paths = {
            str(path.relative_to(repo_root)) for path in rounds_dir.glob("*.json")
        }
        uncommitted_paths = current_paths - anchored_paths
        if uncommitted_paths:
            return [
                "frozen tournament round has no committed history: "
                + ", ".join(sorted(uncommitted_paths))
            ]
    except (OSError, ValueError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        return [f"cannot verify frozen tournament Git history ({type(exc).__name__})"]
    return []


def check_model_tournament_status(
    summary: dict,
    rounds_dir: pathlib.Path = model_tournament.ROUNDS_DIR,
    release_day: date | None = None,
) -> list[str]:
    """Require the generated tournament section to match its canonical projection."""
    section = summary.get("model_tournament")
    if not isinstance(section, dict):
        return ["model_tournament section is missing or malformed"]
    value = section.get("evaluated_as_of")
    try:
        if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            raise ValueError("expected YYYY-MM-DD")
        evaluated = date.fromisoformat(value)
    except ValueError as exc:
        return [f"model_tournament.evaluated_as_of is unreadable ({exc})"]
    if release_day is not None and evaluated != release_day:
        return [
            f"model_tournament.evaluated_as_of is {value}, but release UTC day is {release_day.isoformat()}"
        ]
    if not rounds_dir.is_dir():
        return [f"model-tournament rounds directory is missing: {rounds_dir}"]
    # Round 001 is already frozen. The canonical loader treats a missing round
    # directory as empty, so retain this independent history anchor.
    if evaluated >= date(2026, 10, 5) and not (
        rounds_dir / "bdbv-2026-tournament-round-001.json"
    ).is_file():
        return ["frozen bdbv-2026-tournament-round-001 artifact is missing"]
    if rounds_dir.resolve() == model_tournament.ROUNDS_DIR.resolve():
        history_problems = check_frozen_round_history(rounds_dir)
        if history_problems:
            return history_problems
    if section.get("status") == "invalid":
        return [f"model_tournament.status is invalid at {value}", *_tournament_diagnostics(section)]
    expected = model_tournament.snapshot_status(value, rounds_dir=rounds_dir)
    if expected.get("status") == "invalid":
        return [
            f"canonical model-tournament projection is invalid at {value}",
            *_tournament_diagnostics(expected),
        ]
    mismatch = _tournament_mismatch_path(section, expected, "model_tournament")
    return [f"{mismatch} differs from the canonical projection"] if mismatch else []


def _run_consistency_gate() -> bool:
    """Edition consistency of reviewed SitRep figures (lovs/consistency_gate.py).

    Runs in-process so report-mode warnings are shown on a passing run; the
    mode comes from LOVS_CONSISTENCY_GATE (report | block | off)."""
    try:
        result = consistency_gate.evaluate()
    except (consistency_gate.ConsistencyGateError, sitrep_promotions.SitRepPromotionError,
            KeyError, TypeError, ValueError) as exc:
        sys.stderr.write(f"[FAIL] consistency gate: {type(exc).__name__}: {exc}\n")
        return False
    if result["mode"] == "off":
        print(f"  consistency gate off ({consistency_gate.ENV}=off)")
        return True
    for line in result["warnings"]:
        print(f"    [warn] {line}")
    if result["repeated_rows"]:
        for line in result["repeated_rows"]:
            sys.stderr.write(f"[FAIL] consistency gate: {line}\n")
        return False
    if not result["ok"]:
        sys.stderr.write(
            f"[FAIL] consistency gate: {len(result['blocking'])} undisclosed mismatches from "
            f"SR{consistency_gate.BLOCK_FROM_EDITION}\n"
        )
        return False
    print(
        f"  consistency gate {result['mode']} OK ({result['editions']} editions, {result['relations']} relations, "
        f"{len(result['warnings'])} undisclosed, key messages {result['key_messages']})"
    )
    return True


def run_release_gates(
    summary: dict,
    website_public: pathlib.Path = DEFAULT_WEBSITE_PUBLIC,
) -> bool:
    """Run release gates whose value is broader than ordinary unit tests.

    ``website_public`` is the publisher's ``public/bdbv-2026`` dir that the
    cross-surface byte-parity gate compares against. It defaults to
    DEFAULT_WEBSITE_PUBLIC but MUST be overridable: this gate used to read the
    module default unconditionally while ``--website-root`` was honoured by the
    bundle-parity and hazard-scan gates, so pointing the run at a publisher
    worktree still byte-compared a different checkout and reported a mismatch
    on artifacts that were in fact identical.
    """
    as_of = str(summary.get("as_of", ""))[:10]
    data_as_of = str(summary.get("data_as_of", as_of))[:10]
    promotion_required_through = _promotion_gate_required_through(summary)
    print("Running release gates ...", flush=True)
    tournament_problems = check_model_tournament_status(
        summary, release_day=datetime.now(timezone.utc).date()
    )
    if tournament_problems:
        sys.stderr.write("[FAIL] model-tournament projection gate:\n")
        for problem in tournament_problems:
            sys.stderr.write(f"    {problem}\n")
        return False
    print("  model-tournament status gate OK")
    if not _run(
        "snapshot preflight",
        [PY, "snapshot_preflight.py", "--as-of", as_of, "--data-as-of", data_as_of],
    ):
        return False
    if not _run("evidence chains", [PY, "-m", "lovs.lovs_evidence"]):
        return False
    if not _run("source registry", [PY, "-m", "lovs.source_registry_gate"]):
        return False
    try:
        sitrep_result = sitrep_promotion_gate.validate(
            require_through=promotion_required_through
        )
    except sitrep_promotions.SitRepPromotionError as exc:
        sys.stderr.write(f"[FAIL] SitRep promotion gate: {exc}\n")
        return False
    print(
        "  SitRep promotion gate OK "
        f"({sitrep_result['reviewed_count']} reviewed; latest {sitrep_result['latest_data_as_of']})"
    )
    # Advisory only: it prompts the reviewer and never changes a gate result.
    for line in sitrep_promotions.movement_detail_advisory_lines(sitrep_result["movement_detail_to_check"]):
        print(f"  {line}")
    if not _run_consistency_gate():
        return False
    if not _run(
        "snapshot contract",
        [PY, "-m", "lovs.snapshot_contract", "--check-text", "--check-dataset"],
    ):
        return False
    # Plan A 2026-05-28 (spec section 7.2): additive release gates.
    if not _run(
        "INSP per-zone consistency",
        [PY, "-m", "lovs.insp_per_zone_consistency_gate"],
    ):
        return False
    if not _run(
        "attribution-lag disclosure",
        [PY, "-m", "lovs.attribution_lag_disclosure_gate"],
    ):
        return False
    if not _run(
        "PCR modulator shadow surface (R3 belt-and-suspenders)",
        [PY, "-m", "lovs.pcr_modulator_shadow_gate"],
    ):
        return False
    if not _run(
        "PCR modulator parallel-scoring pre-commitment (evidence-gated promotion, spec 8.2)",
        [PY, "-m", "lovs.pcr_parallel_scoring_precommit_gate"],
    ):
        return False
    if not _run(
        "zone alias bridge coverage",
        [PY, "-m", "lovs.zone_alias_bridge_gate"],
    ):
        return False
    if not _run(
        "retrospective attribution audit (forward-only ledger)",
        [PY, "-m", "lovs.retrospective_attribution_audit_gate"],
    ):
        return False
    try:
        publication_result = publication_clock_contract.validate()
    except publication_clock_contract.PublicationClockContractError as exc:
        sys.stderr.write(f"[FAIL] publication-clock contract gate: {exc}\n")
        return False
    print(
        "  publication-clock contract OK "
        f"({publication_result['primaries_checked']} primaries checked; "
        f"{publication_result['publication_clock_only']} publication-clock-only)"
    )
    reconciliation_problems = check_reconciliation_invariants(summary)
    if reconciliation_problems:
        sys.stderr.write("[FAIL] reconciliation-invariant gate (higher-of-valid-primaries):\n")
        for problem in reconciliation_problems[:40]:
            sys.stderr.write(f"    {problem}\n")
        return False
    print("  reconciliation-invariant gate OK (each primary is the highest valid in-band figure)")
    hygiene_findings = public_repo_hygiene.scan_all()
    if hygiene_findings:
        sys.stderr.write("[FAIL] public repository hygiene gate:\n")
        for finding in hygiene_findings[:40]:
            sys.stderr.write(f"    {finding}: disallowed automation provenance marker\n")
        return False
    print("  public repository hygiene gate clean")
    leaks = scan_public_artifacts_for_leaks()
    if leaks:
        sys.stderr.write("[FAIL] public artifact leak scan:\n")
        for finding in leaks[:40]:
            sys.stderr.write(f"    {finding}\n")
        return False
    print("  public artifact leak scan clean")
    fidelity_sources_dir = (
        REPO_ROOT / "data" / "bundibugyo-2026" / "private" / "sources"
    )
    if fidelity_sources_dir.is_dir():
        fidelity = cdc_date_fidelity.check_cdc_data_as_of_matches_raw(
            REPO_ROOT / "data" / "bundibugyo-2026" / "manifest.json",
            fidelity_sources_dir,
        )
        if fidelity["mismatches"]:
            sys.stderr.write("[FAIL] CDC data-as-of fidelity:\n")
            for finding in fidelity["mismatches"][:40]:
                sys.stderr.write(f"    {finding}\n")
            return False
        print(
            "  CDC data-as-of fidelity OK "
            f"({fidelity['checked']} entries checked; "
            f"{len(fidelity['unverifiable'])} unverifiable)"
        )
        for line in fidelity["unverifiable"][:40]:
            print(f"    info: {line}")
    else:
        # private/sources/ is gitignored (copyrighted source HTML stays
        # local-only). The fidelity gate's protection runs on the founder
        # machine before push, where raw bytes exist; public CI clones
        # never see the raw, so the gate gracefully skips here. Symmetric
        # with the cross_surface_parity SKIPPED branch below.
        print(
            "  CDC data-as-of fidelity SKIPPED "
            f"(private sources not present at {fidelity_sources_dir})"
        )
    if website_public.is_dir():
        parity = cross_surface_parity.check_cross_surface_parity(
            REPO_ROOT, website_public
        )
        if parity["mismatches"] or parity["missing"]:
            sys.stderr.write("[FAIL] cross-surface byte-parity:\n")
            for finding in (parity["mismatches"] + parity["missing"])[:40]:
                sys.stderr.write(f"    {finding}\n")
            return False
        print(
            f"  cross-surface byte-parity OK ({parity['checked']} mirrored file pairs match)"
        )
    else:
        print(
            f"  cross-surface byte-parity SKIPPED (website sibling not present at {website_public})"
        )
    process_roots = [REPO_ROOT / ".process"]
    health = process_health.check_process_health(process_roots)
    if health["hard"]:
        sys.stderr.write("[FAIL] process-health (active change-id sidecars + em-dashes):\n")
        for finding in health["hard"][:40]:
            sys.stderr.write(f"    {finding}\n")
        return False
    print(
        "  process-health OK "
        f"({health['scanned']} change-id dirs scanned; "
        f"{len(health['soft'])} soft findings)"
    )
    for line in health["soft"][:40]:
        print(f"    info: {line}")
    contract = json.loads((REPO_ROOT / "data" / "snapshot_contract.json").read_text(encoding="utf-8"))
    partition = contract["confirmed_case_partition"]
    watchlist = contract["corridor_watchlist"]
    print(
        "  snapshot contract OK "
        f"({partition['headline_confirmed_total']} headline confirmed; "
        f"{partition['zone_attributed_confirmed_total']} zone-attributed; "
        f"{partition['unallocated_confirmed_total']} unallocated; "
        f"{watchlist['corridor_count']} corridors)"
    )
    print("  public dataset evidence contract OK")
    print("  stale corridor narrative scan clean")
    readme_stale = find_stale_readme_snapshot_dates(
        README_PATH.read_text(encoding="utf-8"), as_of
    )
    if readme_stale:
        sys.stderr.write("[FAIL] README snapshot-date currency:\n")
        for finding in readme_stale:
            sys.stderr.write(
                f"    README references '{finding} snapshot' but the built snapshot is "
                f"{_format_snapshot_date(as_of)}\n"
            )
        return False
    print("  README snapshot-date currency OK")
    publication_findings = public_repo_hygiene.scan_new_commit_publication_state()
    if publication_findings:
        sys.stderr.write("[FAIL] publish-state guard (commit subjects ahead of baseline):\n")
        for finding in publication_findings[:40]:
            sys.stderr.write(f"    {finding}\n")
        return False
    print("  publish-state guard clean")
    try:
        clock_result = publication_clock_contract.validate()
    except publication_clock_contract.PublicationClockContractError as exc:
        sys.stderr.write(f"[FAIL] publication-clock contract gate: {exc}\n")
        return False
    print(
        "  publication-clock contract OK "
        f"({clock_result['primaries_checked']} primaries; "
        f"{clock_result['publication_clock_only']} publication-clock-only)"
    )
    # Semantic-freshness gate: prove the CONTENT rendered into the published
    # artifacts is current (not merely byte-identical to a stale committed copy).
    # Anchored to the snapshot's own clocks (as_of + per-zone as_of_data_date);
    # never reads a wall clock.
    source_manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    semantic_result = semantic_freshness_gate.check_artifact_semantic_freshness(
        snapshot=summary,
        manifest=source_manifest,
        brief_dir=REPO_ROOT / "brief",
        workbook=REPO_ROOT
        / "deliverables"
        / "public-health-dataset"
        / "lovs-public-health-dataset.xlsx",
        output_dir=REPO_ROOT / "deliverables" / "public-health-dataset",
    )
    if semantic_result["status"] != "pass":
        sys.stderr.write("[FAIL] semantic-freshness gate FAIL:\n")
        for finding in semantic_result["findings"][:40]:
            sys.stderr.write(f"    {finding}\n")
        print("  semantic-freshness gate FAIL")
        return False
    print("  semantic-freshness gate OK")
    return True


def _promotion_gate_required_through(
    summary: dict,
    manifest: dict | None = None,
) -> str:
    """Return the SitRep report/data date the promotion gate must cover.

    Snapshot cadence is keyed to publication availability, so a source published
    on 14 August for a 13 August report can legitimately produce a 14 August
    knowledge-state snapshot. The SitRep promotion gate is a source-review gate:
    it should require reviewed promotions through the primary SitRep's own
    report/data clock, not through the wrapper snapshot publication date.
    """
    fallback = str(summary.get("data_as_of") or summary.get("as_of") or "")[:10]
    clocks = (summary.get("date_semantics") or {}).get("source_clocks") or {}
    endpoint = clocks.get("headline_count_endpoint")
    if not endpoint:
        endpoint = (
            (summary.get("reported_counts") or {})
            .get("confirmed", {})
            .get("primary_source_id")
        )
    if not isinstance(endpoint, str) or not endpoint:
        return fallback

    manifest_payload = manifest
    if manifest_payload is None and MANIFEST_PATH.exists():
        manifest_payload = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    for entry in (manifest_payload or {}).get("entries", []):
        if not isinstance(entry, dict):
            continue
        source_id = str(entry.get("source_id") or "")
        if source_id == endpoint or (
            source_id.endswith("-live") and source_id[:-5] == endpoint
        ):
            return source_dates.source_data_date(entry) or fallback
    match = re.search(r"(20[0-9]{2}-[0-9]{2}-[0-9]{2})$", endpoint)
    return match.group(1) if match else fallback


def _diff_bytes_inline(rel: str, a: bytes, b: bytes,
                       max_chunks: int = 6, chunk_size: int = 64) -> None:
    """Print up to ``max_chunks`` hex/ascii byte windows where ``a`` and ``b`` differ.

    Temporary CI diagnostic: writes to stderr so a non-deterministic artifact
    surfaces its first divergent regions directly in the release-gate log,
    avoiding a separate artifact-upload round-trip while we identify what
    Chrome (or another generator) is varying between runs.
    """
    sys.stderr.write(f"      sizes: first={len(a)} second={len(b)}\n")
    n = min(len(a), len(b))
    chunks = 0
    i = 0
    while i < n and chunks < max_chunks:
        if a[i] != b[i]:
            start = max(0, i - 8)
            end = min(n, start + chunk_size)
            ascii_a = "".join(chr(c) if 32 <= c < 127 else "." for c in a[start:end])
            ascii_b = "".join(chr(c) if 32 <= c < 127 else "." for c in b[start:end])
            sys.stderr.write(f"      @{start:08x} ({rel}):\n")
            sys.stderr.write(f"        first  hex  : {a[start:end].hex()}\n")
            sys.stderr.write(f"        second hex  : {b[start:end].hex()}\n")
            sys.stderr.write(f"        first  ascii: {ascii_a}\n")
            sys.stderr.write(f"        second ascii: {ascii_b}\n")
            chunks += 1
            i = end
        else:
            i += 1
    if len(a) != len(b) and chunks < max_chunks:
        sys.stderr.write(f"      (size differs; tail not diffed)\n")


def check_determinism(refresh_extra_args: tuple[str, ...] = ()) -> bool:
    """Generate once more and confirm every non-PDF artifact is byte-identical."""
    print("Verifying byte-determinism (second run) ...", flush=True)
    first = _hash_artifacts()
    first_bytes: dict[str, bytes] = {}
    for pattern in DETERMINISTIC_GLOBS:
        for path in sorted(REPO_ROOT.glob(pattern)):
            if path.is_file():
                rel = str(path.relative_to(REPO_ROOT))
                first_bytes[rel] = path.read_bytes()
    if not run_pipeline(refresh_extra_args):
        return False
    second = _hash_artifacts()
    drift = sorted(k for k in first.keys() | second.keys() if first.get(k) != second.get(k))
    if drift:
        sys.stderr.write("[FAIL] non-deterministic artifacts:\n")
        for k in drift:
            sys.stderr.write(f"    {k}\n")
            second_path = REPO_ROOT / k
            a = first_bytes.get(k, b"")
            b = second_path.read_bytes() if second_path.exists() else b""
            _diff_bytes_inline(k, a, b)
        return False
    print(f"  deterministic across {len(second)} artifacts")
    return True


def overdue_review_line(calibration_status: dict) -> str | None:
    """The release-review line for open commitments overdue for resolution, or None.

    It warns and never blocks the release: resolving a block needs its coverage review,
    which can lag the release that first finds it overdue.
    """
    overdue = calibration_status.get("overdue_open_commitments") or []
    if not overdue:
        return None
    dates = ", ".join(sorted({row["resolution_date"] for row in overdue}))
    count = f"{len(overdue)} open commitment{'s' if len(overdue) != 1 else ''}"
    return (
        f"  overdue     : {count} overdue for resolution (resolution date {dates}, "
        f"evidence grace passed); see overdue_open_commitments in {CALIBRATION_STATUS_PATH.relative_to(REPO_ROOT)}"
    )


def print_review(summary: dict) -> None:
    bar = "=" * 62
    print("\n" + bar)
    print("RELEASE REVIEW  (pre-commitment checkpoint)")
    print(bar)
    print(f"  outbreak    : {summary.get('outbreak_id')}")
    print(f"  as_of       : {summary.get('as_of')}")
    print(f"  resolves_at : {summary.get('resolves_at')}")
    overdue_line = overdue_review_line(json.loads(CALIBRATION_STATUS_PATH.read_text(encoding="utf-8")))
    if overdue_line:
        print(overdue_line)
    print("  reported counts  (primary [min-max]):")
    for metric, count in summary.get("reported_counts", {}).items():
        print(f"      {metric:<10} {count.get('primary')} [{count.get('min')}-{count.get('max')}]")
    zone_counts = summary.get("zone_attributed_counts") or {}
    if zone_counts:
        zone_confirmed = sum(
            int(row.get("confirmed") or 0)
            for row in zone_counts.values()
            if isinstance(row, dict)
        )
        headline_confirmed = (
            summary.get("reported_counts", {})
            .get("confirmed", {})
            .get("primary")
        )
        print(
            f"  source zones: {len(zone_counts)} zones, "
            f"{zone_confirmed} zone-attributed confirmed "
            f"(headline confirmed {headline_confirmed})"
        )
    corridors = summary.get("corridors") or []
    if corridors:
        lower_bounds = [float(c["risk_adj_lower_50"]) * 100 for c in corridors]
        upper_bounds = [float(c["risk_adj_upper_50"]) * 100 for c in corridors]
        print(
            "  current corridor watchlist 50% adjusted range: "
            f"{min(lower_bounds):.1f}-{max(lower_bounds):.1f}% lower, "
            f"{min(upper_bounds):.1f}-{max(upper_bounds):.1f}% upper "
            f"({len(corridors)} corridors)"
        )
    print("  carried-forward calibration points:")
    for hyp in summary.get("mode_b_hypotheses", []):
        band = hyp.get("risk_adj_50") or ["?", "?"]
        lo, hi = band[0], band[1]
        print(f"      {hyp.get('corridor'):<28} 50%=[{lo}, {hi}]  {hyp.get('hypothesis_id')}")
    print(bar)


def staged_release_status() -> list[str]:
    """git status --porcelain limited to the public release allowlist."""
    result = subprocess.run(
        ["git", "status", "--porcelain", "--", *PUBLIC_RELEASE_PATHS],
        cwd=REPO_ROOT, text=True, capture_output=True,
    )
    return result.stdout.splitlines()


def do_commit(summary: dict, assume_yes: bool) -> int:
    normal_paths = [
        path for path in PUBLIC_RELEASE_PATHS
        if path not in FORCE_ADD_PUBLIC_RELEASE_PATHS
    ]
    subprocess.run(["git", "add", "--", *normal_paths], cwd=REPO_ROOT, check=True)
    subprocess.run(["git", "add", "-f", "--", *FORCE_ADD_PUBLIC_RELEASE_PATHS], cwd=REPO_ROOT, check=True)
    staged = subprocess.run(
        ["git", "diff", "--cached", "--stat"], cwd=REPO_ROOT, text=True, capture_output=True
    ).stdout.strip()
    if not staged:
        print("Nothing to commit: the released artifacts already match HEAD.")
        return 0
    print("\nStaged for this release:")
    print(staged)

    if not assume_yes:
        if not sys.stdin.isatty():
            sys.stderr.write(
                "\n[ABORT] --commit needs confirmation but stdin is not a TTY. "
                "Re-run interactively or pass --yes.\n"
            )
            return 2
        reply = input('\nType "release" to commit this immutable snapshot: ').strip()
        if reply != "release":
            print("Aborted; nothing committed.")
            return 1

    date = str(summary.get("as_of", ""))[:10]
    message = (
        f"Release LOVS snapshot {date}\n\n"
        f"Regenerated and verified via release_snapshot.py: pipeline output, brief, "
        f"and public-health dataset are byte-deterministic and the full test suite "
        f"passes. resolves_at {summary.get('resolves_at')}."
    )
    subprocess.run(["git", "commit", "-m", message], cwd=REPO_ROOT, check=True)
    print("Committed. Push when ready (git push origin main).")
    return 0


def check_website_bundle_parity(website_root: pathlib.Path) -> bool:
    """Confirm the latest website snapshot and served assets match LOVS."""
    result = website_bundle_parity.check_website_bundle_parity(REPO_ROOT, website_root)
    if result["status"] == "skipped":
        print(f"  website bundle parity SKIPPED ({result.get('reason', 'no reason given')})")
        return True
    if result["status"] != "ok":
        sys.stderr.write("[FAIL] website canonical release-bundle parity:\n")
        for finding in result["findings"][:60]:
            sys.stderr.write(f"    {finding}\n")
        if len(result["findings"]) > 60:
            sys.stderr.write(f"    ... {len(result['findings']) - 60} more finding(s)\n")
        return False
    checked = result.get("checked", {})
    print(
        "  website bundle parity OK "
        f"(latest={result.get('latest_snapshot_date')}; "
        f"counts={checked.get('counts')}; "
        f"source_refs={checked.get('source_refs')}; "
        f"asset_pairs={checked.get('asset_pairs')})"
    )
    return True


def released_coverage_through(summary: dict, manifest: dict) -> str:
    """The data day the released snapshot actually reaches, per its own declaration.

    A snapshot's ``as_of`` is not a reliable stand-in for its analytic coverage: it has
    been a publication clock (as_of one day ahead of the data it carried) and is now a
    data clock, and nothing in the date alone says which. Inferring coverage from
    ``as_of`` therefore has to guess, and both guesses are wrong somewhere - filter the
    manifest by publication date and a batch release (SitReps 94-96, all published
    2026-08-20 into a cut at data day 08-18) reads its own sources as new; filter by data
    date and a legacy publication-clock snapshot swallows the very next edition.

    So do not infer it. The snapshot names the source its headline counts end on; that
    source's data date IS the coverage, in either clock regime.
    """
    endpoint = str(
        ((summary.get("date_semantics") or {}).get("source_clocks") or {})
        .get("headline_count_endpoint")
        or ""
    )
    if not endpoint:
        return ""
    for entry in manifest.get("entries", []):
        if entry.get("source_id") == endpoint:
            return source_dates.source_data_date(entry) or ""
    return ""


def detect_snapshot_readiness(
    manifest: dict,
    last_snapshot_date: str,
    now_utc: datetime,
    covered_through: str | None = None,
) -> dict:
    """Decide whether a new snapshot is due, by source publication availability.

    A snapshot is a knowledge-state artifact, so cadence keys off when a source
    became publicly available, not the report/data date plotted in charts. A
    report published on 23 May with data_as_of/date_rapportage 22 May should
    trigger a 23 May candidate; it should not rewrite the frozen 22 May snapshot.
    """
    # Key off source publication availability, never retrieved_at. A re-fetch of
    # an older report carries a fresh retrieved_at but an unchanged published_at,
    # and must not read as a new snapshot day.
    #
    # Publication availability is necessary but NOT sufficient. A source published after
    # the last snapshot can still carry a cut we have already ingested, and a snapshot is
    # a knowledge-state artifact: if nothing was learned, no knowledge state advanced.
    # The case this guards is a partner REPUBLICATION. On 2026-08-19 the INRB/INSP/UMIE
    # repository released build-2026-08-19-13ed921 ("Add sitrep 93") carrying data_as_of
    # 2026-08-15, the same cut already published in the 16 August snapshot. Keyed on
    # publication date alone that read as a new snapshot day, and a 19 August snapshot was
    # cut whose every count was carried forward and whose corridor and burden surfaces
    # moved on nothing but the clock. So an entry must also reach past the analytic
    # coverage the last snapshot already had.
    entries = manifest.get("entries", [])
    coverage_through = (
        covered_through
        if covered_through
        else source_dates.data_coverage_through(entries, last_snapshot_date)
    )
    publication_dates: list[str] = []
    uninformative: list[str] = []
    for entry in entries:
        if not source_dates.source_triggers_snapshot(entry):
            continue
        published = source_dates.source_publication_date(entry) or ""
        if (
            published > last_snapshot_date
            and not source_dates.source_adds_data_beyond(entry, coverage_through)
        ):
            # Named, never silently dropped: the operator must be able to see which source
            # looked new and why it was not treated as new.
            uninformative.append(
                f"{entry.get('source_id') or 'unknown'} (published {published}, "
                f"data {source_dates.source_data_date(entry)})"
            )
            continue
        publication_dates.append(published)
    publication_dates.sort()
    latest = publication_dates[-1] if publication_dates else ""
    local_now = now_utc + timedelta(hours=OUTBREAK_UTC_OFFSET_HOURS)
    local_today = local_now.date().isoformat()
    evening_reached = local_now.hour >= EVENING_HOUR_LOCAL

    if not latest or latest <= last_snapshot_date:
        reason = f"no source dated after the last snapshot ({last_snapshot_date}); latest is {latest or 'none'}"
        if uninformative:
            reason += (
                f"; {len(uninformative)} later source(s) carry no data beyond the covered "
                f"cut ({coverage_through}): {', '.join(uninformative[:3])}"
            )
        return {
            "ready": False,
            "reason": reason,
            "latest_source_date": latest,
            "uninformative_sources": uninformative,
        }
    if latest < local_today:
        return {"ready": True, "reason": f"new data for {latest}, a completed prior day", "latest_source_date": latest}
    if latest == local_today and evening_reached:
        reason = f"new data for today ({latest}); outbreak-local evening reached ({local_now:%H:%M} CAT)"
        return {"ready": True, "reason": reason, "latest_source_date": latest}
    if latest == local_today:
        reason = f"new data for today ({latest}) but outbreak-local time is {local_now:%H:%M} CAT (before {EVENING_HOUR_LOCAL}:00); day not complete"
        return {"ready": False, "reason": reason, "latest_source_date": latest}
    reason = f"latest source {latest} is ahead of outbreak-local today ({local_today}); verify source dating"
    return {"ready": False, "reason": reason, "latest_source_date": latest}


def run_detect() -> int:
    """Report whether a new snapshot is due, without running the pipeline."""
    if not OUT_PATH.exists():
        sys.stderr.write(f"[FAIL] missing pipeline output: {OUT_PATH}\n")
        return 1
    summary = json.loads(OUT_PATH.read_text(encoding="utf-8"))
    last = str(summary.get("as_of", ""))[:10]
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8")) if MANIFEST_PATH.exists() else {"entries": []}
    verdict = detect_snapshot_readiness(
        manifest,
        last,
        datetime.now(timezone.utc),
        covered_through=released_coverage_through(summary, manifest),
    )
    print(f"last snapshot : {last}")
    print(f"latest source : {verdict['latest_source_date'] or 'none'}")
    print(f"snapshot due  : {'YES' if verdict['ready'] else 'no'}")
    print(f"reason        : {verdict['reason']}")
    return 0 if verdict["ready"] else 3


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="Regenerate and verify only (default).")
    parser.add_argument("--commit", action="store_true", help="Commit after a clean check and confirmation.")
    parser.add_argument("--yes", action="store_true", help="Skip the interactive confirmation (CI).")
    parser.add_argument("--as-of", default=None, help="Assert the built snapshot date is this YYYY-MM-DD.")
    parser.add_argument("--with-website", action="store_true", help="Also check website release-bundle parity; does not sync or publish.")
    parser.add_argument("--website-root", type=pathlib.Path, default=DEFAULT_WEBSITE_ROOT, help=f"Path to apps/site for --with-website (default: {DEFAULT_WEBSITE_ROOT})")
    parser.add_argument("--detect", action="store_true", help="Report whether a new snapshot is due (data recency + outbreak-local evening), then exit.")
    args = parser.parse_args(argv)

    if args.detect:
        return run_detect()

    # Pass --as-of through to refresh_pipeline so a carried-forward snapshot is
    # built when the founder is publishing a LOCF cycle (e.g. May 29-31 after
    # an INRB declaration pause). Default (no --as-of) builds the base snapshot.
    refresh_args: tuple[str, ...] = (
        ("--as-of", args.as_of) if args.as_of else ()
    )
    space_ok, space_line = free_space_preflight()
    if not space_ok:
        sys.stderr.write(f"[FAIL] free-space preflight: {space_line}\n")
        return 1
    print(space_line, flush=True)
    for line in utc_day_stamp_lines(datetime.now(timezone.utc)):
        print(line, flush=True)
    print("Running snapshot pipeline ...", flush=True)
    if not run_pipeline(refresh_args):
        return 1
    if not check_brief_pdf():
        return 1
    print("Running test suite ...", flush=True)
    if not run_tests():
        return 1
    if not check_determinism(refresh_args):
        return 1

    if not OUT_PATH.exists():
        sys.stderr.write(f"[FAIL] missing pipeline output: {OUT_PATH}\n")
        return 1
    summary = json.loads(OUT_PATH.read_text(encoding="utf-8"))

    # --website-root names the publisher checkout for this run; the byte-parity
    # gate must compare against that same checkout, not the module default.
    if not run_release_gates(
        summary, website_public=args.website_root / "public" / "bdbv-2026"
    ):
        return 1

    if args.as_of:
        built = str(summary.get("as_of", ""))[:10]
        if built != args.as_of:
            sys.stderr.write(f"[FAIL] --as-of {args.as_of} but snapshot is {built}\n")
            return 1
        print(f"as_of assertion OK ({built})")

    print_review(summary)

    readiness_manifest = (
        json.loads(MANIFEST_PATH.read_text(encoding="utf-8")) if MANIFEST_PATH.exists() else {"entries": []}
    )
    readiness = detect_snapshot_readiness(
        readiness_manifest,
        str(summary.get("as_of", ""))[:10],
        datetime.now(timezone.utc),
        covered_through=released_coverage_through(summary, readiness_manifest),
    )
    print(f"\nNext-snapshot check: {'DUE' if readiness['ready'] else 'not due'} ({readiness['reason']})")

    if args.with_website:
        print("\nWebsite parity check (website repo is separate; update and commit it there):")
        website_hazards = scan_website_source_for_release_hazards(args.website_root)
        if website_hazards:
            sys.stderr.write("[FAIL] website release-surface hazards:\n")
            for finding in website_hazards[:40]:
                sys.stderr.write(f"    {finding}\n")
            return 1
        print("  website release-surface scan clean")
        if not check_website_bundle_parity(args.website_root):
            return 1
        print("  (website lives in a separate repo; review and commit it there)")

    if args.commit:
        return do_commit(summary, args.yes)

    pending = staged_release_status()
    print("\nCheck passed.")
    if pending:
        print("Working tree differs from HEAD for these release paths:")
        for line in pending:
            print(f"    {line}")
        print("Re-run with --commit to release.")
    else:
        print("Working tree already matches the regenerated artifacts.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

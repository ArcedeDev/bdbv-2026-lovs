#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Autonomous prep loop for unpublished BDBV daily snapshot review.

This script intentionally composes the existing release/source-ingest tools:

* wake Earth MCP if requested;
* run a slot-specific or full registered-source freshness check;
* pull machine-readable source bytes into the private review dropbox when safe;
* rebuild the deterministic LOVS artifacts and sync an unpublished website
  review snapshot for the requested date.

It does not archive reviewed sources into the outbreak manifest, promote watch
signals into scored counts, commit, push, or publish.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import io
import json
import os
import pathlib
import re
import select
import shlex
import subprocess
import sys
import time
from typing import Any

import release_snapshot
import source_ingest
from lovs import daily_prep_health
from lovs import public_exports
from lovs import semantic_freshness_gate
from lovs import sitrep_promotion_gate
from lovs import sitrep_promotions
from lovs import website_bundle_parity

REPO_ROOT = pathlib.Path(__file__).resolve().parent
PREP_DIR = REPO_ROOT / "data" / "external_sources" / "prep"
DEFAULT_WEBSITE_ROOT = pathlib.Path("/private/tmp/lovs-rc-preview/apps/site")
EARTH_MCP_STDIO = pathlib.Path.home() / ".arcede" / "bin" / "earth-mcp-stdio"
DEFAULT_EARTH_AGENT_ID = os.environ.get("LOVS_EARTH_AGENT_ID", "")
PY = sys.executable
AUTO_PULL_REGISTRY_IDS = {
    "drc-moh-epidemie-dashboard",
    "insp-wordpress-sitrep-feed",
}
FAST_REVIEW_STAGES = (
    ("refresh pipeline", [PY, "refresh_pipeline.py"]),
    ("write snapshot contract", [PY, "-m", "lovs.snapshot_contract", "--write"]),
    (
        "export dataset",
        [
            PY,
            "export_public_health_dataset.py",
            "--output-dir",
            "deliverables/public-health-dataset",
        ],
    ),
)


def _today_utc() -> str:
    return dt.datetime.now(dt.timezone.utc).date().isoformat()


def _freshness_path(as_of: str, slot_id: str | None) -> pathlib.Path:
    suffix = f"-{slot_id}" if slot_id else ""
    return source_ingest.FRESHNESS_DIR / f"bdbv-2026-{as_of}{suffix}.json"


def _load_json(path: pathlib.Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def earth_awake(timeout_s: float = 8.0) -> dict[str, Any]:
    """Initialize installed Earth MCP once so scheduled runs can use its runtime."""
    if not EARTH_MCP_STDIO.exists():
        return {"status": "skipped", "reason": f"missing {EARTH_MCP_STDIO}"}

    proc = subprocess.Popen(
        [str(EARTH_MCP_STDIO)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        bufsize=1,
    )

    def send(obj: dict[str, Any]) -> None:
        assert proc.stdin is not None
        proc.stdin.write(json.dumps(obj) + "\n")
        proc.stdin.flush()

    def read_response(request_id: int) -> dict[str, Any]:
        assert proc.stdout is not None
        end = time.time() + timeout_s
        while time.time() < end:
            ready, _, _ = select.select([proc.stdout], [], [], 0.2)
            if not ready:
                continue
            line = proc.stdout.readline()
            if not line:
                continue
            payload = json.loads(line)
            if payload.get("id") == request_id:
                return payload
        raise TimeoutError(f"Earth MCP did not respond within {timeout_s:.1f}s")

    try:
        send({
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "bdbv-lovs-daily-prep", "version": "1"},
            },
        })
        init = read_response(1)
        send({"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}})
        return {
            "status": "ok",
            "server": (init.get("result") or {}).get("serverInfo", {}),
        }
    except Exception as exc:  # noqa: BLE001 - prep should record, not crash, on Earth wake failure.
        return {"status": "failed", "reason": str(exc)}
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=1)
        except subprocess.TimeoutExpired:
            proc.kill()


def earth_tool_call(tool_name: str, arguments: dict[str, Any], timeout_s: float = 8.0) -> dict[str, Any]:
    """Call one installed Earth MCP tool and return the raw result envelope."""
    if not EARTH_MCP_STDIO.exists():
        return {"status": "skipped", "reason": f"missing {EARTH_MCP_STDIO}"}
    proc = subprocess.Popen(
        [str(EARTH_MCP_STDIO)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        bufsize=1,
    )

    def send(obj: dict[str, Any]) -> None:
        assert proc.stdin is not None
        proc.stdin.write(json.dumps(obj) + "\n")
        proc.stdin.flush()

    def read_response(request_id: int) -> dict[str, Any]:
        assert proc.stdout is not None
        end = time.time() + timeout_s
        while time.time() < end:
            ready, _, _ = select.select([proc.stdout], [], [], 0.2)
            if not ready:
                continue
            line = proc.stdout.readline()
            if not line:
                continue
            payload = json.loads(line)
            if payload.get("id") == request_id:
                return payload
        raise TimeoutError(f"Earth MCP tool {tool_name} did not respond within {timeout_s:.1f}s")

    try:
        send({
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "bdbv-lovs-daily-prep", "version": "1"},
            },
        })
        read_response(1)
        send({"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}})
        send({
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {"name": tool_name, "arguments": arguments},
        })
        return {"status": "ok", "result": read_response(2).get("result")}
    except Exception as exc:  # noqa: BLE001 - prep records Earth failures as review metadata.
        return {"status": "failed", "reason": str(exc)}
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=1)
        except subprocess.TimeoutExpired:
            proc.kill()


def summarize_for_journal(packet: dict[str, Any], packet_path: pathlib.Path) -> str:
    review_ids = [row.get("registry_id") for row in packet.get("review_queue", [])]
    review_snapshot_date = packet.get("review_snapshot_date") or {}
    review_date_text = ""
    if review_snapshot_date.get("snapshot_date"):
        review_date_text = (
            f" review_snapshot_date={review_snapshot_date.get('snapshot_date')}"
            f" basis={review_snapshot_date.get('basis')};"
        )
    return (
        f"Daily BDBV snapshot prep completed for {packet['as_of']} "
        f"slot={packet.get('slot_id') or 'full'}; "
        f"freshness={packet.get('freshness_summary')}; "
        f"review_items={review_ids}; "
        f"auto_pulled={packet.get('auto_pulled')}; "
        f"sitrep_candidates={packet.get('sitrep_promotion_candidates')}; "
        f"release_as_of={packet.get('release_as_of')}; "
        f"{review_date_text} "
        f"website_sync={(packet.get('website_sync') or {}).get('status')}; "
        f"live_publish={(packet.get('live_publish') or {}).get('status')}; "
        f"prep_packet={packet_path.relative_to(REPO_ROOT)}. "
        "Unreviewed source claims were not promoted."
    )


def _run_stage(label: str, command: list[str]) -> dict[str, Any]:
    result = subprocess.run(
        command,
        cwd=REPO_ROOT,
        text=True,
        capture_output=True,
        check=False,
    )
    return {
        "label": label,
        "command": command,
        "returncode": result.returncode,
        "stdout_tail": result.stdout[-4000:],
        "stderr_tail": result.stderr[-4000:],
    }


def _public_artifact_hashes(repo_root: pathlib.Path = REPO_ROOT) -> dict[str, str]:
    hashes: dict[str, str] = {}
    for path in sorted((repo_root / "data").glob("public_*")):
        if not path.is_file():
            continue
        rel = path.relative_to(repo_root).as_posix()
        hashes[rel] = hashlib.sha256(path.read_bytes()).hexdigest()
    return hashes


def _git_head_blob(repo_root: pathlib.Path, relpath: str) -> bytes | None:
    result = subprocess.run(
        ["git", "show", f"HEAD:{relpath}"],
        cwd=repo_root,
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:
        return None
    return result.stdout


def _public_head_stability_findings(
    current_hashes: dict[str, str],
    repo_root: pathlib.Path = REPO_ROOT,
) -> list[str]:
    if not current_hashes:
        return ["data/public_*: no public artifacts found"]
    findings: list[str] = []
    for relpath, current_hash in sorted(current_hashes.items()):
        head_blob = _git_head_blob(repo_root, relpath)
        if head_blob is None:
            findings.append(f"{relpath}: missing from HEAD")
            continue
        head_hash = hashlib.sha256(head_blob).hexdigest()
        if head_hash != current_hash:
            findings.append(
                f"{relpath}: differs from HEAD ({current_hash[:12]} != {head_hash[:12]})"
            )
    return findings


def _public_artifact_mutation_findings(
    before: dict[str, str],
    after: dict[str, str],
) -> list[str]:
    findings: list[str] = []
    for relpath in sorted(set(before) - set(after)):
        findings.append(f"{relpath}: removed during website review cycle")
    for relpath in sorted(set(after) - set(before)):
        findings.append(f"{relpath}: added during website review cycle")
    for relpath in sorted(set(before) & set(after)):
        if before[relpath] != after[relpath]:
            findings.append(f"{relpath}: changed during website review cycle")
    return findings


def _calibration_commitment_findings(
    repo_root: pathlib.Path = REPO_ROOT,
) -> list[str]:
    path = repo_root / public_exports.PUBLIC_CALIBRATION_LEDGER_PATH
    if not path.exists():
        return [f"{public_exports.PUBLIC_CALIBRATION_LEDGER_PATH}: missing"]
    with path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    findings: list[str] = []
    if len(rows) < 15:
        findings.append(
            f"{public_exports.PUBLIC_CALIBRATION_LEDGER_PATH}: "
            f"expected at least 15 rows, got {len(rows)}"
        )
    for idx, row in enumerate(rows, start=2):
        commitment_hash = row.get("commitment_hash", "")
        if not commitment_hash:
            findings.append(
                f"{public_exports.PUBLIC_CALIBRATION_LEDGER_PATH}:{idx}: missing commitment_hash"
            )
            continue
        expected = public_exports._commitment_hash(row)
        if commitment_hash != expected:
            findings.append(
                f"{public_exports.PUBLIC_CALIBRATION_LEDGER_PATH}:{idx}: "
                "commitment_hash does not match row payload"
            )
    return findings


def _public_snapshot_orphan_findings(
    repo_root: pathlib.Path = REPO_ROOT,
) -> list[str]:
    path = repo_root / public_exports.PUBLIC_SNAPSHOT_PATH
    if not path.exists():
        return [f"{public_exports.PUBLIC_SNAPSHOT_PATH}: missing"]
    snapshot = json.loads(path.read_text(encoding="utf-8"))
    return [
        f"{public_exports.PUBLIC_SNAPSHOT_PATH}: {finding}"
        for finding in semantic_freshness_gate.check_headline_evidence_chains(snapshot)
    ]


def verify_public_precycle_guards(
    repo_root: pathlib.Path = REPO_ROOT,
    *,
    skip_public_head_stability: bool = False,
) -> list[str]:
    """Fail-closed guard before any private website review cycle runs.

    Full release checks may regenerate public artifacts. The fast website review
    path may not: it starts only when current public artifacts are byte-stable
    against HEAD, calibration commitments are complete, and the public snapshot is
    not orphaned from its headline evidence chain.
    """
    current_hashes = _public_artifact_hashes(repo_root)
    findings: list[str] = []
    if not skip_public_head_stability:
        findings.extend(_public_head_stability_findings(current_hashes, repo_root))
    findings.extend(_calibration_commitment_findings(repo_root))
    findings.extend(_public_snapshot_orphan_findings(repo_root))
    return findings


def _failed_fast_review_result(label: str, findings: list[str]) -> dict[str, Any]:
    stderr = "\n".join(findings[:40])
    return {
        "mode": "fast_private_preview",
        "returncode": 1,
        "results": [
            {
                "label": label,
                "command": [],
                "returncode": 1,
                "stdout_tail": "",
                "stderr_tail": stderr,
            }
        ],
        "stdout_tail": "",
        "stderr_tail": stderr,
    }


def run_fast_review_check(
    as_of: str,
    *,
    skip_public_head_stability: bool = False,
) -> dict[str, Any]:
    precycle_findings = verify_public_precycle_guards(
        skip_public_head_stability=skip_public_head_stability,
    )
    if precycle_findings:
        return _failed_fast_review_result("public pre-cycle guard", precycle_findings)
    public_hashes_before = _public_artifact_hashes()
    results = []
    for label, command in FAST_REVIEW_STAGES:
        full_command = list(command)
        if label == "refresh pipeline":
            full_command.extend(["--as-of", as_of])
        stage = _run_stage(label, full_command)
        results.append(stage)
        if stage["returncode"] != 0:
            return {
                "mode": "fast_private_preview",
                "returncode": stage["returncode"],
                "results": results,
                "stdout_tail": stage["stdout_tail"],
                "stderr_tail": stage["stderr_tail"],
            }
    public_mutations = _public_artifact_mutation_findings(
        public_hashes_before,
        _public_artifact_hashes(),
    )
    if public_mutations:
        return _failed_fast_review_result("public artifact stability", public_mutations)
    return {
        "mode": "fast_private_preview",
        "returncode": 0,
        "results": results,
        "stdout_tail": "",
        "stderr_tail": "",
    }


def run_release_check(
    as_of: str,
    *,
    full_release_check: bool = False,
    skip_public_head_stability: bool = False,
    website_root: pathlib.Path | None = None,
) -> dict[str, Any]:
    if not full_release_check:
        return run_fast_review_check(
            as_of,
            skip_public_head_stability=skip_public_head_stability,
        )
    command = [PY, "release_snapshot.py", "--check", "--as-of", as_of]
    if website_root is not None:
        command.extend(["--website-root", str(website_root)])
    stage = _run_stage("full release check", command)
    return {
        "mode": "full_public_release_check",
        **stage,
    }


def latest_reviewed_sitrep_target() -> dict[str, Any]:
    try:
        rows = sitrep_promotions.load_reviewed_promotions()
    except sitrep_promotions.SitRepPromotionError as exc:
        return {"status": "failed", "reason": str(exc), "release_as_of": ""}
    latest = max(rows, key=lambda row: (str(row["data_as_of"]), int(row["sitrep_number"])))
    return {
        "status": "ok",
        "release_as_of": str(latest["data_as_of"]),
        "sitrep_number": latest["sitrep_number"],
        "source_id": latest["source_id"],
        "published_at": latest["published_at"],
        "basis": "latest_reviewed_sitrep_promotion",
    }


def reviewed_sitrep_for_data_as_of(data_as_of: str) -> dict[str, Any] | None:
    if not data_as_of:
        return None
    try:
        rows = sitrep_promotions.load_reviewed_promotions()
    except sitrep_promotions.SitRepPromotionError:
        return None
    matches = [row for row in rows if str(row.get("data_as_of")) == data_as_of]
    if not matches:
        return None
    return max(matches, key=lambda row: int(row["sitrep_number"]))


def resolve_release_target(
    prep_as_of: str,
    explicit_release_as_of: str,
    *,
    prefer_latest_reviewed_sitrep: bool,
) -> dict[str, Any]:
    if explicit_release_as_of:
        target = {
            "status": "ok",
            "release_as_of": explicit_release_as_of,
            "basis": "explicit_release_as_of",
        }
        reviewed = reviewed_sitrep_for_data_as_of(explicit_release_as_of)
        if reviewed:
            target.update({
                "sitrep_number": reviewed["sitrep_number"],
                "source_id": reviewed["source_id"],
                "published_at": reviewed["published_at"],
            })
        return target
    if prefer_latest_reviewed_sitrep:
        return latest_reviewed_sitrep_target()
    return {"status": "ok", "release_as_of": prep_as_of, "basis": "prep_as_of"}


def run_sitrep_promotion_gate(require_through: str) -> dict[str, Any]:
    try:
        result = sitrep_promotion_gate.validate(require_through=require_through)
    except sitrep_promotions.SitRepPromotionError as exc:
        return {"status": "failed", "returncode": 1, "reason": str(exc)}
    return {"status": "ok", "returncode": 0, **result}


def resolve_review_snapshot_date(
    explicit_snapshot_date: str,
    *,
    reviewed_release_target: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Choose the website review date from source-publication readiness.

    The website now uses publication-state snapshots: the route date is the
    latest completed source-publication date, while the analytic model endpoint
    may still be an earlier report/data date. Falling back to the wall-clock
    prep date creates fake daily snapshots and breaks the live standard.
    """
    if explicit_snapshot_date:
        return {
            "snapshot_date": explicit_snapshot_date,
            "basis": "explicit_override",
            "ready": None,
            "reason": "operator supplied --snapshot-date",
            "latest_source_date": explicit_snapshot_date,
        }
    if reviewed_release_target and reviewed_release_target.get("source_id"):
        release_as_of = str(reviewed_release_target.get("release_as_of") or "")
        if release_as_of:
            return {
                "snapshot_date": release_as_of,
                "basis": "reviewed_sitrep_promotion",
                "ready": True,
                "reason": (
                    "reviewed SitRep promotion is a completed publication-state "
                    "source outside manifest.json"
                ),
                "latest_source_date": str(reviewed_release_target.get("published_at") or release_as_of)[:10],
                "source_id": reviewed_release_target.get("source_id"),
                "sitrep_number": reviewed_release_target.get("sitrep_number"),
            }

    if not release_snapshot.OUT_PATH.exists():
        return {
            "snapshot_date": "",
            "basis": "unresolved",
            "ready": False,
            "reason": f"missing pipeline output: {release_snapshot.OUT_PATH}",
            "latest_source_date": "",
        }

    summary = _load_json(release_snapshot.OUT_PATH)
    last_analytic_date = str(summary.get("as_of", ""))[:10]
    manifest = (
        _load_json(release_snapshot.MANIFEST_PATH)
        if release_snapshot.MANIFEST_PATH.exists()
        else {"entries": []}
    )
    verdict = release_snapshot.detect_snapshot_readiness(
        manifest,
        last_analytic_date,
        dt.datetime.now(dt.timezone.utc),
        covered_through=release_snapshot.released_coverage_through(summary, manifest),
    )
    latest_source_date = str(verdict.get("latest_source_date") or "")
    if verdict.get("ready") and latest_source_date:
        return {
            "snapshot_date": latest_source_date,
            "basis": "latest_completed_source_publication_date",
            **verdict,
        }
    return {
        "snapshot_date": last_analytic_date,
        "basis": "analytic_as_of_no_new_completed_source_publication",
        **verdict,
    }


def sync_review_website(website_root: pathlib.Path, snapshot_date: str, *, dry_run: bool = False) -> dict[str, Any]:
    script = website_root / "lib" / "scripts" / "sync-bdbv-lovs.py"
    if not script.exists():
        return {"status": "skipped", "reason": f"missing {script}"}
    try:
        source_head = subprocess.run(
            ["git", "rev-parse", "--verify", "HEAD^{commit}"],
            cwd=REPO_ROOT, text=True, capture_output=True, check=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return {"status": "failed", "reason": "cannot resolve the LOVS source commit", "returncode": 1}
    if len(source_head) not in (40, 64) or any(char not in "0123456789abcdef" for char in source_head):
        return {"status": "failed", "reason": "LOVS source commit is not a full Git object ID", "returncode": 1}
    command = [
        PY,
        str(script),
        "--website-root",
        str(website_root),
        "--lovs-root",
        str(REPO_ROOT),
        "--expected-lovs-commit",
        source_head,
        "--snapshot-date",
        snapshot_date,
    ]
    if dry_run:
        command.append("--dry-run")
    result = subprocess.run(
        command,
        cwd=website_root.parents[1],
        text=True,
        capture_output=True,
        check=False,
    )
    return {
        "status": "ok" if result.returncode == 0 else "failed",
        "returncode": result.returncode,
        "dry_run": dry_run,
        "source_commit": source_head,
        "stdout_tail": result.stdout[-3000:],
        "stderr_tail": result.stderr[-3000:],
    }


def should_sync_review_website(review_snapshot_date: dict[str, Any], explicit_snapshot_date: str) -> bool:
    """Return true when prep should overwrite a website review snapshot."""
    return bool(explicit_snapshot_date) or (
        review_snapshot_date.get("basis") in {
            "latest_completed_source_publication_date",
            "reviewed_sitrep_promotion",
        }
    )


def run_website_gates(website_root: pathlib.Path, *, require_bundle: bool = False) -> dict[str, Any]:
    """Run focused website gates for the local BDBV review surface."""
    checkout_root = website_root.parents[1]
    bundle = website_bundle_parity.check_website_bundle_parity(REPO_ROOT, website_root)
    commands = [
        [
            "npm",
            "--workspace",
            "@arcede/site",
            "run",
            "test",
            "--",
            "--run",
            "tests/bdbv-date-semantics.test.ts",
            "tests/bdbv-evidence-copy.test.ts",
        ],
        ["npx", "tsc", "-p", "apps/site/tsconfig.json", "--noEmit"],
        ["npm", "--workspace", "@arcede/site", "run", "lint", "--", "--quiet"],
    ]
    results = []
    ok = bundle["status"] == "ok" or (not require_bundle and bundle["status"] == "skipped")
    for command in commands:
        result = subprocess.run(
            command,
            cwd=checkout_root,
            text=True,
            capture_output=True,
            check=False,
        )
        ok = ok and result.returncode == 0
        results.append({
            "command": command,
            "returncode": result.returncode,
            "stdout_tail": result.stdout[-2000:],
            "stderr_tail": result.stderr[-2000:],
        })
    return {
        "status": "ok" if ok else "failed",
        "website_bundle_parity": bundle,
        "results": results,
    }


def verify_tournament_website_publication(
    website_root: pathlib.Path, expected_lovs_commit: str
) -> dict[str, Any]:
    """Read back the exact tournament files that a live website would serve."""
    script = website_root / "lib" / "scripts" / "sync-bdbv-lovs.py"
    if not script.is_file() or not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", expected_lovs_commit):
        return {"status": "failed", "reason": "site verifier or source commit is missing"}
    try:
        result = subprocess.run(
            [
                PY, str(script), "--verify-tournament-publication",
                "--website-root", str(website_root),
                "--lovs-root", str(REPO_ROOT),
                "--expected-lovs-commit", expected_lovs_commit,
            ],
            cwd=website_root.parents[1], text=True, capture_output=True, check=False,
        )
    except OSError as exc:
        return {"status": "failed", "reason": f"site verifier could not run ({type(exc).__name__})"}
    if result.returncode != 0:
        return {
            "status": "failed", "returncode": result.returncode,
            "stdout_tail": result.stdout[-2000:], "stderr_tail": result.stderr[-2000:],
        }

    def same_public_values(source: Any, public: Any) -> bool:
        if type(source) is not type(public):
            return False
        if isinstance(public, dict):
            return all(key in source and same_public_values(source[key], value)
                       for key, value in public.items())
        if isinstance(public, list):
            return len(source) == len(public) and all(
                same_public_values(left, right) for left, right in zip(source, public)
            )
        return source == public

    try:
        source = json.loads(release_snapshot.OUT_PATH.read_bytes())["model_tournament"]
        public_path = website_root / "app" / "bdbv-2026" / "_data" / "model-tournament-status.json"
        public_bytes = public_path.read_bytes()
        public = json.loads(public_bytes)
        receipt = json.loads((
            website_root / "lib" / "generated" / "bdbv-model-tournament-source-receipt.json"
        ).read_bytes())
        if not all(isinstance(value, dict) for value in (source, public, receipt)):
            raise ValueError("tournament payload is malformed")
        required = {
            "schema_version", "outbreak_id", "evaluated_as_of", "status",
            "control", "cadence", "model_registry", "next_eligible_round",
            "rounds", "honesty_notes",
        }
        round_keys = {"count", "frozen", "active", "awaiting_resolution", "resolved", "evaluated"}
        if not required.issubset(public) or not isinstance(public["rounds"], dict):
            raise ValueError("public tournament lifecycle fields are missing")
        if not round_keys.issubset(public["rounds"]):
            raise ValueError("public tournament round groups are missing")
        required_nested = {
            "control": {"state"},
            "cadence": {"cadence_days"},
            "model_registry": {"model_count", "eligible_model_count", "by_readiness", "models"},
            "next_eligible_round": {"round_id", "status"},
        }
        if any(not isinstance(public[name], dict) or not keys.issubset(public[name])
               for name, keys in required_nested.items()):
            raise ValueError("public tournament detail fields are missing")
        if not isinstance(public["model_registry"]["models"], list) or any(
            not isinstance(model, dict) or not {"model_id", "readiness"}.issubset(model)
            for model in public["model_registry"]["models"]
        ):
            raise ValueError("public tournament model identities are missing")
        for group in round_keys - {"count"}:
            if not isinstance(public["rounds"][group], list) or any(
                not isinstance(row, dict) or not {"round_id", "status", "window_start", "window_end"}.issubset(row)
                for row in public["rounds"][group]
            ):
                raise ValueError("public tournament round identities are missing")
        if source["evaluated_as_of"] != _today_utc() or not same_public_values(source, public):
            raise ValueError("public tournament values differ from current canonical source")
        expected_receipt = {
            "schema_version": "bdbv-model-tournament-source-receipt/v1",
            "source_repository": "https://github.com/ArcedeDev/bdbv-2026-lovs.git",
            "source_commit": expected_lovs_commit,
            "source_contract_sha256": hashlib.sha256(json.dumps(
                source, sort_keys=True, separators=(",", ":")
            ).encode("utf-8")).hexdigest(),
            "public_contract_sha256": hashlib.sha256(public_bytes).hexdigest(),
        }
        if receipt != expected_receipt:
            raise ValueError("public tournament source receipt differs from canonical source")
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        return {"status": "failed", "reason": f"independent tournament readback failed ({exc})"}
    return {"status": "ok", "returncode": 0, "source_commit": expected_lovs_commit}


def review_rows(report: dict[str, Any]) -> list[dict[str, Any]]:
    rows = []
    for row in report.get("sources", []):
        if row.get("needs_review") or row.get("extracted_counts"):
            rows.append({
                "registry_id": row.get("registry_id"),
                "title": row.get("title"),
                "url": row.get("url"),
                "capture_backend": row.get("capture_backend"),
                "latest_detected_date": row.get("latest_detected_date"),
                "extracted_counts": row.get("extracted_counts") or {},
                "review_reasons": row.get("review_reasons") or [],
            })
    return rows


def auto_pull_candidates(rows: list[dict[str, Any]], as_of: str) -> list[dict[str, Any]]:
    pulled = []
    for row in rows:
        registry_id = row.get("registry_id")
        if registry_id not in AUTO_PULL_REGISTRY_IDS:
            continue
        code = source_ingest.pull_source(registry_id, as_of)
        pulled.append({
            "registry_id": registry_id,
            "status": "pulled_to_private_dropbox" if code == 0 else "pull_failed",
            "returncode": code,
            "note": (
                "Bytes and sidecars are staged only. A reviewer must confirm "
                "table/date semantics before manifest ingest."
            ),
        })
    return pulled


def propose_sitrep_promotion_candidates(pulled: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not any(
        row.get("registry_id") == "insp-wordpress-sitrep-feed"
        and row.get("status") == "pulled_to_private_dropbox"
        for row in pulled
    ):
        return []
    result = subprocess.run(
        [PY, "sitrep_promotion_extract.py", "--latest-from-dropbox"],
        cwd=REPO_ROOT,
        text=True,
        capture_output=True,
        check=False,
    )
    return [{
        "registry_id": "insp-wordpress-sitrep-feed",
        "status": "candidate_proposed" if result.returncode == 0 else "candidate_failed",
        "returncode": result.returncode,
        "stdout_tail": result.stdout[-2000:],
        "stderr_tail": result.stderr[-2000:],
        "note": (
            "Candidate promotion JSON is fail-closed and not model-ready until "
            "figures, date semantics, review status, and evidence_chain_id are filled."
        ),
    }]


def run_live_publish(
    *,
    website_root: pathlib.Path,
    deploy_command: str,
    enabled: bool,
) -> dict[str, Any] | None:
    if not enabled:
        return None
    if os.environ.get("LOVS_ALLOW_LIVE_PUBLISH") != "1":
        return {
            "status": "blocked",
            "reason": "set LOVS_ALLOW_LIVE_PUBLISH=1 to allow live publication",
        }
    if not deploy_command.strip():
        return {
            "status": "blocked",
            "reason": "no deploy command supplied; set --deploy-command or LOVS_WEBSITE_DEPLOY_COMMAND",
        }
    result = subprocess.run(
        shlex.split(deploy_command),
        cwd=website_root.parents[1],
        text=True,
        capture_output=True,
        check=False,
    )
    return {
        "status": "ok" if result.returncode == 0 else "failed",
        "returncode": result.returncode,
        "command": deploy_command,
        "stdout_tail": result.stdout[-3000:],
        "stderr_tail": result.stderr[-3000:],
    }


def write_prep_packet(packet: dict[str, Any], as_of: str, slot_id: str | None) -> pathlib.Path:
    PREP_DIR.mkdir(parents=True, exist_ok=True)
    suffix = f"-{slot_id}" if slot_id else "-full"
    path = PREP_DIR / f"bdbv-2026-{as_of}{suffix}-prep.json"
    path.write_text(json.dumps(packet, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def _weekly_status(today: dt.date) -> dict:
    """Inspect fetched origin branches only. A branch does not prove on-time arrival."""
    from lovs.forecast.weekly import targets, truth

    def git(*args):
        return subprocess.check_output(
            ["git", "-C", str(REPO_ROOT), *args], text=True, stderr=subprocess.DEVNULL, timeout=12,
        )

    due = targets.registration_day(today)
    next_day = due + dt.timedelta(days=7)
    report = {"expected": due.isoformat(), "deadline": targets.deadline(due).isoformat(),
              "next": next_day.isoformat(), "next_deadline": targets.deadline(next_day).isoformat(),
              "state": "no_fetched_branch"}
    try:
        prefix = "refs/remotes/origin/bdbv-weekly-"
        refs = git("for-each-ref", "--format=%(objectname) %(refname)", prefix + "*")
        branches = {}
        for line in refs.splitlines():
            sha, ref = line.split(" ", 1)
            try:
                day = dt.date.fromisoformat(ref.removeprefix(prefix))
            except ValueError:
                continue
            if day <= due and targets.registration_day(day) == day:
                branches[day] = sha
        if not branches:
            return report
        day = max(branches)
        base = f"{branches[day]}:data/weekly-forecasts"
        manifest = json.loads(git("show", f"{base}/{day}/manifest.json"))
        if manifest["registration_day"] != day.isoformat():
            raise ValueError("registration mismatch")
        report.update(latest=day.isoformat(), commit=branches[day], cutoff=manifest["cutoff"],
                      state="fetched" if day == due else "behind")
        path = f"results/{day}.csv"
        if not git("ls-tree", "--name-only", branches[day], "--", f"data/weekly-forecasts/{path}"):
            report["results"] = "unavailable"
            return report
        resolved, settled, pending = [], [], {}
        for row in csv.DictReader(io.StringIO(git("show", f"{base}/{path}"))):
            end = dt.date.fromisoformat(row["target_end"])
            if end > today:
                continue
            if row["status"] in ("resolved_yes", "resolved_no"):
                resolved.append(end)
                if row["value_kind"] == "settled":
                    settled.append(end)
            elif row["status"] in ("pending", "pending_boundary"):
                key = end.isoformat()
                pending[key] = pending.get(key, 0) + 1
        report.update(last_scored=max(resolved).isoformat() if resolved else None,
                      last_settled=max(settled).isoformat() if settled else None,
                      pending=pending, settlement={k: truth.settle_time(dt.date.fromisoformat(k)).isoformat()
                                                   for k in sorted(pending)})
    except (subprocess.SubprocessError, OSError, KeyError, TypeError, ValueError, csv.Error) as error:
        report.update(state="unavailable", reason=type(error).__name__)
    return report


def forecast_status(as_of: str, live: dict | None = None) -> dict:
    """Read the release projections. The release gate verifies approvals once."""
    def read(path: pathlib.Path) -> dict:
        if not path.is_file():
            return {}
        return json.loads(path.read_text(encoding="utf-8"))

    if live is None:
        live = read(release_snapshot.OUT_PATH)
    as_of = as_of[:10]
    tournament = live.get("model_tournament") or {}
    registry = read(REPO_ROOT / "data" / "public_calibration_status.json")
    # Publication overdue counts include the registered evidence grace. Trigger
    # review on the due day without changing that historical determination.
    calibration = {key: registry.get(key) for key in (
        "snapshot_date", "open_commitments", "next_resolution_date", "overdue_open_commitments")}
    due = calibration["next_resolution_date"]
    calibration["review_due"] = due <= as_of if due else (False if registry else None)
    rounds = tournament.get("rounds") or {}
    # A later cycle can close an active round before another snapshot is published.
    waiting = [*rounds.get("awaiting_resolution", []),
               *(r for r in rounds.get("active", []) if r["window_end"] < as_of)]
    return {
        "weekly": _weekly_status(dt.date.fromisoformat(as_of)),
        "calibration": calibration,
        "tournament": {
            "evaluated_as_of": tournament.get("evaluated_as_of"),
            "status": tournament.get("status", "unavailable"),
            "awaiting_review": [row["round_id"] for row in waiting],
            "next_freeze": (tournament.get("next_eligible_round") or {}).get("first_eligible_freeze_date"),
        },
    }


def run_prep(args: argparse.Namespace) -> int:
    as_of = args.as_of or _today_utc()
    if args.full_cycle_release:
        args.auto_pull = True
        args.build_review_snapshot = True
        args.full_release_check = True
        args.website_gates = True
    if args.publish_live:
        args.build_review_snapshot = True
        args.website_gates = True
    generated_at = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    earth = earth_awake() if args.earth_awake else {"status": "skipped"}

    live_code = source_ingest.live_check(as_of, slot_id=args.slot)
    freshness_path = _freshness_path(as_of, args.slot)
    report = _load_json(freshness_path) if freshness_path.exists() else {}
    rows = review_rows(report)
    pulled = auto_pull_candidates(rows, as_of) if args.auto_pull else []
    sitrep_candidates = propose_sitrep_promotion_candidates(pulled) if args.auto_pull else []

    release_check = None
    release_target = resolve_release_target(
        as_of,
        args.release_as_of,
        prefer_latest_reviewed_sitrep=args.full_cycle_release,
    )
    release_as_of = release_target.get("release_as_of") or as_of
    sitrep_gate = None
    review_snapshot_date = None
    website_sync = None
    website_gates = None
    tournament_website_verification = None
    live_publish = None
    if args.build_review_snapshot:
        if release_target["status"] != "ok":
            release_check = {
                "mode": "release_target",
                "returncode": 1,
                "reason": release_target.get("reason"),
            }
        else:
            if args.full_release_check:
                sitrep_gate = run_sitrep_promotion_gate(str(release_as_of))
            if sitrep_gate and sitrep_gate["status"] != "ok":
                release_check = {
                    "mode": "sitrep_promotion_gate",
                    "returncode": sitrep_gate["returncode"],
                    "reason": sitrep_gate.get("reason"),
                }
            else:
                release_check = run_release_check(
                    str(release_as_of),
                    full_release_check=args.full_release_check and not args.publish_live,
                    skip_public_head_stability=args.interim_public_precycle_dry_run,
                    website_root=args.website_root,
                )
        if args.publish_live and release_check["returncode"] == 0:
            try:
                current_summary = _load_json(release_snapshot.OUT_PATH)
                tournament_problems = release_snapshot.check_model_tournament_status(
                    current_summary, release_day=dt.datetime.now(dt.timezone.utc).date()
                )
            except (OSError, ValueError, TypeError) as exc:
                tournament_problems = [f"cannot read generated tournament status ({type(exc).__name__})"]
            if tournament_problems:
                release_check = {
                    "mode": "model_tournament_projection_gate",
                    "returncode": 1,
                    "reason": "; ".join(tournament_problems),
                }
        if release_check["returncode"] == 0:
            review_snapshot_date = resolve_review_snapshot_date(
                args.snapshot_date,
                reviewed_release_target=release_target if args.full_cycle_release else None,
            )
            snapshot_date = review_snapshot_date.get("snapshot_date") or as_of
            if should_sync_review_website(review_snapshot_date, args.snapshot_date):
                website_sync = sync_review_website(
                    args.website_root,
                    snapshot_date,
                    dry_run=args.website_sync_dry_run,
                )
                if args.website_gates and website_sync["status"] == "ok":
                    if args.website_sync_dry_run:
                        website_gates = {
                            "status": "skipped",
                            "reason": "website sync was dry-run; parity/type gates require written website files",
                        }
                    else:
                        website_gates = run_website_gates(
                            args.website_root, require_bundle=args.publish_live
                        )
            else:
                website_sync = {
                    "status": "skipped",
                    "reason": (
                        "no new completed publication-state snapshot; preserving "
                        "the existing website route instead of overwriting it with "
                        "the current analytic output"
                    ),
                    "snapshot_date": snapshot_date,
                    "basis": review_snapshot_date.get("basis"),
                }
        else:
            website_sync = {
                "status": "skipped",
                "reason": f"{release_check.get('mode', 'release_check')} failed",
            }
        if (
            args.publish_live
            and release_check["returncode"] == 0
            and (website_sync or {}).get("status") == "ok"
            and not (website_sync or {}).get("dry_run")
            and website_gates is not None
            and website_gates["status"] == "ok"
        ):
            try:
                synced_source = release_snapshot.OUT_PATH.read_bytes()
            except OSError as exc:
                release_check = {
                    "mode": "full_public_release_check",
                    "returncode": 1,
                    "reason": f"cannot read synced source output ({type(exc).__name__})",
                }
            else:
                release_check = run_release_check(
                    str(release_as_of), full_release_check=True, website_root=args.website_root
                )
                if release_check["returncode"] == 0:
                    try:
                        source_after_check = release_snapshot.OUT_PATH.read_bytes()
                    except OSError as exc:
                        source_after_check = None
                        reason = f"cannot read checked source output ({type(exc).__name__})"
                    else:
                        reason = "source output changed after website sync; rerun the release cycle"
                    if source_after_check != synced_source:
                        release_check = {
                            "mode": "full_public_release_check",
                            "returncode": 1,
                            "reason": reason,
                        }
        ready_for_publication = (
            args.publish_live
            and live_code == 0
            and all(row.get("returncode") == 0 for row in sitrep_candidates)
            and release_check["returncode"] == 0
            and release_check.get("mode") == "full_public_release_check"
            and (website_sync or {}).get("status") == "ok"
            and not (website_sync or {}).get("dry_run")
            and website_gates is not None
            and website_gates["status"] == "ok"
        )
        if ready_for_publication:
            tournament_website_verification = verify_tournament_website_publication(
                args.website_root, (website_sync or {}).get("source_commit", "")
            )
        if (
            ready_for_publication
            and tournament_website_verification is not None
            and tournament_website_verification["status"] == "ok"
        ):
            live_publish = run_live_publish(
                website_root=args.website_root,
                deploy_command=args.deploy_command or os.environ.get("LOVS_WEBSITE_DEPLOY_COMMAND", ""),
                enabled=True,
            )
        elif args.publish_live:
            live_publish = {
                "status": "blocked",
                "reason": "release, real website sync, and website gates must pass before live publish",
            }

    packet = {
        "schema_version": 1,
        "outbreak_id": "bdbv-uga-cod-2026",
        "as_of": as_of,
        "slot_id": args.slot,
        "generated_at": generated_at,
        "forecasts": forecast_status(as_of),
        "purpose": (
            "Autonomous BDBV snapshot prep. Full-cycle release mode can regenerate "
            "LOVS artifacts, export the public-health workbook, sync the website, "
            "and publish only after reviewed SitRep promotion and website gates pass. "
            "Unreviewed source claims are never promoted."
        ),
        "earth_awake": earth,
        "freshness_report": str(freshness_path.relative_to(REPO_ROOT)) if freshness_path.exists() else None,
        "freshness_summary": report.get("summary", {}),
        "review_queue": rows,
        "auto_pulled": pulled,
        "sitrep_promotion_candidates": sitrep_candidates,
        "release_target": release_target,
        "release_as_of": release_as_of,
        "sitrep_promotion_gate": sitrep_gate,
        "release_check": release_check,
        "review_snapshot_date": review_snapshot_date,
        "website_sync": website_sync,
        "website_gates": website_gates,
        "tournament_website_verification": tournament_website_verification if args.publish_live else None,
        "live_publish": live_publish,
    }
    packet_path = write_prep_packet(packet, as_of, args.slot)
    if args.earth_agent_id:
        packet["earth_journal"] = earth_tool_call(
            "write_agent_journal",
            {
                "agent_id": args.earth_agent_id,
                "entry": summarize_for_journal(packet, packet_path),
                "source_harness": "daily_snapshot_prep.py",
                "entry_type": "daily_snapshot_prep",
                "source_channel": "cron" if args.slot else "manual",
            },
        )
        packet_path = write_prep_packet(packet, as_of, args.slot)
    if not args.skip_health_report:
        health = daily_prep_health.build_health_report(as_of, args.slot)
        health_path = daily_prep_health.write_health_report(health)
        packet["health_report"] = str(health_path.relative_to(REPO_ROOT))
        packet["health_traffic_light"] = health["traffic_light"]
        packet_path = write_prep_packet(packet, as_of, args.slot)
    print(f"prep_packet={packet_path}")
    print(f"review_items={len(rows)} auto_pulled={len(pulled)}")
    if args.build_review_snapshot:
        print(f"release_as_of={release_as_of} basis={release_target.get('basis')}")
    if website_sync:
        snapshot_date = (
            review_snapshot_date or {"snapshot_date": args.snapshot_date or as_of}
        ).get("snapshot_date")
        print(f"website_sync={website_sync.get('status')} snapshot_date={snapshot_date}")
    if website_gates:
        print(f"website_gates={website_gates.get('status')}")
    print("forecasts=" + json.dumps(packet["forecasts"], sort_keys=True))
    if packet.get("health_report"):
        print(f"health_report={packet['health_report']} traffic_light={packet['health_traffic_light']}")
    if live_publish:
        print(f"live_publish={live_publish.get('status')}")
    return 0 if (
        live_code == 0
        and (not release_check or release_check["returncode"] == 0)
        and all(row.get("returncode") == 0 for row in sitrep_candidates)
        and (not website_sync or website_sync.get("status") in {"ok", "skipped"})
        and (not website_gates or website_gates["status"] in {"ok", "skipped"})
        and (not live_publish or live_publish["status"] == "ok")
    ) else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--as-of", default="", help="Prep date in YYYY-MM-DD; defaults to current UTC date.")
    parser.add_argument("--slot", default=None, help="Optional source schedule slot to run.")
    parser.add_argument("--earth-awake", action="store_true", help="Initialize installed Earth MCP before prep.")
    parser.add_argument("--auto-pull", action="store_true", help="Stage supported review sources in the private dropbox.")
    parser.add_argument(
        "--full-cycle-release",
        action="store_true",
        help=(
            "Run the reviewed-SitRep full-cycle path: auto-pull, full public "
            "release check, website sync, website gates, and optional live publish."
        ),
    )
    parser.add_argument(
        "--build-review-snapshot",
        action="store_true",
        help=(
            "Run the fast private preview pipeline and sync an unpublished website "
            "review snapshot. Use --full-release-check for the slower public gate."
        ),
    )
    parser.add_argument(
        "--full-release-check",
        action="store_true",
        help="With --build-review-snapshot, run full release_snapshot.py --check instead of fast private preview.",
    )
    # Temporary freeze bridge through ~2026-06-19: skip only the initial
    # public artifact HEAD byte-stability leg for interim dry runs.
    parser.add_argument(
        "--interim-public-precycle-dry-run",
        action="store_true",
        help=(
            "Temporary freeze bridge for interim engine-ref dry runs: skip only the "
            "fast-preview precycle data/public_* HEAD byte-stability comparison. "
            "Calibration, orphan, and post-stage mutation guards stay armed. "
            "Remove this flag or clean the tree after the public-package freeze lifts."
        ),
    )
    parser.add_argument(
        "--release-as-of",
        default="",
        help=(
            "LOVS analytic data date to build in YYYY-MM-DD. In --full-cycle-release, "
            "defaults to the latest reviewed SitRep promotion data date."
        ),
    )
    parser.add_argument(
        "--website-gates",
        action="store_true",
        help="After website sync, run canonical bundle parity, focused BDBV website tests, typecheck, and lint.",
    )
    parser.add_argument(
        "--website-sync-dry-run",
        action="store_true",
        help="Preview website sync writes without modifying the website checkout.",
    )
    parser.add_argument(
        "--publish-live",
        action="store_true",
        help=(
            "After all gates pass and real website sync completes, run the configured "
            "live deploy command. Requires LOVS_ALLOW_LIVE_PUBLISH=1."
        ),
    )
    parser.add_argument(
        "--deploy-command",
        default=os.environ.get("LOVS_WEBSITE_DEPLOY_COMMAND", ""),
        help="Command to publish the website live, e.g. a Vercel deploy wrapper.",
    )
    parser.add_argument(
        "--skip-health-report",
        action="store_true",
        help="Do not write the generated daily prep health report.",
    )
    parser.add_argument(
        "--snapshot-date",
        default="",
        help=(
            "Website review snapshot date override. By default, derive the date "
            "from release_snapshot.py source-publication readiness, not wall clock."
        ),
    )
    parser.add_argument(
        "--website-root",
        type=pathlib.Path,
        default=DEFAULT_WEBSITE_ROOT,
        help=f"Path to apps/site review worktree (default: {DEFAULT_WEBSITE_ROOT}).",
    )
    parser.add_argument(
        "--earth-agent-id",
        default=DEFAULT_EARTH_AGENT_ID,
        help=(
            "Earth agent journal to update after prep. Defaults to LOVS_EARTH_AGENT_ID; "
            "empty disables journaling."
        ),
    )
    return run_prep(parser.parse_args(argv))


if __name__ == "__main__":
    raise SystemExit(main())

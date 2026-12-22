<!-- SPDX-License-Identifier: CC-BY-4.0 -->

# Snapshot release pipeline

This repository publishes dated, immutable snapshots of the BDBV-2026 LOVS
analysis. This document is both the runbook for releasing a new snapshot when
new public data is reported, and the design contract the release tooling
follows.

## Principles (non-negotiable)

- **Snapshots are immutable.** A released snapshot (its data, its calibration
  points, and its resolution date) is never edited after commit. New
  information produces a NEW dated snapshot. This is the pre-commitment
  integrity the calibration scoring depends on.
- **Every figure traces to a dated, byte-archived source.** No hardcoded
  counts. Counts and the public-reporting timeline derive from the SHA-256
  archive in `data/bundibugyo-2026/manifest.json`.
- **Calibration points are pinned once and carried forward unchanged.** A data
  refresh must never re-derive or overwrite an already-pinned calibration
  point. See "Calibration and resolution" below.
- Stdlib-only Python for everything that makes an output; byte-deterministic HTML and
  SVG for a fixed snapshot; dates derived from the snapshot, never from the wall clock.
  The one outside dependency is pypdf, pinned in `requirements.txt`, which only the
  brief PDF gate uses to read the PDF back.

## The release command

```bash
python release_snapshot.py                             # default --check: regenerate + verify, no commit
python release_snapshot.py --as-of YYYY-MM-DD          # also assert the built snapshot date
python release_snapshot.py --with-website              # also dry-run the website sync (sibling repo)
python release_snapshot.py --commit                    # release after the review gate (type "release")
python release_snapshot.py --commit --yes              # non-interactive confirm (CI)
```

One command builds the snapshot from the manifest plus the active calibration
ledger, computes the LOVS modules, renders the brief, exports the public-health
dataset, and runs the full test suite. It then proves byte-determinism (every
generated artifact, including `brief.pdf`, is identical on a second run) and
prints a review gate: snapshot date, reconciled counts, carried-forward
calibration points, and resolution date. Nothing is committed without explicit
`--commit` plus an operator confirmation. Source ingest (step 1 below) stays a
deliberate manual promotion step; scheduled source-prep jobs may run
`daily_snapshot_prep.py --slot <slot>` throughout the day. Those jobs write
freshness reports, review packets, and ignored health reports, may stage
supported source bytes in the private dropbox, and may refresh the unpublished
RC website snapshot for review, but they do not update the manifest, commit,
push, or publish. Run `python3 daily_snapshot_health.py --as-of <date>
--live-public-check` before publication to verify local generated deliverables
match the currently served `arcede.com` spreadsheet artifacts. Sources marked
`extractor_backend: air_preferred` should be pulled with AIR when ordinary HTTP
fetching cannot capture the full page/post text; AIR is an extraction backend,
not a publication gate. When AIR is reached through Earth, use
`research_import_from_urls` as a capture/staging smoke test and then route the
captured text, direct URL/status id, timestamp, author context, and
screenshot/hash through the same source-ingest archive and evidence-chain
review. A profile page or news paraphrase can create a watch signal, but it
cannot promote a social-post claim into scored counts. The website lives in a
separate repo and is synced with `--with-website`, then committed there.

The command also runs the release gates that catch the May 22 failure mode:
`snapshot_preflight.py --as-of <date>` verifies official per-health-zone source
coverage, `python -m lovs.lovs_evidence` verifies evidence chains and their
manifest/registry/artifact anchors, `python -m lovs.source_registry_gate`
verifies recurring-source roles, licenses, and non-count covariate boundaries,
`python -m lovs.snapshot_contract --check-text --check-dataset` writes and
validates `data/snapshot_contract.json` as the canonical data contract, checks
the headline-vs-zone-attributed-vs-unallocated count partition, and rejects
stale narrative or spreadsheet drift. `sync_to_website.py --dry-run` validates
the website-shaped payload and generated copy, the website source scan blocks a
reintroduced sidebar/page link to the PDF brief while the workbook remains the
canonical appendix, and the public-surface leak scan checks the brief, dataset,
snapshot JSON, contract JSON, and spreadsheet XML for internal tooling or
local-path strings.

The brief PDF gate runs first, straight after the pipeline stages and before the
test suite, so a stale or missing PDF stops the check in seconds. The render stage
runs `make_brief.py --require-pdf`: any earlier `deliverables/brief.pdf` is deleted
before Chrome is looked for, and a missing Chrome or a failed render stops the
check. The gate (`python3 -m lovs.brief_pdf --check`) then reads the PDF's own
page 1 with pypdf (install it once with
`python3 -m pip install --require-hashes -r requirements.txt`; without it the gate
fails and says so) and fails unless it prints the snapshot date and the headline (DRC, Uganda
and DRC + Uganda confirmed cases, confirmed deaths) of
`data/live-bdbv-2026-output.json` and `data/snapshot_contract.json`.
`tests/test_brief_pdf.py` holds the committed PDF to the committed snapshot in
CI, and the evidence-server cadence checks the website's copy against this PDF
for each cycle. `make_brief.py` run by hand without the flag is best-effort:
without Chrome it ends with no PDF and says so. The check prints each stage's
time; on 2026-11-22 the render stage took 16 s, of which the Chrome render was
1.4 s.

## Runbook: releasing a snapshot

1. **Ingest new source(s).** Fetch each new public report, byte-archive it
   under `data/bundibugyo-2026/raw/<sha256>`, and add a manifest entry
   (`published_at`, `publisher`, `source_tier`, `url`, `content_hash`, and
   `normalized_content` figures). For restricted-bytes sources set
   `raw_bytes_relpath: null` and `raw_archive_status: private_restricted_bytes`
   and keep the hash for provenance. Open covariate/geospatial packages such as
   Flowminder and HOT OSM do not enter `outbreak_manifest`; record package and
   resource metadata in `data/external_sources/bdbv-2026.open-covariate-sources.json`
   and publish derived outputs only after a separate sensitivity pass.
   **Outside death checks.** If a new independent estimate of deaths in one
   place has been published (a satellite or cemetery grave count, a mortality
   survey), add it to `lovs/external_death_checks.py` now, before the release
   command builds the snapshot: its source, its kind, method and publication date,
   the health zone (never a burial site, a coordinate or a person), the
   official figure as a range on the same basis (from the zone row alone to
   the row plus the deaths the zone gained when unassigned deaths were
   assigned, net of that SitRep's own new deaths), the SitRep rows that range
   comes from, and the outside estimate, built the way that file states (a
   figure derived from the official toll names the row and ratio). A new kind
   of source, method or outside figure needs its own served wording there.
   Cite it in `CITATIONS.md` and run `tests/test_external_death_checks.py`,
   which rebuilds the official rows from `data/sitrep_promotions`. If a new
   SitRep assigns a province's unassigned deaths to zones in a one-day table,
   declare it in that test's `HARMONISED_TABLES` after review. Never change
   `DEATH_ASCERTAINMENT_BAND` to fit one. With no new estimate, the checks
   carry forward.
2. **Run the release command** for the new as-of date. It builds the snapshot
   counts and the public-reporting timeline from the dated manifest sources,
   recomputes visibility, transmission, and corridor risk, writes the generated
   snapshot contract, carries forward the active calibration ledger unchanged,
   writes the detection-reach indicators (`data/detection-reach.json`) from the
   reviewed SitRep promotions up to the snapshot's data date (if it stops because
   a SitRep follows a gap in data dates, read that edition's movement basis and
   declare the days its new-confirmed count covers in
   `lovs/detection_reach.py` `REVIEWED_GAP_EDITIONS`; the file's `as_of` is the
   latest reviewed edition on or before that date, so a carried-forward snapshot
   dated after its newest edition stops at the release's own tests
   (`tests/test_detection_reach.py`) until an edition for that date is promoted;
   hold the release or ask the owner),
   renders the brief with all dates derived from `as_of` and `resolves_at`,
   exports the public-health dataset, runs the tests, and proves byte-determinism
   before stopping at the review gate.
3. **Review.** Inspect the diff, the rendered brief, and the gates: tests,
   evidence-chain validation, and manifest integrity. Cross-check the headline
   numbers against the cited sources. Read each outside death check's
   `relation_to_band` in `estimated_total_deaths.external_checks`; the
   narrative pass names any check that sits wholly below or above the band.
   If the review prints an `overdue` line, the commitments in
   `overdue_open_commitments` (`data/public_calibration_status.json`)
   are past their resolution date and evidence grace: release anyway, then record
   each block's coverage review and resolve it as registered in its own change,
   never by editing a pin or a resolution date.
4. **Vaccine scenario.** If the promoted SitRep prints any vaccination
   count, add `data/vaccine-field-effectiveness/inputs/sr<N>.json` and build
   `python3 -m lovs.vaccine_scenario_release --sitrep <N>`, following "Each
   release" in `data/vaccine-field-effectiveness/README.md`. The build stops
   when the reviewed record and the inputs disagree; check both against the
   SitRep and correct whichever is wrong. If the SitRep prints no vaccination
   count, skip this step: the latest artifact stays the latest. The tests
   enforce it: from SR189 on, a reviewed promotion that carries a
   `vaccination_by_province` record, or lists a vaccination field under
   `not_promoted_numeric_fields` or `withheld_source_conflict_fields`, with
   no `scenario-sr<N>.json` fails
   `tests/test_vaccine_scenario_release.py`. The release command (step 2)
   runs the tests, so it stops there until this step is done.
5. **Narrative pass.** Only after the data gates pass, review generated
   `updateExplanations`, the brief, spreadsheet README/audit sheets, and website
   copy. Large numeric moves must be explained from the same data that generated
   the snapshot. Headline-vs-zone-table differences must be described as
   source-attribution lag, not missing cases. Carried-forward calibration points
   must be described as historical pre-commitments, not as the current corridor
   watchlist. Hand-written copy is the final pass, not an input to the model.
6. **Release.** Commit the NEW dated files (never edit a prior snapshot) and
   push; redeploy the website.

## Release check aids

**Free space.** Before any stage the release command prints the free space on
the volume that holds the repository against what the check needs
(`RELEASE_CHECK_REQUIRED_FREE_BYTES` in `release_snapshot.py`, with its measured
basis), and stops with a clear message when there is less. Free space and run it
again; nothing has been regenerated at that point.

**UTC day stamp.** The model-tournament section is stamped with the UTC day the
pipeline ran on, and the release gate requires that stamp to equal the UTC day of
the check. The command prints the stamp it will use and the hours left in the UTC
day, and warns when under three hours remain. A release that crosses 00:00Z must
regenerate, so start a late release after midnight UTC or finish it before.

**Failing tests.** When the suite fails, the command prints every failing and
erroring test id with the counts, after the usual tail of the log. If the ids
found do not add up to the counts the suite reported, the list says so.

**Edition pins.** Some tests pin a figure of the newest edition, so the first
check of a new edition fails on them. With the outputs regenerated (a failed
check leaves them so), run `python3 tools/update_edition_pins.py`. It recomputes
only the pins listed in its table (file, test, what is pinned, where the value
comes from; `--list` prints it), prints a unified diff and exits 1 when a pin is
stale. Read the diff against the edition under review, then run it with `--write`
and rerun the check. It never touches a calibration, forecast, tournament or
pre-registration value. It refuses (exit 2, nothing written) when pins are stale
but the outputs end on the edition the tests already pin, because a changed
value is then a regression and not a release, and when a pin marked cumulative
would decrease; exit 1 means only that pins are stale. A pin whose anchor is missing, or whose assertion changes
shape (a value that becomes unknown, a newly listed zone, a disclosed-conflict
sentence, a comment that names the edition), stops the command or is left alone,
and is edited by hand.

**Zone table.** `python3 tools/extract_sitrep_zone_table.py --text <pages.txt>
--date YYYY-MM-DD` reads Table 2 from the layout-preserving text of a
standard-format edition and prints a draft `health_zone_table` for the reviewed
promotion. The row counts come from the parsed rows, so a newly listed zone needs
no code change. It refuses a table whose named zone rows plus the unallocated row
do not reconcile to the printed national totals, or whose zone rows do not add up
to a printed province subtotal, and a figures row with no name unless the lines
around it spell a zone name the layout is known to wrap. Use it only beside a visual
review of the primary pages; the source text stays in the private store.

**Corrections.** A frozen tournament round binds the promotions it read by
SHA-256, so a promotion it names is never edited. When a figure in one is found
wrong, or found to repeat an earlier edition, add an entry to
`data/sitrep_promotion_corrections.json`; the fields and rules are in
`lovs/sitrep_corrections.py`. Code that reads figures for a new publication reads
them through `sitrep_corrections.corrected_promotions()`. A promotion no round
names yet can be corrected directly.

**Repeated rows.** The consistency gate compares every province row of the newest
edition (alerts, contacts, care census, patient movement and control points) with
every earlier edition. When the counts match one, the release stops until the row
is withheld or its note names the edition it repeats. `python3 -m
lovs.consistency.check --ledger <file>` also lists unanswered repeats in older
editions; those never stop a release.

**Movement detail.** Published narrative text states that an event was reported
and withholds the route, the named places and the dates of the movement of one
identified person or one single body. The manual review is the authority for
this rule. Before the first public push, the reviewer reads every narrative
section and every challenge finding of the new edition, and the point of entry
notes, for one identified person's or one single body's route, named places or
dates, and rewords each sentence that carries them. Aggregate counts stay ("4
bodies intercepted at Tshopo points of control"), and so does a closure or a
strike at a named control point.

Two worked examples, in the wording already published:

- A sentence that gave one body's origin city, destination city, transit town,
  movement date and date of death became: "one body conveyed into the DRC from a
  neighbouring country, with route and dates withheld here and no test result or
  case status stated".
- A sentence that named the control point and the town the vehicle came from
  became: "A confirmed-positive body intercepted in transit at a point of control
  in Nord-Kivu was referred for safe burial; the place and route are withheld
  here."

The promotion gate (`python3 -m lovs.sitrep_promotion_gate`) and the release
check print an advisory list headed "Movement detail to check by hand": for each
sentence a simple pattern matched, the promotion file, the field and the sentence
number, never the sentence. It covers editions from SitRep 183
(`MOVEMENT_DETAIL_LISTING_FROM_EDITION` in `lovs/sitrep_promotions.py`); earlier
editions are pinned by a frozen tournament round and cannot be edited. The list
is a starting point only. It never fails a gate or changes an exit code, it lists
some ordinary sentences and misses some real ones, and an empty list is not
evidence of compliance.

## (a) Cadence

Run when new data is reported (assumed roughly daily, but the pipeline assumes
no fixed schedule; it is invoked per as-of date). `--check` reports whether any
source dated after the last snapshot exists, so a release is only cut when there
is genuinely new information. There is no unattended auto-release: every pinned
snapshot passes a human review gate, because each release pins calibration data
for a real outbreak.

## (b) Adding a new data source

A new publisher or source type is additive:

1. Archive its bytes and add a manifest entry with a `source_tier` and
   `normalized_content` figures.
2. If it introduces a new tier, add that tier to the source-tier priority the
   reconciler uses (configuration, not code) so conflicts resolve predictably.
3. Re-run the release command; the snapshot picks it up automatically.

No code change is needed for a new instance of an existing tier (for example,
the next ECDC or WHO update): only a manifest entry.

## (c) Calibration and resolution

- **Pinning.** Calibration points live in `data/calibration-ledger.json`, each
  with: id, corridor, model range, pin date, resolution date, and status. The
  first block pins four corridors on 2026-05-20 resolving 2026-06-19. The
  unpublished 2026-05-21 snapshot appends a second designed-sample block with
  eight corridors resolving 2026-06-20.
- **Carry-forward (critical).** Daily data refreshes DO NOT re-derive
  calibration points. The release command reads the active (unresolved) ledger
  points and carries them into the new snapshot unchanged. Re-deriving them from
  freshly ranked corridors would break the pre-commitment contract.
- **New points.** New calibration points are pinned only at explicit pin moments
  (for example, a new resolution window), appended to the ledger with their own
  resolution date. Existing entries are never edited. The 2026-05-21 block is
  an example: it adds a designed sample across relative high/mid/low ranks,
  cross-border/in-country corridors, and likely positive / likely negative
  controls before publication of that snapshot.
- **Resolution.** On a resolution date, score the points due against public
  reports, append the outcome to the ledger, and update the historical
  calibration. Scoring never edits the original pinned range.

## (d) Additive validation tooling

Standalone, deterministic backtests live alongside the release pipeline. They are
additive: they read committed inputs, write regenerable reports under
`deliverables/robustness/` (not part of the released artifact set), and never
modify a snapshot.

- `robustness_backtest.py` scores the corridor-risk method against the WA-2014
  substrate (skill, discrimination, calibration).
- `lovs/lovs_visibility_backtest.py` validates the reporting-completeness nowcast:
  simulation-based calibration on WA-2014 epidemic shapes (shapes only), a
  delay-misspecification interval-score sweep, a mixture-weight (stacking) sweep,
  and a real BDBV field-delay anchor. It is the evidence for keeping the Rosello
  BDBV onset-to-notification estimate as the default with Camacho EBOV-Zaire as a
  sensitivity comparator rather than merging them (see evidence chain
  `ec:lovs:grepi:reporting-delay-update:2026-05-23`). Its core invariants are
  gated by `tests/test_visibility_backtest.py`, which runs in the release test
  suite.

  ```
  python3 -m lovs.lovs_visibility_backtest --json-out deliverables/robustness/visibility-calibration.json
  ```

- `cycle_status.py` consolidates one prep cycle's existing structured outputs
  (the publication-route basis from `daily_snapshot_prep.resolve_review_snapshot_date`,
  the `release_snapshot.detect_snapshot_readiness` verdict, the analytic data
  date, the full-health review queue routed by classification, and the
  calibration resolution summary) into ONE read-only cycle-status JSON plus a
  human-readable routing plan. It is prep, not publication: it reuses the
  canonical readiness helpers (so it cannot drift from "snapshot due"), promotes
  nothing, and never writes the ledger, manifest, live output, or any snapshot.
  Output lands git-ignored under `deliverables/cycle-status/`. Run it after
  `daily_snapshot_prep.py` so the health report exists:

  ```
  python3 cycle_status.py --as-of YYYY-MM-DD          # write the JSON + routing plan
  python3 cycle_status.py --as-of YYYY-MM-DD --print  # print the JSON, write nothing
  ```

## Landmine status: RESOLVED (stage 1 landed)

`refresh_pipeline.py` previously re-derived the first four calibration points
from the top corridors on every run and hardcoded `resolves_at`, so re-running
it for a new date would overwrite the 2026-05-20 pinned points and break
pre-commitment. Stage 1 closed this: the pinned points now live in
`data/calibration-ledger.json`, and `carry_forward_calibration()` reads all
active blocks and emits the points and nearest `resolves_at` verbatim. The
calibration set no longer depends on the live corridor ranking, so a data
refresh is safe to re-run. `tests/test_calibration_ledger.py` locks the contract
(a perturbed snapshot re-ranks corridors but cannot move the
pins).

One thing the ledger does NOT freeze: a snapshot's non-calibration figures
(visibility, transmission, corridors) are still derived from snapshot content via
a content-seeded Monte Carlo. Revising an already-released snapshot's inputs would
change those figures, which is what the immutability principle above forbids:
revise as a NEW dated snapshot, never in place.

## Build stages

1. **Calibration ledger.** DONE. The four 2026-05-20 points live in
   `data/calibration-ledger.json`; `carry_forward_calibration()` reads and carries
   them forward instead of re-deriving them. Landmine removed; faithfulness proven
   (the 20 May calibration block and resolution date are byte-identical to the
   pre-refactor output). Locked by `tests/test_calibration_ledger.py`.
2. **De-hardcode dates.** DONE. Every displayed date in `refresh_pipeline.py`
   and `make_brief.py` is derived from `as_of` and `resolves_at`.
3. **Manifest-driven counts.** DONE. `build_snapshot()` pulls every reported
   count value from `data/bundibugyo-2026/manifest.json` by source id; only the
   reconciliation policy (which dated source bounds each metric) stays in code,
   and a missing source or field fails loudly. Faithfulness proven (20 May
   output byte-identical). The public-reporting timeline rendering moves to the
   dated-source model in stage 5, alongside the website sync.
4. **Orchestrator + `--check`.** DONE. `release_snapshot.py` runs the full
   pipeline, runs the tests, proves byte-determinism, and gates a commit behind
   a review of snapshot date, reconciled counts, calibration points, and
   resolution date.
5. **Webpage sync.** DONE. `sync_to_website.py` `build_timeline` derives every
   timeline point from the dated manifest by canonical source id (the systemic
   fix that keeps the 19 May ECDC point manifest-driven); only the per-date
   source-and-field selection stays in code. Faithfulness proven: the live
   20 May website snapshot is byte-identical, so no website change ships.

## Invariants checklist (per release)

- [ ] A new dated snapshot file is added; no prior snapshot is edited.
- [ ] Every count traces to a dated manifest source.
- [ ] Active calibration points are carried forward unchanged.
- [ ] If the SitRep prints a vaccination count, `scenario-sr<N>.json` is built
      for it and `python3 -m lovs.vaccine_scenario_release --sitrep <N> --check`
      passes.
- [ ] `python3 -m lovs.detection_reach` reports `data/detection-reach.json` current
      (built from the reviewed promotions up to this snapshot's data date).
- [ ] Any new outside estimate of deaths is in `lovs/external_death_checks.py`
      with its comparison basis, and `tests/test_external_death_checks.py` passes.
- [ ] Tests pass; evidence chains validate; manifest integrity is 1:1.
- [ ] Public-surface leak scan passes for website payload, brief, and workbook.
- [ ] Website-served visuals, brief, and spreadsheet assets are byte-identical
      to regenerated repo artifacts before deploy.
- [ ] Generated `updateExplanations` names any large count, corridor, or
      blindspot changes using current snapshot numbers.
- [ ] Headline-vs-zone-table differences are described as source-attribution
      lag, not missing cases, across the brief, website payload, and workbook.
- [ ] The sidebar/page chrome does not promote the PDF brief; the workbook is
      the canonical downloadable appendix until PDF sync has a stronger owner.
- [ ] The brief is regenerated with dates derived from `as_of`.
- [ ] The brief PDF gate passes: page 1 of `deliverables/brief.pdf` prints this
      snapshot's date and headline.

# Bundibugyo virus, DRC, 2026: public evidence snapshot and adaptation package

This repository accompanies Arcede's public-evidence methodology brief on the 2026 Ebola disease outbreak caused by Bundibugyo virus (BDBV). It publishes the public-facing evidence package for the 17 December 2026 snapshot: browser/PDF brief, visuals, citations, source manifest, public count tables, calibration-accountability artifacts, schemas, and aggregate-only adaptation examples.

The code that builds this package is published here under Apache 2.0 (see [`LICENSES.md`](LICENSES.md)). The repo is designed to be useful to MOH, INSP, INRB, CDC, WHO, Africa CDC, ECDC, and peer analysts; private-data workflows, private source captures, and restricted publisher bytes stay outside it.

**What this is.** A reproducible public-evidence publication package for one dated snapshot. It shows how open outbreak reporting can be reconciled across publishers, source dates, retrieval dates, source-use status, and health-zone attribution lag without treating public reporting as complete line-list surveillance.

**Bottom line.** This work is a methodology contribution in support of responding authorities. It is not an official outbreak dashboard, case-management system, contact-tracing system, forecast, travel advisory, or deployment recommendation. The public package is meant to help partners inspect the evidence trail, adapt the aggregate data shapes, preserve calibration accountability, and identify where public reporting is incomplete.

**Authorities and standing.** The Democratic Republic of the Congo Ministry of Public Health is the lead authority on the DRC response. Uganda Ministry of Health leads Uganda’s surveillance and preparedness following its closed episode. WHO and Africa CDC confirmed the end of that episode on [27 August 2026](https://www.afro.who.int/countries/uganda/news/uganda-ends-ebola-outbreak-following-completion-42-day-countdown). Its cumulative totals remain historical context. INRB confirmed BDBV by polymerase chain reaction. WHO, Africa CDC, CDC, ECDC, and other public-health institutions publish official or reference materials used in this source trail. This repository does not speak for any of them.

**Author:** [Frans Moore](https://www.linkedin.com/in/frans-moore/), [frans@arcede.com](mailto:frans@arcede.com).

## Start Here

Different readers should use different parts of this package:

- **Public-health readers and responders:** start with the published page, the browser brief, [`PUBLIC_HEALTH_USE_CASES.md`](PUBLIC_HEALTH_USE_CASES.md), [`LIMITATIONS.md`](LIMITATIONS.md), and the source-use policy below. You do not need to run anything to interpret the public snapshot.
- **Data reviewers:** start with [`data/public_snapshot.json`](data/public_snapshot.json), [`data/public_reported_counts.csv`](data/public_reported_counts.csv), [`data/public_zone_counts_2026-05-29.csv`](data/public_zone_counts_2026-05-29.csv), [`data/public_source_manifest.json`](data/public_source_manifest.json), [`data/public_source_index.csv`](data/public_source_index.csv), and [`data/public_source_conflicts.json`](data/public_source_conflicts.json).
- **Methodology and accountability reviewers:** start with [`METHODOLOGY_PUBLIC.md`](METHODOLOGY_PUBLIC.md), [`METHOD_CARDS_PUBLIC.md`](METHOD_CARDS_PUBLIC.md), [`WORKED_SNAPSHOT_REVIEW.md`](WORKED_SNAPSHOT_REVIEW.md), [`READONLY_INTERFACE_PUBLIC.md`](READONLY_INTERFACE_PUBLIC.md), [`CALIBRATION_LEDGER_PUBLIC.md`](CALIBRATION_LEDGER_PUBLIC.md), [`CALIBRATION_RESOLUTION_PUBLIC.md`](CALIBRATION_RESOLUTION_PUBLIC.md), and the calibration files under `data/`.
- **Analysts adapting the public package:** start with [`PUBLIC_ADAPTATION_GUIDE.md`](PUBLIC_ADAPTATION_GUIDE.md), [`schemas/`](schemas/), [`examples/`](examples/), `python3 examples/summarize_public_package.py`, and `python3 examples/review_public_methodology.py`.
- **Citation reviewers:** start with [`CITATIONS.md`](CITATIONS.md), [`data/release_manifest.json`](data/release_manifest.json), and [`LICENSES.md`](LICENSES.md).

Primary artifacts:

- Published page: <https://www.arcede.com/bdbv-2026>
- Browser brief: [`brief/brief.html`](brief/brief.html)
- PDF brief: [`deliverables/brief.pdf`](deliverables/brief.pdf)
- Public snapshot data: [`data/public_snapshot.json`](data/public_snapshot.json)
- Public method cards: [`METHOD_CARDS_PUBLIC.md`](METHOD_CARDS_PUBLIC.md)
- Worked snapshot review: [`WORKED_SNAPSHOT_REVIEW.md`](WORKED_SNAPSHOT_REVIEW.md)
- Public read-only interface: [`READONLY_INTERFACE_PUBLIC.md`](READONLY_INTERFACE_PUBLIC.md)
- Public adaptation guide: [`PUBLIC_ADAPTATION_GUIDE.md`](PUBLIC_ADAPTATION_GUIDE.md)
- Public schemas: [`schemas/README.md`](schemas/README.md)
- Public example consumer: [`examples/summarize_public_package.py`](examples/summarize_public_package.py)

## Why This Exists

At the 26 May 2026 reporting state, public BDBV reporting was spread across authority updates, reference reports, health-zone tables, dashboards, and publisher pages with different clocks. The public package complements outbreak size estimates and official situation reports by preserving:

1. **A source-conflict-aware public evidence trail.** Counts remain tied to source IDs, publication dates, retrieval dates, source-use status, and conflict notes.
2. **A dated public snapshot.** Headline counts, affected zones, health-zone rows, source-review geographies, limitations, and checksums are published in reusable machine-readable files.
3. **Calibration accountability.** Pre-registered public questions, target sets, status summaries, blindspots, method cards, and resolution policy are visible before outcomes resolve.
4. **Latency and blindspot tracking.** The package preserves `data_as_of`, `published_at`, and `retrieved_at` separately so analysts can see which reporting lags are measured and which are not.
5. **Aggregate-only adaptation.** Partners can fork the public shapes, map their own aggregate public or internally approved data into those shapes, and keep private records out of the repo.

This is the useful public-good surface: an evidence package, not an operational response system.

## Current Public Snapshot

The current public artifact is a 17 December 2026 analytic snapshot, based on independently reviewed INSP SitRep #217. The report date is 17 December, printed publication date 18 December, and WordPress publication 18 December at 15:37:17 UTC. SitRep #216 (data 16 December; printed 17 December, posted 18 December at 15:33:11 UTC) is the previous edition and has its own snapshot. Both covers again note that the data management pillar is harmonising data with Ituri and Tshopo; no figure is corrected for it. Retrieval and review clocks remain separate.

- **13,493 confirmed cases and 6,767 confirmed deaths in DRC.** Uganda's separately dated historical closeout adds 20 cases and two deaths: **13,513 cases and 6,769 deaths in COD|UGA**. Kenya, Nigeria and France remain separately scoped.
- **3,823 country-scope recoveries:** 3,805 DRC plus 18 Uganda. SR217 alone reports 48 confirmations (Ituri 15, Nord-Kivu 33), 26 confirmed deaths (14 community and 12 intra-CTE), and 15 recoveries; SR216 alone reported 53 confirmations (Ituri 17, Nord-Kivu 36), 31 confirmed deaths (20 community and 11 intra-CTE) and 8 recoveries. 13,392 + 53 = 13,445 and 13,445 + 48 = 13,493; 6,710 + 31 = 6,741 and 6,741 + 26 = 6,767; 3,782 + 8 = 3,790 and 3,790 + 15 = 3,805 all close. These daily figures are not cumulative differences.
- **69 named zones across eight provinces.** Neither edition adds a zone; SR192 added Kibirizi (Nord-Kivu). Named rows sum to 13,493 cases and 6,274 deaths; 493 unallocated Ituri deaths remain separate and reconcile to 6,767. No geographic redistribution is inferred. The cover prints 249 affected health areas of 3,104 (8.0%); no health-area footprint is promoted.
- **Care:** SR217 keeps its national care census of 1,143, which the seven provinces that print a census make (Nord-Kivu 703, of which 188 confirmed and 515 suspects; Ituri 317, 92 and 225; Haut-Uele 23; Tshopo 6, 1 and 5; Bas-Uele 84 suspects; Sud-Ubangi 3 suspects; Nord-Ubangi 7 suspects). SR216 kept its census of 1,135 the same way (Nord-Kivu 684, Ituri 315, Haut-Uele 23, Bas-Uele 89, Sud-Ubangi 8, Nord-Ubangi 10, Tshopo 6). Where a province's printed flows do not carry its census from the day before, the gap is recorded and the census is kept as printed. Nord-Kivu's bed ratios (435 of 562 beds in SR216, printed 77%; 459 of 562 in SR217, no percentage printed) sit beside more patients in beds and are kept only as conflicts, as is Bas-Uele's printed 0% with patients in beds. The national patient-status split is not printed.
- **Contacts and laboratory:** SR217 prints 18,410/25,055 contacts seen (73.5%) across the four provinces reporting a cohort (Ituri 4,027, Nord-Kivu 18,739, Haut-Uele 1,619, Tshopo 670 under follow-up); SR216 printed 23,009/30,910 (74.4%). Ituri's cohort falls from 8,872 to 4,027 in one day with no explanation and is kept as printed, so the rates are not a matched-cohort trend; provinces that print no figure are left empty, not zero. No national laboratory line is printed. SR217 keeps Nord-Kivu's 275 samples received and 277 analysed (including 5 carried over) and Ituri's 244 received and tested; SR216's Nord-Kivu counts are withheld because its printed split exceeds both. Positives are printed only by sample type, so no overall rate is derived. The Haut-Uele lines, which do not say whether their samples were received or analysed, are withheld.
- **Alerts and points of entry:** the alert table keeps the carry-over columns. SR217 (17 December) prints 5,533 alerts, of which 4,568 were received and 965 carried over; all are printed as verified, and 459 validated as suspects, 379 investigated and 261 transferred are kept. SR216 (16 December) printed 4,531, of which 405 were carried over. Bas-Uele's SR217 row repeats SR216's living-alert cells, so those cells are withheld while the national totals stay as printed. Totals that include carried-over alerts are not comparable day to day. No points-of-entry table is printed. Notes left by the report's editors are not carried.
- **Vaccination (per-province record, kept as printed):** Nord-Kivu prints 85 people vaccinated on 17 December and 10,342 in all (SR216's 10,257 plus 85: 8,477 front-line workers and 1,865 contacts), with 10,500 doses received, 157 remaining and one lost; SR216 printed 34 on 16 December. A cumulative of serious adverse events that falls below an earlier edition is withheld. Haut-Uele's SR216 line gives a new cumulative, 10,077 people vaccinated among 10,602 pre-registered (printed 95%), a rise that spans editions, so no daily figure is derived; SR217 repeats it and carries it from SR216. Tshopo printed 16,933 people vaccinated against an expected 14,960 (printed 113.2%) in SR216 and no line in SR217. Ituri prints 6,235 people vaccinated against an expected 8,000 (printed 77.9%) in SR217, its first line since SR214. Provinces count different groups, no national total or cross-province coverage is made, and no daily figure is derived where none is printed. No vaccine product or study name is carried. No vaccine is licensed for Bundibugyo virus disease, so these counts say nothing about protection.

The country-scope headline is 13513 confirmed cases. The DRC national count is 13493 confirmed cases; 13493 confirmed cases are officially zone-attributed across 69 official source zones, leaving 0 confirmed cases unallocated. The descriptive 619-corridor watchlist is not a validated current-outbreak forecast; revised source allocations do not validate prediction.

Cumulative confirmed cases, confirmed active cases and current operational stocks remain separate concepts. Public reporting is not complete line-list surveillance. Registered forecasts, scoring dates and historical released snapshots remain unchanged; descriptive watchlists do not recommend deployment or forecast spread.

The snapshot keeps two count concepts on orthogonal axes that are never summed:

- **Cumulative case classification** (confirmed cases and confirmed deaths) is the only epidemiological case-count surface; it is monotonic and traceable to source.
- **Operational response state** (contacts and the isolation/CTE census) is point-prevalence information that rises and falls. A suspected-only axis is published only when the source supplies that classification.

We report only lab-confirmed cumulative cases. We do not reproduce the INRB dashboard "total" of confirmed plus cases under investigation plus cases in isolation, because that sum conflates a cumulative stock with a point-in-time operational caseload.

The snapshot also keeps two clocks that should not be collapsed:

- **Headline public counts** summarize country-scope public reporting.
- **Health-zone attributed counts** preserve the latest source-attributed zone table available in this package.

National totals may move faster than zone attribution. This repo records that lag instead of scaling health-zone rows up to match a headline total.

For the current contract, no DRC confirmed case remains unallocated against the INSP per-health-zone table; Uganda's 20 confirmed cases are country-scoped and are never assigned to DRC zones. Confirmed-death attribution retains the 1-3 week trailing-note disclosure. The corridor surface remains a descriptive 610-corridor watchlist; its adjusted 50% ranges span 0.5-100.0% lower and 1.5-100.0% upper. It does not recommend deployment or forecast spread.

## Public Export Contract

The sanitized public export contract is:

- [`data/public_snapshot.json`](data/public_snapshot.json) - headline counts, affected zones, source IDs, source-review geographies, reporting context, and limitations.
- [`data/public_reported_counts.csv`](data/public_reported_counts.csv) - source-level reported count values extracted from the public source manifest.
- [`data/public_zone_counts_2026-05-29.csv`](data/public_zone_counts_2026-05-29.csv) - source-attributed health-zone counts.
- [`data/public_source_manifest.json`](data/public_source_manifest.json) and [`data/public_source_index.csv`](data/public_source_index.csv) - public source metadata, clocks, URLs, archive status, and hashes.
- [`data/public_source_conflicts.json`](data/public_source_conflicts.json) - public-source disagreement notes.
- [`data/public_calibration_ledger.csv`](data/public_calibration_ledger.csv) - pre-registered public accountability commitments, resolution dates, status, and commitment hashes.
- [`data/public_calibration_status.json`](data/public_calibration_status.json) - block-level calibration status, scored/unscored counts, remaining days, and resolver caveats.
- [`data/public_precommitment_targets.csv`](data/public_precommitment_targets.csv) - public target set roles and inclusion rationale.
- [`data/public_blindspots.json`](data/public_blindspots.json) - evidence gaps and unscoreable public states.
- [`data/public_latency_observatory.csv`](data/public_latency_observatory.csv) - public reporting latency where source clocks allow measurement.
- [`data/public_nowcast_status.json`](data/public_nowcast_status.json) - standing nowcast interface status for this snapshot.
- [`data/release_manifest.json`](data/release_manifest.json) - artifact inventory with SHA-256 checksums.

## What You Can Do With This Repo

- Inspect the public source trail behind the snapshot.
- Compare conflicting public counts without forcing false agreement.
- Reuse the aggregate file shapes in a partner environment.
- Track which public-source evidence states are currently blindspots.
- Review public calibration commitments before they resolve.
- Walk through the public method on the current real snapshot with [`WORKED_SNAPSHOT_REVIEW.md`](WORKED_SNAPSHOT_REVIEW.md).
- Summarize the package locally with:

```bash
python3 examples/summarize_public_package.py
python3 examples/review_public_methodology.py
```

- Check the public artifacts and tests locally with:

```bash
python3 -m lovs.public_exports --check
python3 export_public_health_dataset.py --check
python3 -m lovs.public_repo_hygiene
python3 -m unittest discover -s tests
```

The dataset check compares bytes, including the workbook's compressed streams, so run it with a Python linked to stock zlib. [`runbooks/public-health-dataset.md`](runbooks/public-health-dataset.md) explains each message it prints.

## What Is Deliberately Not Published

The public repository excludes:

- Partner/private-data adaptation workflows.
- Private process and method-development artifacts.
- Private-data adapters.
- Private source captures, raw restricted publisher bytes, line lists, laboratory records, genomic sample records, contact-tracing chains, and private operational dashboards.
- Weekly forecast quantiles (each registered week publishes its commitment hash) and forecast registration plans that hold case detail (their rules are restated in each artifact's inputs).
- Optional external extraction backends that some sources are pulled through.

Calibration probabilities and the resolvers that score them are published; see [`CALIBRATION_LEDGER_PUBLIC.md`](CALIBRATION_LEDGER_PUBLIC.md).

For aggregate-only reuse, use [`PUBLIC_ADAPTATION_GUIDE.md`](PUBLIC_ADAPTATION_GUIDE.md), [`schemas/`](schemas/), and [`examples/`](examples/). For private-data evaluation or implementation support, contact `frans@arcede.com`.

## Public Source-Use Policy

Operational partners may hold line lists, contact-tracing records, laboratory timestamps, genomic data, field investigation notes, and non-public dashboards that are more complete than public reporting. This snapshot is built for the narrower public-source layer.

- Official sources can support public claims after provenance review.
- Credible media, local reporting, and watch-list signals can trigger source review, but are not treated as confirmed counts without independent confirmation.
- Restricted publisher bytes and private source captures are not redistributed here.
- Public numerical claims should remain traceable to a source ID, publication or retrieval date, and source-use status.
- When source clocks differ, this package preserves the distinction between `data_as_of`, `published_at`, and `retrieved_at` rather than collapsing them into one date.

## Repository Structure

```text
bdbv-2026-lovs/
|-- README.md
|-- PUBLIC_HEALTH_USE_CASES.md
|-- PUBLIC_ADAPTATION_GUIDE.md
|-- METHOD_CARDS_PUBLIC.md
|-- WORKED_SNAPSHOT_REVIEW.md
|-- READONLY_INTERFACE_PUBLIC.md
|-- CALIBRATION_LEDGER_PUBLIC.md
|-- CALIBRATION_RESOLUTION_PUBLIC.md
|-- METHODOLOGY_PUBLIC.md
|-- DATA_DICTIONARY.md
|-- LIMITATIONS.md
|-- CITATIONS.md
|-- LICENSES.md
|-- NOTICE
|-- brief/
|   |-- brief.html
|   `-- visuals/
|-- deliverables/
|   `-- brief.pdf
|-- data/
|   |-- public_snapshot.json
|   |-- public_source_manifest.json
|   |-- public_source_index.csv
|   |-- public_reported_counts.csv
|   |-- public_zone_counts_2026-05-29.csv
|   |-- public_source_conflicts.json
|   |-- public_calibration_ledger.csv
|   |-- public_calibration_status.json
|   |-- public_precommitment_targets.csv
|   |-- public_blindspots.json
|   |-- public_latency_observatory.csv
|   |-- public_nowcast_status.json
|   `-- release_manifest.json
|-- schemas/
|   |-- README.md
|   `-- *.schema.json
|-- examples/
|   |-- README.md
|   |-- local_aggregate_input.example.json
|   |-- source_manifest_minimal.example.json
|   |-- public_calibration_commitments.example.csv
|   |-- review_public_methodology.py
|   `-- summarize_public_package.py
|-- lovs/        (method modules, exports and gates)
|-- tools/       (helper scripts)
|-- docs/, runbooks/
|-- *.py         (top-level refresh, release, ingest and calibration scripts)
`-- tests/
```

The per-release vaccine scenarios are in `data/vaccine-field-effectiveness/` (see its README). The detection-reach indicators are in `data/detection-reach.json` (see `DATA_DICTIONARY.md`).

## License

See [`LICENSE`](LICENSE), [`LICENSES.md`](LICENSES.md), and [`NOTICE`](NOTICE). Code is licensed under Apache 2.0; prose, data and generated artifacts under CC BY 4.0; third-party material keeps its own terms.

Source-attribution lag remains explicitly tracked.

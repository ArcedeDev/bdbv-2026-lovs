# Changelog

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

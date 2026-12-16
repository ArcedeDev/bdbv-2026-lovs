# Vaccine field-effectiveness scenario

Review tier, scenario lane. Situational evidence, not clinical or vaccine advice.

For each INSP SitRep, one artifact answers two questions for the vaccination given (a licensed Zaire ebolavirus vaccine). First, how much protection against Bundibugyo virus would follow for each assumed strain match S, the share of Zaire protection that carries over. Second, what share of infections that protection averts directly. S is not identified by any SitRep or published study, so results are given at S = 0, 0.25, 0.5, 0.75 and 1. A summary under a uniform prior on S is also given; it reflects that prior, not data.

The method is `lovs/vaccine_field_effectiveness.py`. The per-release build is `lovs/vaccine_scenario_release.py`.

## Files

| File | What it holds | Changes |
|---|---|---|
| `inputs/sr<N>.json` | Values as INSP prints them, each with its SitRep locator, plus labelled assumptions for what is not printed | Each release |
| `scenario-sr<N>.json` | The artifact, in the read-only model-artifact shape | Each release, generated |
| `ring-timing.json` | Declared calibration of ring-vaccination timing on Zaire data, carried to Bundibugyo virus as a bounded scenario | Only with a new method version |

## Each release

1. Copy the latest `inputs/sr<N>.json` to the new number.
2. Update `sitrep_number`, `data_as_of`, `source_id` and the printed values with their locators.
3. Define a group only where its coverage is a printed rate, a ratio of printed values (with an ASSUMPTION `denominator_assumption` and a `denominator_factor_range` around 1, so the assumed denominator carries a range), or a labelled ASSUMPTION range. Record rows without a defined group are listed under `not_computed`, never estimated.

   A denominator of contacts listed since vaccination began (19 September) is estimated from every roster of contacts under follow-up that the reviewed records hold, never from the latest roster alone. The roster is `figures.operational_tables.contacts_by_province[].contacts_under_follow_up` for the province in each `data/sitrep_promotions/sitrep-*.json`, keyed by `data_as_of`, from 19 September to the edition's data date. A record with no row for the province in that table (a row that is there with a null roster does not count as missing) takes its roster from the same record's `figures.province_operational.byProvince.<province>.contactsUnderFollowUp`, which is where SitReps 128 to 132 hold Ituri's roster; those records are inputs to frozen model-tournament rounds, so rows are not added to them. An edition with no file or a null roster is skipped. On days before the province's first held roster, the province's roster is the national roster (`contacts_total.contacts_under_follow_up`) times the province's share of the national roster on its first held day; this is an ASSUMPTION and is labelled as one. Ituri has a held roster from 19 September, so no Ituri day is filled this way. Integrate with the trapezoid rule, linear between held days, and divide by 21. With a 21-day follow-up, and if no contact stays on the roster more than 21 days, this counts each contact listed in the window once, apart from two edge effects. Contacts listed before 19 September but still on the roster are counted in error, by at most the roster on 19 September. Contacts listed in the last 21 days are counted only in part, by at most the latest roster. So, under that assumption, the contacts listed lie between the area over 21, less the roster on 19 September, and the area over 21, plus the latest roster. Contacts who leave follow-up early only raise the true count; a contact kept on the roster beyond 21 days lowers it. The coverage range divides by these bounds: the upper end by the lower bound and the lower end by the upper bound, each rounded inward to four decimals. Sensitivity is reported twice: for carrying each held roster forward as a step until the next held day (the exact step integral, divided by 21) instead of interpolating, and for dropping the three held rosters farthest from their neighbours, then interpolating across them. Under a steady roster this equals the latest roster times days over 21. Unlike that shortcut, the area and the lower bound never fall from one edition to the next while the held rosters stay the same, so the upper end of the range never rises while its numerator is unchanged; the lower end still moves with the latest roster. Rule set in SitRep 205. A held roster added for an earlier day can move the area and its lower bound: when the SitRep 128 to 132 Ituri rosters replaced a fill from the national roster that was lower on those days, SitRep 205's Ituri range moved from a range of 1.18% to 13.32% to one of 1.17% to 13.99%.
4. Build the artifact:

   ```
   python3 -m lovs.vaccine_scenario_release --sitrep <N>
   ```

   If the reviewed promotion `data/sitrep_promotions/sitrep-<N>-*.json` carries a per-province vaccination record, the build uses it. Every field that file and the inputs file both hold must agree, or the build stops. A province the inputs file lists but the record does not hold is allowed only when all its values are empty (it says only that the province prints no count). It is listed as not computed unless the inputs file defines a group for it with its own labelled coverage, as SitRep 189 does for Ituri's contacts. If a later record holds a count for a province whose coverage is assumed, and nothing in that province's inputs uses the record or names the count, the build stops until the assumption is revisited or `record_acknowledged` names that count and says why the range still holds.
5. Run the tests: `python3 -m unittest tests.test_vaccine_scenario_release`. They rebuild every committed artifact and require an exact match. They also fail when a reviewed promotion from SR189 on shows printed vaccination counts (a `vaccination_by_province` record, or a vaccination field listed under `not_promoted_numeric_fields` or `withheld_source_conflict_fields`) and no artifact exists for it. A SitRep whose counts the reviewer neither promotes nor lists is not caught; the promotion review is the check for that. When the record is empty, the scenario rests on the inputs file alone, with no cross-check against a reviewed record; the artifact's `vaccination_record_source` says so. When the reviewer withheld a SitRep's counts for a source conflict, leave those provinces' values empty in the inputs file rather than building on the withheld counts. Groups that take their coverage from the record (`"coverage": {"from": "record"}`) are then listed as not computed; a group with its own labelled coverage still computes, so remove or relabel it if that coverage rests on the withheld counts.

## What is never computed

- A national total.
- A measured effectiveness against Bundibugyo virus. That would need the screening method on vaccination status of confirmed cases, registered in advance.
- A share of all cases averted in a province whose vaccinated are not split into a frontline-worker group and a contacts group. Each artifact's `share_of_all_cases_note` says, per province, whether it was computed and why.

## Rebuilding the ring-timing calibration

```
python3 tools/calibrate_vaccine_ring_timing.py --check
```

This takes about 16 minutes and is deterministic. Each parameter set is screened at 6,000 simulated cohort members and confirmed at 40,000 against the exact target windows before it is accepted, which removes most acceptances that rested on simulation noise; a set right at a window edge can still pass. Each parameter set draws a Zaire incubation mean across the 9.1 to 11.4 days printed by the WHO Ebola Response Team in 2014, and its onset-to-transmission mean is that study's serial interval of 15.3 days minus that incubation mean, so the two always add up to the serial interval. The carry to Bundibugyo virus reuses each set's value. The calibration fits Zaire data poorly: the trial's 0 late vaccinee cases are only partly reproduced, and the DRC 2018-19 early-case share of 380/434 = 0.876 (interval 0.84 to 0.905; Muyembe 2024) is not reached. Ring and mixed-timing rows are bounds, not estimates.

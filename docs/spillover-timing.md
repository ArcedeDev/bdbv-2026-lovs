# What LOVS estimated and when

- **21 May 2026.** The [Arcede LOVS audit of the 20 May snapshot](https://github.com/ArcedeDev/BDBV-2026-LOVS/blob/002eecaf1bb7c4c64744806e411a247150de1a16/NUMBERS_AUDIT.md#L59) assigned 92.7% probability to six or more transmission generations before detection. The last group included every count above six. That finding supports substantial undetected spread. It supplies no calendar date.
- **5 June.** [US CDC](https://www.cdc.gov/mmwr/volumes/75/wr/mm7522e1.htm) published scenario medians of 29 January, 8 February and 19 February 2026 for 200, 100 and 50 deaths assumed by 24 May. The chart and clock show their span. Each scenario has additional uncertainty.
- **29 June.** Using data through 27 June, [Arcede LOVS](https://github.com/ArcedeDev/BDBV-2026-LOVS/blob/545162506f9a29005de50e52eb9b24d90e46f6fb/data/spillover-analysis.json) estimated a median of 2 February 2026 (middle 50% from 20 January to 13 February, 95% interval from 27 December 2025 to 5 March 2026). The median falls among CDC’s scenario medians. LOVS already cited CDC in that edition, so the agreement cannot establish prospective accuracy.
- **9 October.** The [genomic preprint](https://doi.org/10.64898/2026.10.07.26365001) placed the common ancestor of sampled viruses in late February 2026 (95% highest posterior density interval from 21 January to 25 March). Ancestry and spillover can differ.

## Why the rolling date moved into 2025

The [29 June publication](https://github.com/ArcedeDev/BDBV-2026-LOVS/blob/54516250/data/spillover-analysis.json) gave a 2 February 2026 median. The [24 December snapshot](https://github.com/ArcedeDev/BDBV-2026-LOVS/blob/ae957a19/data/spillover-analysis.json) gave 22 April 2025. The writer hard-coded the label and both bounds separately.

Each run fitted log cumulative confirmed deaths from 2 June through the cutoff. Extending the fit from 24 to 199 observations lowered daily log growth from 0.06884 to 0.01808 and implied R from 1.60 to 1.14. The [old writer](https://github.com/ArcedeDev/BDBV-2026-LOVS/blob/ae957a19/lovs_spillover_backprojection.py) repeatedly divided adjusted **cases** by R to reach one, then subtracted the simulated generations and reporting lag from the cutoff. The case count rose from 1,294 to 13,966. With R closer to one, the added generations more than offset the later cutoff.

**Withhold both rolling dates.** Freezing just the June rate gave 24 June 2026, after detection on 14 May. Freezing all inputs preserves a historical run. Neither that nor clipping the result establishes pre-detection growth. The case fit also drifted to 31 August.

Schema 2 withholds the rolling dates and intervals with reasons. The [source records](../data/spillover-references.json) preserve the 2 February median and its intervals from the 27 June cutoff, published 29 June. This result stands as the estimate for that edition. Changes in response could have affected later transmission. The cumulative fit cannot establish that effect or recover the growth rate before detection.

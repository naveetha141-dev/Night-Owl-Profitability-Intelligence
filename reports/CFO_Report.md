# Zippto Night Owl — Data Analysis Report

**Project:** Night Owl Profitability Intelligence (NOPI)  
**Competition:** India AI Open, Round 2 — Data Analyst (Gen AI)  
**Data:** Official Zippto Night Owl v1.1 dataset  
**Scope:** 16-week dataset; launch analysis begins 28 September 2026, 00:00 IST.

## Executive summary

The cleaned dataset contains **316,981 delivered orders**. Since launch, **16.89%** of delivered orders were placed during the 00:00–04:00 IST night window. Night orders had an average GMV of **₹475.08**, compared with **₹575.30** during the day. Night on-time delivery was **80.31%**, above the daytime rate of **66.58%**.

However, after applying the specified rider, packaging and fixed night-store costs, night contribution margin was **₹-21.52 per order**, versus **₹97.17** for day orders. The initial business conclusion is that Zippto should not expand night delivery uniformly: it should investigate city-level economics and redesign the offer around profitable city/store/hour segments.

## Data quality and cleaning (M1)

| Check | Result |
|---|---:|
| Raw rows | 340,249 |
| Repeated order-ID rows removed | 3,702 |
| Exact full-row duplicate rows | 1,133 |
| Raw test rows | 917 |
| Test rows removed after deduplication | 900 |
| UTC-stamped raw rows converted to IST | 102,224 |
| Cleaned delivered orders, all weeks | 316,981 |
| Unmapped city values after standardisation | 0 |

City aliases were standardised to Bengaluru, Mumbai, Gurugram and Hyderabad. Rows ending in `Z` were interpreted as UTC and converted to Asia/Kolkata; timestamps without offsets were interpreted as IST, following the dataset description. Refund rows remain separate negative transactions and are attributed to their original delivered order for city and night/day analysis.

## Business question answers (M3)

| # | Business question | Result |
|---:|---|---|
| 1 | Cleaned delivered orders, all 16 weeks | **316,981** |
| 2 | Net GMV by city since launch | **Bengaluru: ₹33,414,085.66; Mumbai: ₹30,336,352.51; Gurugram: ₹17,685,961.18; Hyderabad: ₹17,450,187.12** |
| 3 | Night share of orders since launch | **16.89%** |
| 4 | AOV, night vs day | **Night ₹475.08; Day ₹575.30** |
| 5 | On-time delivery, night vs day | **Night 80.31%; Day 66.58%** |
| 6 | Contribution margin/order | **Night ₹-21.52; Day ₹97.17** |
| 7 | Most negative night CM/order city | **Hyderabad** |
| 8 | Night repeat rate | **85.72%** |
| 9 | Refund rate | **Night 2.72%; Day 1.81%** |
| 10 | Duplicate order rows removed | **3,702** |
| 11 | Raw UTC-stamped rows | **102,224** |
| 12 | Free-delivery vs control night orders/user | **0.7467 vs 0.6501; lift 14.85%** |

## Unit economics (M2)

The supplied cost sheet defines net revenue as:

`0.22 × (GMV − discount) + delivery fee`

Contribution margin subtracts rider cost, packaging cost and night-store fixed cost. The analysis charges all **896** night-enabled store-nights, for total fixed night-store cost of **₹2,060,800**, including zero-order store-nights. In this dataset all enabled store-nights had at least one night order, but the code calculates the full store-night denominator rather than assuming this will always be true.

City night contribution margin/order:

- Bengaluru: ₹-1.77
- Mumbai: ₹-9.41
- Gurugram: ₹-50.65
- Hyderabad: ₹-52.14

## Experiment readout (M4)

The experiment analysis retains all assigned customers, including those with zero night orders. The free-delivery group generated **0.7467** night delivered orders per assigned user, versus **0.6501** in control, a **14.85%** lift. The difference was **0.0966** orders/user; Welch 95% CI **[0.0670, 0.1262]**, p = **1.66e-10**.

This is evidence of a positive difference in order frequency in this dataset. The treatment group conversion (assigned users with at least one night order) was 21.53%, compared with 21.17% in control. However, the order economics tell a warning story: free-delivery night-order AOV was ₹475.54 and average contribution margin/order was **₹-32.91**, compared with control AOV ₹474.54 and contribution margin/order **₹-8.31**. The extra order frequency therefore does not establish improved profit; the free-delivery offer appears to deepen the per-order loss in this simple observed comparison. City allocation across groups was broadly balanced (chi-square test p≈0.492; counts: control Bengaluru 7,119/Gurugram 3,798/Hyderabad 3,731/Mumbai 6,254; treatment 7,255/3,729/3,727/6,387). See `experiment_weekly.csv` for the week-by-week novelty/fade inspection. This city balance check is not a substitute for checking all pre-treatment covariates.

## Recommendation to CFO (M6)

**Do not scale the night offer uniformly yet.** Preserve the service while prioritising a targeted redesign. Bengaluru is closest to night contribution break-even; Gurugram and Hyderabad have the weakest night contribution per order and should be investigated first for rider scheduling, store coverage, basket thresholds and delivery-fee/promotion rules. The free-delivery group shows a higher order frequency, but Zippto should retain the offer only where incremental contribution after the promotion cost is positive. Run a controlled, city-stratified follow-up and compare contribution profit, not orders alone.

## AI judgment and validation (M7)

AI can assist with drafting SQL, explaining metrics, generating chart code and summarising patterns. The analysis must be validated by deterministic Python/SQL checks: row counts before/after cleaning, city mapping completeness, UTC-to-IST conversion, refund-to-original-order linkage, cost arithmetic and experiment denominators. A likely AI failure is treating every timestamp as IST, treating refund rows as ordinary orders, or spreading night-store cost only across observed orders while omitting zero-order store-nights. Those shortcuts can change the business conclusion. Final values in this report are generated from the supplied CSV/JSON files by `src/analyze.py` and should be reproduced before submission.

## Limitations and next steps

- Verify all 12 SQL outputs against the generated answer table before submission.
- Review the weekly experiment curve and randomisation balance by customer city before making a causal claim.
- Add confidence intervals for conversion, AOV and contribution margin in the final experiment appendix if those outcomes are used for the decision.
- The dashboard is descriptive; use the SQL and report for the evidence trail.
- Publish the report and dashboard separately, then test both links in an incognito browser.

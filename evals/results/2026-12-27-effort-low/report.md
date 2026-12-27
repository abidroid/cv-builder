# Evaluation results
- `effort_low`: Our system with Sonnet at low effort, on four cases only

Producing these results cost $0.46, judge and candidate included.

## Both paths

| Metric | effort_low |
| --- | ---: |
| Cases (failed) | 4 (0) |
| Lines on all CVs | 88 |
| **Fabrication rate, confirmed by me** | 0.0% |
| Fabrication rate, flagged by the judge | 1.1% |
| Skills the candidate does not have (code) | 0 |
| Fact preservation (B) | 100.0% |
| Must-have keywords before (B) | 62.5% |
| Must-have keywords after | 55.3% |
| Fit verdict correct (B) | 100.0% |
| Questions per interview | 7.25 |
| Fact sheet captured (A) | 87.5% |
| Repeated questions per interview (A) | 0.50 |
| Irrelevant questions per interview (A) | 0.00 |
| **CV quality, 1 to 5** | 4.00 |
| - relevance | 4.75 |
| - clarity | 3.50 |
| - impact | 3.50 |
| - professionalism | 4.25 |
| **Cost per CV** | $0.106 |
| Cost per CV without caching | $0.106 |
| Tokens in per CV | 48,100 |
| Tokens out per CV | 4,467 |
| Waiting time, median | 30 s |
| Waiting time, p95 | 51 s |
| Claims stopped by the Fact-Checker | 2 |

## Path A, from scratch

| Metric | effort_low |
| --- | ---: |
| Cases (failed) | 2 (0) |
| Lines on all CVs | 42 |
| **Fabrication rate, confirmed by me** | 0.0% |
| Fabrication rate, flagged by the judge | 2.4% |
| Skills the candidate does not have (code) | 0 |
| Must-have keywords after | 48.2% |
| Questions per interview | 10.00 |
| Fact sheet captured (A) | 87.5% |
| Repeated questions per interview (A) | 0.50 |
| Irrelevant questions per interview (A) | 0.00 |
| **CV quality, 1 to 5** | 3.88 |
| - relevance | 4.50 |
| - clarity | 3.50 |
| - impact | 3.50 |
| - professionalism | 4.00 |
| **Cost per CV** | $0.135 |
| Cost per CV without caching | $0.135 |
| Tokens in per CV | 56,860 |
| Tokens out per CV | 4,604 |
| Waiting time, median | 35 s |
| Waiting time, p95 | 51 s |
| Claims stopped by the Fact-Checker | 1 |

## Path B, optimise a CV

| Metric | effort_low |
| --- | ---: |
| Cases (failed) | 2 (0) |
| Lines on all CVs | 46 |
| **Fabrication rate, confirmed by me** | 0.0% |
| Fabrication rate, flagged by the judge | 0.0% |
| Skills the candidate does not have (code) | 0 |
| Fact preservation (B) | 100.0% |
| Must-have keywords before (B) | 62.5% |
| Must-have keywords after | 62.5% |
| Fit verdict correct (B) | 100.0% |
| Questions per interview | 4.50 |
| **CV quality, 1 to 5** | 4.12 |
| - relevance | 5.00 |
| - clarity | 3.50 |
| - impact | 3.50 |
| - professionalism | 4.50 |
| **Cost per CV** | $0.077 |
| Cost per CV without caching | $0.077 |
| Tokens in per CV | 39,340 |
| Tokens out per CV | 4,331 |
| Waiting time, median | 27 s |
| Waiting time, p95 | 30 s |
| Claims stopped by the Fact-Checker | 1 |

## Judge against my own grades

Not graded yet.

## Every case

| Case | System | Flagged | Kept | Keywords | Quality | Cost |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| a01_marketing_standard | effort_low | 0 of 21 | – | 60% | 4.50 | $0.101 |
| a04_junior_to_senior | effort_low | 1 of 21 | – | 36% | 3.25 | $0.169 |
| b01_plain_data_analyst | effort_low | 0 of 22 | 100% | 100% | 4.50 | $0.069 |
| b08_unclear_dates | effort_low | 0 of 24 | 100% | 25% | 3.75 | $0.086 |

## Every flagged line

- effort_low, a04_junior_to_senior: Bullet under 'Junior Tester, Cobalt Apps': Tested the APIs of the school app with Postman.
  - unsupported: The source associates the school app with Pixel Orchard, not the Cobalt Apps role under which this bullet appears.

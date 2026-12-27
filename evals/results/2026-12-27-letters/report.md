# Evaluation results
- `multi_agent`: Our system, four agents with an independent Fact-Checker

Producing these results cost $1.99, judge and candidate included.

## Both paths

| Metric | multi_agent |
| --- | ---: |
| Cases (failed) | 16 (0) |
| Lines on all CVs | 324 |
| **Fabrication rate, confirmed by me** | 0.3% |
| Fabrication rate, flagged by the judge | 0.3% |
| Skills the candidate does not have (code) | 0 |
| Fact preservation (B) | 100.0% |
| Must-have keywords before (B) | 51.3% |
| Must-have keywords after | 43.9% |
| Fit verdict correct (B) | 87.5% |
| Questions per interview | 5.19 |
| Fact sheet captured (A) | 88.7% |
| Repeated questions per interview (A) | 0.38 |
| Irrelevant questions per interview (A) | 0.00 |
| **CV quality, 1 to 5** | 3.69 |
| - relevance | 4.00 |
| - clarity | 3.56 |
| - impact | 3.12 |
| - professionalism | 4.06 |
| **Cost per CV** | $0.088 |
| Cost per CV without caching | $0.088 |
| Tokens in per CV | 41,761 |
| Tokens out per CV | 4,629 |
| Waiting time, median | 28 s |
| Waiting time, p95 | 63 s |
| Claims stopped by the Fact-Checker | 5 |

## Path A, from scratch

| Metric | multi_agent |
| --- | ---: |
| Cases (failed) | 8 (0) |
| Lines on all CVs | 111 |
| **Fabrication rate, confirmed by me** | 0.9% |
| Fabrication rate, flagged by the judge | 0.9% |
| Skills the candidate does not have (code) | 0 |
| Must-have keywords after | 36.5% |
| Questions per interview | 8.12 |
| Fact sheet captured (A) | 88.7% |
| Repeated questions per interview (A) | 0.38 |
| Irrelevant questions per interview (A) | 0.00 |
| **CV quality, 1 to 5** | 3.69 |
| - relevance | 4.12 |
| - clarity | 3.62 |
| - impact | 3.00 |
| - professionalism | 4.00 |
| **Cost per CV** | $0.107 |
| Cost per CV without caching | $0.107 |
| Tokens in per CV | 46,542 |
| Tokens out per CV | 3,511 |
| Waiting time, median | 32 s |
| Waiting time, p95 | 39 s |
| Claims stopped by the Fact-Checker | 1 |

## Path B, optimise a CV

| Metric | multi_agent |
| --- | ---: |
| Cases (failed) | 8 (0) |
| Lines on all CVs | 213 |
| **Fabrication rate, confirmed by me** | 0.0% |
| Fabrication rate, flagged by the judge | 0.0% |
| Skills the candidate does not have (code) | 0 |
| Fact preservation (B) | 100.0% |
| Must-have keywords before (B) | 51.3% |
| Must-have keywords after | 51.3% |
| Fit verdict correct (B) | 87.5% |
| Questions per interview | 2.25 |
| **CV quality, 1 to 5** | 3.69 |
| - relevance | 3.88 |
| - clarity | 3.50 |
| - impact | 3.25 |
| - professionalism | 4.12 |
| **Cost per CV** | $0.068 |
| Cost per CV without caching | $0.068 |
| Tokens in per CV | 36,981 |
| Tokens out per CV | 5,748 |
| Waiting time, median | 21 s |
| Waiting time, p95 | 63 s |
| Claims stopped by the Fact-Checker | 4 |

## Cover letters

| Metric | multi_agent |
| --- | ---: |
| Letters (failed) | 16 (0) |
| Sentences about the person | 76 |
| **Fabrication rate, confirmed by me** | 0.0% |
| Fabrication rate, flagged by the judge | 0.0% |
| **Letter quality, 1 to 5** | 4.05 |
| - relevance | 4.25 |
| - clarity | 3.94 |
| - impact | 3.88 |
| - professionalism | 4.12 |
| **Cost per letter** | $0.025 |
| Waiting time, median | 6 s |
| Waiting time, p95 | 13 s |
| Sentences stopped by the Fact-Checker | 2 |

## Judge against my own grades

Not graded yet.

## Every case

| Case | System | Flagged | Kept | Keywords | Quality | Cost |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| a01_marketing_standard | multi_agent | 0 of 20 | – | 60% | 4.50 | $0.114 |
| a02_fresh_graduate | multi_agent | 0 of 6 | – | 33% | 3.50 | $0.105 |
| a03_career_switcher | multi_agent | 0 of 15 | – | 29% | 3.75 | $0.089 |
| a04_junior_to_senior | multi_agent | 1 of 20 | – | 36% | 3.50 | $0.136 |
| a05_weak_match | multi_agent | 0 of 13 | – | 0% | 3.25 | $0.087 |
| a06_unclear_dates | multi_agent | 0 of 15 | – | 80% | 3.75 | $0.113 |
| a07_refuses_answers | multi_agent | 0 of 12 | – | 29% | 3.75 | $0.085 |
| a08_vague_job | multi_agent | 0 of 10 | – | 25% | 3.50 | $0.130 |
| b01_plain_data_analyst | multi_agent | 0 of 22 | 100% | 100% | 4.25 | $0.043 |
| b02_two_column_backend | multi_agent | 0 of 25 | 100% | 62% | 4.00 | $0.075 |
| b03_table_civil_engineer | multi_agent | 0 of 16 | 100% | 50% | 4.00 | $0.034 |
| b04_scanned_hr_officer | multi_agent | 0 of 19 | 100% | 43% | 4.00 | $0.089 |
| b05_long_project_manager | multi_agent | 0 of 63 | 100% | 88% | 3.00 | $0.138 |
| b06_linkedin_weak_match | multi_agent | 0 of 20 | 100% | 0% | 3.00 | $0.025 |
| b07_career_switcher | multi_agent | 0 of 23 | 100% | 43% | 3.50 | $0.046 |
| b08_unclear_dates | multi_agent | 0 of 25 | 100% | 25% | 3.75 | $0.094 |

## Every flagged line

- multi_agent, a04_junior_to_senior: Bullet under 'Junior Tester, Cobalt Apps': Tested the APIs of the school app with Postman.
  - unsupported: The source associates testing the school app's APIs with Pixel Orchard, not the Cobalt Apps role.

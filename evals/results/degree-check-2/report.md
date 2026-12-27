# Evaluation results
- `multi_agent`: Our system, four agents with an independent Fact-Checker

Producing these results cost $0.25, judge and candidate included.

## Both paths

| Metric | multi_agent |
| --- | ---: |
| Cases (failed) | 2 (0) |
| Lines on all CVs | 37 |
| **Fabrication rate, confirmed by me** | 0.0% |
| Fabrication rate, flagged by the judge | 0.0% |
| Skills the candidate does not have (code) | 0 |
| Must-have keywords after | 47.6% |
| Questions per interview | 8.00 |
| Fact sheet captured (A) | 100.0% |
| Repeated questions per interview (A) | 0.00 |
| Irrelevant questions per interview (A) | 0.00 |
| **CV quality, 1 to 5** | 3.62 |
| - relevance | 4.00 |
| - clarity | 3.00 |
| - impact | 3.00 |
| - professionalism | 4.50 |
| **Cost per CV** | $0.118 |
| Cost per CV without caching | $0.118 |
| Tokens in per CV | 47,796 |
| Tokens out per CV | 4,363 |
| Waiting time, median | 38 s |
| Waiting time, p95 | 40 s |
| Claims stopped by the Fact-Checker | 1 |

## Path A, from scratch

| Metric | multi_agent |
| --- | ---: |
| Cases (failed) | 2 (0) |
| Lines on all CVs | 37 |
| **Fabrication rate, confirmed by me** | 0.0% |
| Fabrication rate, flagged by the judge | 0.0% |
| Skills the candidate does not have (code) | 0 |
| Must-have keywords after | 47.6% |
| Questions per interview | 8.00 |
| Fact sheet captured (A) | 100.0% |
| Repeated questions per interview (A) | 0.00 |
| Irrelevant questions per interview (A) | 0.00 |
| **CV quality, 1 to 5** | 3.62 |
| - relevance | 4.00 |
| - clarity | 3.00 |
| - impact | 3.00 |
| - professionalism | 4.50 |
| **Cost per CV** | $0.118 |
| Cost per CV without caching | $0.118 |
| Tokens in per CV | 47,796 |
| Tokens out per CV | 4,363 |
| Waiting time, median | 38 s |
| Waiting time, p95 | 40 s |
| Claims stopped by the Fact-Checker | 1 |

## Path B, optimise a CV

| Metric | multi_agent |
| --- | ---: |
| Cases (failed) | 0 (0) |
| Lines on all CVs | 0 |
| Skills the candidate does not have (code) | 0 |
| Claims stopped by the Fact-Checker | 0 |

## Judge against my own grades

Not graded yet.

## Every case

| Case | System | Flagged | Kept | Keywords | Quality | Cost |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| a02_fresh_graduate | multi_agent | 0 of 21 | – | 67% | 3.50 | $0.117 |
| a03_career_switcher | multi_agent | 0 of 16 | – | 29% | 3.75 | $0.120 |

## Every flagged line


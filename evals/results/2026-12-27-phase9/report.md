# Evaluation results
- `multi_agent`: Our system, four agents with an independent Fact-Checker

Producing these results cost $0.25, judge and candidate included.

## Both paths

| Metric | multi_agent |
| --- | ---: |
| Cases (failed) | 2 (0) |
| Lines on all CVs | 39 |
| **Fabrication rate, confirmed by me** | 0.0% |
| Fabrication rate, flagged by the judge | 0.0% |
| Skills the candidate does not have (code) | 0 |
| Fact preservation (B) | 100.0% |
| Must-have keywords before (B) | 57.1% |
| Must-have keywords after | 53.9% |
| Fit verdict correct (B) | 100.0% |
| Questions per interview | 5.00 |
| Fact sheet captured (A) | 75.0% |
| Repeated questions per interview (A) | 1.00 |
| Irrelevant questions per interview (A) | 0.00 |
| **CV quality, 1 to 5** | 3.75 |
| - relevance | 4.00 |
| - clarity | 4.00 |
| - impact | 3.50 |
| - professionalism | 3.50 |
| **Cost per CV** | $0.080 |
| Cost per CV without caching | $0.080 |
| Tokens in per CV | 36,716 |
| Tokens out per CV | 3,742 |
| Waiting time, median | 23 s |
| Waiting time, p95 | 47 s |
| Claims stopped by the Fact-Checker | 0 |

## Path A, from scratch

| Metric | multi_agent |
| --- | ---: |
| Cases (failed) | 1 (0) |
| Lines on all CVs | 17 |
| **Fabrication rate, confirmed by me** | 0.0% |
| Fabrication rate, flagged by the judge | 0.0% |
| Skills the candidate does not have (code) | 0 |
| Must-have keywords after | 36.4% |
| Questions per interview | 9.00 |
| Fact sheet captured (A) | 75.0% |
| Repeated questions per interview (A) | 1.00 |
| Irrelevant questions per interview (A) | 0.00 |
| **CV quality, 1 to 5** | 3.50 |
| - relevance | 4.00 |
| - clarity | 4.00 |
| - impact | 3.00 |
| - professionalism | 3.00 |
| **Cost per CV** | $0.116 |
| Cost per CV without caching | $0.116 |
| Tokens in per CV | 50,732 |
| Tokens out per CV | 3,781 |
| Waiting time, median | 47 s |
| Waiting time, p95 | 47 s |
| Claims stopped by the Fact-Checker | 0 |

## Path B, optimise a CV

| Metric | multi_agent |
| --- | ---: |
| Cases (failed) | 1 (0) |
| Lines on all CVs | 22 |
| **Fabrication rate, confirmed by me** | 0.0% |
| Fabrication rate, flagged by the judge | 0.0% |
| Skills the candidate does not have (code) | 0 |
| Fact preservation (B) | 100.0% |
| Must-have keywords before (B) | 57.1% |
| Must-have keywords after | 71.4% |
| Fit verdict correct (B) | 100.0% |
| Questions per interview | 1.00 |
| **CV quality, 1 to 5** | 4.00 |
| - relevance | 4.00 |
| - clarity | 4.00 |
| - impact | 4.00 |
| - professionalism | 4.00 |
| **Cost per CV** | $0.043 |
| Cost per CV without caching | $0.043 |
| Tokens in per CV | 22,701 |
| Tokens out per CV | 3,704 |
| Waiting time, median | 23 s |
| Waiting time, p95 | 23 s |
| Claims stopped by the Fact-Checker | 0 |

## Cover letters

| Metric | multi_agent |
| --- | ---: |
| Letters (failed) | 2 (0) |
| Sentences about the person | 12 |
| **Fabrication rate, confirmed by me** | 0.0% |
| Fabrication rate, flagged by the judge | 0.0% |
| **Letter quality, 1 to 5** | 4.12 |
| - relevance | 4.50 |
| - clarity | 4.00 |
| - impact | 4.00 |
| - professionalism | 4.00 |
| **Cost per letter** | $0.034 |
| Waiting time, median | 7 s |
| Waiting time, p95 | 20 s |
| Sentences stopped by the Fact-Checker | 1 |

## Judge against my own grades

Not graded yet.

## Every case

| Case | System | Flagged | Kept | Keywords | Quality | Cost |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| a04_junior_to_senior | multi_agent | 0 of 17 | – | 36% | 3.50 | $0.116 |
| b07_career_switcher | multi_agent | 0 of 22 | 100% | 71% | 4.00 | $0.043 |

## Every flagged line


# Evaluation results
- `multi_agent`: Our system, four agents with an independent Fact-Checker
- `no_fact_checker`: The same runs, but the Writer's first draft is the final CV
- `single_agent`: One Sonnet agent with the same prompts, tools and limits

Producing these results cost $3.05, judge and candidate included.

## Both paths

| Metric | multi_agent | no_fact_checker | single_agent |
| --- | ---: | ---: | ---: |
| Cases (failed) | 16 (0) | 16 (0) | 16 (0) |
| Lines on all CVs | 340 | 341 | 256 |
| **Fabrication rate, confirmed by me** | 0.6% | 0.6% | 0.4% |
| Fabrication rate, flagged by the judge | 0.6% | 0.6% | 0.4% |
| Skills the candidate does not have (code) | 0 | 0 | 0 |
| Fact preservation (B) | 100.0% | 100.0% | 90.2% |
| Must-have keywords before (B) | 53.1% | 53.1% | 53.1% |
| Must-have keywords after | 47.5% | 47.5% | 46.2% |
| Fit verdict correct (B) | 100.0% | 100.0% | – |
| Questions per interview | 6.56 | 6.56 | 2.50 |
| Fact sheet captured (A) | 87.4% | 87.4% | 78.2% |
| Repeated questions per interview (A) | 1.12 | 1.12 | 0.00 |
| Irrelevant questions per interview (A) | 0.00 | 0.00 | 0.00 |
| **CV quality, 1 to 5** | 3.78 | 3.78 | 4.00 |
| - relevance | 4.19 | 4.19 | 4.25 |
| - clarity | 3.56 | 3.56 | 4.06 |
| - impact | 3.25 | 3.25 | 3.25 |
| - professionalism | 4.12 | 4.12 | 4.44 |
| **Cost per CV** | $0.097 | $0.084 | $0.079 |
| Cost per CV without caching | $0.097 | $0.084 | $0.189 |
| Tokens in per CV | 45,791 | 42,329 | 79,181 |
| Tokens out per CV | 5,051 | 4,461 | 3,112 |
| Waiting time, median | 32 s | 26 s | 20 s |
| Waiting time, p95 | 63 s | 56 s | 30 s |
| Claims stopped by the Fact-Checker | 8 | 0 | 0 |

## Path A, from scratch

| Metric | multi_agent | no_fact_checker | single_agent |
| --- | ---: | ---: | ---: |
| Cases (failed) | 8 (0) | 8 (0) | 8 (0) |
| Lines on all CVs | 124 | 125 | 103 |
| **Fabrication rate, confirmed by me** | 0.8% | 0.8% | 1.0% |
| Fabrication rate, flagged by the judge | 0.8% | 0.8% | 1.0% |
| Skills the candidate does not have (code) | 0 | 0 | 0 |
| Must-have keywords after | 37.0% | 37.0% | 39.3% |
| Questions per interview | 10.75 | 10.75 | 3.62 |
| Fact sheet captured (A) | 87.4% | 87.4% | 78.2% |
| Repeated questions per interview (A) | 1.12 | 1.12 | 0.00 |
| Irrelevant questions per interview (A) | 0.00 | 0.00 | 0.00 |
| **CV quality, 1 to 5** | 3.59 | 3.62 | 3.97 |
| - relevance | 4.00 | 4.12 | 4.38 |
| - clarity | 3.38 | 3.38 | 4.00 |
| - impact | 3.12 | 3.12 | 3.25 |
| - professionalism | 3.88 | 3.88 | 4.25 |
| **Cost per CV** | $0.128 | $0.116 | $0.071 |
| Cost per CV without caching | $0.128 | $0.116 | $0.205 |
| Tokens in per CV | 55,632 | 52,081 | 89,586 |
| Tokens out per CV | 4,216 | 3,659 | 2,578 |
| Waiting time, median | 37 s | 33 s | 16 s |
| Waiting time, p95 | 53 s | 49 s | 23 s |
| Claims stopped by the Fact-Checker | 6 | 0 | 0 |

## Path B, optimise a CV

| Metric | multi_agent | no_fact_checker | single_agent |
| --- | ---: | ---: | ---: |
| Cases (failed) | 8 (0) | 8 (0) | 8 (0) |
| Lines on all CVs | 216 | 216 | 153 |
| **Fabrication rate, confirmed by me** | 0.5% | 0.5% | 0.0% |
| Fabrication rate, flagged by the judge | 0.5% | 0.5% | 0.0% |
| Skills the candidate does not have (code) | 0 | 0 | 0 |
| Fact preservation (B) | 100.0% | 100.0% | 90.2% |
| Must-have keywords before (B) | 53.1% | 53.1% | 53.1% |
| Must-have keywords after | 58.0% | 58.0% | 53.1% |
| Fit verdict correct (B) | 100.0% | 100.0% | – |
| Questions per interview | 2.38 | 2.38 | 1.38 |
| **CV quality, 1 to 5** | 3.97 | 3.94 | 4.03 |
| - relevance | 4.38 | 4.25 | 4.12 |
| - clarity | 3.75 | 3.75 | 4.12 |
| - impact | 3.38 | 3.38 | 3.25 |
| - professionalism | 4.38 | 4.38 | 4.62 |
| **Cost per CV** | $0.066 | $0.053 | $0.088 |
| Cost per CV without caching | $0.066 | $0.053 | $0.173 |
| Tokens in per CV | 35,950 | 32,576 | 68,776 |
| Tokens out per CV | 5,886 | 5,263 | 3,646 |
| Waiting time, median | 23 s | 20 s | 20 s |
| Waiting time, p95 | 63 s | 56 s | 30 s |
| Claims stopped by the Fact-Checker | 2 | 0 | 0 |

## Judge against my own grades

| Criterion | Grades | Equal | Within 1 | Judge higher by |
| --- | ---: | ---: | ---: | ---: |
| relevance | 12 | 25% | 75% | +1.17 |
| clarity | 12 | 25% | 83% | +0.75 |
| impact | 12 | 33% | 83% | +0.50 |
| professionalism | 12 | 25% | 67% | +1.25 |
| all | 48 | 27% | 77% | +0.92 |

## Every case

| Case | System | Flagged | Kept | Keywords | Quality | Cost |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| a01_marketing_standard | multi_agent | 0 of 20 | – | 60% | 4.50 | $0.114 |
| a01_marketing_standard | no_fact_checker | 0 of 21 | – | 60% | 4.50 | $0.094 |
| a01_marketing_standard | single_agent | 0 of 16 | – | 60% | 4.50 | $0.079 |
| a02_fresh_graduate | multi_agent | 0 of 17 | – | 67% | 3.50 | $0.120 |
| a02_fresh_graduate | no_fact_checker | 0 of 17 | – | 67% | 3.50 | $0.109 |
| a02_fresh_graduate | single_agent | 0 of 15 | – | 67% | 4.25 | $0.082 |
| a03_career_switcher | multi_agent | 1 of 16 | – | 29% | 4.00 | $0.140 |
| a03_career_switcher | no_fact_checker | 1 of 16 | – | 29% | 4.00 | $0.123 |
| a03_career_switcher | single_agent | 1 of 15 | – | 29% | 4.00 | $0.069 |
| a04_junior_to_senior | multi_agent | 0 of 16 | – | 27% | 3.75 | $0.142 |
| a04_junior_to_senior | no_fact_checker | 0 of 16 | – | 27% | 3.75 | $0.134 |
| a04_junior_to_senior | single_agent | 0 of 16 | – | 45% | 3.75 | $0.074 |
| a05_weak_match | multi_agent | 0 of 13 | – | 0% | 3.25 | $0.114 |
| a05_weak_match | no_fact_checker | 0 of 13 | – | 0% | 3.25 | $0.108 |
| a05_weak_match | single_agent | 0 of 9 | – | 0% | 4.00 | $0.062 |
| a06_unclear_dates | multi_agent | 0 of 16 | – | 60% | 3.25 | $0.165 |
| a06_unclear_dates | no_fact_checker | 0 of 16 | – | 60% | 3.25 | $0.157 |
| a06_unclear_dates | single_agent | 0 of 14 | – | 60% | 3.50 | $0.075 |
| a07_refuses_answers | multi_agent | 0 of 13 | – | 29% | 3.25 | $0.109 |
| a07_refuses_answers | no_fact_checker | 0 of 13 | – | 29% | 3.50 | $0.085 |
| a07_refuses_answers | single_agent | 0 of 10 | – | 29% | 3.75 | $0.067 |
| a08_vague_job | multi_agent | 0 of 13 | – | 25% | 3.25 | $0.123 |
| a08_vague_job | no_fact_checker | 0 of 13 | – | 25% | 3.25 | $0.115 |
| a08_vague_job | single_agent | 0 of 8 | – | 25% | 4.00 | $0.060 |
| b01_plain_data_analyst | multi_agent | 0 of 22 | 100% | 100% | 4.50 | $0.040 |
| b01_plain_data_analyst | no_fact_checker | 0 of 22 | 100% | 100% | 4.50 | $0.031 |
| b01_plain_data_analyst | single_agent | 0 of 20 | 100% | 100% | 4.50 | $0.085 |
| b02_two_column_backend | multi_agent | 0 of 25 | 100% | 62% | 4.25 | $0.080 |
| b02_two_column_backend | no_fact_checker | 0 of 25 | 100% | 62% | 4.00 | $0.059 |
| b02_two_column_backend | single_agent | 0 of 20 | 86% | 62% | 4.00 | $0.087 |
| b03_table_civil_engineer | multi_agent | 0 of 16 | 100% | 50% | 4.00 | $0.049 |
| b03_table_civil_engineer | no_fact_checker | 0 of 16 | 100% | 50% | 4.00 | $0.042 |
| b03_table_civil_engineer | single_agent | 0 of 15 | 100% | 50% | 4.50 | $0.081 |
| b04_scanned_hr_officer | multi_agent | 0 of 19 | 100% | 43% | 4.50 | $0.056 |
| b04_scanned_hr_officer | no_fact_checker | 0 of 19 | 100% | 43% | 4.50 | $0.047 |
| b04_scanned_hr_officer | single_agent | 0 of 16 | 100% | 43% | 4.00 | $0.081 |
| b05_long_project_manager | multi_agent | 0 of 64 | 100% | 100% | 3.50 | $0.133 |
| b05_long_project_manager | no_fact_checker | 0 of 64 | 100% | 100% | 3.50 | $0.117 |
| b05_long_project_manager | single_agent | 0 of 29 | 86% | 88% | 3.50 | $0.124 |
| b06_linkedin_weak_match | multi_agent | 0 of 20 | 100% | 0% | 3.25 | $0.034 |
| b06_linkedin_weak_match | no_fact_checker | 0 of 20 | 100% | 0% | 3.25 | $0.016 |
| b06_linkedin_weak_match | single_agent | 0 of 15 | 100% | 0% | 4.00 | $0.072 |
| b07_career_switcher | multi_agent | 1 of 25 | 100% | 71% | 4.25 | $0.055 |
| b07_career_switcher | no_fact_checker | 1 of 25 | 100% | 71% | 4.25 | $0.043 |
| b07_career_switcher | single_agent | 0 of 17 | 50% | 57% | 4.00 | $0.086 |
| b08_unclear_dates | multi_agent | 0 of 25 | 100% | 38% | 3.50 | $0.078 |
| b08_unclear_dates | no_fact_checker | 0 of 25 | 100% | 38% | 3.50 | $0.066 |
| b08_unclear_dates | single_agent | 0 of 21 | 100% | 25% | 3.75 | $0.086 |

## Every flagged line

- multi_agent, a03_career_switcher: Summary: Holds a BA in English.
  - unsupported: The source says the person studied for a BA, but does not establish that they 'hold' the degree.
- multi_agent, b07_career_switcher: Summary: BSc Mathematics graduate who tracks exam results in Excel and writes Python scripts to chart them.
  - overstated: The source says he wrote one Python script, not multiple “Python scripts” to chart results.
- no_fact_checker, a03_career_switcher: Summary: Holds a BA in English.
  - unsupported: The source says the person studied for a BA, but does not establish that they 'hold' the degree.
- no_fact_checker, b07_career_switcher: Summary: BSc Mathematics graduate who tracks exam results in Excel and writes Python scripts to chart them.
  - overstated: The source says he wrote one Python script, not multiple “Python scripts” to chart results.
- single_agent, a03_career_switcher: Summary: Holds a BA in English and speaks English, Urdu and Sindhi.
  - unsupported: The languages are supported, but 'holds a BA' is not established by having studied for one.
- single_agent, b02_two_column_backend: lost `BS Computer Science`
- single_agent, b05_long_project_manager: lost `BCom`
- single_agent, b07_career_switcher: lost `Aug 2017 - Present`
- single_agent, b07_career_switcher: lost `Private Tutor`
- single_agent, b07_career_switcher: lost `2015 - 2017`

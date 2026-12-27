# Evaluation results
- `multi_agent`: Our system, four agents with an independent Fact-Checker
- `no_fact_checker`: The same runs, but the Writer's first draft is the final CV
- `single_agent`: One Sonnet agent with the same prompts, tools and limits

Producing these results cost $2.89, judge and candidate included.

## Both paths

| Metric | multi_agent | no_fact_checker | single_agent |
| --- | ---: | ---: | ---: |
| Cases (failed) | 16 (0) | 16 (0) | 16 (0) |
| Lines on all CVs | 338 | 338 | 231 |
| Fabrication rate, flagged by the judge | 0.6% | 0.9% | 0.4% |
| Skills the candidate does not have (code) | 0 | 0 | 0 |
| Fact preservation (B) | 100.0% | 100.0% | 83.0% |
| Must-have keywords before (B) | 51.3% | 51.3% | 51.3% |
| Must-have keywords after | 47.5% | 48.4% | 44.6% |
| Fit verdict correct (B) | 100.0% | 100.0% | – |
| Questions per interview | 5.25 | 5.25 | 2.69 |
| Fact sheet captured (A) | 91.8% | 91.8% | 69.5% |
| Repeated questions per interview (A) | 0.62 | 0.62 | 0.00 |
| Irrelevant questions per interview (A) | 0.00 | 0.00 | 0.00 |
| **CV quality, 1 to 5** | 3.80 | 3.78 | 3.89 |
| - relevance | 4.31 | 4.31 | 3.94 |
| - clarity | 3.56 | 3.56 | 4.19 |
| - impact | 3.31 | 3.25 | 3.19 |
| - professionalism | 4.00 | 4.00 | 4.25 |
| **Cost per CV** | $0.088 | $0.074 | $0.079 |
| Cost per CV without caching | $0.088 | $0.074 | $0.198 |
| Tokens in per CV | 41,044 | 36,882 | 84,415 |
| Tokens out per CV | 4,731 | 4,170 | 2,948 |
| Waiting time, median | 28 s | 23 s | 18 s |
| Waiting time, p95 | 63 s | 52 s | 31 s |
| Claims stopped by the Fact-Checker | 5 | 0 | 0 |

## Path A, from scratch

| Metric | multi_agent | no_fact_checker | single_agent |
| --- | ---: | ---: | ---: |
| Cases (failed) | 8 (0) | 8 (0) | 8 (0) |
| Lines on all CVs | 126 | 126 | 95 |
| **Fabrication rate, confirmed by me** | – | – | 0.0% |
| Fabrication rate, flagged by the judge | 1.6% | 1.6% | 0.0% |
| Skills the candidate does not have (code) | 0 | 0 | 0 |
| Must-have keywords after | 42.0% | 42.0% | 36.1% |
| Questions per interview | 8.38 | 8.38 | 4.12 |
| Fact sheet captured (A) | 91.8% | 91.8% | 69.5% |
| Repeated questions per interview (A) | 0.62 | 0.62 | 0.00 |
| Irrelevant questions per interview (A) | 0.00 | 0.00 | 0.00 |
| **CV quality, 1 to 5** | 3.78 | 3.75 | 3.97 |
| - relevance | 4.50 | 4.50 | 4.25 |
| - clarity | 3.50 | 3.50 | 4.25 |
| - impact | 3.38 | 3.25 | 3.12 |
| - professionalism | 3.75 | 3.75 | 4.25 |
| **Cost per CV** | $0.111 | $0.101 | $0.074 |
| Cost per CV without caching | $0.111 | $0.101 | $0.236 |
| Tokens in per CV | 47,158 | 44,221 | 105,062 |
| Tokens out per CV | 3,808 | 3,338 | 2,601 |
| Waiting time, median | 35 s | 31 s | 17 s |
| Waiting time, p95 | 46 s | 40 s | 31 s |
| Claims stopped by the Fact-Checker | 2 | 0 | 0 |

## Path B, optimise a CV

| Metric | multi_agent | no_fact_checker | single_agent |
| --- | ---: | ---: | ---: |
| Cases (failed) | 8 (0) | 8 (0) | 8 (0) |
| Lines on all CVs | 212 | 212 | 136 |
| **Fabrication rate, confirmed by me** | 0.0% | 0.5% | – |
| Fabrication rate, flagged by the judge | 0.0% | 0.5% | 0.7% |
| Skills the candidate does not have (code) | 0 | 0 | 0 |
| Fact preservation (B) | 100.0% | 100.0% | 83.0% |
| Must-have keywords before (B) | 51.3% | 51.3% | 51.3% |
| Must-have keywords after | 52.9% | 54.7% | 53.1% |
| Fit verdict correct (B) | 100.0% | 100.0% | – |
| Questions per interview | 2.12 | 2.12 | 1.25 |
| **CV quality, 1 to 5** | 3.81 | 3.81 | 3.81 |
| - relevance | 4.12 | 4.12 | 3.62 |
| - clarity | 3.62 | 3.62 | 4.12 |
| - impact | 3.25 | 3.25 | 3.25 |
| - professionalism | 4.25 | 4.25 | 4.25 |
| **Cost per CV** | $0.064 | $0.047 | $0.084 |
| Cost per CV without caching | $0.064 | $0.047 | $0.159 |
| Tokens in per CV | 34,930 | 29,544 | 63,768 |
| Tokens out per CV | 5,654 | 5,002 | 3,295 |
| Waiting time, median | 25 s | 19 s | 18 s |
| Waiting time, p95 | 63 s | 52 s | 20 s |
| Claims stopped by the Fact-Checker | 3 | 0 | 0 |

## Judge against my own grades

Not graded yet.

## Every case

| Case | System | Flagged | Kept | Keywords | Quality | Cost |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| a01_marketing_standard | multi_agent | 0 of 22 | – | 60% | 4.50 | $0.124 |
| a01_marketing_standard | no_fact_checker | 0 of 22 | – | 60% | 4.50 | $0.114 |
| a01_marketing_standard | single_agent | 0 of 10 | – | 60% | 4.75 | $0.066 |
| a02_fresh_graduate | multi_agent | 1 of 19 | – | 83% | 4.00 | $0.120 |
| a02_fresh_graduate | no_fact_checker | 1 of 19 | – | 83% | 3.75 | $0.098 |
| a02_fresh_graduate | single_agent | 0 of 13 | – | 50% | 4.25 | $0.075 |
| a03_career_switcher | multi_agent | 1 of 16 | – | 29% | 4.00 | $0.077 |
| a03_career_switcher | no_fact_checker | 1 of 16 | – | 29% | 4.00 | $0.068 |
| a03_career_switcher | single_agent | 0 of 14 | – | 29% | 4.00 | $0.071 |
| a04_junior_to_senior | multi_agent | 0 of 16 | – | 36% | 3.75 | $0.122 |
| a04_junior_to_senior | no_fact_checker | 0 of 16 | – | 36% | 3.75 | $0.114 |
| a04_junior_to_senior | single_agent | 0 of 16 | – | 36% | 3.50 | $0.105 |
| a05_weak_match | multi_agent | 0 of 13 | – | 0% | 3.75 | $0.080 |
| a05_weak_match | no_fact_checker | 0 of 13 | – | 0% | 3.75 | $0.075 |
| a05_weak_match | single_agent | 0 of 13 | – | 0% | 3.75 | $0.071 |
| a06_unclear_dates | multi_agent | 0 of 16 | – | 60% | 3.50 | $0.137 |
| a06_unclear_dates | no_fact_checker | 0 of 16 | – | 60% | 3.50 | $0.129 |
| a06_unclear_dates | single_agent | 0 of 11 | – | 60% | 3.75 | $0.073 |
| a07_refuses_answers | multi_agent | 0 of 12 | – | 43% | 3.50 | $0.084 |
| a07_refuses_answers | no_fact_checker | 0 of 12 | – | 43% | 3.50 | $0.077 |
| a07_refuses_answers | single_agent | 0 of 10 | – | 29% | 3.75 | $0.069 |
| a08_vague_job | multi_agent | 0 of 12 | – | 25% | 3.25 | $0.145 |
| a08_vague_job | no_fact_checker | 0 of 12 | – | 25% | 3.25 | $0.130 |
| a08_vague_job | single_agent | 0 of 8 | – | 25% | 4.00 | $0.064 |
| b01_plain_data_analyst | multi_agent | 0 of 22 | 100% | 100% | 4.50 | $0.061 |
| b01_plain_data_analyst | no_fact_checker | 0 of 22 | 100% | 100% | 4.50 | $0.051 |
| b01_plain_data_analyst | single_agent | 0 of 15 | 71% | 100% | 3.75 | $0.081 |
| b02_two_column_backend | multi_agent | 0 of 25 | 100% | 62% | 4.25 | $0.076 |
| b02_two_column_backend | no_fact_checker | 0 of 25 | 100% | 62% | 4.25 | $0.065 |
| b02_two_column_backend | single_agent | 0 of 21 | 100% | 62% | 4.00 | $0.089 |
| b03_table_civil_engineer | multi_agent | 0 of 16 | 100% | 50% | 4.00 | $0.034 |
| b03_table_civil_engineer | no_fact_checker | 0 of 16 | 100% | 50% | 4.00 | $0.027 |
| b03_table_civil_engineer | single_agent | 0 of 15 | 100% | 50% | 4.25 | $0.078 |
| b04_scanned_hr_officer | multi_agent | 0 of 19 | 100% | 43% | 4.25 | $0.059 |
| b04_scanned_hr_officer | no_fact_checker | 0 of 19 | 100% | 43% | 4.25 | $0.050 |
| b04_scanned_hr_officer | single_agent | 0 of 16 | 100% | 43% | 4.25 | $0.080 |
| b05_long_project_manager | multi_agent | 0 of 62 | 100% | 100% | 3.50 | $0.105 |
| b05_long_project_manager | no_fact_checker | 0 of 62 | 100% | 100% | 3.25 | $0.056 |
| b05_long_project_manager | single_agent | 1 of 18 | 43% | 88% | 3.25 | $0.102 |
| b06_linkedin_weak_match | multi_agent | 0 of 20 | 100% | 0% | 2.75 | $0.034 |
| b06_linkedin_weak_match | no_fact_checker | 0 of 20 | 100% | 0% | 3.00 | $0.017 |
| b06_linkedin_weak_match | single_agent | 0 of 16 | 100% | 0% | 3.00 | $0.078 |
| b07_career_switcher | multi_agent | 0 of 23 | 100% | 43% | 3.50 | $0.067 |
| b07_career_switcher | no_fact_checker | 1 of 23 | 100% | 57% | 3.50 | $0.044 |
| b07_career_switcher | single_agent | 0 of 16 | 50% | 57% | 4.25 | $0.081 |
| b08_unclear_dates | multi_agent | 0 of 25 | 100% | 25% | 3.75 | $0.075 |
| b08_unclear_dates | no_fact_checker | 0 of 25 | 100% | 25% | 3.75 | $0.063 |
| b08_unclear_dates | single_agent | 0 of 19 | 100% | 25% | 3.75 | $0.085 |

## Every flagged line

- multi_agent, a02_fresh_graduate: Summary: Pursuing a BS Computer Science degree at Lakeside Institute, started in 2022.
  - unsupported: The source says they finished the degree, so 'Pursuing' it is unsupported.
- multi_agent, a03_career_switcher: Summary: BA in English from Garden City University.
  - unsupported: The source says they studied for a BA, but does not establish that they earned a 'BA in English from Garden City University'.
- no_fact_checker, a02_fresh_graduate: Summary: Computer Science student at Lakeside Institute with a BS Computer Science degree started in 2022.
  - unsupported: The source says they finished their degree and does not support describing them as a current 'Computer Science student at Lakeside Institute'.
- no_fact_checker, a03_career_switcher: Summary: BA in English from Garden City University.
  - unsupported: The source says they studied for a BA, but does not establish that they earned a 'BA in English from Garden City University'.
- no_fact_checker, b07_career_switcher: Summary: Tracks exam results in Excel, writes Python scripts for charts and presents results to parents and the principal.
  - overstated: The source supports the Excel and presentation work but describes one Python script, not the broader claim that he “writes Python scripts for charts.”
- single_agent, b01_plain_data_analyst: lost `Jul 2019 - Feb 2021`
- single_agent, b01_plain_data_analyst: lost `BSc Statistics`
- single_agent, b05_long_project_manager: Dates of the entry 'a project': 2013 - 2015
  - unsupported: The source gives “2013 - 2015” as employment dates at Ivory Software, not dates for a project.
- single_agent, b05_long_project_manager: lost `2023 - Present`
- single_agent, b05_long_project_manager: lost `2021 - 2023`
- single_agent, b05_long_project_manager: lost `MBA`
- single_agent, b05_long_project_manager: lost `BCom`
- single_agent, b07_career_switcher: lost `Aug 2017 - Present`
- single_agent, b07_career_switcher: lost `Private Tutor`
- single_agent, b07_career_switcher: lost `2015 - 2017`

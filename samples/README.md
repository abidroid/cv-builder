# Samples

Six CVs with everything needed to check them: the job ad, the source of the facts, the interview, the CV and
the cover letter as PDF and DOCX, and the reports. **All people, companies and contact details are invented.**

| Sample | Situation | Source of the facts | Result |
| --- | --- | --- | --- |
| [a01](path_a/a01_marketing_standard) | Path A: digital marketer, good match | [fact sheet](path_a/a01_marketing_standard/fact_sheet.md) | [CV](path_a/a01_marketing_standard/cv.pdf) · [letter](path_a/a01_marketing_standard/cover_letter.pdf) · [ATS](path_a/a01_marketing_standard/ats_report.md) |
| [a04](path_a/a04_junior_to_senior) | Path A: junior tester applying for a senior job | [fact sheet](path_a/a04_junior_to_senior/fact_sheet.md) | [CV](path_a/a04_junior_to_senior/cv.pdf) · [letter](path_a/a04_junior_to_senior/cover_letter.pdf) · [ATS](path_a/a04_junior_to_senior/ats_report.md) |
| [a05](path_a/a05_weak_match) | Path A: chef applying for a security job, weak match | [fact sheet](path_a/a05_weak_match/fact_sheet.md) | [CV](path_a/a05_weak_match/cv.pdf) · [letter](path_a/a05_weak_match/cover_letter.pdf) · [ATS](path_a/a05_weak_match/ats_report.md) |
| [b01](path_b/b01_plain_data_analyst) | Path B: data analyst, strong match | [original CV](path_b/b01_plain_data_analyst/original_cv.pdf) | [CV](path_b/b01_plain_data_analyst/cv.pdf) · [changes](path_b/b01_plain_data_analyst/change_log.md) · [ATS](path_b/b01_plain_data_analyst/ats_report.md) |
| [b02](path_b/b02_two_column_backend) | Path B: two-column CV, two must-haves missing | [original CV](path_b/b02_two_column_backend/original_cv.pdf) | [CV](path_b/b02_two_column_backend/cv.pdf) · [changes](path_b/b02_two_column_backend/change_log.md) · [ATS](path_b/b02_two_column_backend/ats_report.md) |
| [b07](path_b/b07_career_switcher) | Path B: teacher moving into data analysis | [original CV](path_b/b07_career_switcher/original_cv.pdf) | [CV](path_b/b07_career_switcher/cv.pdf) · [changes](path_b/b07_career_switcher/change_log.md) · [ATS](path_b/b07_career_switcher/ats_report.md) |

## Where they come from

They are results of the evaluation, chosen by hand and not at random: a01, a05, b01 and b02 from
`evals/results/2026-12-27-letters`, a04 and b07 from `evals/results/2026-12-27-phase9`. The judge compared every
line of these six CVs and letters with the source and flagged none. The mistakes in other results are listed in
[EVAL.md](../EVAL.md).

`uv run python -m evals.make_samples` writes the folder again, without calling a model.

- Path A was answered by the simulated candidate, which knows only the fact sheet.
- The scores use the frozen keyword list of the evaluation. The live app reads the job ad anew each time, so
  its score can differ a little.
- The files use the template `classic`.

## What is not perfect

- The simulated candidate repeats its sentences, so the interviews contain answers that do not fit the question.
- a01 leaves out the languages, because the interview did not record them.
- a04 lists "write test cases" as a skill, in the candidate's own words, and has no task for the first job.
- b01 was already a good CV, so little changed. Its score rises by 5 points only because it now has enough words.
- b07 keeps the certificate but loses its school and year.
- a04 and a05 are shorter than the scorer recommends. The app does not fill space with invented lines.

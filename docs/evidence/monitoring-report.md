# Monitoring report

From Langfuse, traces from 27 Dec 2026 12:10 UTC to 27 Dec 2026 12:23 UTC, environments: production, development, evaluation.
Made by `uv run python -m monitoring.report`.

## Model calls per agent step

| Agent | Prompt | Calls | p50 | p95 | Tokens in | Tokens out | Cost |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Analyst | `analyst_job.v1` | 17 | 2.2 s | 3.9 s | 35,396 | 6,932 | $0.007 |
| Analyst | `analyst_cv.v1` | 10 | 3.9 s | 21.6 s | 37,574 | 22,147 | $0.015 |
| Analyst | `analyst_gap.v1` | 9 | 3.3 s | 6.4 s | 43,004 | 7,432 | $0.008 |
| Interviewer | `interviewer_answer.v2` | 84 | 1.7 s | 4.5 s | 317,566 | 17,065 | $0.806 |
| Interviewer | `interviewer_questions.v2` | 15 | 2.3 s | 3.2 s | 24,043 | 3,358 | $0.082 |
| Writer | `writer_letter.v1` | 21 | 3.2 s | 6.5 s | 98,459 | 9,225 | $0.289 |
| Writer | `writer_cv.v2` | 17 | 4.2 s | 6.8 s | 83,446 | 10,708 | $0.274 |
| Writer | `writer_rewrite.v1` | 5 | 2.0 s | 3.9 s | 35,602 | 574 | $0.077 |
| Writer | `writer_letter_rewrite.v1` | 3 | 1.7 s | 1.7 s | 7,177 | 267 | $0.017 |
| Fact-Checker | `fact_checker.v2` | 42 | 2.4 s | 4.0 s | 84,621 | 13,520 | $0.304 |
| Guardrail | `guardrail_chat.v1` | 82 | 0.7 s | 1.0 s | 64,323 | 1,148 | $0.007 |

## Model calls per path

| Path | Calls | p50 | p95 | Tokens in | Tokens out | Cost |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| A, from scratch | 181 | 1.6 s | 4.2 s | 418,172 | 33,908 | $1.009 |
| B, optimise a CV | 124 | 2.3 s | 5.8 s | 413,039 | 58,468 | $0.877 |

## Cost per CV and error rate per path

| Path | Finished CVs | Cost per CV | Failed steps |
| --- | ---: | ---: | ---: |
| A, from scratch | 8 | $0.126 | 0 of 115 (0.0%) |
| B, optimise a CV | 9 | $0.097 | 0 of 106 (0.0%) |

Cost per CV is the cost of every model call of the path, cover letters and unfinished sessions included, divided by the finished CVs.

## Error rate per agent

| Agent | Failed steps |
| --- | ---: |
| Analyst | 0 of 35 (0.0%) |
| Interviewer | 0 of 102 (0.0%) |
| Writer | 0 of 42 (0.0%) |
| Fact-Checker | 0 of 42 (0.0%) |

A step is one graph node. The guardrail runs inside the Interviewer's step.

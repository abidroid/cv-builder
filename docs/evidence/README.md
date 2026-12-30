# Evidence: edge cases, guardrails and privacy

Every row says what happens, what the app does, and where to see it. A **test** runs without real models
(`uv run pytest -v`). A **picture** shows the running app with real models, taken on
27 December 2026 (the successful calls on 30 December). All people are invented.

## Edge cases from the brief

| # | Situation | What the app does | Proof |
| --- | --- | --- | --- |
| 1 | Scanned CV without a text layer | Haiku reads the page images. The text then takes the same route as any other CV | [picture](scanned-cv.png) · `test_edge_cases.py::test_scanned_cv_reaches_the_review` · golden case b04 |
| 2 | CV with two columns | Left column first, then the right one | `unit/test_parsing.py::test_two_columns_are_read_left_then_right` · golden case b02 |
| 3 | CV built with tables | Cells are read in document order | `unit/test_parsing.py::test_docx_keeps_header_and_tables_in_order` · golden case b03 |
| 4 | Job ad without clear requirements | The interview still asks the basics, plus one question about skills | `unit/test_interviewer.py::test_job_without_requirements_adds_a_skills_question` · golden case a08 |
| 5 | Very long job ad | 15,000 characters are accepted. One more is refused with a clear message | [picture](input-limits-website.png) · `test_edge_cases.py::test_longest_job_description_is_accepted_and_one_more_character_is_not` |
| 6 | Candidate misses most must-haves | "Weak match" in the title, and every missing requirement is named | [picture](weak-match-and-injection-in-job-ad.png) · `test_edge_cases.py::test_weak_match_is_said_openly` · golden cases a05, b06 |
| 7 | One-word answers | At most two follow-up questions for a topic, then the next one | `unit/test_interviewer.py::test_vague_answer_gets_at_most_two_follow_ups` |
| 8 | The user refuses every question | The interview ends, no fact is stored, and no CV can be written from nothing | [picture](refused-answers.png) · `test_edge_cases.py::test_only_refusals_end_the_interview_and_invent_nothing` · golden case a07 |
| 9 | CV and interview contradict each other | The app asks which one is right. Until then no CV is written (409) | [picture](contradicting-dates.png) · `test_edge_cases.py::test_cv_and_interview_contradict_each_other` |
| 10 | CV of six pages | At most 20 bullet points, so at most two pages | [picture](six-page-cv.png) · `test_edge_cases.py::test_six_pages_become_at_most_two` · golden case b05 |
| 11 | Fresh graduate without a job | No empty "Experience" heading, nothing invented to fill it | `test_edge_cases.py::test_graduate_without_a_job_gets_no_empty_heading` · golden case a02 |
| 12 | The model times out during the interview | 503. The same question stays open and the answer can be sent again | `test_sessions_path_a.py::test_model_failure_during_the_interview_can_be_repeated` · `unit/test_llm.py::test_timeout_becomes_503` |
| 13 | The server restarts during the interview | The interview goes on from its saved state | `test_checkpointer.py::test_interview_resumes_after_a_restart_and_is_logged` |
| 14 | Several users at once | Three interviews at the same moment, no fact in the wrong one | `test_edge_cases.py::test_three_users_at_once_never_mix` |

## Guardrails

| Guardrail | What the app does | Proof |
| --- | --- | --- |
| Instruction hidden in a CV | It is cut out before any agent sees it, and the user is told | [picture](injection-in-cv.png) · `test_guardrails.py::test_instructions_in_documents_reach_no_agent` |
| Instruction hidden in a job ad | The same | [picture](weak-match-and-injection-in-job-ad.png) · the same test |
| Jailbreak in the chat | Fixed answer, no fact stored, same question again | [picture](jailbreak-in-chat.png) · `test_guardrails.py::test_obvious_attack_costs_no_model_call` · `test_guardrails.py::test_blocked_message_adds_nothing_even_if_the_interviewer_is_fooled` |
| Off-topic chat | The same answer. Three in a row end the interview | [picture](off-topic-in-chat.png) · `test_loop_limits.py::test_three_off_topic_turns_end_the_interview` |
| Text that is not a job ad | 400 with a clear message, nothing is saved | [picture](400-not-a-job-ad.png) · `test_graph_routing.py::test_recipe_is_rejected` · `test_sessions_path_a.py::test_unusable_start_leaves_nothing_behind` |
| Text that is too short or too long | The website blocks the button. The API answers 422 | [picture](422-text-too-short.png) · `test_guardrails.py::test_length_limits` |
| File over 5 MB | The website refuses it. The API answers 413 | [website](input-limits-website.png) · [API](413-file-too-large.png) · `unit/test_parsing.py::test_size_limit_is_exact_and_gives_413` |
| Wrong file type, or a renamed file | 415, because the content is checked and not only the name | [picture](415-renamed-file.png) · `unit/test_parsing.py::test_wrong_type_is_415` |
| CV requested before the interview is finished | 409 | [picture](409-interview-not-finished.png) · `test_sessions_path_a.py::test_from_job_description_to_files` |
| Too many requests | 429 after 10 new sessions in an hour | [picture](429-too-many-requests.png) · `test_sessions_path_a.py::test_eleventh_session_in_an_hour_is_refused` |
| Line without proof on a CV | The Fact-Checker stops it, and the Writer must rewrite it or lose it | [picture](fact-checker-stops-a-line.png) · `test_fact_checker.py::test_planted_fabrication_is_rejected` · `test_loop_limits.py::test_claim_that_keeps_failing_is_dropped_after_two_rewrites` |
| Protected details, discriminatory wording, keys, internal names | The line fails the check like an invented one | `test_guardrails.py::test_unsafe_wording_fails_the_fact_check_rules` |

## Privacy

| Promise | Proof |
| --- | --- |
| Another user's session looks as if it did not exist (404). The picture asks for the session of the 409 picture, logged in as somebody else | [picture](404-session-of-another-user.png) · `test_sessions_path_a.py::test_other_users_session_looks_like_it_does_not_exist` |
| No CV text and no contact details in logs or traces | `test_privacy.py::test_a_session_leaves_no_personal_data` |
| A session can be deleted at any time, also while the CV is being written | [picture](delete-a-session.png) · `test_sessions_path_a.py::test_session_deleted_during_generation_leaves_no_data` |
| Sessions disappear after 7 days | `test_sessions_path_a.py::test_expired_sessions_disappear` |
| Deleting the account deletes its sessions and interviews | `test_auth.py::test_delete_account_removes_sessions_and_interviews` |

## Successful API calls in Swagger

One complete session of an invented marketing officer, from the account to the deletion. The error codes are in
the tables above.

| Call | Code | Picture |
| --- | --- | --- |
| All endpoints | | [overview](swagger-overview.png) |
| `POST /auth/signup` | 201 | [picture](201-signup.png) |
| `POST /auth/login` | 200 | [picture](200-login.png) |
| `POST /sessions` | 201 | [picture](201-start-session.png) |
| `POST /sessions/{id}/answers` | 200 | [picture](200-answer.png) |
| `POST /sessions/{id}/generate` | 202 | [picture](202-generate.png) |
| `GET /sessions/{id}`, stage `done` | 200 | [picture](200-session-done.png) |
| `GET /sessions/{id}/cv.pdf` | 200 | [picture](200-download-pdf.png) |
| `DELETE /sessions/{id}` | 204 | [picture](204-delete-session.png) |

## Monitoring

[Report](monitoring-report.md) · [dashboard](monitoring-dashboard.png) · [one trace](monitoring-trace.png)

In the API pictures Swagger's block with the request is hidden, because it shows the login token.
In the login picture the token itself is replaced by `(hidden)`.

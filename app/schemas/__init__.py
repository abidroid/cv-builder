"""Pydantic models for every API body and every agent input/output.

api.py (requests/responses), profile.py (Fact, CandidateProfile), job.py
(JobProfile), gap.py (GapReport, FitAssessment), interview.py (Slot, Question),
cv.py (Claim, CVDraft, CVDocument), checks.py (Verdict, FactCheckReport),
state.py (CVState).

Rule for models an LLM fills in: fields are required, and nullable only where a
value can really be absent. Claude may skip optional fields, and the API limits
how many optional and nullable fields one schema may have.
"""

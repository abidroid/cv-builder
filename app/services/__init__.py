"""Business logic called by routes: one function per use case.

Services raise domain exceptions (`app.exceptions`), never ``HTTPException``.
Planned: auth_service.py, session_service.py (start, answer, edit profile,
generate, download, delete).
"""

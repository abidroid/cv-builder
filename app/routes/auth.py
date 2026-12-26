"""Account routes: sign up, log in, show and delete the account."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.security import OAuth2PasswordRequestForm

from app.config import settings
from app.deps import CheckpointerDep, CurrentUser, SessionDep
from app.models import User
from app.schemas.api import SignupRequest, TokenResponse, UserResponse, error_responses
from app.security import limiter
from app.services import auth_service

router = APIRouter(tags=["auth"])


@router.post(
    "/auth/signup",
    summary="Create an account",
    description="Public. The email must be new; the password is stored only as an argon2 hash.",
    response_model=UserResponse,
    status_code=201,
    responses=error_responses(409, 422, 429, 503),
)
@limiter.limit(settings.rate_limit_signup)
async def signup(request: Request, data: SignupRequest, db: SessionDep) -> User:
    """Create an account.

    Args:
        request: Needed by the rate limiter.
        data: Email, name and password.
        db: Database session.

    Returns:
        The new user, without the password.
    """
    return await auth_service.signup(db, data)


@router.post(
    "/auth/login",
    summary="Log in and get a token",
    description=(
        "Public. Send the form fields `username` (your email) and `password`. The token is "
        "valid for 60 minutes; send it as `Authorization: Bearer <token>`. In Swagger, use the "
        "**Authorize** button instead."
    ),
    response_model=TokenResponse,
    status_code=200,
    responses=error_responses(401, 422, 429, 503),
)
@limiter.limit(settings.rate_limit_login)
async def login(
    request: Request, form: Annotated[OAuth2PasswordRequestForm, Depends()], db: SessionDep
) -> TokenResponse:
    """Exchange email and password for a token.

    Args:
        request: Needed by the rate limiter.
        form: The OAuth2 form; ``username`` holds the email.
        db: Database session.

    Returns:
        The bearer token.
    """
    return await auth_service.login(db, form.username, form.password)


@router.get(
    "/auth/me",
    summary="Show the current user",
    description="Returns the account the token belongs to.",
    response_model=UserResponse,
    status_code=200,
    responses=error_responses(401, 503),
)
async def me(user: CurrentUser) -> User:
    """Return the logged-in user.

    Args:
        user: Found through the token.

    Returns:
        The user, without the password.
    """
    return user


@router.delete(
    "/me",
    summary="Delete the account",
    description="Deletes the account with all its sessions, interviews and CVs. Cannot be undone.",
    status_code=204,
    responses=error_responses(401, 503),
)
async def delete_me(user: CurrentUser, db: SessionDep, checkpointer: CheckpointerDep) -> None:
    """Delete the logged-in user and everything they own.

    Args:
        user: Found through the token.
        db: Database session.
        checkpointer: Where the interviews are saved.
    """
    await auth_service.delete_account(db, user, checkpointer)

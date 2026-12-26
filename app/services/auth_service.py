"""Accounts: sign up, log in, find the user behind a token, delete an account."""

import uuid

import anyio
from langgraph.checkpoint.base import BaseCheckpointSaver
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.exceptions import EmailTakenError, InvalidCredentialsError
from app.models import CVSession, User
from app.schemas.api import SignupRequest, TokenResponse
from app.security import create_access_token, decode_access_token, hash_password, verify_password

# An unknown email is checked against this hash. Without it the answer would come
# back faster than for a wrong password and reveal which emails have an account.
_DUMMY_HASH = hash_password("dummy-password-for-timing")


async def _find_by_email(db: AsyncSession, email: str) -> User | None:
    """Look up an account; emails are stored in lower case."""
    return await db.scalar(select(User).where(User.email == email.lower()))


async def signup(db: AsyncSession, data: SignupRequest) -> User:
    """Create an account.

    Args:
        db: Database session.
        data: Email, name and password.

    Returns:
        The saved user.

    Raises:
        EmailTakenError: If the email already has an account (409).
    """
    if await _find_by_email(db, data.email):
        raise EmailTakenError()
    # argon2 keeps the CPU busy for a moment; in a thread it blocks nobody else.
    hashed = await anyio.to_thread.run_sync(hash_password, data.password.get_secret_value())
    user = User(email=data.email.lower(), full_name=data.full_name, hashed_password=hashed)
    db.add(user)
    try:
        await db.commit()
    except IntegrityError:
        # Two signups at the same moment both pass the check above; the unique
        # index in the database stops the second one.
        await db.rollback()
        raise EmailTakenError() from None
    await db.refresh(user)  # loads created_at, which the database set
    return user


async def login(db: AsyncSession, email: str, password: str) -> TokenResponse:
    """Check email and password and issue a token.

    Args:
        db: Database session.
        email: Login name.
        password: What the user typed.

    Returns:
        The bearer token.

    Raises:
        InvalidCredentialsError: Unknown email or wrong password (401). The message
            is the same, so nobody can test which emails exist.
    """
    user = await _find_by_email(db, email)
    stored = user.hashed_password if user else _DUMMY_HASH
    matches = await anyio.to_thread.run_sync(verify_password, password, stored)
    if user is None or not matches:
        raise InvalidCredentialsError("Incorrect email or password.")
    return TokenResponse(access_token=create_access_token(str(user.id)))


async def get_user(db: AsyncSession, token: str) -> User:
    """Find the user a token was issued for.

    Args:
        db: Database session.
        token: The raw token.

    Returns:
        The user.

    Raises:
        InvalidCredentialsError: If the token is not valid or the account was
            deleted (401).
    """
    try:
        user_id = uuid.UUID(decode_access_token(token))
    except ValueError:
        raise InvalidCredentialsError() from None
    user = await db.get(User, user_id)
    if user is None:
        raise InvalidCredentialsError()
    return user


async def delete_account(db: AsyncSession, user: User, checkpointer: BaseCheckpointSaver) -> None:
    """Delete a user with every session, activity line and saved interview.

    Args:
        db: Database session.
        user: The account.
        checkpointer: Holds the interviews. They are LangGraph's tables, so the
            database cannot delete them along with the user.
    """
    ids = (await db.scalars(select(CVSession.id).where(CVSession.owner_id == user.id))).all()
    # Checkpoints first: if this fails, the rows still show what must be deleted.
    for session_id in ids:
        await checkpointer.adelete_thread(str(session_id))
    await db.delete(user)
    await db.commit()

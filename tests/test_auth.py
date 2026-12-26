"""Accounts and tokens over HTTP, on the Neon ``test`` branch."""

from collections.abc import Awaitable, Callable
from datetime import timedelta

import httpx
import jwt
import pytest
from fastapi import FastAPI
from langgraph.checkpoint.memory import InMemorySaver
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import settings
from app.deps import get_checkpointer
from app.models import CVSession, User
from app.security import create_access_token, decode_access_token

ADA = {"email": "Ada@Example.com", "full_name": "Ada Test", "password": "correct horse"}
LOGIN = {"username": "ada@example.com", "password": "correct horse"}


async def test_signup_login_me(
    api: httpx.AsyncClient, db_sessionmaker: async_sessionmaker[AsyncSession]
) -> None:
    created = await api.post("/auth/signup", json=ADA)
    login = await api.post("/auth/login", data=LOGIN)
    token = login.json()["access_token"]
    me = await api.get("/auth/me", headers={"Authorization": f"Bearer {token}"})

    assert (created.status_code, login.status_code, me.status_code) == (201, 200, 200)
    assert me.json() == created.json()
    assert me.json()["email"] == "ada@example.com"
    assert "password" not in created.text
    async with db_sessionmaker() as db:
        stored = await db.scalar(select(User.hashed_password))
    assert stored.startswith("$argon2id$")


async def test_email_can_be_used_once_in_any_spelling(api: httpx.AsyncClient) -> None:
    await api.post("/auth/signup", json=ADA)

    again = await api.post("/auth/signup", json=ADA | {"email": "ADA@example.com"})

    assert again.status_code == 409
    assert again.json()["error"]["code"] == "email_taken"


@pytest.mark.parametrize("change", [{"email": "no-email"}, {"password": "short"}])
async def test_invalid_signup_does_not_echo_the_input(
    api: httpx.AsyncClient, change: dict[str, str]
) -> None:
    response = await api.post("/auth/signup", json=ADA | change)

    assert response.status_code == 422
    assert ADA["password"] not in response.text


async def test_wrong_password_and_unknown_email_look_the_same(api: httpx.AsyncClient) -> None:
    await api.post("/auth/signup", json=ADA)

    wrong = await api.post("/auth/login", data=LOGIN | {"password": "wrong password"})
    unknown = await api.post("/auth/login", data=LOGIN | {"username": "bob@example.com"})

    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json()["error"]["message"] == unknown.json()["error"]["message"]


async def test_sixth_login_in_a_minute_is_refused(api: httpx.AsyncClient) -> None:
    for _ in range(5):
        assert (await api.post("/auth/login", data=LOGIN)).status_code == 401

    refused = await api.post("/auth/login", data=LOGIN)

    assert refused.status_code == 429
    assert refused.json()["error"]["code"] == "rate_limit_exceeded"
    assert 1 <= int(refused.headers["Retry-After"]) <= 61


async def test_requests_without_a_valid_token_get_401(
    api: httpx.AsyncClient, make_user: Callable[[str], Awaitable[dict[str, str]]]
) -> None:
    valid = (await make_user("ada@example.com"))["Authorization"].removeprefix("Bearer ")
    user_id = decode_access_token(valid)
    expired = create_access_token(user_id, timedelta(minutes=-1))
    forged = jwt.encode({"sub": user_id, "exp": 9999999999}, "x" * 40, algorithm="HS256")
    unsigned = jwt.encode({"sub": user_id, "exp": 9999999999}, None, algorithm="none")
    deleted = create_access_token("3f2a9c1e-5b7d-4e0f-8a6b-2c4d1e3f5a7b")
    not_an_id = create_access_token("admin")

    for token in (expired, forged, unsigned, deleted, not_an_id, "nonsense"):
        response = await api.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 401
        assert response.headers["WWW-Authenticate"] == "Bearer"
    assert (await api.get("/auth/me")).status_code == 401


async def test_delete_account_removes_sessions_and_interviews(
    api: httpx.AsyncClient,
    db_app: FastAPI,
    db_sessionmaker: async_sessionmaker[AsyncSession],
    make_user: Callable[[str], Awaitable[dict[str, str]]],
) -> None:
    ada = await make_user("ada@example.com")
    bob = await make_user("bob@example.com")
    async with db_sessionmaker() as db:
        owner = await db.scalar(select(User.id).where(User.email == "ada@example.com"))
        cv_session = CVSession(owner_id=owner, path="A")
        db.add(cv_session)
        await db.commit()
    deleted: list[str] = []

    class Saver(InMemorySaver):
        async def adelete_thread(self, thread_id: str) -> None:
            deleted.append(thread_id)

    db_app.dependency_overrides[get_checkpointer] = lambda: Saver()

    assert (await api.delete("/me", headers=ada)).status_code == 204

    assert deleted == [str(cv_session.id)]
    assert (await api.get("/auth/me", headers=ada)).status_code == 401
    assert (await api.get("/auth/me", headers=bob)).status_code == 200
    async with db_sessionmaker() as db:
        assert await db.scalar(select(func.count()).select_from(CVSession)) == 0


def test_token_lifetime_is_the_configured_one() -> None:
    token = create_access_token("someone")

    payload = jwt.decode(token, options={"verify_signature": False})

    assert payload["exp"] - payload["iat"] == settings.jwt_expire_minutes * 60

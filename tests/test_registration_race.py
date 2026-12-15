import pytest

from crud import (
    AlreadyExistsError,
    create_user,
    create_user_with_activation,
    get_user_by_email,
)
from schemas import UserCreate

pytestmark = pytest.mark.asyncio

PASSWORD = "StrongPass123"
EMAIL_TAKEN = {"detail": "Email already registered"}


def new_user(email="race@example.com"):
    return UserCreate(email=email, password=PASSWORD)


@pytest.fixture
def sent_emails(monkeypatch):
    """Record activation e-mails instead of sending them."""
    sent = []

    async def fake_send(email, token):
        sent.append(email)

    monkeypatch.setattr("routers.auth.send_activation_email", fake_send)
    return sent


@pytest.fixture
def check_finds_nobody(monkeypatch):
    """Make the "already registered" check pass, as it does when two
    requests with the same e-mail run at the same moment."""

    async def nobody(db, email):
        return None

    def apply():
        monkeypatch.setattr("routers.auth.get_user_by_email", nobody)

    return apply


async def register(client, email="race@example.com"):
    return await client.post(
        "/register", json={"email": email, "password": PASSWORD}
    )


# ---------------------------------------------------------------------------
# the endpoint
# ---------------------------------------------------------------------------

async def test_duplicate_email_is_rejected_by_the_check(client, sent_emails):
    await register(client)

    response = await register(client)

    assert response.status_code == 400
    assert response.json() == EMAIL_TAKEN


async def test_race_on_the_same_email_returns_400_not_500(
        client, sent_emails, check_finds_nobody
):
    first = await register(client)
    check_finds_nobody()

    second = await register(client)

    assert first.status_code == 201
    assert second.status_code == 400
    assert second.json() == EMAIL_TAKEN


async def test_race_gives_the_same_answer_as_the_check(
        client, sent_emails, check_finds_nobody
):
    await register(client)
    by_check = await register(client)
    check_finds_nobody()

    by_constraint = await register(client)

    assert by_constraint.status_code == by_check.status_code
    assert by_constraint.json() == by_check.json()


async def test_race_sends_no_second_activation_email(
        client, sent_emails, check_finds_nobody
):
    await register(client)
    check_finds_nobody()

    await register(client)

    assert sent_emails == ["race@example.com"]


async def test_race_is_case_insensitive(
        client, sent_emails, check_finds_nobody
):
    await register(client, "Race@Example.com")
    check_finds_nobody()

    response = await register(client, "race@example.COM")

    assert response.status_code == 400


async def test_application_keeps_working_after_a_lost_race(
        client, sent_emails, check_finds_nobody
):
    await register(client)
    check_finds_nobody()
    await register(client)

    other = await register(client, "someone-else@example.com")

    assert other.status_code == 201
    assert sent_emails == ["race@example.com", "someone-else@example.com"]


# ---------------------------------------------------------------------------
# the database functions
# ---------------------------------------------------------------------------

async def test_create_user_with_activation_rejects_a_duplicate(
        session_factory
):
    async with session_factory() as db:
        await create_user_with_activation(db, new_user())

    async with session_factory() as db:
        with pytest.raises(AlreadyExistsError):
            await create_user_with_activation(db, new_user())


async def test_create_user_rejects_a_duplicate(session_factory):
    async with session_factory() as db:
        await create_user(db, new_user())

    async with session_factory() as db:
        with pytest.raises(AlreadyExistsError):
            await create_user(db, new_user())


async def test_duplicate_check_ignores_the_case_of_the_email(
        session_factory
):
    async with session_factory() as db:
        await create_user_with_activation(db, new_user("Race@Example.com"))

    async with session_factory() as db:
        with pytest.raises(AlreadyExistsError):
            await create_user_with_activation(
                db, new_user("race@example.com")
            )


async def test_session_is_usable_after_a_duplicate(session_factory):
    async with session_factory() as db:
        await create_user_with_activation(db, new_user())

    async with session_factory() as db:
        with pytest.raises(AlreadyExistsError):
            await create_user_with_activation(db, new_user())

        # The failed insert was rolled back, so the session still works.
        assert await get_user_by_email(db, "race@example.com") is not None
        other, _ = await create_user_with_activation(
            db, new_user("other@example.com")
        )
        assert other.id is not None

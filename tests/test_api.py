from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from sqlalchemy import select

from crud import activate_user, get_user_by_email, set_user_role
from models import ActivationToken, PasswordResetToken

FILM = {"title": "Matrix", "genre": "Sci-Fi", "price": 9.99}
USER = {"email": "a@a.com", "password": "12345678"}
NEW_PASSWORD = "NewPassword123"

SEND_ACTIVATION = "routers.auth.send_activation_email"
SEND_RESET = "routers.auth.send_password_reset_email"


async def activate_in_db(session_factory, email: str = USER["email"]):
    async with session_factory() as db:
        user = await get_user_by_email(db, email)
        await activate_user(db, user)


async def expire_token(session_factory, model) -> None:
    async with session_factory() as db:
        record = await db.scalar(select(model))
        record.expires_at = datetime.now(timezone.utc) - timedelta(hours=1)
        await db.commit()


async def register_and_get_token(client) -> str:
    with patch(SEND_ACTIVATION) as mocked:
        await client.post("/register", json=USER)
    return mocked.call_args.args[1]


async def request_reset(client):
    with patch(SEND_RESET) as mocked:
        response = await client.post(
            "/password-reset/request", json={"email": USER["email"]}
        )
    return response, mocked


async def login(client, password: str = USER["password"]):
    return await client.post(
        "/login",
        data={"username": USER["email"], "password": password},
    )


async def auth_headers(client, session_factory) -> dict:
    await client.post("/register", json=USER)
    await activate_in_db(session_factory)
    response = await login(client)
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


async def admin_headers(client, session_factory) -> dict:
    headers = await auth_headers(client, session_factory)
    async with session_factory() as db:
        user = await get_user_by_email(db, USER["email"])
        await set_user_role(db, user, "admin")
    return headers


# --- registration -------------------------------------------------------

async def test_register_ok(client):
    response = await client.post("/register", json=USER)
    assert response.status_code == 201
    body = response.json()
    assert body["email"] == USER["email"]
    assert body["role"] == "user"
    assert body["is_active"] is False
    assert "password" not in body
    assert "hashed_password" not in body


async def test_register_ignores_role_field(client):
    response = await client.post(
        "/register", json={**USER, "role": "admin"}
    )
    assert response.status_code == 201
    assert response.json()["role"] == "user"


async def test_register_duplicate_email(client):
    await client.post("/register", json=USER)
    response = await client.post("/register", json=USER)
    assert response.status_code == 400


async def test_register_short_password(client):
    response = await client.post(
        "/register", json={"email": "a@a.com", "password": "123"}
    )
    assert response.status_code == 422


async def test_register_sends_activation_email(client):
    with patch(SEND_ACTIVATION) as mocked:
        response = await client.post("/register", json=USER)
    assert response.status_code == 201
    mocked.assert_called_once()
    email, token = mocked.call_args.args
    assert email == USER["email"]
    assert token


async def test_email_is_case_insensitive(
        client, session_factory
):
    await client.post("/register", json=USER)
    await activate_in_db(session_factory)

    duplicate = await client.post(
        "/register", json={**USER, "email": USER["email"].upper()}
    )
    assert duplicate.status_code == 400

    response = await client.post(
        "/login",
        data={
            "username": USER["email"].upper(),
            "password": USER["password"],
        },
    )
    assert response.status_code == 200


# --- activation ---------------------------------------------------------

async def test_login_inactive_user_forbidden(client):
    await client.post("/register", json=USER)
    response = await login(client)
    assert response.status_code == 403


async def test_activation_flow(client):
    token = await register_and_get_token(client)

    response = await client.post(
        "/activate", json={"email": USER["email"], "token": token}
    )
    assert response.status_code == 200

    assert (await login(client)).status_code == 200


async def test_activation_token_is_single_use(client):
    token = await register_and_get_token(client)
    payload = {"email": USER["email"], "token": token}

    await client.post("/activate", json=payload)
    response = await client.post("/activate", json=payload)
    assert response.status_code == 400


async def test_activation_wrong_token(client):
    await register_and_get_token(client)
    response = await client.post(
        "/activate", json={"email": USER["email"], "token": "wrong"}
    )
    assert response.status_code == 400
    assert (await login(client)).status_code == 403


async def test_activation_unknown_email(client):
    response = await client.post(
        "/activate", json={"email": "no@no.com", "token": "x"}
    )
    assert response.status_code == 400


async def test_activation_expired_token(client, session_factory):
    token = await register_and_get_token(client)
    await expire_token(session_factory, ActivationToken)

    response = await client.post(
        "/activate", json={"email": USER["email"], "token": token}
    )
    assert response.status_code == 400
    assert (await login(client)).status_code == 403


# --- login and /me ------------------------------------------------------

async def test_login_wrong_password(client, session_factory):
    await client.post("/register", json=USER)
    await activate_in_db(session_factory)
    response = await login(client, password="wrong-password")
    assert response.status_code == 401


async def test_login_unknown_user(client):
    response = await client.post(
        "/login", data={"username": "no@no.com", "password": "12345678"}
    )
    assert response.status_code == 401


async def test_me_requires_token(client):
    response = await client.get("/me")
    assert response.status_code == 401


async def test_me_with_token(client, session_factory):
    headers = await auth_headers(client, session_factory)
    response = await client.get("/me", headers=headers)
    assert response.status_code == 200
    assert response.json()["email"] == USER["email"]
    assert response.json()["is_active"] is True


async def test_me_with_garbage_token(client):
    response = await client.get(
        "/me", headers={"Authorization": "Bearer not-a-token"}
    )
    assert response.status_code == 401


# --- password reset -----------------------------------------------------

async def test_reset_request_unknown_email_same_response(client):
    with patch(SEND_RESET) as mocked:
        response = await client.post(
            "/password-reset/request", json={"email": "no@no.com"}
        )
    assert response.status_code == 200
    assert "If you are registered" in response.json()["message"]
    mocked.assert_not_called()


async def test_reset_request_inactive_user_gets_no_email(client):
    await client.post("/register", json=USER)
    response, mocked = await request_reset(client)
    assert response.status_code == 200
    mocked.assert_not_called()


async def test_reset_request_sends_email_to_active_user(
        client, session_factory
):
    await client.post("/register", json=USER)
    await activate_in_db(session_factory)

    response, mocked = await request_reset(client)
    assert response.status_code == 200
    mocked.assert_called_once()
    assert mocked.call_args.args[0] == USER["email"]


async def test_reset_flow(client, session_factory):
    await client.post("/register", json=USER)
    await activate_in_db(session_factory)
    _, mocked = await request_reset(client)
    token = mocked.call_args.args[1]

    response = await client.post(
        "/password-reset/complete",
        json={
            "email": USER["email"],
            "token": token,
            "password": NEW_PASSWORD,
        },
    )
    assert response.status_code == 200

    assert (await login(client, NEW_PASSWORD)).status_code == 200
    assert (await login(client)).status_code == 401


async def test_reset_token_is_single_use(client, session_factory):
    await client.post("/register", json=USER)
    await activate_in_db(session_factory)
    _, mocked = await request_reset(client)
    payload = {
        "email": USER["email"],
        "token": mocked.call_args.args[1],
        "password": NEW_PASSWORD,
    }

    await client.post("/password-reset/complete", json=payload)
    response = await client.post("/password-reset/complete", json=payload)
    assert response.status_code == 400


async def test_reset_new_request_invalidates_old_token(
        client, session_factory
):
    await client.post("/register", json=USER)
    await activate_in_db(session_factory)
    _, first = await request_reset(client)
    _, second = await request_reset(client)

    old = await client.post(
        "/password-reset/complete",
        json={
            "email": USER["email"],
            "token": first.call_args.args[1],
            "password": NEW_PASSWORD,
        },
    )
    assert old.status_code == 400


async def test_reset_wrong_token(client, session_factory):
    await client.post("/register", json=USER)
    await activate_in_db(session_factory)
    await request_reset(client)

    response = await client.post(
        "/password-reset/complete",
        json={
            "email": USER["email"],
            "token": "wrong",
            "password": NEW_PASSWORD,
        },
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "Invalid email or token."


async def test_reset_expired_token(client, session_factory):
    await client.post("/register", json=USER)
    await activate_in_db(session_factory)
    _, mocked = await request_reset(client)
    await expire_token(session_factory, PasswordResetToken)

    response = await client.post(
        "/password-reset/complete",
        json={
            "email": USER["email"],
            "token": mocked.call_args.args[1],
            "password": NEW_PASSWORD,
        },
    )
    assert response.status_code == 400
    assert (await login(client)).status_code == 200


async def test_reset_weak_password(client):
    response = await client.post(
        "/password-reset/complete",
        json={"email": USER["email"], "token": "x", "password": "123"},
    )
    assert response.status_code == 422


# --- movies -------------------------------------------------------------

async def test_movies_list_is_public(client):
    response = await client.get("/movies/")
    assert response.status_code == 200
    assert response.json() == []


async def test_create_film_requires_token(client):
    response = await client.post("/movies/", json=FILM)
    assert response.status_code == 401


async def test_create_film_invalid_body(client, session_factory):
    headers = await auth_headers(client, session_factory)
    response = await client.post(
        "/movies/", json={"title": 123, "genre": "x"}, headers=headers
    )
    assert response.status_code == 422


async def test_user_can_create_and_update_film(client, session_factory):
    headers = await auth_headers(client, session_factory)

    created = await client.post("/movies/", json=FILM, headers=headers)
    assert created.status_code == 201
    film_id = created.json()["id"]

    read = await client.get(f"/movies/{film_id}")
    assert read.json()["title"] == "Matrix"

    updated = await client.put(
        f"/movies/{film_id}",
        json={**FILM, "price": 19.99},
        headers=headers,
    )
    assert updated.status_code == 200
    assert updated.json()["price"] == 19.99


async def test_user_cannot_delete_film(client, session_factory):
    headers = await auth_headers(client, session_factory)
    film = await client.post("/movies/", json=FILM, headers=headers)
    response = await client.delete(
        f"/movies/{film.json()['id']}", headers=headers
    )
    assert response.status_code == 403


async def test_admin_can_delete_film(client, session_factory):
    headers = await admin_headers(client, session_factory)
    film = await client.post("/movies/", json=FILM, headers=headers)
    film_id = film.json()["id"]

    deleted = await client.delete(f"/movies/{film_id}", headers=headers)
    assert deleted.status_code == 200

    missing = await client.get(f"/movies/{film_id}")
    assert missing.status_code == 404


async def test_update_and_delete_missing_film(client, session_factory):
    headers = await admin_headers(client, session_factory)
    put = await client.put("/movies/999", json=FILM, headers=headers)
    delete = await client.delete("/movies/999", headers=headers)
    assert put.status_code == 404
    assert delete.status_code == 404


# --- roles --------------------------------------------------------------

async def test_make_admin_requires_admin(client, session_factory):
    headers = await auth_headers(client, session_factory)
    response = await client.post("/users/1/make_admin", headers=headers)
    assert response.status_code == 403


async def test_admin_can_promote_user(client, session_factory):
    headers = await admin_headers(client, session_factory)
    await client.post(
        "/register", json={"email": "b@b.com", "password": "12345678"}
    )
    response = await client.post("/users/2/make_admin", headers=headers)
    assert response.status_code == 200
    assert response.json()["role"] == "admin"

from decimal import Decimal

import pytest
import pytest_asyncio

pytestmark = pytest.mark.asyncio

REFERENCE_PATHS = ["genres", "stars", "directors", "certifications"]


async def create_reference(client, headers, path, name):
    response = await client.post(
        f"/{path}/", json={"name": name}, headers=headers
    )
    assert response.status_code == 201, response.text
    return response.json()


def movie_payload(certification_id, **overrides):
    payload = {
        "name": "Inception",
        "year": 2010,
        "time": 148,
        "imdb": 8.8,
        "votes": 2300000,
        "meta_score": 74.0,
        "gross": 836.8,
        "description": "A thief who steals secrets through dreams.",
        "price": 9.99,
        "certification_id": certification_id,
        "genre_ids": [],
        "star_ids": [],
        "director_ids": [],
    }
    payload.update(overrides)
    return payload


@pytest_asyncio.fixture
async def moderator_headers(make_headers):
    return await make_headers("moderator")


@pytest_asyncio.fixture
async def user_headers(make_headers):
    return await make_headers("user")


@pytest_asyncio.fixture
async def certification(client, moderator_headers):
    return await create_reference(
        client, moderator_headers, "certifications", "PG-13"
    )


@pytest.mark.parametrize("path", REFERENCE_PATHS)
async def test_list_is_public_and_starts_empty(client, path):
    response = await client.get(f"/{path}/")

    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.parametrize("path", REFERENCE_PATHS)
async def test_moderator_can_create_and_read(
        client, moderator_headers, path
):
    created = await create_reference(client, moderator_headers, path, "Alpha")

    assert created["name"] == "Alpha"
    response = await client.get(f"/{path}/{created['id']}")
    assert response.status_code == 200
    data = response.json()
    assert data["id"] == created["id"]
    assert data["name"] == created["name"]


@pytest.mark.parametrize("path", REFERENCE_PATHS)
async def test_admin_inherits_moderator_rights(client, make_headers, path):
    admin_headers = await make_headers("admin")

    created = await create_reference(client, admin_headers, path, "Beta")

    assert created["name"] == "Beta"


@pytest.mark.parametrize("path", REFERENCE_PATHS)
async def test_name_is_stripped(client, moderator_headers, path):
    created = await create_reference(
        client, moderator_headers, path, "  Gamma  "
    )

    assert created["name"] == "Gamma"


@pytest.mark.parametrize("path", REFERENCE_PATHS)
async def test_create_requires_authentication(client, path):
    response = await client.post(f"/{path}/", json={"name": "Alpha"})

    assert response.status_code == 401


@pytest.mark.parametrize("path", REFERENCE_PATHS)
async def test_regular_user_cannot_create(client, user_headers, path):
    response = await client.post(
        f"/{path}/", json={"name": "Alpha"}, headers=user_headers
    )

    assert response.status_code == 403


@pytest.mark.parametrize("path", REFERENCE_PATHS)
async def test_duplicate_name_returns_409(client, moderator_headers, path):
    await create_reference(client, moderator_headers, path, "Alpha")

    response = await client.post(
        f"/{path}/", json={"name": "Alpha"}, headers=moderator_headers
    )

    assert response.status_code == 409


@pytest.mark.parametrize("path", REFERENCE_PATHS)
async def test_empty_name_returns_422(client, moderator_headers, path):
    response = await client.post(
        f"/{path}/", json={"name": "   "}, headers=moderator_headers
    )

    assert response.status_code == 422


@pytest.mark.parametrize("path", REFERENCE_PATHS)
async def test_read_missing_returns_404(client, path):
    response = await client.get(f"/{path}/999")

    assert response.status_code == 404


@pytest.mark.parametrize("path", REFERENCE_PATHS)
async def test_update_renames(client, moderator_headers, path):
    created = await create_reference(client, moderator_headers, path, "Old")

    response = await client.put(
        f"/{path}/{created['id']}",
        json={"name": "New"},
        headers=moderator_headers,
    )

    assert response.status_code == 200
    assert response.json() == {"id": created["id"], "name": "New"}


@pytest.mark.parametrize("path", REFERENCE_PATHS)
async def test_update_to_taken_name_returns_409(
        client, moderator_headers, path
):
    await create_reference(client, moderator_headers, path, "First")
    second = await create_reference(client, moderator_headers, path, "Second")

    response = await client.put(
        f"/{path}/{second['id']}",
        json={"name": "First"},
        headers=moderator_headers,
    )

    assert response.status_code == 409


@pytest.mark.parametrize("path", REFERENCE_PATHS)
async def test_update_missing_returns_404(client, moderator_headers, path):
    response = await client.put(
        f"/{path}/999", json={"name": "Any"}, headers=moderator_headers
    )

    assert response.status_code == 404


@pytest.mark.parametrize("path", REFERENCE_PATHS)
async def test_delete_removes_record(client, moderator_headers, path):
    created = await create_reference(client, moderator_headers, path, "Gone")

    response = await client.delete(
        f"/{path}/{created['id']}", headers=moderator_headers
    )

    assert response.status_code == 204
    assert (await client.get(f"/{path}/{created['id']}")).status_code == 404


@pytest.mark.parametrize("path", REFERENCE_PATHS)
async def test_delete_missing_returns_404(client, moderator_headers, path):
    response = await client.delete(f"/{path}/999", headers=moderator_headers)

    assert response.status_code == 404


@pytest.mark.parametrize("path", REFERENCE_PATHS)
async def test_regular_user_cannot_delete(
        client, moderator_headers, user_headers, path
):
    created = await create_reference(client, moderator_headers, path, "Keep")

    response = await client.delete(
        f"/{path}/{created['id']}", headers=user_headers
    )

    assert response.status_code == 403


async def test_certification_in_use_cannot_be_deleted(
        client, moderator_headers, certification
):
    await client.post(
        "/movies/",
        json=movie_payload(certification["id"]),
        headers=moderator_headers,
    )

    response = await client.delete(
        f"/certifications/{certification['id']}", headers=moderator_headers
    )

    assert response.status_code == 409


async def test_deleting_genre_keeps_movie(
        client, moderator_headers, certification
):
    genre = await create_reference(
        client, moderator_headers, "genres", "Sci-Fi"
    )
    created = (
        await client.post(
            "/movies/",
            json=movie_payload(certification["id"], genre_ids=[genre["id"]]),
            headers=moderator_headers,
        )
    ).json()

    await client.delete(f"/genres/{genre['id']}", headers=moderator_headers)

    movie = (await client.get(f"/movies/{created['id']}")).json()
    assert movie["genres"] == []


async def test_create_movie_with_relations(
        client, moderator_headers, certification
):
    genre = await create_reference(
        client, moderator_headers, "genres", "Sci-Fi"
    )
    star = await create_reference(
        client, moderator_headers, "stars", "Leonardo DiCaprio"
    )
    director = await create_reference(
        client, moderator_headers, "directors", "Christopher Nolan"
    )

    response = await client.post(
        "/movies/",
        json=movie_payload(
            certification["id"],
            genre_ids=[genre["id"]],
            star_ids=[star["id"]],
            director_ids=[director["id"]],
        ),
        headers=moderator_headers,
    )

    assert response.status_code == 201
    data = response.json()
    assert data["name"] == "Inception"
    assert data["uuid"]
    assert Decimal(data["price"]) == Decimal("9.99")
    assert data["certification"] == certification
    assert data["genres"] == [genre]
    assert data["stars"] == [star]
    assert data["directors"] == [director]


async def test_read_movie_and_list(client, moderator_headers, certification):
    created = (
        await client.post(
            "/movies/",
            json=movie_payload(certification["id"]),
            headers=moderator_headers,
        )
    ).json()

    one = await client.get(f"/movies/{created['id']}")
    listing = await client.get("/movies/")

    assert one.status_code == 200
    assert one.json()["name"] == "Inception"
    assert listing.status_code == 200
    assert [movie["id"] for movie in listing.json()["items"]] == [
        created["id"]
    ]


async def test_read_missing_movie_returns_404(client):
    response = await client.get("/movies/999")

    assert response.status_code == 404


async def test_create_movie_requires_authentication(client, certification):
    response = await client.post(
        "/movies/", json=movie_payload(certification["id"])
    )

    assert response.status_code == 401


async def test_regular_user_cannot_create_movie(
        client, user_headers, certification
):
    response = await client.post(
        "/movies/",
        json=movie_payload(certification["id"]),
        headers=user_headers,
    )

    assert response.status_code == 403


async def test_duplicate_movie_returns_409(
        client, moderator_headers, certification
):
    payload = movie_payload(certification["id"])
    await client.post("/movies/", json=payload, headers=moderator_headers)

    response = await client.post(
        "/movies/", json=payload, headers=moderator_headers
    )

    assert response.status_code == 409


async def test_same_name_with_other_year_is_allowed(
        client, moderator_headers, certification
):
    await client.post(
        "/movies/",
        json=movie_payload(certification["id"]),
        headers=moderator_headers,
    )

    response = await client.post(
        "/movies/",
        json=movie_payload(certification["id"], year=2011),
        headers=moderator_headers,
    )

    assert response.status_code == 201


async def test_unknown_certification_returns_404(client, moderator_headers):
    response = await client.post(
        "/movies/", json=movie_payload(999), headers=moderator_headers
    )

    assert response.status_code == 404
    assert "Certification" in response.json()["detail"]


async def test_unknown_genre_returns_404(
        client, moderator_headers, certification
):
    response = await client.post(
        "/movies/",
        json=movie_payload(certification["id"], genre_ids=[999]),
        headers=moderator_headers,
    )

    assert response.status_code == 404
    assert "Genre" in response.json()["detail"]


@pytest.mark.parametrize(
    "overrides",
    [
        {"imdb": 11},
        {"imdb": -1},
        {"year": 1800},
        {"time": 0},
        {"price": -5},
        {"price": 1.999},
        {"name": " "},
        {"meta_score": 101},
        {"votes": -1},
    ],
)
async def test_invalid_movie_returns_422(
        client, moderator_headers, certification, overrides
):
    response = await client.post(
        "/movies/",
        json=movie_payload(certification["id"], **overrides),
        headers=moderator_headers,
    )

    assert response.status_code == 422


async def test_update_replaces_fields_and_relations(
        client, moderator_headers, certification
):
    old_genre = await create_reference(
        client, moderator_headers, "genres", "Drama"
    )
    new_genre = await create_reference(
        client, moderator_headers, "genres", "Thriller"
    )
    created = (
        await client.post(
            "/movies/",
            json=movie_payload(
                certification["id"], genre_ids=[old_genre["id"]]
            ),
            headers=moderator_headers,
        )
    ).json()

    response = await client.put(
        f"/movies/{created['id']}",
        json=movie_payload(
            certification["id"],
            price=14.5,
            genre_ids=[new_genre["id"]],
        ),
        headers=moderator_headers,
    )

    assert response.status_code == 200
    data = response.json()
    assert Decimal(data["price"]) == Decimal("14.50")
    assert data["genres"] == [new_genre]


async def test_update_to_existing_movie_returns_409(
        client, moderator_headers, certification
):
    await client.post(
        "/movies/",
        json=movie_payload(certification["id"]),
        headers=moderator_headers,
    )
    other = (
        await client.post(
            "/movies/",
            json=movie_payload(certification["id"], year=2011),
            headers=moderator_headers,
        )
    ).json()

    response = await client.put(
        f"/movies/{other['id']}",
        json=movie_payload(certification["id"], year=2010),
        headers=moderator_headers,
    )

    assert response.status_code == 409


async def test_update_missing_movie_returns_404(
        client, moderator_headers, certification
):
    response = await client.put(
        "/movies/999",
        json=movie_payload(certification["id"]),
        headers=moderator_headers,
    )

    assert response.status_code == 404


async def test_regular_user_cannot_update_movie(
        client, moderator_headers, user_headers, certification
):
    created = (
        await client.post(
            "/movies/",
            json=movie_payload(certification["id"]),
            headers=moderator_headers,
        )
    ).json()

    response = await client.put(
        f"/movies/{created['id']}",
        json=movie_payload(certification["id"], price=1),
        headers=user_headers,
    )

    assert response.status_code == 403


async def test_delete_movie(client, moderator_headers, certification):
    created = (
        await client.post(
            "/movies/",
            json=movie_payload(certification["id"]),
            headers=moderator_headers,
        )
    ).json()

    response = await client.delete(
        f"/movies/{created['id']}", headers=moderator_headers
    )

    assert response.status_code == 204
    assert (await client.get(f"/movies/{created['id']}")).status_code == 404


async def test_delete_missing_movie_returns_404(client, moderator_headers):
    response = await client.delete("/movies/999", headers=moderator_headers)

    assert response.status_code == 404


async def test_regular_user_cannot_delete_movie(
        client, moderator_headers, user_headers, certification
):
    created = (
        await client.post(
            "/movies/",
            json=movie_payload(certification["id"]),
            headers=moderator_headers,
        )
    ).json()

    response = await client.delete(
        f"/movies/{created['id']}", headers=user_headers
    )

    assert response.status_code == 403

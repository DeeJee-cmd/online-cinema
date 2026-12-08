import pytest
import pytest_asyncio

pytestmark = pytest.mark.asyncio


@pytest_asyncio.fixture
async def headers(make_headers):
    return await make_headers("moderator")


@pytest_asyncio.fixture
async def certification_id(client, headers):
    response = await client.post(
        "/certifications/", json={"name": "PG-13"}, headers=headers
    )
    return response.json()["id"]


async def add_genre(client, headers, name):
    response = await client.post(
        "/genres/", json={"name": name}, headers=headers
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def add_movie(client, headers, certification_id, name, genre_ids):
    response = await client.post(
        "/movies/",
        json={
            "name": name,
            "year": 2000,
            "time": 100,
            "imdb": 7.0,
            "votes": 1000,
            "description": f"About {name}.",
            "price": 5,
            "certification_id": certification_id,
            "genre_ids": genre_ids,
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def counts(client, **params):
    response = await client.get("/genres/", params=params)
    assert response.status_code == 200, response.text
    return {genre["name"]: genre["movies_count"] for genre in response.json()}


@pytest_asyncio.fixture
async def library(client, headers, certification_id):
    """Drama: 3 movies, Sci-Fi: 2, Comedy: 1, Western: 0."""
    ids = {
        name: await add_genre(client, headers, name)
        for name in ("Drama", "Sci-Fi", "Comedy", "Western")
    }
    await add_movie(
        client, headers, certification_id, "Alpha",
        [ids["Drama"], ids["Sci-Fi"]],
    )
    await add_movie(
        client, headers, certification_id, "Beta",
        [ids["Drama"], ids["Sci-Fi"]],
    )
    await add_movie(
        client, headers, certification_id, "Gamma",
        [ids["Drama"], ids["Comedy"]],
    )
    return ids


async def test_empty_list(client):
    response = await client.get("/genres/")

    assert response.status_code == 200
    assert response.json() == []


async def test_list_contains_counts(client, library):
    assert await counts(client) == {
        "Drama": 3, "Sci-Fi": 2, "Comedy": 1, "Western": 0,
    }


async def test_list_items_have_id_name_and_count(client, library):
    response = await client.get("/genres/")

    first = response.json()[0]
    assert set(first) == {"id", "name", "movies_count"}
    assert first["id"] == library["Drama"]


async def test_new_genre_has_zero_movies(client, headers):
    genre_id = await add_genre(client, headers, "Horror")

    response = await client.get(f"/genres/{genre_id}")

    assert response.status_code == 200
    assert response.json() == {
        "id": genre_id, "name": "Horror", "movies_count": 0,
    }


async def test_movie_with_two_genres_counts_in_both(
        client, headers, certification_id
):
    first = await add_genre(client, headers, "Action")
    second = await add_genre(client, headers, "Thriller")
    await add_movie(
        client, headers, certification_id, "Double", [first, second]
    )

    assert await counts(client) == {"Action": 1, "Thriller": 1}


async def test_count_grows_when_a_movie_is_added(
        client, headers, certification_id, library
):
    await add_movie(
        client, headers, certification_id, "Delta", [library["Western"]]
    )

    assert (await counts(client))["Western"] == 1


async def test_count_drops_when_a_movie_is_deleted(
        client, headers, certification_id
):
    genre_id = await add_genre(client, headers, "Drama")
    movie_id = await add_movie(
        client, headers, certification_id, "Alpha", [genre_id]
    )

    await client.delete(f"/movies/{movie_id}", headers=headers)

    assert await counts(client) == {"Drama": 0}


async def test_count_follows_movie_update(
        client, headers, certification_id
):
    drama = await add_genre(client, headers, "Drama")
    comedy = await add_genre(client, headers, "Comedy")
    movie_id = await add_movie(
        client, headers, certification_id, "Alpha", [drama]
    )

    response = await client.put(
        f"/movies/{movie_id}",
        json={
            "name": "Alpha", "year": 2000, "time": 100, "imdb": 7.0,
            "votes": 1000, "description": "About Alpha.", "price": 5,
            "certification_id": certification_id, "genre_ids": [comedy],
        },
        headers=headers,
    )

    assert response.status_code == 200
    assert await counts(client) == {"Drama": 0, "Comedy": 1}


async def test_deleted_genre_disappears(client, headers, library):
    await client.delete(f"/genres/{library['Western']}", headers=headers)

    assert "Western" not in await counts(client)


async def test_renamed_genre_keeps_its_count(client, headers, library):
    await client.put(
        f"/genres/{library['Drama']}",
        json={"name": "Dramas"},
        headers=headers,
    )

    result = await counts(client)
    assert result["Dramas"] == 3
    assert "Drama" not in result


async def test_count_matches_the_movie_list_of_the_genre(client, library):
    for genre_id in library.values():
        genre = (await client.get(f"/genres/{genre_id}")).json()
        movies = (
            await client.get("/movies/", params={"genre_id": genre_id})
        ).json()

        assert movies["total_items"] == genre["movies_count"]


async def test_read_one_genre(client, library):
    response = await client.get(f"/genres/{library['Sci-Fi']}")

    assert response.status_code == 200
    assert response.json() == {
        "id": library["Sci-Fi"], "name": "Sci-Fi", "movies_count": 2,
    }


async def test_read_missing_genre_returns_404(client):
    response = await client.get("/genres/999")

    assert response.status_code == 404


async def test_default_order_is_by_id(client, library):
    response = await client.get("/genres/")

    assert [g["name"] for g in response.json()] == [
        "Drama", "Sci-Fi", "Comedy", "Western",
    ]


@pytest.mark.parametrize(
    "params, expected",
    [
        (
            {"sort_by": "movies_count", "order": "desc"},
            ["Drama", "Sci-Fi", "Comedy", "Western"],
        ),
        (
            {"sort_by": "movies_count", "order": "asc"},
            ["Western", "Comedy", "Sci-Fi", "Drama"],
        ),
        (
            {"sort_by": "name"},
            ["Comedy", "Drama", "Sci-Fi", "Western"],
        ),
        (
            {"sort_by": "name", "order": "desc"},
            ["Western", "Sci-Fi", "Drama", "Comedy"],
        ),
        (
            {"sort_by": "id", "order": "desc"},
            ["Western", "Comedy", "Sci-Fi", "Drama"],
        ),
    ],
)
async def test_sorting(client, library, params, expected):
    response = await client.get("/genres/", params=params)

    assert [g["name"] for g in response.json()] == expected


async def test_equal_counts_are_ordered_by_id(
        client, headers, certification_id
):
    first = await add_genre(client, headers, "Zeta")
    second = await add_genre(client, headers, "Alpha")
    await add_movie(client, headers, certification_id, "One", [first])
    await add_movie(client, headers, certification_id, "Two", [second])

    response = await client.get(
        "/genres/", params={"sort_by": "movies_count", "order": "desc"}
    )

    assert [g["name"] for g in response.json()] == ["Zeta", "Alpha"]


async def test_sorting_by_name_ignores_case(client, headers):
    for name in ("banana", "Apple", "cherry"):
        await add_genre(client, headers, name)

    response = await client.get("/genres/", params={"sort_by": "name"})

    assert [g["name"] for g in response.json()] == [
        "Apple", "banana", "cherry",
    ]


@pytest.mark.parametrize(
    "min_movies, expected",
    [
        (0, {"Drama", "Sci-Fi", "Comedy", "Western"}),
        (1, {"Drama", "Sci-Fi", "Comedy"}),
        (2, {"Drama", "Sci-Fi"}),
        (3, {"Drama"}),
        (4, set()),
    ],
)
async def test_min_movies_hides_small_genres(
        client, library, min_movies, expected
):
    result = await counts(client, min_movies=min_movies)

    assert set(result) == expected


@pytest.mark.parametrize(
    "params",
    [
        {"sort_by": "color"},
        {"order": "sideways"},
        {"min_movies": -1},
        {"min_movies": "many"},
    ],
)
async def test_invalid_parameters_return_422(client, params):
    response = await client.get("/genres/", params=params)

    assert response.status_code == 422


async def test_listing_is_public(client, library):
    response = await client.get("/genres/")

    assert response.status_code == 200

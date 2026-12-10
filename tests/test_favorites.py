import pytest
import pytest_asyncio

pytestmark = pytest.mark.asyncio

MOVIES = [
    {
        "name": "Inception", "year": 2010, "time": 148, "imdb": 8.8,
        "votes": 2300000, "price": 9.99,
        "description": "A thief who steals secrets through dreams.",
        "genres": ["Sci-Fi"], "stars": ["Leonardo DiCaprio"],
        "directors": ["Christopher Nolan"],
    },
    {
        "name": "The Dark Knight", "year": 2008, "time": 152, "imdb": 9.0,
        "votes": 2500000, "price": 7.5,
        "description": "Batman faces the Joker in Gotham.",
        "genres": ["Action"], "stars": ["Christian Bale"],
        "directors": ["Christopher Nolan"],
    },
    {
        "name": "Titanic", "year": 1997, "time": 194, "imdb": 7.9,
        "votes": 1200000, "price": 5,
        "description": "A romance aboard a doomed ship.",
        "genres": ["Drama"], "stars": ["Leonardo DiCaprio"],
        "directors": ["James Cameron"],
    },
    {
        "name": "Avatar", "year": 2009, "time": 162, "imdb": 7.9,
        "votes": 1300000, "price": 12,
        "description": "A marine travels to the moon Pandora.",
        "genres": ["Sci-Fi"], "stars": ["Sam Worthington"],
        "directors": ["James Cameron"],
    },
]


@pytest_asyncio.fixture
async def catalog(client, make_headers):
    """Create four movies. Returns {"movies": {name: id}, "genres": {...}}."""
    headers = await make_headers("moderator", "catalog@example.com")
    ids = {"genres": {}, "stars": {}, "directors": {}, "movies": {}}

    async def get_id(path, name):
        if name not in ids[path]:
            response = await client.post(
                f"/{path}/", json={"name": name}, headers=headers
            )
            assert response.status_code == 201, response.text
            ids[path][name] = response.json()["id"]
        return ids[path][name]

    certification = (
        await client.post(
            "/certifications/", json={"name": "PG-13"}, headers=headers
        )
    ).json()["id"]

    for movie in MOVIES:
        payload = {
            key: movie[key]
            for key in (
                "name", "year", "time", "imdb", "votes", "price",
                "description",
            )
        }
        payload["certification_id"] = certification
        payload["genre_ids"] = [
            await get_id("genres", name) for name in movie["genres"]
        ]
        payload["star_ids"] = [
            await get_id("stars", name) for name in movie["stars"]
        ]
        payload["director_ids"] = [
            await get_id("directors", name) for name in movie["directors"]
        ]
        response = await client.post(
            "/movies/", json=payload, headers=headers
        )
        assert response.status_code == 201, response.text
        ids["movies"][movie["name"]] = response.json()["id"]
    ids["moderator_headers"] = headers
    return ids


@pytest_asyncio.fixture
async def alice(make_headers):
    return await make_headers("user", "alice@example.com")


@pytest_asyncio.fixture
async def bob(make_headers):
    return await make_headers("user", "bob@example.com")


async def favorite(client, headers, catalog, name):
    response = await client.post(
        f"/favorites/{catalog['movies'][name]}", headers=headers
    )
    assert response.status_code == 201, response.text
    return response.json()


@pytest_asyncio.fixture
async def alice_favorites(client, catalog, alice):
    """Alice adds Titanic, then Inception, then Avatar (in this order)."""
    for name in ("Titanic", "Inception", "Avatar"):
        await favorite(client, alice, catalog, name)
    return alice


async def favorite_names(client, headers, **params):
    response = await client.get("/favorites/", headers=headers, params=params)
    assert response.status_code == 200, response.text
    return [movie["name"] for movie in response.json()["items"]]


# ---------------------------------------------------------------------------
# authentication
# ---------------------------------------------------------------------------

async def test_list_requires_authentication(client):
    assert (await client.get("/favorites/")).status_code == 401


async def test_add_requires_authentication(client, catalog):
    response = await client.post(f"/favorites/{catalog['movies']['Titanic']}")

    assert response.status_code == 401


async def test_remove_requires_authentication(client, catalog):
    response = await client.delete(
        f"/favorites/{catalog['movies']['Titanic']}"
    )

    assert response.status_code == 401


async def test_moderator_can_use_favorites_too(client, catalog):
    response = await client.post(
        f"/favorites/{catalog['movies']['Titanic']}",
        headers=catalog["moderator_headers"],
    )

    assert response.status_code == 201


# ---------------------------------------------------------------------------
# add and remove
# ---------------------------------------------------------------------------

async def test_empty_favorites(client, alice):
    response = await client.get("/favorites/", headers=alice)

    assert response.status_code == 200
    assert response.json() == {
        "items": [], "page": 1, "per_page": 10,
        "total_items": 0, "total_pages": 0,
    }


async def test_add_returns_the_movie(client, catalog, alice):
    data = await favorite(client, alice, catalog, "Inception")

    assert data["id"] == catalog["movies"]["Inception"]
    assert data["name"] == "Inception"
    assert data["added_at"]
    assert [g["name"] for g in data["genres"]] == ["Sci-Fi"]
    assert [d["name"] for d in data["directors"]] == ["Christopher Nolan"]


async def test_added_movie_appears_in_the_list(client, catalog, alice):
    await favorite(client, alice, catalog, "Inception")

    response = await client.get("/favorites/", headers=alice)

    data = response.json()
    assert data["total_items"] == 1
    assert data["items"][0]["name"] == "Inception"
    assert data["items"][0]["added_at"]


async def test_adding_twice_returns_409(client, catalog, alice):
    await favorite(client, alice, catalog, "Inception")

    response = await client.post(
        f"/favorites/{catalog['movies']['Inception']}", headers=alice
    )

    assert response.status_code == 409
    assert await favorite_names(client, alice) == ["Inception"]


async def test_adding_missing_movie_returns_404(client, alice):
    response = await client.post("/favorites/999", headers=alice)

    assert response.status_code == 404


async def test_remove_favorite(client, catalog, alice):
    await favorite(client, alice, catalog, "Inception")

    response = await client.delete(
        f"/favorites/{catalog['movies']['Inception']}", headers=alice
    )

    assert response.status_code == 204
    assert await favorite_names(client, alice) == []


async def test_remove_keeps_the_movie_in_the_catalog(
        client, catalog, alice
):
    await favorite(client, alice, catalog, "Inception")
    movie_id = catalog["movies"]["Inception"]

    await client.delete(f"/favorites/{movie_id}", headers=alice)

    assert (await client.get(f"/movies/{movie_id}")).status_code == 200


async def test_remove_twice_returns_404(client, catalog, alice):
    await favorite(client, alice, catalog, "Inception")
    movie_id = catalog["movies"]["Inception"]
    await client.delete(f"/favorites/{movie_id}", headers=alice)

    response = await client.delete(f"/favorites/{movie_id}", headers=alice)

    assert response.status_code == 404


async def test_remove_movie_that_is_not_a_favorite_returns_404(
        client, catalog, alice
):
    response = await client.delete(
        f"/favorites/{catalog['movies']['Titanic']}", headers=alice
    )

    assert response.status_code == 404


async def test_movie_can_be_added_again_after_removal(
        client, catalog, alice
):
    await favorite(client, alice, catalog, "Inception")
    await client.delete(
        f"/favorites/{catalog['movies']['Inception']}", headers=alice
    )

    await favorite(client, alice, catalog, "Inception")

    assert await favorite_names(client, alice) == ["Inception"]


# ---------------------------------------------------------------------------
# every user has their own list
# ---------------------------------------------------------------------------

async def test_favorites_are_private(client, catalog, alice, bob):
    await favorite(client, alice, catalog, "Inception")

    assert await favorite_names(client, bob) == []


async def test_two_users_can_favorite_the_same_movie(
        client, catalog, alice, bob
):
    await favorite(client, alice, catalog, "Inception")
    await favorite(client, bob, catalog, "Inception")

    assert await favorite_names(client, alice) == ["Inception"]
    assert await favorite_names(client, bob) == ["Inception"]


async def test_removing_does_not_touch_another_users_list(
        client, catalog, alice, bob
):
    await favorite(client, alice, catalog, "Inception")
    await favorite(client, bob, catalog, "Inception")

    await client.delete(
        f"/favorites/{catalog['movies']['Inception']}", headers=alice
    )

    assert await favorite_names(client, alice) == []
    assert await favorite_names(client, bob) == ["Inception"]


async def test_deleting_a_movie_removes_it_from_favorites(
        client, catalog, alice, bob
):
    await favorite(client, alice, catalog, "Inception")
    await favorite(client, bob, catalog, "Inception")
    await favorite(client, bob, catalog, "Titanic")

    response = await client.delete(
        f"/movies/{catalog['movies']['Inception']}",
        headers=catalog["moderator_headers"],
    )

    assert response.status_code == 204
    assert await favorite_names(client, alice) == []
    assert await favorite_names(client, bob) == ["Titanic"]


# ---------------------------------------------------------------------------
# order
# ---------------------------------------------------------------------------

async def test_newest_favorite_comes_first(client, alice_favorites):
    assert await favorite_names(client, alice_favorites) == [
        "Avatar", "Inception", "Titanic",
    ]


async def test_sort_by_added_at_ascending(client, alice_favorites):
    result = await favorite_names(
        client, alice_favorites, sort_by="added_at", order="asc"
    )

    assert result == ["Titanic", "Inception", "Avatar"]


@pytest.mark.parametrize(
    "params, expected",
    [
        ({"sort_by": "year"}, ["Titanic", "Avatar", "Inception"]),
        (
            {"sort_by": "year", "order": "desc"},
            ["Inception", "Avatar", "Titanic"],
        ),
        ({"sort_by": "name"}, ["Avatar", "Inception", "Titanic"]),
        (
            {"sort_by": "price", "order": "desc"},
            ["Avatar", "Inception", "Titanic"],
        ),
        (
            {"sort_by": "votes", "order": "desc"},
            ["Inception", "Avatar", "Titanic"],
        ),
    ],
)
async def test_sorting(client, alice_favorites, params, expected):
    assert await favorite_names(client, alice_favorites, **params) == expected


# ---------------------------------------------------------------------------
# catalog features applied to favorites
# ---------------------------------------------------------------------------

async def test_the_dark_knight_is_not_leaked_into_filters(
        client, alice_favorites
):
    # imdb 9.0 would be the best match, but it is not a favorite.
    result = await favorite_names(client, alice_favorites, imdb_min=8.5)

    assert result == ["Inception"]


@pytest.mark.parametrize(
    "params, expected",
    [
        ({"year": 1997}, {"Titanic"}),
        ({"year_from": 2009}, {"Inception", "Avatar"}),
        ({"year_to": 2009}, {"Titanic", "Avatar"}),
        ({"imdb_max": 8.0}, {"Titanic", "Avatar"}),
        ({"price_min": 9}, {"Inception", "Avatar"}),
        ({"price_max": 9}, {"Titanic"}),
        ({"search": "dicaprio"}, {"Inception", "Titanic"}),
        ({"search": "joker"}, set()),
        ({"search": "pandora"}, {"Avatar"}),
        ({"search": "cameron"}, {"Titanic", "Avatar"}),
    ],
)
async def test_filters_and_search(client, alice_favorites, params, expected):
    result = await favorite_names(client, alice_favorites, **params)

    assert set(result) == expected


async def test_filter_by_genre(client, catalog, alice_favorites):
    sci_fi = catalog["genres"]["Sci-Fi"]

    result = await favorite_names(client, alice_favorites, genre_id=sci_fi)

    assert set(result) == {"Inception", "Avatar"}


async def test_filter_by_star_and_director(client, catalog, alice_favorites):
    star = catalog["stars"]["Leonardo DiCaprio"]
    director = catalog["directors"]["James Cameron"]

    result = await favorite_names(
        client, alice_favorites, star_id=star, director_id=director
    )

    assert result == ["Titanic"]


async def test_pagination(client, alice_favorites):
    first = await client.get(
        "/favorites/", headers=alice_favorites, params={"per_page": 2}
    )
    second = await client.get(
        "/favorites/",
        headers=alice_favorites,
        params={"per_page": 2, "page": 2},
    )

    assert first.json()["total_items"] == 3
    assert first.json()["total_pages"] == 2
    assert [m["name"] for m in first.json()["items"]] == [
        "Avatar", "Inception",
    ]
    assert [m["name"] for m in second.json()["items"]] == ["Titanic"]


async def test_total_counts_only_matching_favorites(
        client, alice_favorites
):
    response = await client.get(
        "/favorites/",
        headers=alice_favorites,
        params={"year_from": 2009, "per_page": 1},
    )

    data = response.json()
    assert data["total_items"] == 2
    assert data["total_pages"] == 2
    assert len(data["items"]) == 1


@pytest.mark.parametrize(
    "params",
    [
        {"page": 0},
        {"per_page": 101},
        {"sort_by": "color"},
        {"order": "sideways"},
        {"year_from": 2010, "year_to": 2000},
        {"imdb_max": 11},
        {"search": "  "},
    ],
)
async def test_invalid_parameters_return_422(client, alice, params):
    response = await client.get("/favorites/", headers=alice, params=params)

    assert response.status_code == 422


async def test_catalog_sorting_does_not_accept_added_at(client):
    response = await client.get("/movies/", params={"sort_by": "added_at"})

    assert response.status_code == 422

import pytest
import pytest_asyncio

pytestmark = pytest.mark.asyncio

MOVIES = [
    {
        "name": "Inception", "year": 2010, "time": 148, "imdb": 8.8,
        "votes": 2300000, "price": 9.99, "certification": "PG-13",
        "description": "A thief who steals secrets through dreams.",
        "genres": ["Sci-Fi"], "stars": ["Leonardo DiCaprio"],
        "directors": ["Christopher Nolan"],
    },
    {
        "name": "The Dark Knight", "year": 2008, "time": 152, "imdb": 9.0,
        "votes": 2500000, "price": 7.5, "certification": "PG-13",
        "description": "Batman faces the Joker in Gotham.",
        "genres": ["Action", "Drama"], "stars": ["Christian Bale"],
        "directors": ["Christopher Nolan"],
    },
    {
        "name": "Titanic", "year": 1997, "time": 194, "imdb": 7.9,
        "votes": 1200000, "price": 5, "certification": "PG-13",
        "description": "A romance aboard a doomed ship.",
        "genres": ["Drama"], "stars": ["Leonardo DiCaprio"],
        "directors": ["James Cameron"],
    },
    {
        "name": "Avatar", "year": 2009, "time": 162, "imdb": 7.9,
        "votes": 1300000, "price": 12, "certification": "PG-13",
        "description": "A marine travels to the moon Pandora.",
        "genres": ["Sci-Fi"], "stars": ["Sam Worthington"],
        "directors": ["James Cameron"],
    },
    {
        "name": "Parasite", "year": 2019, "time": 132, "imdb": 8.5,
        "votes": 800000, "price": 8, "certification": "R",
        "description": "A poor family infiltrates a wealthy household.",
        "genres": ["Drama"], "stars": ["Song Kang-ho"],
        "directors": ["Bong Joon-ho"],
    },
]


@pytest_asyncio.fixture
async def catalog(client, make_headers):
    """Create five movies and return the ids of the related records."""
    headers = await make_headers("moderator")
    ids = {
        "genres": {}, "stars": {}, "directors": {}, "certifications": {},
    }

    async def get_id(path, name):
        if name not in ids[path]:
            response = await client.post(
                f"/{path}/", json={"name": name}, headers=headers
            )
            assert response.status_code == 201, response.text
            ids[path][name] = response.json()["id"]
        return ids[path][name]

    for movie in MOVIES:
        payload = {
            key: movie[key]
            for key in (
                "name", "year", "time", "imdb", "votes", "price",
                "description",
            )
        }
        payload["certification_id"] = await get_id(
            "certifications", movie["certification"]
        )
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
    return ids


async def names(client, **params):
    response = await client.get("/movies/", params=params)
    assert response.status_code == 200, response.text
    return [movie["name"] for movie in response.json()["items"]]


async def test_empty_catalog(client):
    response = await client.get("/movies/")

    assert response.status_code == 200
    assert response.json() == {
        "items": [], "page": 1, "per_page": 10,
        "total_items": 0, "total_pages": 0,
    }


async def test_default_page(client, catalog):
    response = await client.get("/movies/")

    data = response.json()
    assert response.status_code == 200
    assert data["page"] == 1
    assert data["per_page"] == 10
    assert data["total_items"] == 5
    assert data["total_pages"] == 1
    assert [m["name"] for m in data["items"]] == [
        "Inception", "The Dark Knight", "Titanic", "Avatar", "Parasite",
    ]


async def test_items_include_relations(client, catalog):
    response = await client.get("/movies/", params={"search": "Inception"})

    movie = response.json()["items"][0]
    assert movie["certification"]["name"] == "PG-13"
    assert [g["name"] for g in movie["genres"]] == ["Sci-Fi"]
    assert [s["name"] for s in movie["stars"]] == ["Leonardo DiCaprio"]
    assert [d["name"] for d in movie["directors"]] == ["Christopher Nolan"]


async def test_pagination_splits_results(client, catalog):
    first = (await client.get("/movies/", params={"per_page": 2})).json()
    third = (
        await client.get("/movies/", params={"per_page": 2, "page": 3})
    ).json()

    assert first["total_items"] == 5
    assert first["total_pages"] == 3
    assert [m["name"] for m in first["items"]] == [
        "Inception", "The Dark Knight",
    ]
    assert [m["name"] for m in third["items"]] == ["Parasite"]


async def test_page_beyond_the_last_is_empty(client, catalog):
    response = await client.get(
        "/movies/", params={"per_page": 2, "page": 4}
    )

    data = response.json()
    assert response.status_code == 200
    assert data["items"] == []
    assert data["total_items"] == 5


@pytest.mark.parametrize(
    "params",
    [
        {"page": 0},
        {"page": -1},
        {"per_page": 0},
        {"per_page": 101},
        {"page": "abc"},
    ],
)
async def test_invalid_pagination_returns_422(client, params):
    response = await client.get("/movies/", params=params)

    assert response.status_code == 422


async def test_total_counts_only_matching_movies(client, catalog):
    response = await client.get(
        "/movies/", params={"year_from": 2009, "per_page": 1}
    )

    data = response.json()
    assert data["total_items"] == 3
    assert data["total_pages"] == 3
    assert len(data["items"]) == 1


@pytest.mark.parametrize(
    "params, expected",
    [
        ({"year": 2010}, {"Inception"}),
        ({"year_from": 2009}, {"Inception", "Avatar", "Parasite"}),
        ({"year_to": 2008}, {"The Dark Knight", "Titanic"}),
        (
            {"year_from": 2008, "year_to": 2010},
            {"The Dark Knight", "Avatar", "Inception"},
        ),
        ({"imdb_min": 8.5}, {"Inception", "The Dark Knight", "Parasite"}),
        ({"imdb_max": 8.0}, {"Titanic", "Avatar"}),
        ({"imdb_min": 8.0, "imdb_max": 8.8}, {"Inception", "Parasite"}),
        ({"price_min": 8, "price_max": 10}, {"Inception", "Parasite"}),
        ({"price_max": 7.5}, {"The Dark Knight", "Titanic"}),
        ({"price_min": 12}, {"Avatar"}),
        ({"year": 2010, "imdb_min": 9}, set()),
    ],
)
async def test_numeric_filters(client, catalog, params, expected):
    assert set(await names(client, **params)) == expected


async def test_filter_by_genre(client, catalog):
    drama = catalog["genres"]["Drama"]

    result = await names(client, genre_id=drama)

    assert set(result) == {"The Dark Knight", "Titanic", "Parasite"}


async def test_filter_by_star(client, catalog):
    star = catalog["stars"]["Leonardo DiCaprio"]

    result = await names(client, star_id=star)

    assert set(result) == {"Inception", "Titanic"}


async def test_filter_by_director(client, catalog):
    director = catalog["directors"]["James Cameron"]

    result = await names(client, director_id=director)

    assert set(result) == {"Titanic", "Avatar"}


async def test_filter_by_certification(client, catalog):
    certification = catalog["certifications"]["R"]

    result = await names(client, certification_id=certification)

    assert result == ["Parasite"]


async def test_filters_are_combined(client, catalog):
    drama = catalog["genres"]["Drama"]
    nolan = catalog["directors"]["Christopher Nolan"]

    result = await names(client, genre_id=drama, director_id=nolan)

    assert result == ["The Dark Knight"]


async def test_unknown_related_id_returns_empty_list(client, catalog):
    response = await client.get("/movies/", params={"genre_id": 999})

    assert response.status_code == 200
    assert response.json()["items"] == []


@pytest.mark.parametrize(
    "params",
    [
        {"year_from": 2010, "year_to": 2000},
        {"imdb_min": 9, "imdb_max": 5},
        {"price_min": 10, "price_max": 5},
        {"imdb_max": 11},
        {"year": 1800},
        {"price_min": -1},
    ],
)
async def test_invalid_filters_return_422(client, params):
    response = await client.get("/movies/", params=params)

    assert response.status_code == 422


@pytest.mark.parametrize(
    "text, expected",
    [
        ("incep", ["Inception"]),
        ("TITANIC", ["Titanic"]),
        ("dreams", ["Inception"]),
        ("joker", ["The Dark Knight"]),
        ("dicaprio", ["Inception", "Titanic"]),
        ("cameron", ["Titanic", "Avatar"]),
        ("nolan", ["Inception", "The Dark Knight"]),
        ("no such movie", []),
    ],
)
async def test_search(client, catalog, text, expected):
    assert await names(client, search=text) == expected


async def test_search_treats_wildcards_literally(client, catalog):
    assert await names(client, search="%") == []
    assert await names(client, search="_") == []


async def test_blank_search_returns_422(client):
    response = await client.get("/movies/", params={"search": "   "})

    assert response.status_code == 422


async def test_search_combines_with_filters(client, catalog):
    result = await names(client, search="dicaprio", year_from=2000)

    assert result == ["Inception"]


@pytest.mark.parametrize(
    "params, expected",
    [
        (
            {"sort_by": "year"},
            ["Titanic", "The Dark Knight", "Avatar", "Inception", "Parasite"],
        ),
        (
            {"sort_by": "year", "order": "desc"},
            ["Parasite", "Inception", "Avatar", "The Dark Knight", "Titanic"],
        ),
        (
            {"sort_by": "price"},
            ["Titanic", "The Dark Knight", "Parasite", "Inception", "Avatar"],
        ),
        (
            {"sort_by": "votes", "order": "desc"},
            ["The Dark Knight", "Inception", "Avatar", "Titanic", "Parasite"],
        ),
        (
            {"sort_by": "name"},
            ["Avatar", "Inception", "Parasite", "The Dark Knight", "Titanic"],
        ),
        (
            {"sort_by": "id", "order": "desc"},
            ["Parasite", "Avatar", "Titanic", "The Dark Knight", "Inception"],
        ),
    ],
)
async def test_sorting(client, catalog, params, expected):
    assert await names(client, **params) == expected


async def test_equal_values_are_ordered_by_id(client, catalog):
    result = await names(client, sort_by="imdb", order="desc")

    assert result == [
        "The Dark Knight", "Inception", "Parasite", "Titanic", "Avatar",
    ]


async def test_sorting_works_across_pages(client, catalog):
    first = await names(client, sort_by="year", per_page=2, page=1)
    second = await names(client, sort_by="year", per_page=2, page=2)

    assert first == ["Titanic", "The Dark Knight"]
    assert second == ["Avatar", "Inception"]


@pytest.mark.parametrize(
    "params", [{"sort_by": "color"}, {"order": "sideways"}]
)
async def test_invalid_sorting_returns_422(client, params):
    response = await client.get("/movies/", params=params)

    assert response.status_code == 422


async def test_listing_is_public(client, catalog):
    response = await client.get("/movies/")

    assert response.status_code == 200

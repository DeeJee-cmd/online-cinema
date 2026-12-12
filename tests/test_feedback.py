import pytest
import pytest_asyncio

pytestmark = pytest.mark.asyncio


@pytest_asyncio.fixture
async def moderator(make_headers):
    return await make_headers("moderator", "mod@example.com")


@pytest_asyncio.fixture
async def alice(make_headers):
    return await make_headers("user", "alice@example.com")


@pytest_asyncio.fixture
async def bob(make_headers):
    return await make_headers("user", "bob@example.com")


@pytest_asyncio.fixture
async def carol(make_headers):
    return await make_headers("user", "carol@example.com")


@pytest_asyncio.fixture
async def certification_id(client, moderator):
    response = await client.post(
        "/certifications/", json={"name": "PG-13"}, headers=moderator
    )
    return response.json()["id"]


async def create_movie(client, headers, certification_id, name="Inception"):
    response = await client.post(
        "/movies/",
        json={
            "name": name, "year": 2010, "time": 148, "imdb": 8.8,
            "votes": 1000, "description": f"About {name}.", "price": 5,
            "certification_id": certification_id,
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


@pytest_asyncio.fixture
async def movie_id(client, moderator, certification_id):
    return await create_movie(client, moderator, certification_id)


async def react(client, headers, movie_id, reaction):
    return await client.put(
        f"/movies/{movie_id}/reaction",
        json={"reaction": reaction},
        headers=headers,
    )


async def rate(client, headers, movie_id, score):
    return await client.put(
        f"/movies/{movie_id}/rating", json={"score": score}, headers=headers
    )


async def stats(client, movie_id):
    response = await client.get(f"/movies/{movie_id}/feedback")
    assert response.status_code == 200, response.text
    return response.json()


# ---------------------------------------------------------------------------
# authentication and missing movies
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "method, suffix, body",
    [
        ("PUT", "reaction", {"reaction": "like"}),
        ("DELETE", "reaction", None),
        ("PUT", "rating", {"score": 5}),
        ("DELETE", "rating", None),
        ("GET", "feedback/me", None),
    ],
)
async def test_protected_endpoints_require_authentication(
        client, movie_id, method, suffix, body
):
    response = await client.request(
        method, f"/movies/{movie_id}/{suffix}", json=body
    )

    assert response.status_code == 401


async def test_statistics_are_public(client, movie_id):
    response = await client.get(f"/movies/{movie_id}/feedback")

    assert response.status_code == 200


@pytest.mark.parametrize(
    "method, suffix, body",
    [
        ("GET", "feedback", None),
        ("GET", "feedback/me", None),
        ("PUT", "reaction", {"reaction": "like"}),
        ("DELETE", "reaction", None),
        ("PUT", "rating", {"score": 5}),
        ("DELETE", "rating", None),
    ],
)
async def test_missing_movie_returns_404(
        client, alice, method, suffix, body
):
    response = await client.request(
        method, f"/movies/999/{suffix}", json=body, headers=alice
    )

    assert response.status_code == 404
    assert "Movie" in response.json()["detail"]


# ---------------------------------------------------------------------------
# likes and dislikes
# ---------------------------------------------------------------------------

async def test_new_movie_has_no_feedback(client, movie_id):
    assert await stats(client, movie_id) == {
        "movie_id": movie_id, "likes": 0, "dislikes": 0,
        "ratings_count": 0, "average_rating": None,
    }


async def test_like_is_counted(client, alice, movie_id):
    response = await react(client, alice, movie_id, "like")

    assert response.status_code == 200
    assert response.json()["likes"] == 1
    assert response.json()["dislikes"] == 0
    assert (await stats(client, movie_id))["likes"] == 1


async def test_dislike_is_counted(client, alice, movie_id):
    response = await react(client, alice, movie_id, "dislike")

    assert response.json()["likes"] == 0
    assert response.json()["dislikes"] == 1


async def test_changing_a_reaction_replaces_it(client, alice, movie_id):
    await react(client, alice, movie_id, "like")

    response = await react(client, alice, movie_id, "dislike")

    assert response.json()["likes"] == 0
    assert response.json()["dislikes"] == 1


async def test_same_reaction_twice_counts_once(client, alice, movie_id):
    await react(client, alice, movie_id, "like")

    response = await react(client, alice, movie_id, "like")

    assert response.status_code == 200
    assert response.json()["likes"] == 1


async def test_reactions_of_different_users_add_up(
        client, alice, bob, carol, movie_id
):
    await react(client, alice, movie_id, "like")
    await react(client, bob, movie_id, "like")
    await react(client, carol, movie_id, "dislike")

    data = await stats(client, movie_id)
    assert data["likes"] == 2
    assert data["dislikes"] == 1


async def test_remove_reaction(client, alice, bob, movie_id):
    await react(client, alice, movie_id, "like")
    await react(client, bob, movie_id, "like")

    response = await client.delete(
        f"/movies/{movie_id}/reaction", headers=alice
    )

    assert response.status_code == 204
    assert (await stats(client, movie_id))["likes"] == 1


async def test_remove_missing_reaction_returns_404(client, alice, movie_id):
    response = await client.delete(
        f"/movies/{movie_id}/reaction", headers=alice
    )

    assert response.status_code == 404
    assert "reaction" in response.json()["detail"]


async def test_cannot_remove_the_reaction_of_another_user(
        client, alice, bob, movie_id
):
    await react(client, alice, movie_id, "like")

    response = await client.delete(
        f"/movies/{movie_id}/reaction", headers=bob
    )

    assert response.status_code == 404
    assert (await stats(client, movie_id))["likes"] == 1


@pytest.mark.parametrize(
    "body",
    [{"reaction": "love"}, {"reaction": ""}, {"reaction": None}, {}],
)
async def test_invalid_reaction_returns_422(client, alice, movie_id, body):
    response = await client.put(
        f"/movies/{movie_id}/reaction", json=body, headers=alice
    )

    assert response.status_code == 422


# ---------------------------------------------------------------------------
# ratings
# ---------------------------------------------------------------------------

async def test_rating_is_counted(client, alice, movie_id):
    response = await rate(client, alice, movie_id, 8)

    assert response.status_code == 200
    assert response.json()["ratings_count"] == 1
    assert response.json()["average_rating"] == 8.0


@pytest.mark.parametrize("score", [1, 5, 10])
async def test_boundary_scores_are_accepted(client, alice, movie_id, score):
    response = await rate(client, alice, movie_id, score)

    assert response.status_code == 200
    assert response.json()["average_rating"] == float(score)


async def test_average_of_several_users(client, alice, bob, movie_id):
    await rate(client, alice, movie_id, 8)
    await rate(client, bob, movie_id, 9)

    data = await stats(client, movie_id)
    assert data["ratings_count"] == 2
    assert data["average_rating"] == 8.5


async def test_average_is_rounded_to_two_decimals(
        client, alice, bob, carol, movie_id
):
    await rate(client, alice, movie_id, 1)
    await rate(client, bob, movie_id, 2)
    await rate(client, carol, movie_id, 2)

    assert (await stats(client, movie_id))["average_rating"] == 1.67


async def test_new_score_replaces_the_old_one(client, alice, bob, movie_id):
    await rate(client, alice, movie_id, 8)
    await rate(client, bob, movie_id, 9)

    response = await rate(client, alice, movie_id, 6)

    data = response.json()
    assert data["ratings_count"] == 2
    assert data["average_rating"] == 7.5


async def test_remove_rating(client, alice, bob, movie_id):
    await rate(client, alice, movie_id, 4)
    await rate(client, bob, movie_id, 10)

    response = await client.delete(f"/movies/{movie_id}/rating", headers=alice)

    assert response.status_code == 204
    data = await stats(client, movie_id)
    assert data["ratings_count"] == 1
    assert data["average_rating"] == 10.0


async def test_average_is_null_again_after_the_last_rating_is_removed(
        client, alice, movie_id
):
    await rate(client, alice, movie_id, 4)
    await client.delete(f"/movies/{movie_id}/rating", headers=alice)

    data = await stats(client, movie_id)
    assert data["ratings_count"] == 0
    assert data["average_rating"] is None


async def test_remove_missing_rating_returns_404(client, alice, movie_id):
    response = await client.delete(f"/movies/{movie_id}/rating", headers=alice)

    assert response.status_code == 404
    assert "rating" in response.json()["detail"]


@pytest.mark.parametrize("score", [0, 11, -1, 100, 7.5, "abc", None])
async def test_invalid_score_returns_422(client, alice, movie_id, score):
    response = await client.put(
        f"/movies/{movie_id}/rating", json={"score": score}, headers=alice
    )

    assert response.status_code == 422
    assert (await stats(client, movie_id))["ratings_count"] == 0


async def test_missing_score_returns_422(client, alice, movie_id):
    response = await client.put(
        f"/movies/{movie_id}/rating", json={}, headers=alice
    )

    assert response.status_code == 422


# ---------------------------------------------------------------------------
# reactions and ratings are independent; my feedback
# ---------------------------------------------------------------------------

async def test_reaction_and_rating_do_not_affect_each_other(
        client, alice, movie_id
):
    await react(client, alice, movie_id, "like")
    await rate(client, alice, movie_id, 7)
    await client.delete(f"/movies/{movie_id}/reaction", headers=alice)

    data = await stats(client, movie_id)
    assert data["likes"] == 0
    assert data["average_rating"] == 7.0


async def test_my_feedback_is_empty_at_first(client, alice, movie_id):
    response = await client.get(
        f"/movies/{movie_id}/feedback/me", headers=alice
    )

    assert response.status_code == 200
    assert response.json() == {
        "movie_id": movie_id, "reaction": None, "score": None,
    }


async def test_my_feedback_shows_my_reaction_and_score(
        client, alice, movie_id
):
    await react(client, alice, movie_id, "dislike")
    await rate(client, alice, movie_id, 3)

    response = await client.get(
        f"/movies/{movie_id}/feedback/me", headers=alice
    )

    assert response.json() == {
        "movie_id": movie_id, "reaction": "dislike", "score": 3,
    }


async def test_my_feedback_ignores_other_users(client, alice, bob, movie_id):
    await react(client, bob, movie_id, "like")
    await rate(client, bob, movie_id, 9)

    response = await client.get(
        f"/movies/{movie_id}/feedback/me", headers=alice
    )

    assert response.json()["reaction"] is None
    assert response.json()["score"] is None


async def test_feedback_is_per_movie(
        client, moderator, alice, certification_id, movie_id
):
    other_id = await create_movie(
        client, moderator, certification_id, name="Titanic"
    )
    await react(client, alice, movie_id, "like")
    await rate(client, alice, movie_id, 9)

    data = await stats(client, other_id)
    assert data["likes"] == 0
    assert data["ratings_count"] == 0


async def test_moderators_can_react_and_rate_too(client, moderator, movie_id):
    reaction = await react(client, moderator, movie_id, "like")
    rating = await rate(client, moderator, movie_id, 10)

    assert reaction.status_code == 200
    assert rating.status_code == 200


async def test_deleting_a_movie_removes_its_feedback(
        client, moderator, alice, certification_id, movie_id
):
    await react(client, alice, movie_id, "like")
    await rate(client, alice, movie_id, 9)

    deleted = await client.delete(f"/movies/{movie_id}", headers=moderator)
    assert deleted.status_code == 204
    gone = await client.get(f"/movies/{movie_id}/feedback")
    assert gone.status_code == 404

    # SQLite reuses the freed id: the new movie must start without feedback.
    new_id = await create_movie(
        client, moderator, certification_id, name="Another"
    )
    data = await stats(client, new_id)
    assert data["likes"] == 0
    assert data["ratings_count"] == 0

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_add_to_favorites_success(
    client: AsyncClient, user_headers, test_movie
):
    """Test adding a movie to favorites."""
    response = await client.post(
        f"/favorites/{test_movie.id}", headers=user_headers
    )
    assert response.status_code == 200
    assert response.json()["message"] == "Movie added to favorites"


@pytest.mark.asyncio
async def test_add_to_favorites_idempotent(
    client: AsyncClient, user_headers, test_movie
):
    """Test adding the same movie twice returns success."""
    await client.post(f"/favorites/{test_movie.id}", headers=user_headers)
    response = await client.post(
        f"/favorites/{test_movie.id}", headers=user_headers
    )
    assert response.status_code == 200


@pytest.mark.asyncio
async def test_add_to_favorites_movie_not_found(
    client: AsyncClient, user_headers
):
    """Test adding non-existent movie returns 404."""
    response = await client.post("/favorites/99999", headers=user_headers)
    assert response.status_code == 404
    assert "Movie not found" in response.json()["detail"]


@pytest.mark.asyncio
async def test_add_to_favorites_unauthorized(client: AsyncClient, test_movie):
    """Test adding to favorites without auth returns 401."""
    response = await client.post(f"/favorites/{test_movie.id}")
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_list_favorites_empty(client: AsyncClient, user_headers):
    """Test listing favorites when user has none."""
    response = await client.get("/favorites/", headers=user_headers)
    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.asyncio
async def test_list_favorites_with_movies(
    client: AsyncClient, user_headers, test_movie, test_movie_2
):
    """Test listing favorites returns all favorited movies."""
    await client.post(f"/favorites/{test_movie.id}", headers=user_headers)
    await client.post(f"/favorites/{test_movie_2.id}", headers=user_headers)

    response = await client.get("/favorites/", headers=user_headers)
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 2
    # Newest first
    assert data[0]["movie_id"] == test_movie_2.id
    assert data[1]["movie_id"] == test_movie.id
    # Check movie data is included
    assert data[0]["movie"]["name"] == test_movie_2.name
    assert "added_at" in data[0]


@pytest.mark.asyncio
async def test_list_favorites_unauthorized(client: AsyncClient):
    """Test listing favorites without auth returns 401."""
    response = await client.get("/favorites/")
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_remove_from_favorites_success(
    client: AsyncClient, user_headers, test_movie
):
    """Test removing a movie from favorites."""
    await client.post(f"/favorites/{test_movie.id}", headers=user_headers)

    response = await client.delete(
        f"/favorites/{test_movie.id}", headers=user_headers
    )
    assert response.status_code == 204

    # Verify it's removed
    list_response = await client.get("/favorites/", headers=user_headers)
    assert len(list_response.json()) == 0


@pytest.mark.asyncio
async def test_remove_from_favorites_idempotent(
    client: AsyncClient, user_headers, test_movie
):
    """Test removing movie that's not in favorites returns 204."""
    response = await client.delete(
        f"/favorites/{test_movie.id}", headers=user_headers
    )
    assert response.status_code == 204


@pytest.mark.asyncio
async def test_remove_from_favorites_unauthorized(
    client: AsyncClient, test_movie
):
    """Test removing from favorites without auth returns 401."""
    response = await client.delete(f"/favorites/{test_movie.id}")
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_favorites_isolated_per_user(
    client: AsyncClient, user_headers, moderator_headers, test_movie
):
    """Test that favorites are isolated per user."""
    # User adds to favorites
    await client.post(f"/favorites/{test_movie.id}", headers=user_headers)

    # Moderator sees empty list
    response = await client.get("/favorites/", headers=moderator_headers)
    assert response.status_code == 200
    assert len(response.json()) == 0

    # User still sees their favorite
    response = await client.get("/favorites/", headers=user_headers)
    assert len(response.json()) == 1


@pytest.mark.asyncio
async def test_favorites_deleted_when_movie_deleted(
    client: AsyncClient, user_headers, moderator_headers, test_movie
):
    """Test that favorites are deleted when movie is deleted (CASCADE)."""
    # User adds to favorites
    await client.post(f"/favorites/{test_movie.id}", headers=user_headers)

    # Moderator deletes the movie
    await client.delete(
        f"/movies/{test_movie.id}", headers=moderator_headers
    )

    # User's favorites list is now empty
    response = await client.get("/favorites/", headers=user_headers)
    assert response.status_code == 200
    assert len(response.json()) == 0

import math
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from crud import (
    AlreadyExistsError,
    RelatedNotFoundError,
    add_favorite,
    get_favorites_page,
    remove_favorite,
)
from database import get_db
from dependencies import get_current_user
from models import Movie, User
from schemas import (
    FavoriteFilters,
    FavoriteMovieRead,
    FavoritePage,
    MovieRead,
)

router = APIRouter(prefix="/favorites", tags=["Favorites"])

AUTH_RESPONSES = {
    401: {"description": "Not authenticated."},
    403: {"description": "The account is not activated."},
}

LIST_DESCRIPTION = """
Returns a page of the movies that the current user added to the favorites.
Every user sees only their own favorites.

It accepts **all the parameters of `GET /movies/`**: pagination (`page`,
`per_page`), filters (`year`, `year_from`, `year_to`, `imdb_min`, `imdb_max`,
`price_min`, `price_max`, `genre_id`, `star_id`, `director_id`,
`certification_id`), text search (`search`) and sorting (`sort_by`, `order`).
The filters apply only to the favorites.

Sorting also accepts `sort_by=added_at`, the time the movie was added. It
is the default, and its default order is `desc`, so the newest favorite comes
first. For every other `sort_by` the default order is `asc`, as in the
catalog. Each item has an `added_at` field (UTC).
"""


def _to_item(movie: Movie, added_at: datetime) -> dict:
    data = MovieRead.model_validate(movie).model_dump()
    data["added_at"] = added_at
    return data


@router.get(
    "/",
    response_model=FavoritePage,
    summary="List my favorite movies",
    description=LIST_DESCRIPTION,
    responses=AUTH_RESPONSES,
)
async def list_favorites(
        filters: Annotated[FavoriteFilters, Query()],
        db: AsyncSession = Depends(get_db),
        current_user: User = Depends(get_current_user),
):
    rows, total = await get_favorites_page(db, current_user.id, filters)
    return {
        "items": [_to_item(movie, added_at) for movie, added_at in rows],
        "page": filters.page,
        "per_page": filters.per_page,
        "total_items": total,
        "total_pages": math.ceil(total / filters.per_page),
    }


@router.post(
    "/{movie_id}",
    response_model=FavoriteMovieRead,
    status_code=201,
    summary="Add a movie to my favorites",
    description="Adds the movie to the favorites of the current user and "
                "returns it with the time it was added.",
    responses={
        **AUTH_RESPONSES,
        404: {"description": "The movie does not exist."},
        409: {"description": "The movie is already in the favorites."},
    },
)
async def add_to_favorites(
        movie_id: int,
        db: AsyncSession = Depends(get_db),
        current_user: User = Depends(get_current_user),
):
    try:
        movie, added_at = await add_favorite(db, current_user.id, movie_id)
    except RelatedNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except AlreadyExistsError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return _to_item(movie, added_at)


@router.delete(
    "/{movie_id}",
    status_code=204,
    summary="Remove a movie from my favorites",
    description="Removes the movie from the favorites of the current user. "
                "The movie itself is not deleted.",
    responses={
        **AUTH_RESPONSES,
        404: {"description": "The movie is not in the favorites."},
    },
)
async def remove_from_favorites(
        movie_id: int,
        db: AsyncSession = Depends(get_db),
        current_user: User = Depends(get_current_user),
):
    if not await remove_favorite(db, current_user.id, movie_id):
        raise HTTPException(
            status_code=404, detail="The movie is not in favorites"
        )
    return Response(status_code=204)

import math
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from crud import (
    AlreadyExistsError,
    RelatedNotFoundError,
    create_movie,
    delete_movie,
    get_movie,
    get_movies_page,
    update_movie,
)
from database import get_db
from dependencies import require_moderator
from schemas import (
    MovieCreate,
    MovieFilters,
    MoviePage,
    MovieRead,
    MovieUpdate,
)

router = APIRouter(tags=["Movies"])

MOVIE_NOT_FOUND = "Movie not found"

MODERATOR_RESPONSES = {
    401: {"description": "Not authenticated."},
    403: {"description": "Moderator or admin role required."},
}
BODY_RESPONSES = {
    404: {"description": "A genre, star, director or certification in the "
                         "request body does not exist."},
    409: {"description": "A movie with the same name, year and time exists."},
}


LIST_DESCRIPTION = """
Returns a page of movies with their certification, genres, stars and
directors. Public. All parameters are optional and can be combined
(a movie must match every filter that is given).

**Pagination:** `page` (from 1) and `per_page` (1 to 100, default 10).

**Filters**

| Parameter | Meaning |
|---|---|
| `year` | exact release year |
| `year_from`, `year_to` | release year range, both ends included |
| `imdb_min`, `imdb_max` | IMDb rating range, both ends included |
| `price_min`, `price_max` | price range, both ends included |
| `genre_id`, `star_id`, `director_id`, `certification_id` | related record |

**Search:** `search` looks for the text in the title, description, star
names and director names, ignoring case.

**Sorting:** `sort_by` is one of `id`, `name`, `year`, `imdb`, `price`,
`votes` (popularity). `order` is `asc` or `desc`. Movies with equal values
are ordered by id, so pages never overlap.

A range with the lower bound above the upper bound returns `422`.
A page beyond the last one returns an empty `items` list.
"""


@router.get(
    "/movies/",
    response_model=MoviePage,
    summary="List movies with pagination, filters, sorting and search",
    description=LIST_DESCRIPTION,
)
async def list_movies(
        filters: Annotated[MovieFilters, Query()],
        db: AsyncSession = Depends(get_db),
):
    movies, total = await get_movies_page(db, filters)
    return {
        "items": movies,
        "page": filters.page,
        "per_page": filters.per_page,
        "total_items": total,
        "total_pages": math.ceil(total / filters.per_page),
    }


@router.get(
    "/movies/{movie_id}",
    response_model=MovieRead,
    summary="Get one movie",
    responses={404: {"description": MOVIE_NOT_FOUND}},
)
async def read_movie(movie_id: int, db: AsyncSession = Depends(get_db)):
    movie = await get_movie(db, movie_id)
    if movie is None:
        raise HTTPException(status_code=404, detail=MOVIE_NOT_FOUND)
    return movie


@router.post(
    "/movies/",
    response_model=MovieRead,
    status_code=201,
    summary="Create a movie",
    description=(
        "Creates a movie. `certification_id` is required and must exist. "
        "`genre_ids`, `star_ids` and `director_ids` are optional lists of "
        "existing ids. The combination of name, year and time must be "
        "unique. Moderators and admins only."
    ),
    responses={**MODERATOR_RESPONSES, **BODY_RESPONSES},
)
async def add_movie(
        body: MovieCreate,
        db: AsyncSession = Depends(get_db),
        moderator=Depends(require_moderator),
):
    try:
        return await create_movie(db, body)
    except AlreadyExistsError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except RelatedNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.put(
    "/movies/{movie_id}",
    response_model=MovieRead,
    summary="Replace a movie",
    description=(
        "Replaces all fields of a movie, including its genres, stars and "
        "directors. Moderators and admins only."
    ),
    responses={
        **MODERATOR_RESPONSES,
        **BODY_RESPONSES,
        404: {"description": "Movie, or a record from the body, not found."},
    },
)
async def edit_movie(
        movie_id: int,
        body: MovieUpdate,
        db: AsyncSession = Depends(get_db),
        moderator=Depends(require_moderator),
):
    try:
        movie = await update_movie(db, movie_id, body)
    except AlreadyExistsError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except RelatedNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if movie is None:
        raise HTTPException(status_code=404, detail=MOVIE_NOT_FOUND)
    return movie


@router.delete(
    "/movies/{movie_id}",
    status_code=204,
    summary="Delete a movie",
    description="Moderators and admins only.",
    responses={
        **MODERATOR_RESPONSES,
        404: {"description": MOVIE_NOT_FOUND},
    },
)
async def remove_movie(
        movie_id: int,
        db: AsyncSession = Depends(get_db),
        moderator=Depends(require_moderator),
):
    if not await delete_movie(db, movie_id):
        raise HTTPException(status_code=404, detail=MOVIE_NOT_FOUND)
    return Response(status_code=204)

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.ext.asyncio import AsyncSession

from crud import (
    AlreadyExistsError,
    RelatedNotFoundError,
    create_movie,
    delete_movie,
    get_movie,
    get_movies,
    update_movie,
)
from database import get_db
from dependencies import require_moderator
from schemas import MovieCreate, MovieRead, MovieUpdate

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


@router.get(
    "/movies/",
    response_model=list[MovieRead],
    summary="List movies",
    description="Returns all movies with their certification, genres, "
                "stars and directors. Public.",
)
async def list_movies(db: AsyncSession = Depends(get_db)):
    return await get_movies(db)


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

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.ext.asyncio import AsyncSession

from crud import add_favorite, get_movie, get_user_favorites, remove_favorite
from database import get_db
from dependencies import get_current_user
from models import User
from schemas import FavoriteRead, Message

router = APIRouter(prefix="/favorites", tags=["Favorites"])


@router.post(
    "/{movie_id}",
    response_model=Message,
    summary="Add movie to favorites",
    description="Add a movie to the authenticated user's favorites. "
                "Returns success message even if already favorited.",
    responses={
        401: {"description": "Not authenticated"},
        404: {"description": "Movie not found"},
    },
)
async def add_to_favorites(
    movie_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    movie = await get_movie(db, movie_id)
    if movie is None:
        raise HTTPException(status_code=404, detail="Movie not found")

    await add_favorite(db, current_user.id, movie_id)
    return {"message": "Movie added to favorites"}


@router.delete(
    "/{movie_id}",
    status_code=204,
    summary="Remove movie from favorites",
    description="Remove a movie from favorites. Returns 204 whether the movie "
                "was in favorites or not.",
    responses={
        401: {"description": "Not authenticated"},
    },
)
async def remove_from_favorites(
    movie_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    await remove_favorite(db, current_user.id, movie_id)
    return Response(status_code=204)


@router.get(
    "/",
    response_model=list[FavoriteRead],
    summary="Get user's favorites",
    description="Returns all movies in the authenticated user's favorites, "
                "ordered by when they were added (newest first).",
    responses={
        401: {"description": "Not authenticated"},
    },
)
async def list_favorites(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return await get_user_favorites(db, current_user.id)

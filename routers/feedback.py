from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.ext.asyncio import AsyncSession

from crud import (
    RelatedNotFoundError,
    get_feedback_stats,
    get_my_feedback,
    remove_rating,
    remove_reaction,
    set_rating,
    set_reaction,
)
from database import get_db
from dependencies import get_current_user
from models import User
from schemas import (
    FeedbackStats,
    MyFeedback,
    RatingBody,
    ReactionBody,
)

router = APIRouter(tags=["Reactions and ratings"])

AUTH_RESPONSES = {
    401: {"description": "Not authenticated."},
    403: {"description": "The account is not activated."},
}
MOVIE_NOT_FOUND = {404: {"description": "The movie does not exist."}}


def _movie_not_found(exc: RelatedNotFoundError) -> HTTPException:
    return HTTPException(status_code=404, detail=str(exc))


@router.get(
    "/movies/{movie_id}/feedback",
    response_model=FeedbackStats,
    summary="Likes, dislikes and average rating of a movie",
    description="Public. `average_rating` is the average of all scores "
                "(1 to 10) rounded to 2 decimals, or `null` when nobody "
                "rated the movie.",
    responses=MOVIE_NOT_FOUND,
)
async def read_feedback(movie_id: int, db: AsyncSession = Depends(get_db)):
    try:
        return await get_feedback_stats(db, movie_id)
    except RelatedNotFoundError as exc:
        raise _movie_not_found(exc) from exc


@router.get(
    "/movies/{movie_id}/feedback/me",
    response_model=MyFeedback,
    summary="My reaction and my rating of a movie",
    description="Returns what the current user did with the movie. "
                "`reaction` and `score` are `null` when not set.",
    responses={**AUTH_RESPONSES, **MOVIE_NOT_FOUND},
)
async def read_my_feedback(
        movie_id: int,
        db: AsyncSession = Depends(get_db),
        current_user: User = Depends(get_current_user),
):
    try:
        return await get_my_feedback(db, current_user.id, movie_id)
    except RelatedNotFoundError as exc:
        raise _movie_not_found(exc) from exc


@router.put(
    "/movies/{movie_id}/reaction",
    response_model=FeedbackStats,
    summary="Like or dislike a movie",
    description=(
        "Sets the reaction of the current user. A user has one reaction per "
        "movie: sending `dislike` after `like` replaces it, and sending the "
        "same reaction again changes nothing. Returns the updated statistics."
    ),
    responses={**AUTH_RESPONSES, **MOVIE_NOT_FOUND},
)
async def put_reaction(
        movie_id: int,
        body: ReactionBody,
        db: AsyncSession = Depends(get_db),
        current_user: User = Depends(get_current_user),
):
    try:
        return await set_reaction(
            db, current_user.id, movie_id, body.reaction
        )
    except RelatedNotFoundError as exc:
        raise _movie_not_found(exc) from exc


@router.delete(
    "/movies/{movie_id}/reaction",
    status_code=204,
    summary="Remove my like or dislike",
    responses={
        **AUTH_RESPONSES,
        404: {"description": "The movie does not exist, or the user has "
                             "no reaction to it."},
    },
)
async def delete_reaction(
        movie_id: int,
        db: AsyncSession = Depends(get_db),
        current_user: User = Depends(get_current_user),
):
    try:
        removed = await remove_reaction(db, current_user.id, movie_id)
    except RelatedNotFoundError as exc:
        raise _movie_not_found(exc) from exc
    if not removed:
        raise HTTPException(status_code=404, detail="You have no reaction")
    return Response(status_code=204)


@router.put(
    "/movies/{movie_id}/rating",
    response_model=FeedbackStats,
    summary="Rate a movie from 1 to 10",
    description=(
        "Sets the rating of the current user. The score is a whole number "
        "from 1 to 10. A user has one rating per movie: sending a new score "
        "replaces the old one. Returns the updated statistics."
    ),
    responses={**AUTH_RESPONSES, **MOVIE_NOT_FOUND},
)
async def put_rating(
        movie_id: int,
        body: RatingBody,
        db: AsyncSession = Depends(get_db),
        current_user: User = Depends(get_current_user),
):
    try:
        return await set_rating(db, current_user.id, movie_id, body.score)
    except RelatedNotFoundError as exc:
        raise _movie_not_found(exc) from exc


@router.delete(
    "/movies/{movie_id}/rating",
    status_code=204,
    summary="Remove my rating",
    responses={
        **AUTH_RESPONSES,
        404: {"description": "The movie does not exist, or the user has "
                             "not rated it."},
    },
)
async def delete_rating(
        movie_id: int,
        db: AsyncSession = Depends(get_db),
        current_user: User = Depends(get_current_user),
):
    try:
        removed = await remove_rating(db, current_user.id, movie_id)
    except RelatedNotFoundError as exc:
        raise _movie_not_found(exc) from exc
    if not removed:
        raise HTTPException(status_code=404, detail="You have no rating")
    return Response(status_code=204)

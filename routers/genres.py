from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from crud import get_genre_with_count, get_genres_with_counts
from database import get_db
from schemas import GenreListQuery, GenreRead

router = APIRouter(prefix="/genres", tags=["Genres"])

LIST_DESCRIPTION = """
Returns every genre with the number of movies in it (`movies_count`).
Genres without movies are included with `movies_count` 0. Public.

To show the movies of a genre, call `GET /movies/?genre_id=<id>`: its
`total_items` equals the `movies_count` returned here.

**Parameters** (all optional)

| Parameter | Meaning |
|---|---|
| `sort_by` | `id` (default), `name` or `movies_count` |
| `order` | `asc` (default) or `desc` |
| `min_movies` | hide genres with fewer movies, `1` hides empty genres |

Genres with equal values are ordered by id.
"""


@router.get(
    "/",
    response_model=list[GenreRead],
    summary="List genres with movie counts",
    description=LIST_DESCRIPTION,
)
async def list_genres(
        query: Annotated[GenreListQuery, Query()],
        db: AsyncSession = Depends(get_db),
):
    return await get_genres_with_counts(db, query)


@router.get(
    "/{item_id}",
    response_model=GenreRead,
    summary="Get one genre with its movie count",
    responses={404: {"description": "Genre not found."}},
)
async def read_genre(item_id: int, db: AsyncSession = Depends(get_db)):
    genre = await get_genre_with_count(db, item_id)
    if genre is None:
        raise HTTPException(status_code=404, detail="Genre not found")
    return genre

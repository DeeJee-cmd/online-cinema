from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from crud import (
    create_film,
    delete_film,
    get_film,
    get_films,
    update_film,
)
from database import get_db
from dependencies import get_current_user, require_admin
from models import User
from schemas import FilmCreate, FilmRead, FilmUpdate

router = APIRouter()

FILM_NOT_FOUND = "Film not found"


@router.get("/movies/", response_model=list[FilmRead])
async def list_films(db: AsyncSession = Depends(get_db)):
    return await get_films(db)


@router.get("/movies/{film_id}", response_model=FilmRead)
async def read_film(film_id: int, db: AsyncSession = Depends(get_db)):
    film = await get_film(db, film_id)
    if film is None:
        raise HTTPException(status_code=404, detail=FILM_NOT_FOUND)
    return film


@router.post("/movies/", response_model=FilmRead, status_code=201)
async def add_film(
        film: FilmCreate,
        db: AsyncSession = Depends(get_db),
        current_user: User = Depends(get_current_user),
):
    return await create_film(db, film)


@router.put("/movies/{film_id}", response_model=FilmRead)
async def edit_film(
        film_id: int,
        film: FilmUpdate,
        db: AsyncSession = Depends(get_db),
        current_user: User = Depends(get_current_user),
):
    updated_film = await update_film(db, film_id, film)
    if updated_film is None:
        raise HTTPException(status_code=404, detail=FILM_NOT_FOUND)
    return updated_film


@router.delete("/movies/{film_id}", response_model=FilmRead)
async def remove_film(
        film_id: int,
        db: AsyncSession = Depends(get_db),
        admin: User = Depends(require_admin),
):
    deleted_film = await delete_film(db, film_id)
    if deleted_film is None:
        raise HTTPException(status_code=404, detail=FILM_NOT_FOUND)
    return deleted_film

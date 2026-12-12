from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.ext.asyncio import AsyncSession

from crud import (
    AlreadyExistsError,
    InUseError,
    create_named,
    delete_named,
    get_named,
    list_named,
    update_named,
)
from database import get_db
from dependencies import require_moderator
from models import Certification, Director, Genre, Star
from schemas import NameCreate, NameRead

MODERATOR_RESPONSES = {
    401: {"description": "Not authenticated."},
    403: {"description": "Moderator or admin role required."},
}


def build_reference_router(
        model: type,
        prefix: str,
        tag: str,
        label: str,
        include_reads: bool = True,
) -> APIRouter:
    """Create CRUD endpoints for an entity that only has a unique name.

    Reading is public. Creating, updating and deleting require the
    moderator or admin role. Pass include_reads=False when the GET endpoints
    are provided by another router (genres return movie counts).
    """
    router = APIRouter(prefix=prefix, tags=[tag])
    not_found = f"{label} not found"

    if include_reads:

        @router.get(
            "/",
            response_model=list[NameRead],
            summary=f"List all {tag.lower()}",
            description=(
                    f"Returns every {label.lower()} ordered by id. Public."
            ),
        )
        async def list_items(db: AsyncSession = Depends(get_db)):
            return await list_named(db, model)

        @router.get(
            "/{item_id}",
            response_model=NameRead,
            summary=f"Get one {label.lower()}",
            responses={404: {"description": f"{label} not found."}},
        )
        async def read_item(item_id: int, db: AsyncSession = Depends(get_db)):
            item = await get_named(db, model, item_id)
            if item is None:
                raise HTTPException(status_code=404, detail=not_found)
            return item

    @router.post(
        "/",
        response_model=NameRead,
        status_code=201,
        summary=f"Create a {label.lower()}",
        description=(
                f"Creates a {label.lower()}. The name must be unique. "
                "Moderators and admins only."
        ),
        responses={
            **MODERATOR_RESPONSES,
            409: {"description": "A record with this name already exists."},
        },
    )
    async def create_item(
            body: NameCreate,
            db: AsyncSession = Depends(get_db),
            moderator=Depends(require_moderator),
    ):
        try:
            return await create_named(db, model, body.name)
        except AlreadyExistsError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @router.put(
        "/{item_id}",
        response_model=NameRead,
        summary=f"Rename a {label.lower()}",
        description="Moderators and admins only.",
        responses={
            **MODERATOR_RESPONSES,
            404: {"description": f"{label} not found."},
            409: {"description": "A record with this name already exists."},
        },
    )
    async def update_item(
            item_id: int,
            body: NameCreate,
            db: AsyncSession = Depends(get_db),
            moderator=Depends(require_moderator),
    ):
        try:
            item = await update_named(db, model, item_id, body.name)
        except AlreadyExistsError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        if item is None:
            raise HTTPException(status_code=404, detail=not_found)
        return item

    @router.delete(
        "/{item_id}",
        status_code=204,
        summary=f"Delete a {label.lower()}",
        description=(
                "Moderators and admins only. A certification that is used by "
                "movies cannot be deleted."
        ),
        responses={
            **MODERATOR_RESPONSES,
            404: {"description": f"{label} not found."},
            409: {"description": "The record is used by movies."},
        },
    )
    async def delete_item(
            item_id: int,
            db: AsyncSession = Depends(get_db),
            moderator=Depends(require_moderator),
    ):
        try:
            deleted = await delete_named(db, model, item_id)
        except InUseError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        if not deleted:
            raise HTTPException(status_code=404, detail=not_found)
        return Response(status_code=204)

    return router


# GET /genres/ is in routers/genres.py because it also returns movie counts.
genres_router = build_reference_router(
    Genre, "/genres", "Genres", "Genre", include_reads=False
)
stars_router = build_reference_router(Star, "/stars", "Stars", "Star")
directors_router = build_reference_router(
    Director, "/directors", "Directors", "Director"
)
certifications_router = build_reference_router(
    Certification, "/certifications", "Certifications", "Certification"
)

routers = [
    genres_router,
    stars_router,
    directors_router,
    certifications_router,
]

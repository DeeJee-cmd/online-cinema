from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from models import (
    ActivationToken,
    Certification,
    Director,
    Genre,
    Movie,
    PasswordResetToken,
    Star,
    User,
)
from schemas import MovieCreate, MovieUpdate, UserCreate
from security import generate_token, hash_password

RELATION_FIELDS = {"genre_ids", "star_ids", "director_ids"}


class AlreadyExistsError(Exception):
    """A unique value (name, or name + year + time) is already taken."""


class InUseError(Exception):
    """The record is referenced by other records and cannot be deleted."""


class RelatedNotFoundError(Exception):
    """A record referenced in the request body does not exist."""

    def __init__(self, label: str, missing: set[int]) -> None:
        self.label = label
        self.missing = sorted(missing)
        super().__init__(f"{label} not found: {self.missing}")


# ---------------------------------------------------------------------------
# Genres, stars, directors, certifications (name-only entities)
# ---------------------------------------------------------------------------

async def list_named(db: AsyncSession, model: type) -> list:
    result = await db.execute(select(model).order_by(model.id))
    return list(result.scalars().all())


async def get_named(db: AsyncSession, model: type, item_id: int):
    return await db.get(model, item_id)


async def _name_taken(
        db: AsyncSession,
        model: type,
        name: str,
        exclude_id: int | None = None,
) -> bool:
    query = select(model.id).where(model.name == name)
    if exclude_id is not None:
        query = query.where(model.id != exclude_id)
    result = await db.execute(query)
    return result.first() is not None


async def create_named(db: AsyncSession, model: type, name: str):
    if await _name_taken(db, model, name):
        raise AlreadyExistsError(f"'{name}' already exists.")
    item = model(name=name)
    db.add(item)
    await db.commit()
    await db.refresh(item)
    return item


async def update_named(
        db: AsyncSession,
        model: type,
        item_id: int,
        name: str,
):
    item = await db.get(model, item_id)
    if item is None:
        return None
    if await _name_taken(db, model, name, exclude_id=item_id):
        raise AlreadyExistsError(f"'{name}' already exists.")
    item.name = name
    await db.commit()
    await db.refresh(item)
    return item


async def delete_named(db: AsyncSession, model: type, item_id: int) -> bool:
    item = await db.get(model, item_id)
    if item is None:
        return False
    if model is Certification:
        used = await db.execute(
            select(Movie.id).where(Movie.certification_id == item_id).limit(1)
        )
        if used.first() is not None:
            raise InUseError(
                "Certification is used by movies and cannot be deleted."
            )
    await db.delete(item)
    await db.commit()
    return True


# ---------------------------------------------------------------------------
# Movies
# ---------------------------------------------------------------------------

async def _load_related(
        db: AsyncSession,
        model: type,
        label: str,
        ids: list[int],
) -> list:
    unique_ids = set(ids)
    if not unique_ids:
        return []
    result = await db.execute(select(model).where(model.id.in_(unique_ids)))
    items = list(result.scalars().all())
    missing = unique_ids - {item.id for item in items}
    if missing:
        raise RelatedNotFoundError(label, missing)
    return items


async def _resolve_relations(
        db: AsyncSession,
        data: MovieCreate | MovieUpdate,
) -> tuple[list, list, list]:
    certification = await db.get(Certification, data.certification_id)
    if certification is None:
        raise RelatedNotFoundError("Certification", {data.certification_id})
    genres = await _load_related(db, Genre, "Genre", data.genre_ids)
    stars = await _load_related(db, Star, "Star", data.star_ids)
    directors = await _load_related(
        db, Director, "Director", data.director_ids
    )
    return genres, stars, directors


async def _movie_exists(
        db: AsyncSession,
        name: str,
        year: int,
        time: int,
        exclude_id: int | None = None,
) -> bool:
    query = select(Movie.id).where(
        Movie.name == name, Movie.year == year, Movie.time == time
    )
    if exclude_id is not None:
        query = query.where(Movie.id != exclude_id)
    result = await db.execute(query)
    return result.first() is not None


async def get_movie(db: AsyncSession, movie_id: int) -> Movie | None:
    # populate_existing makes sure relationships are re-read after a commit.
    result = await db.execute(
        select(Movie)
        .where(Movie.id == movie_id)
        .execution_options(populate_existing=True)
    )
    return result.scalar_one_or_none()


async def get_movies(db: AsyncSession) -> list[Movie]:
    result = await db.execute(select(Movie).order_by(Movie.id))
    return list(result.scalars().all())


async def create_movie(db: AsyncSession, data: MovieCreate) -> Movie:
    if await _movie_exists(db, data.name, data.year, data.time):
        raise AlreadyExistsError(
            "A movie with this name, year and time already exists."
        )
    genres, stars, directors = await _resolve_relations(db, data)
    movie = Movie(
        **data.model_dump(exclude=RELATION_FIELDS),
        genres=genres,
        stars=stars,
        directors=directors,
    )
    db.add(movie)
    await db.commit()
    return await get_movie(db, movie.id)


async def update_movie(
        db: AsyncSession,
        movie_id: int,
        data: MovieUpdate,
) -> Movie | None:
    movie = await get_movie(db, movie_id)
    if movie is None:
        return None
    if await _movie_exists(
            db, data.name, data.year, data.time, exclude_id=movie_id
    ):
        raise AlreadyExistsError(
            "A movie with this name, year and time already exists."
        )
    genres, stars, directors = await _resolve_relations(db, data)

    for field, value in data.model_dump(exclude=RELATION_FIELDS).items():
        setattr(movie, field, value)
    movie.genres = genres
    movie.stars = stars
    movie.directors = directors

    await db.commit()
    return await get_movie(db, movie_id)


async def delete_movie(db: AsyncSession, movie_id: int) -> bool:
    movie = await get_movie(db, movie_id)
    if movie is None:
        return False
    # Later (orders feature): refuse to delete a movie that was purchased.
    await db.delete(movie)
    await db.commit()
    return True


# ---------------------------------------------------------------------------
# Users and tokens
# ---------------------------------------------------------------------------

async def get_user(db: AsyncSession, user_id: int) -> User | None:
    return await db.get(User, user_id)


async def get_user_by_email(db: AsyncSession, email: str) -> User | None:
    result = await db.execute(
        select(User).where(User.email == email.lower())
    )
    return result.scalar_one_or_none()


async def create_user(
        db: AsyncSession,
        user: UserCreate,
        is_active: bool = False,
) -> User:
    db_user = User(
        email=user.email.lower(),
        hashed_password=hash_password(user.password),
        is_active=is_active,
    )
    db.add(db_user)
    await db.commit()
    await db.refresh(db_user)
    return db_user


async def create_user_with_activation(
        db: AsyncSession,
        user: UserCreate,
) -> tuple[User, str]:
    db_user = User(
        email=user.email.lower(),
        hashed_password=hash_password(user.password),
    )
    db.add(db_user)
    await db.flush()

    token = generate_token()
    db.add(ActivationToken(user_id=db_user.id, token=token))
    await db.commit()
    await db.refresh(db_user)
    return db_user, token


async def set_user_role(
        db: AsyncSession,
        user: User,
        role: str,
) -> User:
    user.role = role
    await db.commit()
    await db.refresh(user)
    return user


async def activate_user(
        db: AsyncSession,
        user: User,
        token_record: ActivationToken | None = None,
) -> None:
    user.is_active = True
    if token_record is not None:
        await db.delete(token_record)
    await db.commit()


async def get_token_record(
        db: AsyncSession,
        model: type,
        user_id: int,
        token: str,
):
    result = await db.execute(
        select(model).where(
            model.user_id == user_id,
            model.token == token,
        )
    )
    return result.scalar_one_or_none()


async def delete_record(db: AsyncSession, record) -> None:
    await db.delete(record)
    await db.commit()


async def create_reset_token(db: AsyncSession, user_id: int) -> str:
    await db.execute(
        delete(PasswordResetToken).where(
            PasswordResetToken.user_id == user_id
        )
    )
    token = generate_token()
    db.add(PasswordResetToken(user_id=user_id, token=token))
    await db.commit()
    return token


async def set_user_password(
        db: AsyncSession,
        user: User,
        raw_password: str,
        token_record: PasswordResetToken,
) -> None:
    user.hashed_password = hash_password(raw_password)
    await db.delete(token_record)
    await db.commit()

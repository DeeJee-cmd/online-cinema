from datetime import datetime

from sqlalchemy import delete, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from models import (
    ActivationToken,
    Certification,
    Director,
    Favorite,
    Genre,
    Movie,
    MovieRating,
    MovieReaction,
    PasswordResetToken,
    Star,
    User,
    movie_genres,
)
from schemas import (
    FavoriteFilters,
    GenreListQuery,
    MovieCreate,
    MovieFilters,
    MovieUpdate,
    UserCreate,
)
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
# Genres with movie counts
# ---------------------------------------------------------------------------

def _genre_rows():
    """SELECT genre id, name and the number of its movies (0 when empty)."""
    movies_count = func.count(movie_genres.c.movie_id)
    statement = (
        select(Genre.id, Genre.name, movies_count.label("movies_count"))
        .outerjoin(movie_genres, movie_genres.c.genre_id == Genre.id)
        .group_by(Genre.id, Genre.name)
    )
    return statement, movies_count


def _row_to_dict(row) -> dict:
    return {
        "id": row.id,
        "name": row.name,
        "movies_count": row.movies_count,
    }


async def get_genres_with_counts(
        db: AsyncSession,
        query: GenreListQuery,
) -> list[dict]:
    statement, movies_count = _genre_rows()
    if query.min_movies > 0:
        statement = statement.having(movies_count >= query.min_movies)

    columns = {
        "id": Genre.id,
        "name": func.lower(Genre.name),
        "movies_count": movies_count,
    }
    column = columns[query.sort_by]
    ordering = column.desc() if query.order == "desc" else column.asc()
    # Genre.id keeps the order stable when sorted values are equal.
    result = await db.execute(statement.order_by(ordering, Genre.id.asc()))
    return [_row_to_dict(row) for row in result.all()]


async def get_genre_with_count(
        db: AsyncSession,
        genre_id: int,
) -> dict | None:
    statement, _ = _genre_rows()
    result = await db.execute(statement.where(Genre.id == genre_id))
    row = result.first()
    return _row_to_dict(row) if row is not None else None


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


SORT_COLUMNS = {
    "id": Movie.id,
    "name": Movie.name,
    "year": Movie.year,
    "imdb": Movie.imdb,
    "price": Movie.price,
    "votes": Movie.votes,
}


def _escape_like(value: str) -> str:
    """Escape LIKE wildcards so that '%' and '_' are searched literally."""
    return (
        value.replace("\\", "\\\\")
        .replace("%", "\\%")
        .replace("_", "\\_")
    )


def _apply_filters(query, filters: MovieFilters):
    if filters.year is not None:
        query = query.where(Movie.year == filters.year)
    if filters.year_from is not None:
        query = query.where(Movie.year >= filters.year_from)
    if filters.year_to is not None:
        query = query.where(Movie.year <= filters.year_to)
    if filters.imdb_min is not None:
        query = query.where(Movie.imdb >= filters.imdb_min)
    if filters.imdb_max is not None:
        query = query.where(Movie.imdb <= filters.imdb_max)
    if filters.price_min is not None:
        query = query.where(Movie.price >= filters.price_min)
    if filters.price_max is not None:
        query = query.where(Movie.price <= filters.price_max)
    if filters.certification_id is not None:
        query = query.where(
            Movie.certification_id == filters.certification_id
        )
    if filters.genre_id is not None:
        query = query.where(Movie.genres.any(Genre.id == filters.genre_id))
    if filters.star_id is not None:
        query = query.where(Movie.stars.any(Star.id == filters.star_id))
    if filters.director_id is not None:
        query = query.where(
            Movie.directors.any(Director.id == filters.director_id)
        )
    if filters.search:
        pattern = f"%{_escape_like(filters.search)}%"
        query = query.where(
            or_(
                Movie.name.ilike(pattern, escape="\\"),
                Movie.description.ilike(pattern, escape="\\"),
                Movie.stars.any(Star.name.ilike(pattern, escape="\\")),
                Movie.directors.any(
                    Director.name.ilike(pattern, escape="\\")
                ),
            )
        )
    return query


async def get_movies_page(
        db: AsyncSession,
        filters: MovieFilters,
) -> tuple[list[Movie], int]:
    """Return one page of movies and the total number of matches."""
    count_query = _apply_filters(
        select(func.count()).select_from(Movie), filters
    )
    total = (await db.execute(count_query)).scalar_one()

    column = SORT_COLUMNS[filters.sort_by]
    ordering = column.desc() if filters.order == "desc" else column.asc()
    query = (
        _apply_filters(select(Movie), filters)
        # Movie.id keeps the order stable when sorted values are equal.
        .order_by(ordering, Movie.id.asc())
        .offset((filters.page - 1) * filters.per_page)
        .limit(filters.per_page)
    )
    result = await db.execute(query)
    return list(result.scalars().all()), total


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
    # SQLite does not enforce ON DELETE CASCADE, so remove the links here.
    for model in (Favorite, MovieReaction, MovieRating):
        await db.execute(delete(model).where(model.movie_id == movie_id))
    # Later (orders feature): refuse to delete a movie that was purchased.
    await db.delete(movie)
    await db.commit()
    return True


# ---------------------------------------------------------------------------
# Favorites
# ---------------------------------------------------------------------------

async def add_favorite(
        db: AsyncSession,
        user_id: int,
        movie_id: int,
) -> tuple[Movie, datetime]:
    movie = await get_movie(db, movie_id)
    if movie is None:
        raise RelatedNotFoundError("Movie", {movie_id})

    exists = await db.execute(
        select(Favorite.id).where(
            Favorite.user_id == user_id, Favorite.movie_id == movie_id
        )
    )
    if exists.first() is not None:
        raise AlreadyExistsError("The movie is already in favorites.")

    favorite = Favorite(user_id=user_id, movie_id=movie_id)
    db.add(favorite)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AlreadyExistsError("The movie is already in favorites.") from exc
    return movie, favorite.added_at


async def remove_favorite(
        db: AsyncSession,
        user_id: int,
        movie_id: int,
) -> bool:
    result = await db.execute(
        delete(Favorite).where(
            Favorite.user_id == user_id, Favorite.movie_id == movie_id
        )
    )
    await db.commit()
    return result.rowcount > 0


async def get_favorites_page(
        db: AsyncSession,
        user_id: int,
        filters: FavoriteFilters,
) -> tuple[list[tuple[Movie, datetime]], int]:
    """One page of the user's favorite movies and the total number."""
    on_movie = Favorite.movie_id == Movie.id

    count_query = _apply_filters(
        select(func.count())
        .select_from(Movie)
        .join(Favorite, on_movie)
        .where(Favorite.user_id == user_id),
        filters,
    )
    total = (await db.execute(count_query)).scalar_one()

    order = filters.order or (
        "desc" if filters.sort_by == "added_at" else "asc"
    )

    def direction(column):
        return column.desc() if order == "desc" else column.asc()

    if filters.sort_by == "added_at":
        # Favorite.id keeps the order stable for equal timestamps.
        ordering = [direction(Favorite.added_at), direction(Favorite.id)]
    else:
        ordering = [direction(SORT_COLUMNS[filters.sort_by]), Movie.id.asc()]

    query = _apply_filters(
        select(Movie, Favorite.added_at)
        .join(Favorite, on_movie)
        .where(Favorite.user_id == user_id),
        filters,
    )
    result = await db.execute(
        query.order_by(*ordering)
        .offset((filters.page - 1) * filters.per_page)
        .limit(filters.per_page)
    )
    return [(row[0], row[1]) for row in result.all()], total


# ---------------------------------------------------------------------------
# Reactions (likes, dislikes) and ratings
# ---------------------------------------------------------------------------

async def _ensure_movie(db: AsyncSession, movie_id: int) -> None:
    result = await db.execute(select(Movie.id).where(Movie.id == movie_id))
    if result.first() is None:
        raise RelatedNotFoundError("Movie", {movie_id})


async def _upsert_user_movie_row(
        db: AsyncSession,
        model: type,
        user_id: int,
        movie_id: int,
        **values,
) -> None:
    """Create the row of this user and movie, or update the existing one.

    The second attempt covers two requests of the same user racing to insert
    the same row (the unique constraint rejects one of them).
    """
    for attempt in range(2):
        result = await db.execute(
            select(model).where(
                model.user_id == user_id, model.movie_id == movie_id
            )
        )
        row = result.scalar_one_or_none()
        if row is None:
            db.add(model(user_id=user_id, movie_id=movie_id, **values))
        else:
            for field, value in values.items():
                setattr(row, field, value)
        try:
            await db.commit()
            return
        except IntegrityError:
            await db.rollback()
            if attempt == 1:
                raise


async def _delete_user_movie_row(
        db: AsyncSession,
        model: type,
        user_id: int,
        movie_id: int,
) -> bool:
    result = await db.execute(
        delete(model).where(
            model.user_id == user_id, model.movie_id == movie_id
        )
    )
    await db.commit()
    return result.rowcount > 0


async def get_feedback_stats(db: AsyncSession, movie_id: int) -> dict:
    await _ensure_movie(db, movie_id)

    reactions = await db.execute(
        select(MovieReaction.is_like, func.count())
        .where(MovieReaction.movie_id == movie_id)
        .group_by(MovieReaction.is_like)
    )
    counts = {bool(is_like): total for is_like, total in reactions.all()}

    ratings = await db.execute(
        select(func.count(), func.avg(MovieRating.score)).where(
            MovieRating.movie_id == movie_id
        )
    )
    ratings_count, average = ratings.one()
    return {
        "movie_id": movie_id,
        "likes": counts.get(True, 0),
        "dislikes": counts.get(False, 0),
        "ratings_count": ratings_count,
        "average_rating": (
            round(float(average), 2) if average is not None else None
        ),
    }


async def get_my_feedback(
        db: AsyncSession,
        user_id: int,
        movie_id: int,
) -> dict:
    await _ensure_movie(db, movie_id)

    reaction = await db.execute(
        select(MovieReaction.is_like).where(
            MovieReaction.user_id == user_id,
            MovieReaction.movie_id == movie_id,
        )
    )
    is_like = reaction.scalar_one_or_none()
    score = await db.execute(
        select(MovieRating.score).where(
            MovieRating.user_id == user_id,
            MovieRating.movie_id == movie_id,
        )
    )
    return {
        "movie_id": movie_id,
        "reaction": (
            None if is_like is None else ("like" if is_like else "dislike")
        ),
        "score": score.scalar_one_or_none(),
    }


async def set_reaction(
        db: AsyncSession,
        user_id: int,
        movie_id: int,
        reaction: str,
) -> dict:
    await _ensure_movie(db, movie_id)
    await _upsert_user_movie_row(
        db, MovieReaction, user_id, movie_id, is_like=(reaction == "like")
    )
    return await get_feedback_stats(db, movie_id)


async def remove_reaction(
        db: AsyncSession,
        user_id: int,
        movie_id: int,
) -> bool:
    await _ensure_movie(db, movie_id)
    return await _delete_user_movie_row(db, MovieReaction, user_id, movie_id)


async def set_rating(
        db: AsyncSession,
        user_id: int,
        movie_id: int,
        score: int,
) -> dict:
    await _ensure_movie(db, movie_id)
    await _upsert_user_movie_row(
        db, MovieRating, user_id, movie_id, score=score
    )
    return await get_feedback_stats(db, movie_id)


async def remove_rating(
        db: AsyncSession,
        user_id: int,
        movie_id: int,
) -> bool:
    await _ensure_movie(db, movie_id)
    return await _delete_user_movie_row(db, MovieRating, user_id, movie_id)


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
    try:
        await db.commit()
    except IntegrityError as exc:
        # Two requests with the same email passed the "already exists"
        # check at the same time; the unique constraint rejected this one.
        await db.rollback()
        raise AlreadyExistsError("Email is already registered.") from exc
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
    try:
        await db.flush()
        token = generate_token()
        db.add(ActivationToken(user_id=db_user.id, token=token))
        await db.commit()
    except IntegrityError as exc:
        # Same race as in create_user: the unique email constraint fired.
        await db.rollback()
        raise AlreadyExistsError("Email is already registered.") from exc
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

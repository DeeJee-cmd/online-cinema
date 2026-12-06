from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from models import ActivationToken, Film, PasswordResetToken, User
from schemas import FilmCreate, FilmUpdate, UserCreate
from security import generate_token, hash_password


async def create_film(db: AsyncSession, film: FilmCreate) -> Film:
    new_film = Film(**film.model_dump())
    db.add(new_film)
    await db.commit()
    await db.refresh(new_film)
    return new_film


async def get_films(db: AsyncSession) -> list[Film]:
    result = await db.execute(select(Film))
    return list(result.scalars().all())


async def get_film(db: AsyncSession, film_id: int) -> Film | None:
    return await db.get(Film, film_id)


async def update_film(
        db: AsyncSession,
        film_id: int,
        film: FilmUpdate,
) -> Film | None:
    db_film = await db.get(Film, film_id)
    if db_film is None:
        return None

    for field, value in film.model_dump().items():
        setattr(db_film, field, value)
    await db.commit()
    await db.refresh(db_film)
    return db_film


async def delete_film(db: AsyncSession, film_id: int) -> Film | None:
    db_film = await db.get(Film, film_id)
    if db_film is None:
        return None

    await db.delete(db_film)
    await db.commit()
    return db_film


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

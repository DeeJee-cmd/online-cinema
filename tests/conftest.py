import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from crud import create_movie, create_named, create_user, set_user_role
from database import get_db
from main import app
from models import Base, Certification, Genre
from schemas import MovieCreate, UserCreate

TEST_PASSWORD = "StrongPass123"


@pytest_asyncio.fixture
async def session_factory():
    engine = create_async_engine(
        "sqlite+aiosqlite://",
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()


@pytest_asyncio.fixture
async def client(session_factory):
    async def override_get_db():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def make_headers(client, session_factory):
    """Return a factory: make_headers("moderator") -> Authorization header.

    Creates an active user with the given role and logs in through the API.
    """

    async def _make(role: str = "user", email: str | None = None) -> dict:
        email = email or f"{role}@example.com"
        async with session_factory() as db:
            user = await create_user(
                db,
                UserCreate(email=email, password=TEST_PASSWORD),
                is_active=True,
            )
            if role != "user":
                await set_user_role(db, user, role)
        response = await client.post(
            "/login", data={"username": email, "password": TEST_PASSWORD}
        )
        assert response.status_code == 200, response.text
        token = response.json()["access_token"]
        return {"Authorization": f"Bearer {token}"}

    return _make


@pytest_asyncio.fixture
async def user_headers(make_headers):
    """Authorization header for a regular user."""
    return await make_headers("user")


@pytest_asyncio.fixture
async def moderator_headers(make_headers):
    """Authorization header for a moderator."""
    return await make_headers("moderator")


@pytest_asyncio.fixture
async def test_movie(session_factory):
    """Create a test movie in the database."""
    async with session_factory() as db:
        cert = await create_named(db, Certification, "PG-13")
        genre = await create_named(db, Genre, "Action")
        movie = await create_movie(
            db,
            MovieCreate(
                name="Test Movie",
                year=2020,
                time=120,
                imdb=7.5,
                votes=10000,
                description="A test movie",
                price=9.99,
                certification_id=cert.id,
                genre_ids=[genre.id],
            ),
        )
        return movie


@pytest_asyncio.fixture
async def test_movie_2(session_factory):
    """Create a second test movie in the database."""
    async with session_factory() as db:
        # Reuse existing certification
        from sqlalchemy import select
        result = await db.execute(select(Certification))
        cert = result.scalar_one()

        movie = await create_movie(
            db,
            MovieCreate(
                name="Test Movie 2",
                year=2021,
                time=110,
                imdb=8.0,
                votes=20000,
                description="Another test movie",
                price=12.99,
                certification_id=cert.id,
            ),
        )
        return movie

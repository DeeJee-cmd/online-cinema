import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from crud import create_user, set_user_role
from database import get_db
from main import app
from models import Base
from schemas import UserCreate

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

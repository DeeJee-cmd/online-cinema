from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from routers import (
    auth,
    favorites,
    feedback,
    genres,
    movies,
    reference,
    users,
)

app = FastAPI(
    title="Online Cinema",
    description="Backend of an online cinema: accounts, movie catalog, "
                "cart and orders.",
    version="0.1.0",
)

app.include_router(auth.router)
app.include_router(users.router)
app.include_router(movies.router)
app.include_router(genres.router)
app.include_router(favorites.router)
app.include_router(feedback.router)
for reference_router in reference.routers:
    app.include_router(reference_router)

# The web interface is optional: without the `static` folder /ui returns 404.
STATIC_DIR = Path(__file__).parent / "static"
app.mount(
    "/ui",
    StaticFiles(directory=STATIC_DIR, html=True, check_dir=False),
    name="ui",
)


@app.get("/")
async def read_root() -> dict:
    return {"message": "Hello, World!"}

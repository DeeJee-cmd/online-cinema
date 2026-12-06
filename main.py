from fastapi import FastAPI

from routers import auth, movies, users

app = FastAPI()

app.include_router(auth.router)
app.include_router(users.router)
app.include_router(movies.router)


@app.get("/")
async def read_root() -> dict:
    return {"message": "Hello, World!"}

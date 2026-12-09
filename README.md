# Online Cinema

A backend for an online cinema platform: users register, browse a movie
catalog, rate and comment on movies, and buy access to them through a cart
and orders.

The project is built step by step. Every feature lives in its own branch,
is covered by tests and is documented in Swagger and in this README.

> **Status:** work in progress. See the [Roadmap](#roadmap) for what is done.

---

## Table of contents

1. [Tech stack](#tech-stack)
2. [Project structure](#project-structure)
3. [Getting started](#getting-started)
4. [Running tests](#running-tests)
5. [API documentation](#api-documentation)
6. [Roles and access](#roles-and-access)
7. [Authentication](#authentication)
8. [Feature 1: movie catalog management](#feature-1-movie-catalog-management)
9. [Feature 2: browsing the catalog](#feature-2-browsing-the-catalog)
10. [Feature 3: genres with movie counts](#feature-3-genres-with-movie-counts)
11. [Error format](#error-format)
12. [Roadmap](#roadmap)
13. [Git workflow](#git-workflow)

---

## Tech stack

| Area | Tool |
|---|---|
| Language | Python 3 |
| Web framework | FastAPI (Swagger UI is generated automatically) |
| Database | SQLite (`online_cinema.db`) through async SQLAlchemy |
| Migrations | Alembic |
| Authentication | JWT bearer tokens |
| Email | `email_service.py` (activation and password reset messages) |
| Tests | pytest, pytest-asyncio, pytest-cov, httpx |

## Project structure

```
online-cinema/
├── alembic/                 # database migrations
├── routers/
│   ├── auth.py              # registration, activation, login, password reset
│   ├── users.py             # user endpoints
│   ├── movies.py            # movie list, details and moderator CRUD
│   ├── genres.py            # genre list and details with movie counts
│   └── reference.py         # create, rename and delete genres, stars, directors, certifications
├── tests/
│   ├── conftest.py          # shared fixtures (test database, auth headers)
│   ├── test_api.py          # accounts and authentication tests
│   ├── test_catalog_crud.py # moderator CRUD tests
│   ├── test_movie_catalog.py# pagination, filters, search, sorting tests
│   └── test_genre_counts.py # genres with movie counts tests
├── main.py                  # application entry point
├── models.py                # database models
├── schemas.py               # request and response schemas
├── crud.py                  # database operations
├── database.py              # database connection and session
├── dependencies.py          # current user and role checks
├── security.py              # password hashing and JWT helpers
├── email_service.py         # sending emails
├── create_admin.py          # script that creates the first admin user
├── alembic.ini              # Alembic configuration
├── pytest.ini               # pytest configuration
├── .coveragerc              # coverage configuration
├── requirements.txt         # Python dependencies
└── .env.example             # template for environment variables
```

## Getting started

### 1. Clone the repository

```bash
git clone https://github.com/DeeJee-cmd/online-cinema.git
cd online-cinema
```

### 2. Create a virtual environment and install dependencies

Windows (PowerShell):

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Linux / macOS:

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 3. Configure environment variables

Copy the template and fill in your own values:

```bash
cp .env.example .env
```

On Windows PowerShell use `Copy-Item .env.example .env`.
The `.env` file contains secrets and is never committed to git.

### 4. Apply database migrations

```bash
alembic upgrade head
```

### 5. Create the first administrator (optional)

```bash
python create_admin.py
```

### 6. Run the application

```bash
uvicorn main:app --reload
```

The API is available at <http://127.0.0.1:8000>.

## Running tests

```bash
pytest
```

Tests use an in-memory SQLite database, so they never touch
`online_cinema.db`.

Run with a coverage report:

```bash
pytest --cov=. --cov-report=term-missing
```

The `.coveragerc` file enables `concurrency = greenlet`. Without it the report
under-counts the code that runs inside async SQLAlchemy calls.

## API documentation

Interactive documentation is generated automatically:

| Page | URL |
|---|---|
| Swagger UI | <http://127.0.0.1:8000/docs> |
| ReDoc | <http://127.0.0.1:8000/redoc> |

Every endpoint has a summary, a description of its parameters and the list of
error codes it can return. The sections below describe the custom features in
more detail.

## Roles and access

Every user has one role, stored in the `role` field.

| Role | Rights |
|---|---|
| `user` | Browse the catalog and use the basic interface |
| `moderator` | Everything a user can do, plus manage movies, genres, stars, directors and certifications |
| `admin` | Everything a moderator can do, plus admin-only actions |

Reading the catalog is public. Changing it requires a moderator or an admin.

| Request | Response |
|---|---|
| No token | `401 Not authenticated` |
| Token of a regular user | `403 Access forbidden: moderators only` |
| Token of a moderator or admin | allowed |

## Authentication

Protected endpoints expect a JWT access token in the `Authorization` header.

1. Log in with `POST /login`. The body is a form
   (`application/x-www-form-urlencoded`) with `username` (the email) and
   `password`.
2. The response contains `access_token`.
3. Send it with every protected request:

```
Authorization: Bearer <access_token>
```

```bash
curl -X POST http://127.0.0.1:8000/login \
  -d "username=moderator@example.com" -d "password=StrongPass123"
```

```json
{"access_token": "eyJhbGciOi...", "token_type": "bearer"}
```

An account must be activated before it can be used: registration sends an
email with an activation token, and inactive accounts get `403`. Registration,
activation and password reset endpoints are listed under **Auth** in Swagger.

---

## Feature 1: movie catalog management

Moderators and admins manage the data of the catalog. Anyone can read it.

Branch: `feature/movie-models-moderator-crud`.

### Data model

| Entity | Fields | Rules |
|---|---|---|
| Movie | `id`, `uuid`, `name`, `year`, `time`, `imdb`, `votes`, `meta_score`, `gross`, `description`, `price`, `certification` | The combination `name` + `year` + `time` is unique |
| Genre | `id`, `name` | Name is unique |
| Star | `id`, `name` | Name is unique |
| Director | `id`, `name` | Name is unique |
| Certification | `id`, `name` | Name is unique, for example `PG-13` |

A movie has exactly one certification and any number of genres, stars and
directors.

### Endpoints

| Method | Path | Access | Description |
|---|---|---|---|
| GET | `/movies/` | public | Page of movies, see [Feature 2](#feature-2-browsing-the-catalog) |
| GET | `/movies/{movie_id}` | public | One movie with its relations |
| POST | `/movies/` | moderator | Create a movie |
| PUT | `/movies/{movie_id}` | moderator | Replace a movie completely |
| DELETE | `/movies/{movie_id}` | moderator | Delete a movie |

Genres, stars, directors and certifications use the same five operations under
`/genres/`, `/stars/`, `/directors/` and `/certifications/`:

| Method | Path | Access | Description |
|---|---|---|---|
| GET | `/genres/` | public | List all, ordered by id (genres also return `movies_count`, see [Feature 3](#feature-3-genres-with-movie-counts)) |
| GET | `/genres/{item_id}` | public | One record |
| POST | `/genres/` | moderator | Create, body `{"name": "Drama"}` |
| PUT | `/genres/{item_id}` | moderator | Rename, body `{"name": "Thriller"}` |
| DELETE | `/genres/{item_id}` | moderator | Delete |

### Movie body (POST and PUT)

`PUT` replaces the whole movie, so every field must be sent.

| Field | Type | Required | Rules |
|---|---|---|---|
| `name` | string | yes | 1 to 255 characters, spaces around are trimmed |
| `year` | integer | yes | 1888 to 2100 |
| `time` | integer | yes | duration in minutes, greater than 0 |
| `imdb` | number | yes | 0 to 10 |
| `votes` | integer | yes | 0 or more |
| `meta_score` | number | no | 0 to 100 |
| `gross` | number | no | 0 or more |
| `description` | string | yes | not empty |
| `price` | number | yes | 0 or more, at most 2 decimal places |
| `certification_id` | integer | yes | id of an existing certification |
| `genre_ids` | list of integers | no | ids of existing genres |
| `star_ids` | list of integers | no | ids of existing stars |
| `director_ids` | list of integers | no | ids of existing directors |

### Rules

- A movie with the same `name`, `year` and `time` cannot be created twice
  (`409`).
- Every id in the body must exist. Otherwise the response is `404` and the
  message names the missing records, for example `Certification not found: [999]`.
- A certification that is used by at least one movie cannot be deleted
  (`409`).
- Deleting a genre, star or director keeps the movies and only removes the link.
- `DELETE` returns `204` with an empty body.
- `price` is returned as a string (`"9.99"`) to avoid rounding errors.

### Example

Create a movie as a moderator (the certification, genre, star and director
must already exist):

```bash
curl -X POST http://127.0.0.1:8000/movies/ \
  -H "Authorization: Bearer <access_token>" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Inception",
    "year": 2010,
    "time": 148,
    "imdb": 8.8,
    "votes": 2300000,
    "meta_score": 74,
    "gross": 836.8,
    "description": "A thief who steals secrets through dreams.",
    "price": 9.99,
    "certification_id": 1,
    "genre_ids": [1],
    "star_ids": [1],
    "director_ids": [1]
  }'
```

Response `201 Created`:

```json
{
  "id": 1,
  "uuid": "f88cde90-96dc-48bd-b987-30c7816650e5",
  "name": "Inception",
  "year": 2010,
  "time": 148,
  "imdb": 8.8,
  "votes": 2300000,
  "meta_score": 74.0,
  "gross": 836.8,
  "description": "A thief who steals secrets through dreams.",
  "price": "9.99",
  "certification": {"id": 1, "name": "PG-13"},
  "genres": [{"id": 1, "name": "Sci-Fi"}],
  "stars": [{"id": 1, "name": "Leonardo DiCaprio"}],
  "directors": [{"id": 1, "name": "Christopher Nolan"}]
}
```

### Status codes

| Code | When |
|---|---|
| 201 | Created |
| 204 | Deleted |
| 401 | No token |
| 403 | The user is not a moderator or admin |
| 404 | Record not found, or an id in the body does not exist |
| 409 | Duplicate name, or the certification is used by movies |
| 422 | Invalid body, for example `imdb` above 10 or an empty name |

---

## Feature 2: browsing the catalog

`GET /movies/` returns one page of movies. It supports filters, text search
and sorting. The endpoint is public.

Branch: `feature/movie-catalog-filters`.

All parameters are optional and can be combined: a movie must match every
filter that is given.

### Pagination

| Parameter | Default | Rules |
|---|---|---|
| `page` | 1 | 1 or more |
| `per_page` | 10 | 1 to 100 |

### Filters

| Parameter | Type | Meaning |
|---|---|---|
| `year` | integer | Exact release year |
| `year_from` | integer | Released in or after this year |
| `year_to` | integer | Released in or before this year |
| `imdb_min` | number | Minimum IMDb rating |
| `imdb_max` | number | Maximum IMDb rating |
| `price_min` | number | Minimum price |
| `price_max` | number | Maximum price |
| `genre_id` | integer | Movies of this genre |
| `star_id` | integer | Movies with this star |
| `director_id` | integer | Movies of this director |
| `certification_id` | integer | Movies with this certification |

Range ends are included. A range whose lower bound is above the upper bound
returns `422`.

### Search

| Parameter | Meaning |
|---|---|
| `search` | Text to find in the title, the description, the star names or the director names. Case-insensitive. `%` and `_` are searched as normal characters. A blank value returns `422`. |

### Sorting

| Parameter | Values | Default |
|---|---|---|
| `sort_by` | `id`, `name`, `year`, `imdb`, `price`, `votes` (popularity) | `id` |
| `order` | `asc`, `desc` | `asc` |

Movies with equal values are ordered by id, so pages never overlap.

### Response

```json
{
  "items": [ { "id": 1, "name": "Inception", "...": "..." } ],
  "page": 1,
  "per_page": 5,
  "total_items": 1,
  "total_pages": 1
}
```

`total_items` counts all movies that match the filters, not only the current
page. A page beyond the last one returns an empty `items` list with status
`200`. An unknown `genre_id`, `star_id` or `director_id` also returns an empty
list.

### Examples

Sci-Fi movies released since 2000, best rated first, five per page:

```bash
curl "http://127.0.0.1:8000/movies/?genre_id=1&year_from=2000&sort_by=imdb&order=desc&page=1&per_page=5"
```

Movies with DiCaprio under 10 in price:

```bash
curl "http://127.0.0.1:8000/movies/?search=dicaprio&price_max=10"
```

The most popular movies:

```bash
curl "http://127.0.0.1:8000/movies/?sort_by=votes&order=desc"
```

### Status codes

| Code | When |
|---|---|
| 200 | Always for a valid request, even when nothing matches |
| 422 | Invalid parameter: `page=0`, `per_page=101`, `imdb_max=11`, `sort_by=color`, a reversed range, a blank `search` |

### Known limitation

SQLite compares case-insensitively only for Latin letters, so a search for
Cyrillic text must match the case exactly. Search for English titles is not
affected.

---

## Feature 3: genres with movie counts

The genre list shows how many movies each genre has. Following a genre to its
movies is done with the catalog filter from Feature 2.

Branch: `feature/genres-with-counts`.

### Endpoints

| Method | Path | Access | Description |
|---|---|---|---|
| GET | `/genres/` | public | All genres with `movies_count` |
| GET | `/genres/{item_id}` | public | One genre with `movies_count` |

Creating, renaming and deleting genres is described in
[Feature 1](#feature-1-movie-catalog-management). Those responses contain only
`id` and `name`.

### Parameters of `GET /genres/`

All parameters are optional.

| Parameter | Values | Default | Meaning |
|---|---|---|---|
| `sort_by` | `id`, `name`, `movies_count` | `id` | Field to sort by. Sorting by `name` ignores case. |
| `order` | `asc`, `desc` | `asc` | Sort direction |
| `min_movies` | integer, 0 or more | `0` | Hide genres with fewer movies. `1` hides empty genres. |

Genres with equal values are ordered by id.

### Response

```json
[
  {"id": 1, "name": "Drama", "movies_count": 3},
  {"id": 2, "name": "Sci-Fi", "movies_count": 2},
  {"id": 3, "name": "Comedy", "movies_count": 1},
  {"id": 4, "name": "Western", "movies_count": 0}
]
```

### Rules

- A genre without movies is listed with `movies_count` 0 (use `min_movies=1`
  to hide it).
- A movie with several genres is counted once in each of them.
- The count always reflects the current data: it changes when a movie is
  created, deleted, or when its genres are replaced with `PUT /movies/{id}`.
- To show the movies of a genre, call `GET /movies/?genre_id=<id>`. Its
  `total_items` equals the `movies_count` of that genre.

### Examples

The most popular genres first:

```bash
curl "http://127.0.0.1:8000/genres/?sort_by=movies_count&order=desc"
```

Only genres that have movies, sorted by name:

```bash
curl "http://127.0.0.1:8000/genres/?min_movies=1&sort_by=name"
```

One genre:

```bash
curl http://127.0.0.1:8000/genres/2
```

```json
{"id": 2, "name": "Sci-Fi", "movies_count": 2}
```

### Status codes

| Code | When |
|---|---|
| 200 | Valid request |
| 404 | `GET /genres/{item_id}` for a genre that does not exist |
| 422 | Invalid parameter: `sort_by=color`, `order=sideways`, `min_movies=-1` |

---

## Feature 4: favorites

Authenticated users can add movies to their favorites and browse them.

Branch: `feature/favorites`.

### Endpoints

| Method | Path | Access | Description |
|---|---|---|---|
| POST | `/favorites/{movie_id}` | authenticated | Add movie to favorites |
| DELETE | `/favorites/{movie_id}` | authenticated | Remove movie from favorites |
| GET | `/favorites/` | authenticated | List user's favorites |

### Rules

- Each user has their own favorites list, isolated from other users.
- Adding a movie that's already in favorites succeeds (idempotent).
- Removing a movie that's not in favorites succeeds (idempotent).
- Favorites are ordered by when they were added, newest first.
- When a movie is deleted, it's automatically removed from all users' favorites
  (CASCADE).
- The response includes the full movie details (name, year, genres, etc.).

### Examples

Add a movie to favorites:

```bash
curl -X POST http://127.0.0.1:8000/favorites/1 \
  -H "Authorization: Bearer <access_token>"
```

Response `200 OK`:

```json
{"message": "Movie added to favorites"}
```

List favorites:

```bash
curl http://127.0.0.1:8000/favorites/ \
  -H "Authorization: Bearer <access_token>"
```

Response:

```json
[
  {
    "id": 2,
    "movie_id": 5,
    "added_at": "2026-12-09T13:30:00Z",
    "movie": {
      "id": 5,
      "uuid": "...",
      "name": "Inception",
      "year": 2010,
      "time": 148,
      "imdb": 8.8,
      "votes": 2300000,
      "meta_score": 74.0,
      "gross": 836.8,
      "description": "A thief who steals secrets through dreams.",
      "price": "9.99",
      "certification": {"id": 1, "name": "PG-13"},
      "genres": [{"id": 1, "name": "Sci-Fi"}],
      "stars": [{"id": 1, "name": "Leonardo DiCaprio"}],
      "directors": [{"id": 1, "name": "Christopher Nolan"}]
    }
  }
]
```

Remove from favorites:

```bash
curl -X DELETE http://127.0.0.1:8000/favorites/1 \
  -H "Authorization: Bearer <access_token>"
```

Response: `204 No Content`

### Status codes

| Code | When |
|---|---|
| 200 | Added to favorites |
| 204 | Removed from favorites |
| 401 | No token |
| 404 | `POST /favorites/{movie_id}` when movie does not exist |

---

## Error format

All errors use the same JSON shape.

```json
{"detail": "A movie with this name, year and time already exists."}
```

Validation errors (`422`) contain a list that points to the invalid parameter:

```json
{
  "detail": [
    {
      "type": "value_error",
      "loc": ["query"],
      "msg": "Value error, year_from must not be greater than year_to"
    }
  ]
}
```

## Roadmap

Each feature has its own branch, tests and documentation.

| # | Feature | Branch | Status |
|---|---|---|---|
| 1 | Movie models and moderator CRUD | `feature/movie-models-moderator-crud` | done |
| 2 | Catalog: pagination, filters, sorting, search | `feature/movie-catalog-filters` | done |
| 3 | Genres with movie counts | `feature/genres-with-counts` | done |
| 4 | Favorites | `feature/favorites` | done |
| 5 | Likes, dislikes and 10-point ratings | `feature/movie-likes-ratings` | planned |
| 6 | Comments, replies and notifications | `feature/movie-comments` | planned |
| 7 | Shopping cart | `feature/shopping-cart` | planned |
| 8 | Orders | `feature/orders` | planned |

## Git workflow

- `main` always contains working code.
- One branch per feature, named `feature/<short-description>`.
- Small, frequent commits with a clear prefix:
  `feat:`, `fix:`, `test:`, `docs:`, `chore:`, `refactor:`.
- Every feature is merged into `main` through a pull request.

Examples:

```
feat: add movie and genre models
test: cover duplicate cart item
docs: describe catalog filter parameters
```
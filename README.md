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
11. [Feature 4: favorites](#feature-4-favorites)
12. [Feature 5: likes, dislikes and ratings](#feature-5-likes-dislikes-and-ratings)
13. [Error format](#error-format)
14. [Roadmap](#roadmap)
15. [Git workflow](#git-workflow)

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
│   ├── favorites.py         # add, remove and list favorite movies
│   ├── feedback.py          # likes, dislikes and ratings of movies
│   └── reference.py         # create, rename and delete genres, stars, directors, certifications
├── tests/
│   ├── conftest.py          # shared fixtures (test database, auth headers)
│   ├── test_api.py          # accounts and authentication tests
│   ├── test_catalog_crud.py # moderator CRUD tests
│   ├── test_movie_catalog.py# pagination, filters, search, sorting tests
│   ├── test_genre_counts.py # genres with movie counts tests
│   ├── test_favorites.py    # favorites tests
│   └── test_feedback.py     # likes, dislikes and ratings tests
├── main.py                  # application entry point
├── models.py                # database models
├── schemas.py               # request and response schemas
├── crud.py                  # database operations
├── config.py                # loads .env, database URL
├── database.py              # database connection and session
├── dependencies.py          # current user and role checks
├── security.py              # password hashing and JWT helpers
├── email_service.py         # sending emails
├── create_admin.py          # script that creates the first admin user
├── alembic.ini              # Alembic configuration
├── pytest.ini               # pytest configuration
├── .coveragerc              # coverage configuration
├── .flake8                  # flake8 configuration
├── requirements.txt         # runtime dependencies
├── requirements-dev.txt     # test and lint tools (includes requirements.txt)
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
pip install -r requirements-dev.txt
```

Linux / macOS:

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements-dev.txt
```

`requirements.txt` holds only what the application needs to run.
`requirements-dev.txt` adds pytest, pytest-cov and flake8; use it for
development. On a server install just `pip install -r requirements.txt`.

### 3. Configure environment variables

Copy the template and fill in your own values:

```bash
cp .env.example .env
```

On Windows PowerShell use `Copy-Item .env.example .env`.
The `.env` file contains secrets and is never committed to git.

`config.py` is the only place that reads environment variables. It loads
`.env` with python-dotenv and the other modules import their settings from
it, so `.env` is always loaded before a value is used.

| Variable | Required | Meaning |
|---|---|---|
| `SECRET_KEY` | yes | Signs the JWT tokens, at least 32 characters |
| `DATABASE_URL` | no | Async SQLAlchemy URL, default is the local SQLite file |
| `APP_URL` | no | Public address used in e-mail links |
| `EMAIL_FROM` | no | Sender of e-mails |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD` | no | Mail server. Without `SMTP_HOST` e-mails are only logged |

The application refuses to start when `SECRET_KEY` is missing, too short or
still has the placeholder from `.env.example`. Generate a key with:

```bash
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

### 4. Apply database migrations

```bash
alembic upgrade head
```

### 5. Create the first administrator (optional)

```bash
python create_admin.py admin@example.com StrongPassword123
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
`online_cinema.db`. `pytest.ini` gives them their own `SECRET_KEY` (through the
pytest-env plugin), so they do not need a `.env` file.

Run with a coverage report:

```bash
pytest --cov=. --cov-report=term-missing
```

Check the code style:

```bash
.flake8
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

A user keeps a personal list of favorite movies. The list supports the same
pagination, filters, search and sorting as the catalog.

Branch: `feature/favorites`.

### Endpoints

All endpoints require a token and work for every role.

| Method | Path | Description |
|---|---|---|
| GET | `/favorites/` | Page of my favorite movies |
| POST | `/favorites/{movie_id}` | Add a movie to my favorites |
| DELETE | `/favorites/{movie_id}` | Remove a movie from my favorites |

### Rules

- Every user sees and changes only their own favorites. Two users can have the
  same movie in their lists.
- Adding a movie that is already a favorite returns `409`.
- Adding a movie that does not exist returns `404`.
- Removing a movie that is not a favorite returns `404`. The movie itself is
  never deleted by this call.
- When a moderator deletes a movie from the catalog, it disappears from every
  user's favorites.

### Add a movie

```bash
curl -X POST http://127.0.0.1:8000/favorites/1 \
  -H "Authorization: Bearer <access_token>"
```

Response `201 Created`: the movie, in the same format as the catalog, plus
`added_at` (UTC):

```json
{
  "id": 1,
  "uuid": "f88cde90-96dc-48bd-b987-30c7816650e5",
  "name": "Inception",
  "year": 2010,
  "price": "9.99",
  "certification": {"id": 1, "name": "PG-13"},
  "genres": [{"id": 1, "name": "Sci-Fi"}],
  "stars": [{"id": 1, "name": "Leonardo DiCaprio"}],
  "directors": [{"id": 1, "name": "Christopher Nolan"}],
  "added_at": "2026-12-10T12:30:15.482913"
}
```

(The example is shortened: the response contains every field of the movie.)

### List favorites

`GET /favorites/` accepts **all the parameters of `GET /movies/`**, see
[Feature 2](#feature-2-browsing-the-catalog): `page`, `per_page`, `year`,
`year_from`, `year_to`, `imdb_min`, `imdb_max`, `price_min`, `price_max`,
`genre_id`, `star_id`, `director_id`, `certification_id`, `search`, `sort_by`
and `order`. The filters apply only to the user's favorites, and
`total_items` counts only the matching favorites.

Sorting has one extra option:

| Parameter | Values | Default |
|---|---|---|
| `sort_by` | `added_at`, `id`, `name`, `year`, `imdb`, `price`, `votes` | `added_at` |
| `order` | `asc`, `desc` | `desc` for `added_at`, `asc` for every other field |

So without parameters the newest favorite comes first. Each item has the
`added_at` field.

The response has the same shape as the catalog:

```json
{
  "items": [ { "id": 1, "name": "Inception", "added_at": "...", "...": "..." } ],
  "page": 1,
  "per_page": 10,
  "total_items": 1,
  "total_pages": 1
}
```

Examples:

```bash
# my favorites, newest first
curl http://127.0.0.1:8000/favorites/ -H "Authorization: Bearer <access_token>"

# my Sci-Fi favorites released since 2000, best rated first
curl "http://127.0.0.1:8000/favorites/?genre_id=1&year_from=2000&sort_by=imdb&order=desc" \
  -H "Authorization: Bearer <access_token>"

# search inside my favorites
curl "http://127.0.0.1:8000/favorites/?search=dicaprio" \
  -H "Authorization: Bearer <access_token>"
```

### Remove a movie

```bash
curl -X DELETE http://127.0.0.1:8000/favorites/1 \
  -H "Authorization: Bearer <access_token>"
```

Response `204 No Content`.

### Status codes

| Code | When |
|---|---|
| 200 | List returned |
| 201 | Movie added |
| 204 | Movie removed |
| 401 | No token |
| 403 | The account is not activated |
| 404 | The movie does not exist (add) or is not a favorite (remove) |
| 409 | The movie is already a favorite |
| 422 | Invalid parameter, for example `page=0` or a reversed range |

---

## Feature 5: likes, dislikes and ratings

Users react to a movie with a like or a dislike and rate it from 1 to 10.
Anyone can see the totals.

Branch: `feature/movie-likes-ratings`.

### Endpoints

| Method | Path | Access | Description |
|---|---|---|---|
| GET | `/movies/{movie_id}/feedback` | public | Likes, dislikes and average rating |
| GET | `/movies/{movie_id}/feedback/me` | token | My reaction and my rating |
| PUT | `/movies/{movie_id}/reaction` | token | Like or dislike the movie |
| DELETE | `/movies/{movie_id}/reaction` | token | Remove my like or dislike |
| PUT | `/movies/{movie_id}/rating` | token | Rate the movie from 1 to 10 |
| DELETE | `/movies/{movie_id}/rating` | token | Remove my rating |

All users with an activated account can react and rate, whatever their role.

### Rules

- A user has **one reaction** per movie. Sending `dislike` after `like`
  replaces the like, and sending the same reaction again changes nothing.
- A user has **one rating** per movie. Sending a new score replaces the old
  one, so the average is never counted twice for the same user.
- The score is a whole number from 1 to 10. Values such as `0`, `11` or `7.5`
  return `422`. The database also enforces the range.
- A reaction and a rating are independent: removing one does not touch the
  other.
- `average_rating` is rounded to 2 decimals and is `null` when nobody rated
  the movie.
- Deleting a movie deletes its reactions and ratings.
- `PUT` returns the updated statistics, so a client can refresh the numbers
  without another request.

### Like or dislike a movie

```bash
curl -X PUT http://127.0.0.1:8000/movies/1/reaction \
  -H "Authorization: Bearer <access_token>" \
  -H "Content-Type: application/json" \
  -d '{"reaction": "like"}'
```

`reaction` is `like` or `dislike`. Response `200 OK`:

```json
{
  "movie_id": 1,
  "likes": 1,
  "dislikes": 0,
  "ratings_count": 0,
  "average_rating": null
}
```

### Rate a movie

```bash
curl -X PUT http://127.0.0.1:8000/movies/1/rating \
  -H "Authorization: Bearer <access_token>" \
  -H "Content-Type: application/json" \
  -d '{"score": 8}'
```

Response `200 OK`:

```json
{
  "movie_id": 1,
  "likes": 1,
  "dislikes": 0,
  "ratings_count": 1,
  "average_rating": 8.0
}
```

### Read the totals and my own feedback

```bash
curl http://127.0.0.1:8000/movies/1/feedback

curl http://127.0.0.1:8000/movies/1/feedback/me \
  -H "Authorization: Bearer <access_token>"
```

```json
{"movie_id": 1, "reaction": "like", "score": 8}
```

`reaction` and `score` are `null` when the user has not set them.

### Remove

```bash
curl -X DELETE http://127.0.0.1:8000/movies/1/reaction -H "Authorization: Bearer <access_token>"
curl -X DELETE http://127.0.0.1:8000/movies/1/rating   -H "Authorization: Bearer <access_token>"
```

Response `204 No Content`.

### Status codes

| Code | When |
|---|---|
| 200 | Reaction or rating saved, statistics returned |
| 204 | Reaction or rating removed |
| 401 | No token (except the public statistics) |
| 403 | The account is not activated |
| 404 | The movie does not exist, or there is nothing to remove |
| 422 | Invalid body: `reaction` is not `like` or `dislike`, `score` is not a whole number from 1 to 10 |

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
| 5 | Likes, dislikes and 10-point ratings | `feature/movie-likes-ratings` | done |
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

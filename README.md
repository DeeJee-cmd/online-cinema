# Online Cinema

A backend for an online cinema platform: users register, browse a movie catalog,
rate and comment on movies, and buy access to them through a cart and orders.

The project is built step by step. Every feature lives in its own branch,
is covered by tests and documented in Swagger and in this README.

> **Status:** work in progress. See the [Roadmap](#roadmap) for what is done.

---

## Table of contents

1. [Tech stack](#tech-stack)
2. [Project structure](#project-structure)
3. [Getting started](#getting-started)
4. [Running tests](#running-tests)
5. [API documentation](#api-documentation)
6. [Roadmap](#roadmap)
7. [Git workflow](#git-workflow)

---

## Tech stack

| Area | Tool |
|---|---|
| Language | Python 3 |
| Web framework | FastAPI (Swagger UI is generated automatically) |
| Database | SQLite (`online_cinema.db`) |
| Migrations | Alembic |
| Authentication | JWT access and refresh tokens |
| Email | `email_service.py` (activation and password reset messages) |
| Tests | pytest, pytest-cov |

## Project structure

```
online-cinema/
├── alembic/             # database migrations
├── routers/             # API endpoints grouped by feature
├── tests/               # automated tests
├── main.py              # application entry point
├── models.py            # database models
├── schemas.py           # request and response schemas
├── crud.py              # database operations
├── database.py          # database connection and session
├── dependencies.py      # shared dependencies (current user, roles)
├── security.py          # password hashing and JWT helpers
├── email_service.py     # sending emails
├── create_admin.py      # script that creates the first admin user
├── alembic.ini          # Alembic configuration
├── pytest.ini           # pytest configuration
├── requirements.txt     # Python dependencies
└── .env.example         # template for environment variables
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

Run with a coverage report:

```bash
pytest --cov=. --cov-report=term-missing
```

## API documentation

Interactive documentation is generated automatically:

| Page | URL |
|---|---|
| Swagger UI | <http://127.0.0.1:8000/docs> |
| ReDoc | <http://127.0.0.1:8000/redoc> |

Every custom endpoint also has its own description in the sections below
(what it does, which parameters it accepts, and example requests).

### Authentication (implemented)

> Fill in after reviewing the existing routers: registration, account
> activation, login, token refresh, logout, password reset.

### Features added in this project

Each feature section follows the same template:

```
#### <Feature name>

| Method | Path | Access | Description |
|---|---|---|---|
| GET | /example | public | What the endpoint does |

**Parameters:** name, type, required or optional, meaning.
**Example request / response:** short JSON examples.
**Errors:** status codes and when they are returned.
```

## Roadmap

The selected features (draft, to be confirmed). Each one gets its own branch,
tests and documentation.

| # | Feature | Branch | Status |
|---|---|---|---|
| 1 | Movie models and moderator CRUD | `feature/movie-models-moderator-crud` | planned |
| 2 | Catalog: pagination, filters, sorting, search | `feature/movie-catalog-filters` | planned |
| 3 | Genres with movie counts | `feature/genres-with-counts` | planned |
| 4 | Favorites | `feature/favorites` | planned |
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

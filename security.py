from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    StringConstraints,
    model_validator,
)

Name = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=255),
]


class NameCreate(BaseModel):
    """Body for genres, stars, directors and certifications."""

    name: Name = Field(description="Unique name, e.g. 'Drama' or 'PG-13'.")


class NameRead(NameCreate):
    id: int

    model_config = ConfigDict(from_attributes=True)


class GenreRead(NameRead):
    movies_count: int = Field(description="Number of movies in this genre.")


class GenreListQuery(BaseModel):
    """Query parameters of GET /genres/."""

    sort_by: Literal["id", "name", "movies_count"] = Field(
        default="id", description="Field to sort by."
    )
    order: Literal["asc", "desc"] = Field(
        default="asc", description="Sort direction."
    )
    min_movies: int = Field(
        default=0,
        ge=0,
        description="Hide genres that have fewer movies. "
                    "Use 1 to hide empty genres.",
    )


class MovieBase(BaseModel):
    name: Name = Field(description="Movie title.")
    year: int = Field(ge=1888, le=2100, description="Release year.")
    time: int = Field(gt=0, description="Duration in minutes.")
    imdb: float = Field(ge=0, le=10, description="IMDb rating from 0 to 10.")
    votes: int = Field(ge=0, description="Number of IMDb votes.")
    meta_score: float | None = Field(
        default=None, ge=0, le=100, description="Metascore from 0 to 100."
    )
    gross: float | None = Field(
        default=None, ge=0, description="Gross revenue."
    )
    description: str = Field(min_length=1, description="Short synopsis.")
    price: Decimal = Field(
        ge=0, max_digits=10, decimal_places=2, description="Price of access."
    )
    certification_id: int = Field(
        description="Id of an existing certification."
    )
    genre_ids: list[int] = Field(
        default_factory=list, description="Ids of existing genres."
    )
    star_ids: list[int] = Field(
        default_factory=list, description="Ids of existing stars."
    )
    director_ids: list[int] = Field(
        default_factory=list, description="Ids of existing directors."
    )


class MovieCreate(MovieBase):
    pass


class MovieUpdate(MovieBase):
    """Full replacement: every field must be sent."""


class MovieRead(BaseModel):
    id: int
    uuid: str
    name: str
    year: int
    time: int
    imdb: float
    votes: int
    meta_score: float | None
    gross: float | None
    description: str
    price: Decimal
    certification: NameRead
    genres: list[NameRead]
    stars: list[NameRead]
    directors: list[NameRead]

    model_config = ConfigDict(from_attributes=True)


class MovieFilters(BaseModel):
    """Query parameters of GET /movies/."""

    page: int = Field(default=1, ge=1, description="Page number, from 1.")
    per_page: int = Field(
        default=10, ge=1, le=100, description="Items per page, 1 to 100."
    )

    year: int | None = Field(
        default=None, ge=1888, le=2100, description="Exact release year."
    )
    year_from: int | None = Field(
        default=None, ge=1888, le=2100, description="Released in or after."
    )
    year_to: int | None = Field(
        default=None, ge=1888, le=2100, description="Released in or before."
    )
    imdb_min: float | None = Field(
        default=None, ge=0, le=10, description="Minimum IMDb rating."
    )
    imdb_max: float | None = Field(
        default=None, ge=0, le=10, description="Maximum IMDb rating."
    )
    price_min: Decimal | None = Field(
        default=None, ge=0, description="Minimum price."
    )
    price_max: Decimal | None = Field(
        default=None, ge=0, description="Maximum price."
    )

    genre_id: int | None = Field(default=None, description="Genre id.")
    star_id: int | None = Field(default=None, description="Star id.")
    director_id: int | None = Field(default=None, description="Director id.")
    certification_id: int | None = Field(
        default=None, description="Certification id."
    )

    search: Annotated[
                str,
                StringConstraints(strip_whitespace=True, min_length=1, max_length=100),
            ] | None = Field(
        default=None,
        description="Text to find in the title, description, star names "
                    "or director names. Case-insensitive.",
    )

    sort_by: Literal["id", "name", "year", "imdb", "price", "votes"] = Field(
        default="id",
        description="Field to sort by. `votes` is the popularity.",
    )
    order: Literal["asc", "desc"] = Field(
        default="asc", description="Sort direction."
    )

    @model_validator(mode="after")
    def check_ranges(self) -> "MovieFilters":
        pairs = (
            ("year_from", "year_to"),
            ("imdb_min", "imdb_max"),
            ("price_min", "price_max"),
        )
        for low, high in pairs:
            low_value = getattr(self, low)
            high_value = getattr(self, high)
            if (
                    low_value is not None
                    and high_value is not None
                    and low_value > high_value
            ):
                raise ValueError(f"{low} must not be greater than {high}")
        return self


class MoviePage(BaseModel):
    items: list[MovieRead]
    page: int
    per_page: int
    total_items: int
    total_pages: int


class FavoriteFilters(MovieFilters):
    """Query parameters of GET /favorites/.

    The same filters, search and sorting as the catalog, plus sorting by the
    time a movie was added to the favorites (newest first by default).
    """

    sort_by: Literal[
        "added_at", "id", "name", "year", "imdb", "price", "votes"
    ] = Field(
        default="added_at",
        description="Field to sort by. `added_at` is the time the movie "
                    "was added to the favorites.",
    )
    order: Literal["asc", "desc"] | None = Field(
        default=None,
        description="Sort direction. When omitted: `desc` for `added_at` "
                    "(newest first) and `asc` for every other field.",
    )


class FavoriteMovieRead(MovieRead):
    added_at: datetime = Field(
        description="When the movie was added to the favorites (UTC)."
    )


class FavoritePage(BaseModel):
    items: list[FavoriteMovieRead]
    page: int
    per_page: int
    total_items: int
    total_pages: int


class ReactionBody(BaseModel):
    reaction: Literal["like", "dislike"] = Field(
        description="`like` or `dislike`."
    )


class RatingBody(BaseModel):
    score: int = Field(ge=1, le=10, description="Whole number from 1 to 10.")


class FeedbackStats(BaseModel):
    movie_id: int
    likes: int = Field(description="Number of likes.")
    dislikes: int = Field(description="Number of dislikes.")
    ratings_count: int = Field(description="Number of users who rated.")
    average_rating: float | None = Field(
        description="Average score rounded to 2 decimals, "
                    "or null when nobody rated the movie."
    )


class MyFeedback(BaseModel):
    movie_id: int
    reaction: Literal["like", "dislike"] | None = Field(
        description="My reaction, or null."
    )
    score: int | None = Field(description="My rating, or null.")


class UserBase(BaseModel):
    email: EmailStr


class UserCreate(UserBase):
    password: str = Field(min_length=8, max_length=72)


class UserRead(UserBase):
    id: int
    role: str
    is_active: bool

    model_config = ConfigDict(from_attributes=True)


class Token(BaseModel):
    access_token: str
    token_type: str


class ActivationRequest(BaseModel):
    email: EmailStr
    token: str


class PasswordResetRequest(BaseModel):
    email: EmailStr


class PasswordResetComplete(BaseModel):
    email: EmailStr
    token: str
    password: str = Field(min_length=8, max_length=72)


class Message(BaseModel):
    message: str

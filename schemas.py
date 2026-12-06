from decimal import Decimal
from typing import Annotated

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    StringConstraints,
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
    certification_id: int = Field(description="Id of an existing certification.")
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

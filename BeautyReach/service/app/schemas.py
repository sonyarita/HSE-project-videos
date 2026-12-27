import re
from datetime import UTC, datetime

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, SecretStr, field_validator


class Video(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=100, examples=["My everyday makeup routine"])
    duration_s: int = Field(strict=True, ge=1, le=3600, examples=[180])
    published_at: AwareDatetime = Field(
        description="Дата и время публикации в формате ISO 8601 с часовым поясом",
        examples=["2026-12-19T15:00:00+03:00"],
    )

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str) -> str:
        if not value.strip() or "\x00" in value:
            raise ValueError("Укажите заголовок без нулевых символов")
        return value

    @field_validator("published_at", mode="before")
    @classmethod
    def validate_time_format(cls, value):
        if isinstance(value, datetime):
            return value
        # Pydantic может принять числовую строку за Unix-время.
        if not isinstance(value, str) or not re.match(r"^\d{4}-\d{2}-\d{2}[Tt ]", value):
            raise ValueError("Укажите дату и время с часовым поясом")
        return value

    @field_validator("published_at")
    @classmethod
    def as_utc(cls, value: datetime) -> datetime:
        try:
            return value.astimezone(UTC)
        except OverflowError as error:
            raise ValueError("Время выходит за допустимые границы UTC") from error


class Result(BaseModel):
    id: int
    predicted_views_d7: int = Field(ge=0, description="Прогноз просмотров через 7 дней")
    model_version: str


class Record(Result):
    title: str
    duration_s: int
    published_at: datetime
    created_at: datetime


class History(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[Record]


class Login(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str = Field(examples=["admin"])
    password: SecretStr


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


class Info(BaseModel):
    description: str
    model_version: str
    model: str
    horizon_days: int


class Health(BaseModel):
    status: str


class Deleted(BaseModel):
    deleted: int


class Error(BaseModel):
    detail: str

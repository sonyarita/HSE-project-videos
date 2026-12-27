import os
from datetime import datetime

from sqlalchemy import URL, BigInteger, DateTime, String, create_engine, func
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column


url = URL.create(
    "postgresql+psycopg", username="beautyreach", password=os.environ["POSTGRES_PASSWORD"],
    host="db", database="beautyreach",
)
engine = create_engine(url, pool_pre_ping=True, connect_args={"connect_timeout": 3})


class Base(DeclarativeBase):
    pass


class Prediction(Base):
    __tablename__ = "predictions"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(100))
    duration_s: Mapped[int]
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    predicted_views_d7: Mapped[int] = mapped_column(BigInteger)
    model_version: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


def get_db():
    with Session(engine, expire_on_commit=False) as session:
        yield session

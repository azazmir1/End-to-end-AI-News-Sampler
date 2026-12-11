"""Connects to the Postgres container, using the settings in .env."""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL, create_engine
from sqlalchemy.orm import sessionmaker

ENV_FILE = Path(__file__).parents[3] / ".env"


class DatabaseSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, env_prefix="POSTGRES_", extra="ignore")

    user: str
    password: str
    db: str
    port: int = 5432


settings = DatabaseSettings()
engine = create_engine(
    URL.create(
        "postgresql+psycopg",
        username=settings.user,
        password=settings.password,
        host="127.0.0.1",
        port=settings.port,
        database=settings.db,
    )
)
SessionLocal = sessionmaker(engine)

"""Connects to the Postgres database in DATABASE_URL: the local container, or Neon for the daily run."""

from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import create_engine, make_url
from sqlalchemy.orm import sessionmaker

from ai_news_aggregator_copy.config import ENV_FILE


class DatabaseSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore")

    database_url: str


engine = create_engine(
    make_url(DatabaseSettings().database_url).set(drivername="postgresql+psycopg"),
    pool_pre_ping=True,  # reconnects if the database closed the connection, which Neon does when idle
)
SessionLocal = sessionmaker(engine)

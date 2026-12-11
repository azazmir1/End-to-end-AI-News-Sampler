"""Creates any tables that don't exist yet. Safe to run again: existing tables are left alone."""

from ai_news_aggregator_copy.db.connection import engine
from ai_news_aggregator_copy.db.models import Base

if __name__ == "__main__":
    Base.metadata.create_all(engine)
    print("Tables ready:", ", ".join(Base.metadata.tables))

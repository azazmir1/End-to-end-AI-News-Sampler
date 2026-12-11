"""Reads and writes the database, so the rest of the app doesn't need any SQL.

    with SessionLocal.begin() as session:  # saves at the end, or undoes everything on an error
        videos = Repository(session).get_all(YouTubeVideoRow)
"""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from ai_news_aggregator_copy.db.models import (
    AnthropicArticleRow,
    Base,
    OpenAIArticleRow,
    YouTubeVideoRow,
)
from ai_news_aggregator_copy.services.anthropic_news import AnthropicArticle
from ai_news_aggregator_copy.services.openai_news import OpenAIArticle
from ai_news_aggregator_copy.services.youtube import ChannelVideo


class Repository:
    def __init__(self, session: Session) -> None:
        self.session = session

    # Create: each returns how many were new. Ones already saved are skipped.

    def add_videos(self, videos: list[ChannelVideo]) -> int:
        rows = [
            video.model_dump() | {"transcript": video.transcript.text if video.transcript else None}
            for video in videos
        ]
        return self._add(YouTubeVideoRow, rows)

    def add_openai_articles(self, articles: list[OpenAIArticle]) -> int:
        return self._add(OpenAIArticleRow, [article.model_dump() for article in articles])

    def add_anthropic_articles(self, articles: list[AnthropicArticle]) -> int:
        return self._add(AnthropicArticleRow, [article.model_dump() for article in articles])

    # Read, update and delete work on any table. The key is a video ID or an article URL.

    def get[Row: Base](self, table: type[Row], key: str) -> Row | None:
        return self.session.get(table, key)

    def get_all[Row: Base](self, table: type[Row], limit: int = 100) -> list[Row]:
        """The newest rows first."""
        return list(self.session.scalars(select(table).order_by(table.published_at.desc()).limit(limit)))

    def get_videos_without_transcript(self, days: int = 7) -> list[str]:
        """IDs of videos from the last `days` that still need a transcript, newest first."""
        return list(
            self.session.scalars(
                select(YouTubeVideoRow.video_id)
                .where(YouTubeVideoRow.transcript.is_(None))
                .where(YouTubeVideoRow.published_at >= datetime.now(UTC) - timedelta(days=days))
                .order_by(YouTubeVideoRow.published_at.desc())
            )
        )

    def get_articles_without_markdown(self) -> list[str]:
        """URLs of Anthropic articles that still need their page text, newest first."""
        return list(
            self.session.scalars(
                select(AnthropicArticleRow.url)
                .where(AnthropicArticleRow.markdown.is_(None))
                .order_by(AnthropicArticleRow.published_at.desc())
            )
        )

    def update(self, table: type[Base], key: str, **values) -> None:
        row = self.session.get_one(table, key)
        for column, value in values.items():
            setattr(row, column, value)

    def delete(self, table: type[Base], key: str) -> None:
        self.session.delete(self.session.get_one(table, key))

    def _add(self, table: type[Base], rows: list[dict]) -> int:
        if not rows:
            return 0
        statement = insert(table).values(rows).on_conflict_do_nothing().returning(table.title)
        return len(self.session.execute(statement).all())

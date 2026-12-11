"""Reads and writes the database, so the rest of the app doesn't need any SQL.

    with SessionLocal.begin() as session:  # saves at the end, or undoes everything on an error
        videos = Repository(session).get_all(YouTubeVideoRow)
"""

from datetime import UTC, datetime, timedelta

from sqlalchemy import exists, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from ai_news_aggregator_copy.agents.digest_agent import Digest
from ai_news_aggregator_copy.db.models import (
    AnthropicArticleRow,
    ArticleColumns,
    Base,
    DigestRow,
    OpenAIArticleRow,
    YouTubeVideoRow,
)
from ai_news_aggregator_copy.services.anthropic_news import AnthropicArticle
from ai_news_aggregator_copy.services.openai_news import OpenAIArticle
from ai_news_aggregator_copy.services.youtube import ChannelVideo

type Item = YouTubeVideoRow | OpenAIArticleRow | AnthropicArticleRow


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

    def add_digest(self, item: Item, digest: Digest) -> None:
        match item:
            case YouTubeVideoRow():
                link = {"youtube_video_id": item.video_id}
            case OpenAIArticleRow():
                link = {"openai_article_url": item.url}
            case AnthropicArticleRow():
                link = {"anthropic_article_url": item.url}
        self.session.add(
            DigestRow(
                **link, url=item.url, title=digest.title, summary=digest.summary, created_at=item.published_at
            )
        )

    # Read, update and delete work on any table. The key is a video ID or an article URL.

    def get[Row: Base](self, table: type[Row], key: str) -> Row | None:
        return self.session.get(table, key)

    def get_all[Row: Base](self, table: type[Row], limit: int = 100) -> list[Row]:
        """The newest rows first."""
        return list(self.session.scalars(select(table).order_by(table.published_at.desc()).limit(limit)))

    def get_videos_without_transcript(self) -> list[str]:
        """IDs of videos that still need a transcript, newest first. Skips ones marked unavailable."""
        return list(
            self.session.scalars(
                select(YouTubeVideoRow.video_id)
                .where(YouTubeVideoRow.transcript.is_(None))
                .where(YouTubeVideoRow.transcript_unavailable.is_(False))
                .order_by(YouTubeVideoRow.published_at.desc())
            )
        )

    def get_articles_without_markdown(self, table: type[ArticleColumns]) -> list[str]:
        """URLs of a table's articles that still need their page text, newest first."""
        return list(
            self.session.scalars(
                select(table.url).where(table.markdown.is_(None)).order_by(table.published_at.desc())
            )
        )

    def get_items_without_digest(self) -> list[Item]:
        """Articles and videos from every source that are ready for a digest but don't have one.

        Ready means we have the full text, or know that the video has no transcript. After a day
        we stop waiting for the text, and the digest is written from the description.
        """
        a_day_ago = datetime.now(UTC) - timedelta(days=1)
        videos = select(YouTubeVideoRow).where(
            or_(
                YouTubeVideoRow.transcript.is_not(None),
                YouTubeVideoRow.transcript_unavailable,
                YouTubeVideoRow.published_at < a_day_ago,
            ),
            ~exists().where(DigestRow.youtube_video_id == YouTubeVideoRow.video_id),
        )
        openai = select(OpenAIArticleRow).where(
            or_(OpenAIArticleRow.markdown.is_not(None), OpenAIArticleRow.published_at < a_day_ago),
            ~exists().where(DigestRow.openai_article_url == OpenAIArticleRow.url),
        )
        anthropic = select(AnthropicArticleRow).where(
            or_(AnthropicArticleRow.markdown.is_not(None), AnthropicArticleRow.published_at < a_day_ago),
            ~exists().where(DigestRow.anthropic_article_url == AnthropicArticleRow.url),
        )
        return [item for query in (videos, openai, anthropic) for item in self.session.scalars(query)]

    def get_unsent_digests(self) -> list[DigestRow]:
        """Digests that haven't been in an email yet, newest first."""
        return list(
            self.session.scalars(
                select(DigestRow).where(DigestRow.emailed_at.is_(None)).order_by(DigestRow.created_at.desc())
            )
        )

    def mark_emailed(self, digests: list[DigestRow]) -> None:
        for digest in digests:
            self.update(DigestRow, digest.id, emailed_at=datetime.now(UTC))

    def update(self, table: type[Base], key: str | int, **values) -> None:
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

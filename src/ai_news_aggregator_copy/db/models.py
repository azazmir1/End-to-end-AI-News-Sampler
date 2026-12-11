"""The database tables: one class per table, one attribute per column."""

from datetime import datetime

from sqlalchemy import DateTime, false, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    type_annotation_map = {datetime: DateTime(timezone=True)}


class YouTubeVideoRow(Base):
    __tablename__ = "youtube_videos"

    video_id: Mapped[str] = mapped_column(primary_key=True)
    title: Mapped[str]
    url: Mapped[str]
    channel_id: Mapped[str]
    channel_name: Mapped[str]
    published_at: Mapped[datetime]
    description: Mapped[str]
    transcript: Mapped[str | None]
    # True once we know the video has no transcript, so we stop asking for it.
    transcript_unavailable: Mapped[bool] = mapped_column(server_default=false())
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class ArticleColumns:
    """The columns that both article tables share."""

    url: Mapped[str] = mapped_column(primary_key=True)
    title: Mapped[str]
    published_at: Mapped[datetime]
    description: Mapped[str]
    category: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class OpenAIArticleRow(ArticleColumns, Base):
    __tablename__ = "openai_articles"


class AnthropicArticleRow(ArticleColumns, Base):
    __tablename__ = "anthropic_articles"

    markdown: Mapped[str | None]  # the full page text, empty until stage 2 fills it in

"""The database tables: one class per table, one attribute per column."""

from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, false, func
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
    markdown: Mapped[str | None]  # the full page text, empty until stage 2 fills it in
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class OpenAIArticleRow(ArticleColumns, Base):
    __tablename__ = "openai_articles"


class AnthropicArticleRow(ArticleColumns, Base):
    __tablename__ = "anthropic_articles"


class DigestRow(Base):
    """The AI's title and summary for one article or video."""

    __tablename__ = "digests"

    id: Mapped[int] = mapped_column(primary_key=True)

    # The link to the source. Exactly one of these is filled in, depending on where it came from.
    youtube_video_id: Mapped[str | None] = mapped_column(
        ForeignKey("youtube_videos.video_id", ondelete="CASCADE"), unique=True
    )
    openai_article_url: Mapped[str | None] = mapped_column(
        ForeignKey("openai_articles.url", ondelete="CASCADE"), unique=True
    )
    anthropic_article_url: Mapped[str | None] = mapped_column(
        ForeignKey("anthropic_articles.url", ondelete="CASCADE"), unique=True
    )

    url: Mapped[str]
    title: Mapped[str]
    summary: Mapped[str]
    created_at: Mapped[datetime]  # when the article or video was published, not when this was written
    emailed_at: Mapped[datetime | None]  # empty until it has been considered for an email that was sent

    __table_args__ = (
        CheckConstraint(
            "num_nonnulls(youtube_video_id, openai_article_url, anthropic_article_url) = 1",
            name="digest_has_one_source",
        ),
    )

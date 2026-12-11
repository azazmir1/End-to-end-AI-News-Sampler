"""These need the Postgres container. They use a temporary schema, so real data isn't touched."""

from datetime import UTC, datetime

import pytest
from sqlalchemy import text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from ai_news_aggregator_copy.db.connection import engine
from ai_news_aggregator_copy.db.models import (
    AnthropicArticleRow,
    Base,
    OpenAIArticleRow,
    YouTubeVideoRow,
)
from ai_news_aggregator_copy.db.repository import Repository
from ai_news_aggregator_copy.services.anthropic_news import AnthropicArticle
from ai_news_aggregator_copy.services.openai_news import OpenAIArticle
from ai_news_aggregator_copy.services.youtube import ChannelVideo, Transcript


@pytest.fixture
def repository():
    try:
        connection = engine.connect()
    except OperationalError:
        pytest.skip("Postgres isn't running")
    with connection:
        connection.execute(text("CREATE SCHEMA repository_test"))
        connection.execute(text("SET LOCAL search_path TO repository_test"))
        Base.metadata.create_all(connection)
        with Session(connection) as session:
            yield Repository(session)
        connection.rollback()  # removes the schema and everything in it


def video(**changes):
    fields = dict(
        video_id="v1", title="Video", url="https://youtu.be/v1", channel_id="c1",
        channel_name="Channel", published_at=datetime(2026, 12, 10, tzinfo=UTC),
    )
    return ChannelVideo(**fields | changes)


@pytest.mark.parametrize(
    ("model", "table", "method"),
    [
        (OpenAIArticle, OpenAIArticleRow, "add_openai_articles"),
        (AnthropicArticle, AnthropicArticleRow, "add_anthropic_articles"),
    ],
)
def test_articles_are_saved_once(repository, model, table, method):
    articles = [
        model(title=str(day), url=f"https://example.com/{day}", published_at=datetime(2026, 12, day, tzinfo=UTC))
        for day in (8, 9)
    ]
    add = getattr(repository, method)
    assert add(articles) == 2
    assert add(articles) == 0
    assert [row.title for row in repository.get_all(table)] == ["9", "8"]


def test_only_videos_without_a_transcript_need_one(repository):
    now = datetime.now(UTC)
    repository.add_videos([
        video(video_id="needed", published_at=now),
        video(video_id="has-one", published_at=now, transcript=Transcript(text="hello")),
        video(video_id="unavailable", published_at=now),
    ])
    repository.update(YouTubeVideoRow, "unavailable", transcript_unavailable=True)
    assert repository.get_videos_without_transcript() == ["needed"]

    repository.update(YouTubeVideoRow, "needed", transcript="hi")
    assert repository.get_videos_without_transcript() == []

    # Scraping the same video again doesn't wipe its transcript.
    repository.add_videos([video(video_id="has-one", published_at=now)])
    assert repository.get(YouTubeVideoRow, "has-one").transcript == "hello"


def test_update_and_delete(repository):
    repository.add_videos([video()])
    repository.update(YouTubeVideoRow, "v1", title="New title")
    assert repository.get(YouTubeVideoRow, "v1").title == "New title"
    repository.delete(YouTubeVideoRow, "v1")
    assert repository.get_all(YouTubeVideoRow) == []


def test_nothing_to_save(repository):
    assert repository.add_videos([]) == 0


@pytest.mark.parametrize(
    ("model", "table", "method"),
    [
        (OpenAIArticle, OpenAIArticleRow, "add_openai_articles"),
        (AnthropicArticle, AnthropicArticleRow, "add_anthropic_articles"),
    ],
)
def test_only_articles_without_markdown_need_it(repository, model, table, method):
    published = datetime(2026, 12, 10, tzinfo=UTC)
    getattr(repository, method)([model(title=url, url=url, published_at=published) for url in ("a", "b")])
    repository.update(table, "a", markdown="text")
    assert repository.get_articles_without_markdown(table) == ["b"]

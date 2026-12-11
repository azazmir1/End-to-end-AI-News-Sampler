"""These need the Postgres container. They use a temporary schema, so real data isn't touched."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from ai_news_aggregator_copy.agents.digest_agent import Digest
from ai_news_aggregator_copy.db.connection import engine
from ai_news_aggregator_copy.db.models import (
    AnthropicArticleRow,
    Base,
    DigestRow,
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


def test_digests_cover_every_source_once_the_text_is_ready(repository):
    now = datetime.now(UTC)
    repository.add_videos([
        video(video_id="has-transcript", published_at=now, transcript=Transcript(text="hello")),
        video(video_id="no-transcript", published_at=now),
        video(video_id="still-waiting", published_at=now),
    ])
    repository.update(YouTubeVideoRow, "no-transcript", transcript_unavailable=True)
    repository.add_openai_articles([OpenAIArticle(title=u, url=u, published_at=now) for u in ("ready", "waiting")])
    repository.add_anthropic_articles([AnthropicArticle(title="a", url="ready", published_at=now)])
    repository.update(OpenAIArticleRow, "ready", markdown="text")
    repository.update(AnthropicArticleRow, "ready", markdown="text")

    items = repository.get_items_without_digest()
    assert len(items) == 4
    for item in items:
        repository.add_digest(item, Digest(title="T", summary="S"))

    assert repository.get_items_without_digest() == []
    links = repository.session.execute(
        select(DigestRow.youtube_video_id, DigestRow.openai_article_url, DigestRow.anthropic_article_url)
    ).all()
    assert set(links) == {
        ("has-transcript", None, None), ("no-transcript", None, None), (None, "ready", None), (None, None, "ready"),
    }

    # Deleting an article deletes its digest too.
    repository.delete(OpenAIArticleRow, "ready")
    repository.session.flush()
    assert repository.session.scalar(select(func.count()).select_from(DigestRow)) == 3


def test_after_a_day_digests_stop_waiting_for_the_text(repository):
    now = datetime.now(UTC)
    for name, published in {"old": now - timedelta(hours=25), "new": now - timedelta(hours=23)}.items():
        repository.add_videos([video(video_id=name, url=name, published_at=published)])
        repository.add_openai_articles([OpenAIArticle(title=name, url=name, published_at=published)])
        repository.add_anthropic_articles([AnthropicArticle(title=name, url=name, published_at=published)])
    assert [item.url for item in repository.get_items_without_digest()] == ["old", "old", "old"]


def test_digest_gets_the_date_of_its_article(repository):
    published = datetime(2026, 11, 27, 9, 30, tzinfo=UTC)
    repository.add_openai_articles([OpenAIArticle(title="a", url="a", published_at=published)])
    repository.add_digest(repository.get(OpenAIArticleRow, "a"), Digest(title="T", summary="S"))
    assert repository.session.scalar(select(DigestRow.created_at)) == published


def test_digest_must_link_to_a_source(repository):
    repository.session.add(DigestRow(url="u", title="T", summary="S", created_at=datetime.now(UTC)))
    with pytest.raises(IntegrityError):
        repository.session.flush()


def test_digests_are_emailed_once_however_old_they_are(repository):
    now = datetime.now(UTC)
    ages = {"two-weeks-old": 14, "yesterday": 1}
    repository.add_openai_articles(
        [OpenAIArticle(title=u, url=u, published_at=now - timedelta(days=age)) for u, age in ages.items()]
    )
    for url in ages:
        repository.add_digest(repository.get(OpenAIArticleRow, url), Digest(title=url, summary="S"))

    unsent = repository.get_unsent_digests()
    assert [digest.title for digest in unsent] == ["yesterday", "two-weeks-old"]
    repository.mark_emailed(unsent[:1])
    assert [digest.title for digest in repository.get_unsent_digests()] == ["two-weeks-old"]

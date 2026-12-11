from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from ai_news_aggregator_copy.services import process_news as module
from ai_news_aggregator_copy.services.youtube import Transcript


def test_scrapes_every_source_then_saves(monkeypatch):
    calls = []
    monkeypatch.setattr(
        module.YouTubeScraper, "get_recent_videos", lambda self, channels, hours: calls.append((channels, hours)) or []
    )
    for scraper in (module.OpenAIScraper, module.AnthropicScraper):
        monkeypatch.setattr(scraper, "get_articles", lambda self, hours: calls.append(hours) or [])
    saved = []
    monkeypatch.setattr(
        module, "save", lambda news: saved.append(news) or {"youtube": 0, "openai": 0, "anthropic": 0}
    )
    monkeypatch.setattr(module, "add_transcripts", lambda: saved.append("transcripts"))
    monkeypatch.setattr(module, "add_markdown", lambda scraper, table: saved.append(table))

    news = module.process_news(hours=48)

    assert calls == [(module.YOUTUBE_CHANNELS, 48), 48, 48]
    assert news == module.News(youtube=[], openai=[], anthropic=[])
    assert saved == [news, "transcripts", module.OpenAIArticleRow, module.AnthropicArticleRow]


@pytest.mark.parametrize(
    ("scraper", "table"),
    [
        (module.OpenAIScraper, module.OpenAIArticleRow),
        (module.AnthropicScraper, module.AnthropicArticleRow),
    ],
)
def test_add_markdown_saves_good_pages_and_skips_bad_ones(monkeypatch, caplog, scraper, table):
    caplog.set_level("INFO")
    saved = {}

    class FakeRepository:
        def __init__(self, session):
            pass

        def get_articles_without_markdown(self, table):
            return ["bad", "good"]

        def update(self, table, url, markdown):
            saved[table, url] = markdown

    def get_markdown(self, url):
        if url == "bad":
            raise ValueError("empty page")
        return "text"

    monkeypatch.setattr(module, "SessionLocal", MagicMock())
    monkeypatch.setattr(module, "Repository", FakeRepository)
    monkeypatch.setattr(scraper, "get_markdown", get_markdown)

    module.add_markdown(scraper(), table)

    assert saved == {(table, "good"): "text"}
    assert "needed 2, got 1" in caplog.text


def test_add_transcripts_marks_only_older_videos_without_one(monkeypatch):
    def row(hours_old):
        published = datetime.now(UTC) - timedelta(hours=hours_old)
        return SimpleNamespace(published_at=published, transcript=None, transcript_unavailable=False)

    rows = {"has-one": row(48), "old": row(48), "new": row(2), "blocked": row(48)}
    results = {"has-one": Transcript(text="hello"), "old": None, "new": None}
    repository = SimpleNamespace(
        get_videos_without_transcript=lambda: list(rows), get=lambda table, video_id: rows[video_id]
    )
    monkeypatch.setattr(module, "SessionLocal", MagicMock())
    monkeypatch.setattr(module, "Repository", lambda session: repository)
    monkeypatch.setattr(module.YouTubeScraper, "get_transcripts", lambda self, video_ids: results)

    module.add_transcripts()

    assert rows["has-one"].transcript == "hello"
    assert [video_id for video_id, r in rows.items() if r.transcript_unavailable] == ["old"]

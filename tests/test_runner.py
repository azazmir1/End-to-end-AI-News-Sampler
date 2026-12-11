from unittest.mock import MagicMock

from ai_news_aggregator_copy import runner


def test_run_scrapes_every_source_then_saves(monkeypatch):
    calls = []
    monkeypatch.setattr(
        runner.YouTubeScraper, "get_recent_videos", lambda self, channels, hours: calls.append((channels, hours)) or []
    )
    for scraper in (runner.OpenAIScraper, runner.AnthropicScraper):
        monkeypatch.setattr(scraper, "get_articles", lambda self, hours: calls.append(hours) or [])
    saved = []
    monkeypatch.setattr(
        runner, "save", lambda news: saved.append(news) or {"youtube": 0, "openai": 0, "anthropic": 0}
    )
    monkeypatch.setattr(runner, "add_transcripts", lambda: saved.append("transcripts"))
    monkeypatch.setattr(runner, "add_markdown", lambda: saved.append("markdown"))

    news = runner.run(hours=48)

    assert calls == [(runner.YOUTUBE_CHANNELS, 48), 48, 48]
    assert news == runner.News(youtube=[], openai=[], anthropic=[])
    assert saved == [news, "transcripts", "markdown"]


def test_add_markdown_saves_good_pages_and_skips_bad_ones(monkeypatch, capsys):
    saved = {}

    class FakeRepository:
        def __init__(self, session):
            pass

        def get_articles_without_markdown(self):
            return ["bad", "good"]

        def update(self, table, url, markdown):
            saved[table, url] = markdown

    def get_markdown(self, url):
        if url == "bad":
            raise ValueError("empty page")
        return "text"

    monkeypatch.setattr(runner, "SessionLocal", MagicMock())
    monkeypatch.setattr(runner, "Repository", FakeRepository)
    monkeypatch.setattr(runner.AnthropicScraper, "get_markdown", get_markdown)

    runner.add_markdown()

    assert saved == {(runner.AnthropicArticleRow, "good"): "text"}
    assert "needed 2, got 1" in capsys.readouterr().out

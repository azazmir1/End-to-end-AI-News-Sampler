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

    news = runner.run(hours=48)

    assert calls == [(runner.YOUTUBE_CHANNELS, 48), 48, 48]
    assert news == runner.News(youtube=[], openai=[], anthropic=[])
    assert saved == [news, "transcripts"]

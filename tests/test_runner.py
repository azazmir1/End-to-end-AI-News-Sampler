from ai_news_aggregator_copy import runner


def test_run_passes_channels_and_hours_to_every_scraper(monkeypatch):
    calls = []
    monkeypatch.setattr(
        runner.YouTubeScraper, "scrape", lambda self, channels, hours: calls.append((channels, hours)) or []
    )
    for scraper in (runner.OpenAIScraper, runner.AnthropicScraper):
        monkeypatch.setattr(scraper, "get_articles", lambda self, hours: calls.append(hours) or [])

    news = runner.run(hours=48)

    assert calls == [(runner.YOUTUBE_CHANNELS, 48), 48, 48]
    assert news == runner.News(youtube=[], openai=[], anthropic=[])

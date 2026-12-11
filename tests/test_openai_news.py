from datetime import UTC, datetime, timedelta
from email.utils import format_datetime
from types import SimpleNamespace

import httpx
import pytest

from ai_news_aggregator_copy.services.openai_news import OpenAIScraper


def item(name, hours_ago, extra=""):
    published = format_datetime(datetime.now(UTC) - timedelta(hours=hours_ago), usegmt=True)
    return f"""<item><title><![CDATA[ {name} ]]></title><link>https://openai.com/index/{name}</link>
    <pubDate>{published}</pubDate>{extra}</item>"""


def test_returns_recent_articles_newest_first(monkeypatch):
    extra = "<description><![CDATA[ About it ]]></description><category><![CDATA[ Product ]]></category>"
    items = item("older", 23) + item("newest", 1, extra) + item("too-old", 25)
    feed = f'<rss version="2.0"><channel>{items}</channel></rss>'
    request = httpx.Request("GET", OpenAIScraper.RSS_URL)
    monkeypatch.setattr(httpx, "get", lambda *a, **k: httpx.Response(200, text=feed, request=request))

    newest, older = OpenAIScraper().get_articles(hours=24)

    assert (newest.title, newest.description, newest.category) == ("newest", "About it", "Product")
    assert newest.url == "https://openai.com/index/newest"
    assert (older.title, older.description, older.category) == ("older", "", None)


def scraper_returning(markdown):
    """A scraper whose converter returns this Markdown without using the network."""
    document = SimpleNamespace(export_to_markdown=lambda **options: markdown)
    scraper = OpenAIScraper()
    scraper._converter = SimpleNamespace(convert=lambda url: SimpleNamespace(document=document))
    return scraper


def test_markdown_is_cleaned_up():
    scraper = scraper_returning(
        "# Title\n\nSee [a study(opens in a new window)](https://example.com/a) and [more](/index/b)."
        "\n\n## Keep reading\n\n[Other news](/news)"
    )
    assert scraper.get_markdown("https://openai.com/index/x") == (
        "# Title\n\nSee [a study](https://example.com/a) and [more](https://openai.com/index/b)."
    )


def test_page_without_content_raises():
    with pytest.raises(ValueError, match="No article content"):
        scraper_returning("").get_markdown("https://openai.com/index/x")


def test_feed_that_is_down_is_skipped(monkeypatch):
    def down(*args, **kwargs):
        raise httpx.ConnectError("down")

    monkeypatch.setattr(httpx, "get", down)
    assert OpenAIScraper().get_articles() == []

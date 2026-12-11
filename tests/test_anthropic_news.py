from datetime import UTC, datetime, time, timedelta
from email.utils import format_datetime

import httpx
import pytest

from ai_news_aggregator_copy.services.anthropic_news import AnthropicScraper


def item(name, days_ago):
    day = datetime.now(UTC).date() - timedelta(days=days_ago)
    published = format_datetime(datetime.combine(day, time(), UTC))
    return f"""<item><title>{name}</title><link>https://www.anthropic.com/{name}</link>
    <pubDate>{published}</pubDate><category>Research</category></item>"""


def serve(monkeypatch, pages):
    """Answer requests from {end of URL: body}; anything else is a server error."""

    def get(url, **options):
        body = next((body for end, body in pages.items() if url.endswith(end)), None)
        status = 200 if body is not None else 500
        return httpx.Response(status, text=body or "", request=httpx.Request("GET", url))

    monkeypatch.setattr(httpx, "get", get)


def feed(*items):
    return f'<rss version="2.0"><channel>{"".join(items)}</channel></rss>'


def test_combines_feeds_without_duplicates_newest_first(monkeypatch):
    pages = {
        "news.xml": feed(item("shared", 1), item("too-old", 2)),
        "research.xml": feed(item("today", 0), item("shared", 1)),
        "engineering.xml": feed(),
    }
    serve(monkeypatch, pages)
    # "shared" is dated midnight yesterday, usually over 24 hours ago, but still counts.
    assert [a.title for a in AnthropicScraper().get_articles(hours=24)] == ["today", "shared"]


def test_a_broken_feed_does_not_stop_the_others(monkeypatch):
    serve(monkeypatch, {"news.xml": feed(item("today", 0)), "research.xml": feed()})
    assert [a.title for a in AnthropicScraper().get_articles()] == ["today"]


def test_markdown_keeps_articles_without_headings(monkeypatch):
    page = """<html><body><nav>Menu</nav>
    <main><p>Research &amp; news, see <a href="/b">this</a>.</p></main>
    <footer><h3>Company</h3><p>Footer</p></footer></body></html>"""
    serve(monkeypatch, {"/a": page})
    markdown = AnthropicScraper().get_markdown("https://www.anthropic.com/a")
    assert markdown == "Research & news, see [this](https://www.anthropic.com/b)."


def test_page_without_content_raises(monkeypatch):
    serve(monkeypatch, {"/a": "<html><body><main></main></body></html>"})
    with pytest.raises(ValueError, match="No article content"):
        AnthropicScraper().get_markdown("https://www.anthropic.com/a")

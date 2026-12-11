from datetime import UTC, datetime, timedelta
from email.utils import format_datetime

import httpx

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

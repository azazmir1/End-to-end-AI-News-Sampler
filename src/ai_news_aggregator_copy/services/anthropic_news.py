"""Anthropic scraper: combines the news, research and engineering feeds into one list.

Anthropic has no RSS feed, so this uses the feeds from github.com/Olshansk/rss-feeds.
"""

import logging
from datetime import UTC, datetime, timedelta
from functools import cached_property
from io import BytesIO

import feedparser
import httpx
from lxml import html
from pydantic import BaseModel

logger = logging.getLogger(__name__)

FEEDS = "https://raw.githubusercontent.com/Olshansk/rss-feeds/main/feeds"


class AnthropicArticle(BaseModel):
    title: str
    url: str
    published_at: datetime
    description: str = ""
    category: str | None = None


class AnthropicScraper:
    RSS_URLS = [
        f"{FEEDS}/feed_anthropic_news.xml",
        f"{FEEDS}/feed_anthropic_research.xml",
        f"{FEEDS}/feed_anthropic_engineering.xml",
    ]

    def get_articles(self, hours: float = 24) -> list[AnthropicArticle]:
        """Articles from all the feeds in the last `hours`, newest first.

        The feeds only give a date, not a time, so the earliest day is included in full.
        """
        first_day = (datetime.now(UTC) - timedelta(hours=hours)).date()
        found: dict[str, AnthropicArticle] = {}  # keyed by URL: some are in several feeds
        for rss_url in self.RSS_URLS:
            try:
                articles = self._read_feed(rss_url)
            except httpx.HTTPError as error:
                logger.warning("Skipping %s: %s", rss_url, error)
                continue
            for article in articles:
                if article.published_at.date() >= first_day:
                    found.setdefault(article.url, article)
        return sorted(found.values(), key=lambda article: article.published_at, reverse=True)

    def get_markdown(self, url: str) -> str:
        """An article's content as Markdown, without the title."""
        from docling.datamodel.base_models import DocumentStream

        response = httpx.get(url, timeout=20, follow_redirects=True)
        response.raise_for_status()
        # Only convert the main part of the page, not the menus and footer.
        page = html.fromstring(response.text, base_url=str(response.url))
        page.make_links_absolute()
        main = page.find(".//main")
        content = html.tostring(main if main is not None else page, encoding="utf-8")
        stream = DocumentStream(name="article.html", stream=BytesIO(content))
        document = self._converter.convert(stream).document
        markdown = document.export_to_markdown(image_placeholder="", escape_html=False).strip()
        if not markdown:
            raise ValueError(f"No article content found at {url}")
        return markdown

    def _read_feed(self, rss_url: str) -> list[AnthropicArticle]:
        response = httpx.get(rss_url, timeout=20, follow_redirects=True)
        response.raise_for_status()
        return [
            AnthropicArticle(
                title=entry.title,
                url=entry.link,
                published_at=datetime(*entry.published_parsed[:6], tzinfo=UTC),
                description=entry.get("summary", ""),
                category=entry.tags[0].term if entry.get("tags") else None,
            )
            for entry in feedparser.parse(response.content).entries
        ]

    @cached_property
    def _converter(self):
        # Docling is slow to load, so only load it when an article is converted.
        from docling.datamodel.backend_options import HTMLBackendOptions
        from docling.datamodel.base_models import InputFormat
        from docling.document_converter import DocumentConverter, HTMLFormatOption

        # By default Docling drops all text before the first heading. Many Anthropic
        # articles have no headings, so they would come out empty.
        options = HTMLBackendOptions(infer_furniture=False)
        return DocumentConverter(
            format_options={InputFormat.HTML: HTMLFormatOption(backend_options=options)}
        )

if __name__ == "__main__":
    scraper = AnthropicScraper()
    for article in scraper.get_articles(hours=24):
        print(f"{article.published_at:%Y-%m-%d}  [{article.category}] {article.title}")
        print(f"  {article.url}\n  {article.description}\n")
        print(scraper.get_markdown(article.url))
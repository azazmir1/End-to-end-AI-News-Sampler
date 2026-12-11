"""OpenAI scraper: lists recent articles from the RSS feed and gets them as Markdown."""

import logging
from datetime import UTC, datetime, timedelta
from functools import cached_property

import feedparser
import httpx
from pydantic import BaseModel

logger = logging.getLogger(__name__)


class OpenAIArticle(BaseModel):
    title: str
    url: str
    published_at: datetime
    description: str = ""
    category: str | None = None


class OpenAIScraper:
    RSS_URL = "https://openai.com/news/rss.xml"

    def get_articles(self, hours: float = 24) -> list[OpenAIArticle]:
        """Articles published in the last `hours`, newest first."""
        try:
            response = httpx.get(self.RSS_URL, timeout=20, follow_redirects=True)
            response.raise_for_status()
        except httpx.HTTPError as error:  # so it can't stop the other sources
            logger.warning("Skipping %s: %s", self.RSS_URL, error)
            return []
        cutoff = datetime.now(UTC) - timedelta(hours=hours)
        articles = [
            OpenAIArticle(
                title=entry.title,
                url=entry.link,
                published_at=datetime(*entry.published_parsed[:6], tzinfo=UTC),
                description=entry.get("summary", ""),
                category=entry.tags[0].term if entry.get("tags") else None,
            )
            for entry in feedparser.parse(response.content).entries
        ]
        recent = [article for article in articles if article.published_at >= cutoff]
        return sorted(recent, key=lambda article: article.published_at, reverse=True)

    def get_markdown(self, url: str) -> str:
        """An article's full content as Markdown."""
        document = self._converter.convert(url).document
        markdown = document.export_to_markdown(image_placeholder="")
        # Drop the related-articles footer, and the hidden text on external links.
        markdown = markdown.split("\n## Keep reading\n")[0].strip()
        markdown = markdown.replace("(opens in a new window)", "")
        if not markdown:
            raise ValueError(f"No article content found at {url}")
        return markdown.replace("](/", "](https://openai.com/")  # make links absolute

    @cached_property
    def _converter(self):
        # Docling is slow to load, so only load it when an article is converted.
        from docling.document_converter import DocumentConverter

        return DocumentConverter()


if __name__ == "__main__":
    scraper = OpenAIScraper()
    for article in scraper.get_articles(hours=48):
        print(f"{article.published_at:%Y-%m-%d %H:%M}  [{article.category}] {article.title}")
        print(f"  {article.url}\n  {article.description}\n")
        print(scraper.get_markdown(article.url))

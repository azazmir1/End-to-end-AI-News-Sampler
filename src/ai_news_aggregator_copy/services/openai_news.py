"""OpenAI scraper: lists recent articles from the OpenAI News RSS feed."""

from datetime import UTC, datetime, timedelta

import feedparser
import httpx
from pydantic import BaseModel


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
        response = httpx.get(self.RSS_URL, timeout=20, follow_redirects=True)
        response.raise_for_status()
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


if __name__ == "__main__":
    for article in OpenAIScraper().get_articles(hours=24):
        print(f"{article.published_at:%Y-%m-%d %H:%M}  [{article.category}] {article.title}")
        print(f"  {article.url}\n  {article.description}\n")

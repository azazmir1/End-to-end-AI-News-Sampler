"""Runs all the scrapers and saves what they find to the database.

The YouTube channels to follow are listed in config.py.
"""

from pydantic import BaseModel

from ai_news_aggregator_copy.config import YOUTUBE_CHANNELS
from ai_news_aggregator_copy.db.connection import SessionLocal
from ai_news_aggregator_copy.db.repository import Repository
from ai_news_aggregator_copy.services.anthropic_news import AnthropicArticle, AnthropicScraper
from ai_news_aggregator_copy.services.openai_news import OpenAIArticle, OpenAIScraper
from ai_news_aggregator_copy.services.youtube import ChannelVideo, YouTubeScraper


class News(BaseModel):
    youtube: list[ChannelVideo]
    openai: list[OpenAIArticle]
    anthropic: list[AnthropicArticle]


def scrape(hours: float = 24) -> News:
    """Everything published in the last `hours`, from every source."""
    with YouTubeScraper() as youtube:
        return News(
            youtube=youtube.scrape(YOUTUBE_CHANNELS, hours),
            openai=OpenAIScraper().get_articles(hours),
            anthropic=AnthropicScraper().get_articles(hours),
        )


def save(news: News) -> dict[str, int]:
    """Save to the database. Returns how many items were new, per source."""
    with SessionLocal.begin() as session:
        repository = Repository(session)
        return {
            "youtube": repository.add_videos(news.youtube),
            "openai": repository.add_openai_articles(news.openai),
            "anthropic": repository.add_anthropic_articles(news.anthropic),
        }


def run(hours: float = 24) -> News:
    """Scrape every source and save the results."""
    news = scrape(hours)
    added = save(news)
    for source, items in news:
        print(f"{source}: found {len(items)}, {added[source]} new")
    return news


if __name__ == "__main__":
    run(hours=24)

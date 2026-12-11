"""Runs all the scrapers together. The YouTube channels to follow are listed in config.py."""

from pydantic import BaseModel

from ai_news_aggregator_copy.config import YOUTUBE_CHANNELS
from ai_news_aggregator_copy.services.anthropic_news import AnthropicArticle, AnthropicScraper
from ai_news_aggregator_copy.services.openai_news import OpenAIArticle, OpenAIScraper
from ai_news_aggregator_copy.services.youtube import ChannelVideo, YouTubeScraper


class News(BaseModel):
    youtube: list[ChannelVideo]
    openai: list[OpenAIArticle]
    anthropic: list[AnthropicArticle]


def run(hours: float = 24) -> News:
    """Everything published in the last `hours`, from every source."""
    with YouTubeScraper() as youtube:
        return News(
            youtube=youtube.scrape(YOUTUBE_CHANNELS, hours),
            openai=OpenAIScraper().get_articles(hours),
            anthropic=AnthropicScraper().get_articles(hours),
        )


if __name__ == "__main__":
    news = run(hours=24)
    for source, items in news:
        print(f"\n{source}: {len(items)} item(s)")
        for item in items:
            print(f"  {item.published_at:%Y-%m-%d %H:%M}  {item.title}\n    {item.url}")

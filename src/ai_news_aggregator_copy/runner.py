"""Runs the pipeline.

Stage 1 scrapes every source and saves what it finds to the database.
Stage 2 fills in what's missing: video transcripts and the text of Anthropic articles.

The YouTube channels to follow are listed in config.py.
"""

import logging

from pydantic import BaseModel

from ai_news_aggregator_copy.config import YOUTUBE_CHANNELS
from ai_news_aggregator_copy.db.connection import SessionLocal
from ai_news_aggregator_copy.db.models import AnthropicArticleRow, YouTubeVideoRow
from ai_news_aggregator_copy.db.repository import Repository
from ai_news_aggregator_copy.services.anthropic_news import AnthropicArticle, AnthropicScraper
from ai_news_aggregator_copy.services.openai_news import OpenAIArticle, OpenAIScraper
from ai_news_aggregator_copy.services.youtube import ChannelVideo, YouTubeScraper

logger = logging.getLogger(__name__)


class News(BaseModel):
    youtube: list[ChannelVideo]
    openai: list[OpenAIArticle]
    anthropic: list[AnthropicArticle]


def scrape(hours: float = 24) -> News:
    """Everything published in the last `hours`, from every source. Transcripts are added later."""
    with YouTubeScraper() as youtube:
        return News(
            youtube=youtube.get_recent_videos(YOUTUBE_CHANNELS, hours),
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


def add_transcripts() -> None:
    """Get transcripts only for saved videos that don't have one yet."""
    with SessionLocal() as session:
        missing = Repository(session).get_videos_without_transcript()
    with YouTubeScraper() as youtube:
        transcripts = youtube.get_transcripts(missing)
    with SessionLocal.begin() as session:
        for video_id, transcript in transcripts.items():
            Repository(session).update(YouTubeVideoRow, video_id, transcript=transcript.text)
    print(f"transcripts: needed {len(missing)}, got {len(transcripts)}")


def add_markdown() -> None:
    """Get the page text only for saved Anthropic articles that don't have it yet."""
    with SessionLocal() as session:
        missing = Repository(session).get_articles_without_markdown()
    scraper = AnthropicScraper()
    added = 0
    for url in missing:
        try:
            markdown = scraper.get_markdown(url)
        except Exception as error:  # one bad page shouldn't stop the rest; the next run retries it
            logger.warning("No markdown for %s: %s", url, error)
            continue
        with SessionLocal.begin() as session:
            Repository(session).update(AnthropicArticleRow, url, markdown=markdown)
        added += 1
    print(f"anthropic markdown: needed {len(missing)}, got {added}")


def run(hours: float = 24) -> News:
    """Scrape every source, save the results, then fill in missing transcripts and article text."""
    news = scrape(hours)
    added = save(news)
    for source, items in news:
        print(f"{source}: found {len(items)}, {added[source]} new")
    add_transcripts()
    add_markdown()
    return news


if __name__ == "__main__":
    run(hours=24)

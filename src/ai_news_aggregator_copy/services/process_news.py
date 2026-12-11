"""Collects the news and saves it to the database.

Stage 1 scrapes every source and saves what it finds to the database.
Stage 2 fills in what's missing: video transcripts and the text of articles.

The YouTube channels to follow are listed in config.py.
"""

import logging
from datetime import UTC, datetime, timedelta

from pydantic import BaseModel

from ai_news_aggregator_copy.config import YOUTUBE_CHANNELS
from ai_news_aggregator_copy.db.connection import SessionLocal
from ai_news_aggregator_copy.db.models import AnthropicArticleRow, OpenAIArticleRow, YouTubeVideoRow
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
    """Get transcripts only for saved videos that don't have one yet.

    Videos that turn out to have no transcript are marked, so we don't ask again. New videos
    get a day first, because YouTube can take a while to create the captions.
    """
    with SessionLocal() as session:
        missing = Repository(session).get_videos_without_transcript()
    with YouTubeScraper() as youtube:
        transcripts = youtube.get_transcripts(missing)
    added = unavailable = 0
    with SessionLocal.begin() as session:
        for video_id, transcript in transcripts.items():
            video = Repository(session).get(YouTubeVideoRow, video_id)
            if transcript:
                video.transcript = transcript.text
                added += 1
            elif video.published_at < datetime.now(UTC) - timedelta(days=1):
                video.transcript_unavailable = True
                unavailable += 1
    logger.info(f"transcripts: needed {len(missing)}, got {added}, marked unavailable {unavailable}")


def add_markdown(
    scraper: OpenAIScraper | AnthropicScraper,
    table: type[OpenAIArticleRow] | type[AnthropicArticleRow],
) -> None:
    """Get the page text only for a table's articles that don't have it yet."""
    with SessionLocal() as session:
        missing = Repository(session).get_articles_without_markdown(table)
    added = 0
    for url in missing:
        try:
            markdown = scraper.get_markdown(url)
        except Exception as error:  # one bad page shouldn't stop the rest; the next run retries it
            logger.warning("No markdown for %s: %s", url, error)
            continue
        with SessionLocal.begin() as session:
            Repository(session).update(table, url, markdown=markdown)
        added += 1
    logger.info(f"{table.__tablename__} markdown: needed {len(missing)}, got {added}")


def process_news(hours: float = 24) -> News:
    """Scrape every source, save the results, then fill in missing transcripts and article text."""
    news = scrape(hours)
    added = save(news)
    for source, items in news:
        logger.info(f"{source}: found {len(items)}, {added[source]} new")
    add_transcripts()
    add_markdown(OpenAIScraper(), OpenAIArticleRow)
    add_markdown(AnthropicScraper(), AnthropicArticleRow)
    return news

"""Find recent videos from a list of YouTube channels and get their transcripts.

Try it from the project folder:

    uv run python -m ai_news_aggregator_copy.ingest.youtube --hours 24
"""

import argparse
import logging
import re
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit

import feedparser
import httpx
from pydantic import BaseModel
from youtube_transcript_api import YouTubeTranscriptApi, YouTubeTranscriptApiException

from ai_news_aggregator_copy.config import YOUTUBE_CHANNELS

logger = logging.getLogger(__name__)

FEED_URL = "https://www.youtube.com/feeds/videos.xml"
CHANNEL_ID = re.compile(r"UC[\w-]{22}")
# Every channel page links to its own RSS feed, and that link contains the ID.
FEED_LINK = re.compile(r"feeds/videos\.xml\?channel_id=(UC[\w-]{22})")


class ChannelNotFound(Exception):
    """The channel does not exist, or its page did not contain an ID."""


class Video(BaseModel):
    video_id: str
    title: str
    url: str
    channel_id: str
    channel_name: str
    published_at: datetime
    description: str = ""
    transcript: str | None = None
    transcript_error: str | None = None


def resolve_channel_id(channel: str, client: httpx.Client) -> str:
    """Turn a handle, channel URL or channel ID into a channel ID."""
    channel = channel.strip()
    if CHANNEL_ID.fullmatch(channel):
        return channel

    if "/" in channel:
        parts = urlsplit(channel if "://" in channel else f"https://{channel}")
        if parts.hostname not in {"youtube.com", "www.youtube.com", "m.youtube.com"}:
            raise ChannelNotFound(f"{channel!r} is not a YouTube channel URL")
        path = parts.path
        if match := re.match(r"/channel/(UC[\w-]{22})(?:/|$)", path):
            return match[1]
    else:
        path = f"/@{channel.removeprefix('@')}"

    response = client.get(f"https://www.youtube.com{path}")
    if response.status_code == 404:
        raise ChannelNotFound(f"No YouTube channel found for {channel!r}")
    response.raise_for_status()
    match = FEED_LINK.search(response.text)
    if not match:
        raise ChannelNotFound(f"Could not find a channel ID on the page for {channel!r}")
    return match[1]


def fetch_channel_videos(channel_id: str, client: httpx.Client) -> list[Video]:
    """Read a channel's RSS feed. YouTube only lists about the 15 latest videos."""
    response = client.get(FEED_URL, params={"channel_id": channel_id})
    response.raise_for_status()
    feed = feedparser.parse(response.content)
    return [
        Video(
            video_id=entry.yt_videoid,
            title=entry.title,
            url=entry.link,
            channel_id=channel_id,
            channel_name=feed.feed.get("title", channel_id),
            published_at=datetime.fromisoformat(entry.published),
            description=entry.get("summary", ""),
        )
        for entry in feed.entries
    ]


def get_recent_videos(
    channels: list[str],
    hours: float = 24,
    *,
    client: httpx.Client | None = None,
    now: datetime | None = None,
) -> list[Video]:
    """Videos published in the last `hours`, newest first.

    A channel that fails is logged and skipped, so it can't stop the others.
    """
    cutoff = (now or datetime.now(UTC)) - timedelta(hours=hours)
    own_client = client is None
    client = client or httpx.Client(timeout=20, follow_redirects=True)
    videos: dict[str, Video] = {}  # keyed by ID, so a channel listed twice is harmless
    try:
        for channel in channels:
            try:
                channel_id = resolve_channel_id(channel, client)
                for video in fetch_channel_videos(channel_id, client):
                    if video.published_at >= cutoff:
                        videos[video.video_id] = video
            except (ChannelNotFound, httpx.HTTPError) as error:
                logger.warning("Skipping %s: %s", channel, error)
    finally:
        if own_client:
            client.close()
    return sorted(videos.values(), key=lambda video: video.published_at, reverse=True)


def add_transcript(video: Video, api: YouTubeTranscriptApi | None = None) -> Video:
    """Return the video with its transcript, or with the reason there isn't one."""
    api = api or YouTubeTranscriptApi()
    try:
        available = api.list(video.video_id)
        # Prefer English, otherwise take whatever language the video has.
        languages = ["en", "en-US", "en-GB", *(t.language_code for t in available)]
        snippets = available.find_transcript(languages).fetch()
    except (YouTubeTranscriptApiException, OSError) as error:  # OSError: network trouble
        logger.info("No transcript for %s: %s", video.video_id, error)
        return video.model_copy(update={"transcript_error": type(error).__name__})
    text = " ".join(" ".join(snippet.text.split()) for snippet in snippets)
    return video.model_copy(update={"transcript": text})


def main() -> None:
    parser = argparse.ArgumentParser(description="Show recent videos and their transcripts.")
    parser.add_argument("channels", nargs="*", help="defaults to YOUTUBE_CHANNELS in config.py")
    parser.add_argument("--hours", type=float, default=24)
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s: %(message)s")

    videos = get_recent_videos(args.channels or YOUTUBE_CHANNELS, args.hours)
    print(f"{len(videos)} video(s) in the last {args.hours:g} hours\n")
    for video in videos:
        video = add_transcript(video)
        print(f"[{video.channel_name}] {video.title}")
        print(f"  {video.published_at:%Y-%m-%d %H:%M} UTC  {video.url}")
        if video.transcript:
            print(f"  Transcript ({len(video.transcript.split())} words): {video.transcript[:200]}...\n")
        else:
            print(f"  No transcript ({video.transcript_error or 'empty'})\n")


if __name__ == "__main__":
    main()

"""YouTube scraper: finds a channel's videos and gets their transcripts.

    with YouTubeScraper() as scraper:
        video = scraper.get_latest_video("@OpenAI")
        transcript = scraper.get_transcript(video.video_id)
        print(transcript.text if transcript else "No transcript")

A channel can be a handle ("@OpenAI"), a channel URL, or a channel ID ("UC...").
"""

import logging
import re
import time
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit

import feedparser
import httpx
from pydantic import BaseModel
from youtube_transcript_api import (
    AgeRestricted,
    InvalidVideoId,
    NoTranscriptFound,
    PoTokenRequired,
    RequestBlocked,
    TranscriptsDisabled,
    VideoUnavailable,
    VideoUnplayable,
    YouTubeTranscriptApi,
    YouTubeTranscriptApiException,
)

from ai_news_aggregator_copy.config import YOUTUBE_CHANNELS

logger = logging.getLogger(__name__)

# These mean the video itself has no transcript we can get. Any other error is temporary.
NO_TRANSCRIPT = (
    AgeRestricted,
    InvalidVideoId,
    NoTranscriptFound,
    PoTokenRequired,
    TranscriptsDisabled,
    VideoUnavailable,
    VideoUnplayable,
)


class ChannelNotFound(Exception):
    """The channel doesn't exist, or its page didn't contain an ID."""


class Transcript(BaseModel):
    text: str


class ChannelVideo(BaseModel):
    video_id: str
    title: str
    url: str
    channel_id: str
    channel_name: str
    published_at: datetime
    description: str = ""
    transcript: Transcript | None = None


class YouTubeScraper:
    BASE_URL = "https://www.youtube.com"
    HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com"}
    TRANSCRIPT_PAUSE = 3  # seconds between transcripts, so YouTube is less likely to block us

    def __init__(
        self,
        http: httpx.Client | None = None,
        transcripts: YouTubeTranscriptApi | None = None,
    ) -> None:
        self._http = http or httpx.Client(timeout=20, follow_redirects=True)
        self._transcripts = transcripts or YouTubeTranscriptApi()

    def __enter__(self) -> "YouTubeScraper":
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    def close(self) -> None:
        self._http.close()

    def get_channel_id(self, channel: str) -> str:
        """Turn a handle, channel URL or channel ID into a channel ID."""
        channel = channel.strip()
        if re.fullmatch(r"UC[\w-]{22}", channel):
            return channel

        path = self._channel_path(channel)
        if match := re.match(r"/channel/(UC[\w-]{22})(?:/|$)", path):
            return match[1]

        response = self._http.get(f"{self.BASE_URL}{path}")
        if response.status_code == 404:
            raise ChannelNotFound(f"No YouTube channel found for {channel!r}")
        response.raise_for_status()
        # Every channel page links to its own RSS feed, and that link contains the ID.
        match = re.search(r"feeds/videos\.xml\?channel_id=(UC[\w-]{22})", response.text)
        if not match:
            raise ChannelNotFound(f"No channel ID on the page for {channel!r}")
        return match[1]

    def get_videos(self, channel: str) -> list[ChannelVideo]:
        """A channel's videos, newest first. YouTube's feed only lists about 15."""
        channel_id = self.get_channel_id(channel)
        response = self._http.get(
            f"{self.BASE_URL}/feeds/videos.xml", params={"channel_id": channel_id}
        )
        response.raise_for_status()
        feed = feedparser.parse(response.content)
        videos = [
            ChannelVideo(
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
        return self._newest_first(videos)

    def get_latest_video(self, channel: str) -> ChannelVideo | None:
        """A channel's newest video, or None if it has no videos."""
        return next(iter(self.get_videos(channel)), None)

    def get_recent_videos(self, channels: list[str], hours: float = 24) -> list[ChannelVideo]:
        """Videos from all the channels in the last `hours`, newest first.

        A channel that fails is logged and skipped, so it can't stop the others.
        """
        cutoff = datetime.now(UTC) - timedelta(hours=hours)
        found: dict[str, ChannelVideo] = {}  # keyed by ID, so a channel listed twice is harmless
        for channel in channels:
            try:
                videos = self.get_videos(channel)
            except (ChannelNotFound, httpx.HTTPError) as error:
                logger.warning("Skipping %s: %s", channel, error)
                continue
            found.update({v.video_id: v for v in videos if v.published_at >= cutoff})
        return self._newest_first(found.values())

    def get_transcript(self, video_id: str) -> Transcript | None:
        """A video's transcript, or None if it doesn't have one we can get.

        Raises an error for temporary problems, such as YouTube blocking us.
        """
        try:
            available = self._transcripts.list(video_id)
            # Prefer English, otherwise take whatever language the video has.
            languages = ["en", "en-US", "en-GB", *(t.language_code for t in available)]
            snippets = available.find_transcript(languages).fetch()
        except NO_TRANSCRIPT as error:
            logger.warning("No transcript for %s (%s)", video_id, type(error).__name__)
            return None
        text = " ".join(" ".join(snippet.text.split()) for snippet in snippets)
        return Transcript(text=text)

    def get_transcripts(self, video_ids: list[str]) -> dict[str, Transcript | None]:
        """Transcripts by video ID, or None for videos that don't have one.

        Pauses between videos, and stops if YouTube blocks us. Videos that are missing from
        the result had a temporary problem, so they're worth trying again later.
        """
        found: dict[str, Transcript | None] = {}
        for number, video_id in enumerate(video_ids):
            if number:
                time.sleep(self.TRANSCRIPT_PAUSE)
            try:
                found[video_id] = self.get_transcript(video_id)
            except RequestBlocked:
                logger.warning("YouTube is blocking transcripts for now. Try again later.")
                break
            except (YouTubeTranscriptApiException, OSError) as error:  # OSError: network trouble
                logger.warning("Will retry %s later (%s)", video_id, type(error).__name__)
        return found

    def scrape(self, channels: list[str], hours: float = 24) -> list[ChannelVideo]:
        """Recent videos from all the channels, with their transcripts filled in."""
        videos = self.get_recent_videos(channels, hours)
        transcripts = self.get_transcripts([video.video_id for video in videos])
        for video in videos:
            video.transcript = transcripts.get(video.video_id)
        return videos

    def _channel_path(self, channel: str) -> str:
        if "/" not in channel:
            return f"/@{channel.removeprefix('@')}"
        url = urlsplit(channel if "://" in channel else f"https://{channel}")
        if url.hostname not in self.HOSTS:
            raise ChannelNotFound(f"{channel!r} is not a YouTube channel URL")
        return url.path

    @staticmethod
    def _newest_first(videos) -> list[ChannelVideo]:
        return sorted(videos, key=lambda video: video.published_at, reverse=True)


if __name__ == "__main__":
    with YouTubeScraper() as scraper:
        videos = scraper.scrape(YOUTUBE_CHANNELS, hours=24)

    print(f"{len(videos)} video(s) in the last 24 hours\n")
    for video in videos:
        print(f"[{video.channel_name}] {video.title}")
        print(f"{video.published_at:%Y-%m-%d %H:%M} UTC  {video.url}")
        text = video.transcript.text if video.transcript else "No transcript"
        print(f"{text[:300]}\n")

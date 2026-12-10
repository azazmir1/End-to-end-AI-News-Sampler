"""Get the transcript of a YouTube channel's latest video."""

import sys

import feedparser
import httpx
from youtube_transcript_api import YouTubeTranscriptApi

FEED_URL = "https://www.youtube.com/feeds/videos.xml"
DEFAULT_CHANNEL_ID = "UCXZCJLdBC09xxGZ6gcdrc6A"  # OpenAI


def get_latest_video(channel_id: str) -> dict:
    response = httpx.get(FEED_URL, params={"channel_id": channel_id}, timeout=20)
    response.raise_for_status()
    videos = feedparser.parse(response.content).entries
    if not videos:
        raise ValueError(f"No videos found for channel {channel_id}")
    latest = max(videos, key=lambda video: video.published)
    return {"id": latest.yt_videoid, "title": latest.title, "url": latest.link}


def get_transcript(video_id: str) -> str:
    snippets = YouTubeTranscriptApi().fetch(video_id)  # English by default
    return " ".join(snippet.text.replace("\n", " ") for snippet in snippets)


if __name__ == "__main__":
    channel_id = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_CHANNEL_ID
    video = get_latest_video(channel_id)
    print(video["title"], video["url"], sep="\n", end="\n\n")
    print(get_transcript(video["id"]))

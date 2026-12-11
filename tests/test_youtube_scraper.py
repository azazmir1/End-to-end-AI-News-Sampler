from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import httpx
import pytest
from youtube_transcript_api import IpBlocked, TranscriptsDisabled

from ai_news_aggregator_copy.services.youtube import (
    ChannelNotFound,
    Transcript,
    YouTubeScraper,
)

ID = "UCXZCJLdBC09xxGZ6gcdrc6A"
EMPTY_ID = "UC" + "x" * 22


def entry(video_id, hours_ago):
    published = (datetime.now(UTC) - timedelta(hours=hours_ago)).isoformat()
    return f"""<entry><yt:videoId>{video_id}</yt:videoId><title>Video {video_id}</title>
    <link rel="alternate" href="https://www.youtube.com/watch?v={video_id}"/>
    <published>{published}</published></entry>"""


def feed(*entries):
    return f"""<feed xmlns:yt="http://www.youtube.com/xml/schemas/2015"
    xmlns="http://www.w3.org/2005/Atom"><title>OpenAI</title>{"".join(entries)}</feed>"""


def respond(request):
    if request.url.path == "/feeds/videos.xml":
        if request.url.params["channel_id"] == EMPTY_ID:
            return httpx.Response(200, text=feed())
        return httpx.Response(
            200, text=feed(entry("older", 23), entry("newest", 1), entry("too-old", 25))
        )
    if request.url.path == "/@OpenAI":
        return httpx.Response(200, text=f'href="/feeds/videos.xml?channel_id={ID}"')
    return httpx.Response(500 if request.url.path == "/@broken" else 404)


class FakeTranscripts:
    """Stands in for the transcript library: {video_id: {language: lines}}."""

    def __init__(self, videos):
        self.videos = videos
        self.asked = []

    def list(self, video_id):
        self.asked.append(video_id)
        if video_id == "offline":
            raise ConnectionError
        if video_id == "blocked":
            raise IpBlocked(video_id)
        if video_id not in self.videos:
            raise TranscriptsDisabled(video_id)
        return FakeList(
            SimpleNamespace(
                language_code=language,
                fetch=lambda lines=lines: [SimpleNamespace(text=line) for line in lines],
            )
            for language, lines in self.videos[video_id].items()
        )


class FakeList(list):
    def find_transcript(self, languages):
        return next(t for code in languages for t in self if t.language_code == code)


@pytest.fixture
def scraper():
    transcripts = FakeTranscripts(
        {"newest": {"de": ["hallo"], "en": ["hello\nthere", "world"]}, "german": {"de": ["hallo"]}}
    )
    http = httpx.Client(transport=httpx.MockTransport(respond))
    with YouTubeScraper(http, transcripts) as scraper:
        scraper.TRANSCRIPT_PAUSE = 0
        yield scraper


@pytest.mark.parametrize(
    "channel",
    [ID, "@OpenAI", "OpenAI", "youtube.com/@OpenAI", f"https://www.youtube.com/channel/{ID}/videos"],
)
def test_finds_channel_id(scraper, channel):
    assert scraper.get_channel_id(channel) == ID


@pytest.mark.parametrize("channel", ["@missing", "https://example.com/@OpenAI"])
def test_unknown_channel_raises(scraper, channel):
    with pytest.raises(ChannelNotFound):
        scraper.get_channel_id(channel)


def test_latest_video(scraper):
    assert scraper.get_latest_video("@OpenAI").video_id == "newest"
    assert scraper.get_latest_video(EMPTY_ID) is None


def test_transcript_prefers_english_then_any_language(scraper):
    assert scraper.get_transcript("newest") == Transcript(text="hello there world")
    assert scraper.get_transcript("german") == Transcript(text="hallo")
    assert scraper.get_transcript("none") is None


def test_scrape_skips_bad_channels_and_keeps_videos_without_transcripts(scraper):
    videos = scraper.scrape(["@missing", "@broken", "@OpenAI", ID], hours=24)
    assert [(v.video_id, v.transcript) for v in videos] == [
        ("newest", Transcript(text="hello there world")),
        ("older", None),
    ]


def test_transcripts_stop_at_the_first_block_and_keep_earlier_ones(scraper):
    found = scraper.get_transcripts(["german", "none", "blocked", "newest"])
    assert found == {"german": Transcript(text="hallo"), "none": None}
    assert scraper._transcripts.asked == ["german", "none", "blocked"]


def test_network_trouble_is_not_reported_as_no_transcript(scraper):
    assert scraper.get_transcripts(["offline", "german"]) == {"german": Transcript(text="hallo")}

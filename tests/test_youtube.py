from datetime import UTC, datetime
from types import SimpleNamespace

import httpx
import pytest
from youtube_transcript_api import TranscriptsDisabled

from ai_news_aggregator_copy.ingest.youtube import (
    ChannelNotFound,
    Video,
    add_transcript,
    get_recent_videos,
    resolve_channel_id,
)

ID = "UCXZCJLdBC09xxGZ6gcdrc6A"
NOW = datetime(2026, 12, 10, 18, 0, tzinfo=UTC)


def entry(video_id, published):
    return f"""<entry><yt:videoId>{video_id}</yt:videoId><title>Video {video_id}</title>
    <link rel="alternate" href="https://www.youtube.com/watch?v={video_id}"/>
    <published>{published}</published>
    <media:group><media:description>About {video_id}</media:description></media:group></entry>"""


FEED = f"""<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns:yt="http://www.youtube.com/xml/schemas/2015"
 xmlns:media="http://search.yahoo.com/mrss/" xmlns="http://www.w3.org/2005/Atom">
<title>OpenAI</title>
{entry("older", "2026-12-09T19:00:00+00:00")}
{entry("newest", "2026-12-10T17:00:00+00:00")}
{entry("too-old", "2026-12-09T17:59:00+00:00")}
</feed>"""


def respond(request):
    if request.url.path == "/feeds/videos.xml":
        return httpx.Response(200, text=FEED)
    if request.url.path == "/@OpenAI":
        link = f"https://www.youtube.com/feeds/videos.xml?channel_id={ID}"
        return httpx.Response(200, text=f'<link rel="alternate" href="{link}">')
    if request.url.path == "/@broken":
        return httpx.Response(500)
    return httpx.Response(404)


@pytest.fixture
def client():
    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        yield client


@pytest.mark.parametrize(
    "channel",
    [
        ID,
        "@OpenAI",
        "OpenAI",
        "https://www.youtube.com/@OpenAI",
        "youtube.com/@OpenAI",
        f"https://www.youtube.com/channel/{ID}/videos",
    ],
)
def test_resolves_every_way_of_naming_a_channel(channel, client):
    assert resolve_channel_id(channel, client) == ID


@pytest.mark.parametrize("channel", ["@missing", "https://example.com/@OpenAI"])
def test_unknown_channel_is_an_error(channel, client):
    with pytest.raises(ChannelNotFound):
        resolve_channel_id(channel, client)


def test_keeps_only_the_time_window_newest_first(client):
    videos = get_recent_videos(["@OpenAI"], 24, client=client, now=NOW)
    assert [v.video_id for v in videos] == ["newest", "older"]
    assert videos[0].channel_name == "OpenAI"
    assert videos[0].description == "About newest"


def test_bad_channels_are_skipped_and_repeats_ignored(client):
    channels = ["@missing", "@broken", "@OpenAI", ID]
    assert len(get_recent_videos(channels, 24, client=client, now=NOW)) == 2


VIDEO = Video(
    video_id="abc", title="t", url="u", channel_id=ID, channel_name="OpenAI", published_at=NOW
)


class FakeTranscripts(list):
    def find_transcript(self, languages):
        return next(t for code in languages for t in self if t.language_code == code)


def transcript(language, *lines):
    return SimpleNamespace(
        language_code=language, fetch=lambda: [SimpleNamespace(text=line) for line in lines]
    )


@pytest.mark.parametrize(
    ("available", "expected"),
    [
        ([transcript("de", "hallo"), transcript("en", "hello\nthere", "world")], "hello there world"),
        ([transcript("de", "hallo")], "hallo"),
    ],
)
def test_transcript_prefers_english_then_any_language(available, expected):
    api = SimpleNamespace(list=lambda video_id: FakeTranscripts(available))
    assert add_transcript(VIDEO, api).transcript == expected


def test_missing_transcript_is_recorded_not_raised():
    def fail(video_id):
        raise TranscriptsDisabled(video_id)

    video = add_transcript(VIDEO, SimpleNamespace(list=fail))
    assert video.transcript is None
    assert video.transcript_error == "TranscriptsDisabled"

# Click inside a block and press Shift+Enter. Run them from top to bottom.

# %% 1. Set up
from ai_news_aggregator_copy.config import YOUTUBE_CHANNELS
from ai_news_aggregator_copy.services.youtube import YouTubeScraper

scraper = YouTubeScraper()

# %% 2. Get recent videos with transcripts
videos = scraper.scrape(YOUTUBE_CHANNELS, hours=72)
for video in videos:
    print(video.published_at, video.channel_name, "-", video.title)

# %% 3. Read the newest transcript
if videos and videos[0].transcript:
    print(videos[0].transcript.text)
else:
    print("No video or no transcript. Try more hours.")

# AI News Aggregator

This project will collect AI news from several sources and turn it into a daily digest. So far, the YouTube part is built: `YouTubeScraper` (in `src/ai_news_aggregator_copy/services/youtube.py`) takes a list of channels, finds their IDs, reads their RSS feeds for videos from the last 24 hours, and fetches the transcripts. The results are checked with two Pydantic models, `ChannelVideo` and `Transcript`. The project runs on Python 3.13 with `uv`, has tests for the scraper, and includes a Docker setup for a local Postgres database, though nothing is saved to it yet. To try it, run `uv sync`, list your channels in `src/ai_news_aggregator_copy/config.py`, then run `uv run python -m ai_news_aggregator_copy.services.youtube`. Other news sources, AI summaries, and email delivery are still to come.



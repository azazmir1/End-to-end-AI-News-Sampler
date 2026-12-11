# AI News Aggregator

Collects AI news from YouTube, OpenAI and Anthropic every day, summarizes it with Gemini, ranks it for you and emails you the best 10 stories.

## Set up

You need Docker, [uv](https://docs.astral.sh/uv/), a free Gemini API key and a Gmail app password.

1. Copy `docker/example.env` to `.env` in the main folder and fill it in.
2. Start the database: `docker compose --env-file .env -f docker/docker-compose.yml up -d`
3. Create the tables: `uv run python -m ai_news_aggregator_copy.db.create_tables`
4. Put your name and interests in `src/ai_news_aggregator_copy/user_profile.md`, and your YouTube channels in `config.py` next to it.

## Run

```
uv run python -m ai_news_aggregator_copy.runner
```

This runs three steps, all in `src/ai_news_aggregator_copy/services/`:

1. `process_news.py` collects articles and videos from the last 24 hours and saves them.
2. `process_digest.py` writes a short summary of each new one.
3. `process_email.py` ranks the summaries from the last 24 hours and emails the best.

Run the tests with `uv run pytest`.

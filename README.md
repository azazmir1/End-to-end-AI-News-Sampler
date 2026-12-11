# AI News Aggregator

Collects AI news from YouTube, OpenAI and Anthropic every day, summarizes it with Claude, ranks it for you and emails you the best 10 stories.

## Set up

You need Docker, [uv](https://docs.astral.sh/uv/), a Claude API key and a Gmail app password.

1. Copy `docker/example.env` to `.env` in the main folder and fill it in.
2. Start the database: `docker compose --env-file .env -f docker/docker-compose.yml up -d`
3. Create the tables: `uv run python -m ai_news_aggregator_copy.db.create_tables`
4. Put your name and interests in `src/ai_news_aggregator_copy/user_profile.md`, and your YouTube channels in `config.py` next to it.

## Run

```
uv run python -m ai_news_aggregator_copy.runner
```

This runs three steps, all in `src/ai_news_aggregator_copy/services/`:

1. `process_news.py` collects articles and videos from the last three days and saves the new ones.
2. `process_digest.py` writes a short summary of each new one.
3. `process_email.py` ranks the summaries you haven't been sent yet and emails the best.

Run the tests with `uv run pytest`.

## Daily run and CI/CD

GitHub Actions does this for free. The two workflows are in `.github/workflows/`:

- `tests.yml` runs the tests on every push, with a temporary Postgres database.
- `daily-digest.yml` runs the pipeline every day at 7:17 AM Chicago time, using the code on `main`. Merging to `main` is all it takes to deploy a change.

To set it up:

1. Create a Postgres 18 project on [Neon](https://neon.com) and copy its connection string, with connection pooling off.
2. In the GitHub repo, go to Settings > Secrets and variables > Actions and add `DATABASE_URL` (the Neon connection string), `ANTHROPIC_API_KEY`, `GMAIL_ADDRESS` and `GMAIL_APP_PASSWORD`.
3. Open the Actions tab, choose "Daily digest" and press "Run workflow" to try it.

Good to know:

- In a public repo, anyone can read the run logs, including the summaries. GitHub hides the secrets.
- YouTube often blocks cloud servers. If a transcript can't be downloaded within a day, the summary is based on the video's description.
- GitHub turns off the schedule in a public repo after 60 days without activity. Turn it back on in the Actions tab.

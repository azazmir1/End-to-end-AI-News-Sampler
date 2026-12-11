# AI News Aggregator

I wanted one short email each morning with the AI news that actually matters to me, instead of checking YouTube and a handful of blogs every day. So I built this.

Every morning it collects new videos and posts from OpenAI and Anthropic, has Claude summarize each one, ranks them against my interests and emails me the top 10. It runs for free on GitHub Actions, so my laptop doesn't need to be on.

## How it works

```mermaid
flowchart LR
    subgraph Sources
        YT[YouTube channels]
        OA[OpenAI news]
        AN[Anthropic news]
    end

    subgraph App["Daily run (GitHub Actions)"]
        direction TB
        S1[Collect] --> S2[Summarize] --> S3[Rank and email]
    end

    Sources --> S1
    S1 <--> DB[(Postgres on Neon)]
    S2 <--> DB
    S3 <--> DB
    S2 <-.-> C[Claude API]
    S3 <-.-> C
    S3 --> G[Gmail] --> Me((My inbox))
```

The run has three steps, and each one only works on what the database says is still left to do:

1. **Collect.** Fetches videos and articles from the last three days, plus YouTube transcripts and the full text of each article, and saves anything new. Things already saved are skipped.
2. **Summarize.** Claude writes a short title and a two or three sentence summary for every item that doesn't have one yet.
3. **Rank and email.** Claude scores every summary I haven't been sent yet against my profile ([`user_profile.md`](src/ai_news_aggregator_copy/user_profile.md)), writes a short introduction, and the top 10 go out through Gmail. Everything that was ranked is marked as emailed, so nothing comes twice.

Because the database remembers what's been done, a run can stop halfway or be skipped and the next one just picks up where it left off.

## Project layout

```
src/ai_news_aggregator_copy/
├── runner.py        # runs the three steps in order
├── config.py        # YouTube channels and file paths
├── user_profile.md  # who the digest is for, used for ranking
├── services/        # fetching news, the three steps, sending email
├── agents/          # the Claude parts: summarize, rank, write the email
└── db/              # tables and all the database queries
tests/               # 59 tests, with fakes for Claude, Gmail and the websites
.github/workflows/   # the daily run and the tests
docker/              # a local Postgres for development
```

The stack is Python 3.13 with uv, Postgres with SQLAlchemy, Pydantic for the data models and Claude Haiku for all the AI work. Claude's answers come back as Pydantic models, so a bad answer fails loudly instead of ending up in my inbox.

## Running it on your own machine

You need [uv](https://docs.astral.sh/uv/), a Claude API key, a Gmail [app password](https://myaccount.google.com/apppasswords) and a Postgres database: either Docker or a free [Neon](https://neon.com) project.

1. Copy `docker/example.env` to `.env` and fill it in. `DATABASE_URL` decides which database the app uses.
2. If you're using Docker, start Postgres with `docker compose --env-file .env -f docker/docker-compose.yml up -d`.
3. Create the tables with `uv run python -m ai_news_aggregator_copy.db.create_tables`.
4. Put your own name and interests in `user_profile.md`, and your YouTube channels in `config.py`.
5. Run it with `uv run python -m ai_news_aggregator_copy.runner`.

Run the tests with `uv run pytest`. They never call the real Claude, Gmail or news sites, but the database tests do need Postgres.

## Deployment and CI/CD

Everything runs on GitHub Actions, using the two workflows in `.github/workflows/`:

- **`tests.yml`** runs the tests on every push, against a throwaway Postgres.
- **`daily-digest.yml`** runs the app every day at 7:17 AM Chicago time, using whatever is on `main`.

So deploying a change is just merging it into `main`. You can also start a run any time from the Actions tab with "Run workflow".

To set it up on your own fork, add four secrets under Settings > Secrets and variables > Actions: `DATABASE_URL`, `ANTHROPIC_API_KEY`, `GMAIL_ADDRESS` and `GMAIL_APP_PASSWORD`.

It costs nothing apart from a few cents a day of Claude usage: GitHub Actions is free for public repos, and the database fits easily in Neon's free plan.

## Things to know

- YouTube blocks most cloud servers from downloading transcripts. If a transcript still isn't there after a day, the video is summarized from its description instead.
- In a public repo, anyone can read the run logs, including the summaries. GitHub hides the secrets.
- GitHub turns off scheduled runs in a public repo after 60 days without activity. You can turn it back on in the Actions tab.

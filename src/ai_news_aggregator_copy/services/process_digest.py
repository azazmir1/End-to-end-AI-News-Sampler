"""Writes a digest entry for every saved article and video that doesn't have one yet."""

import json
import logging

from openai import ContentFilterFinishReasonError, LengthFinishReasonError, RateLimitError

from ai_news_aggregator_copy.agents.digest_agent import DigestAgent
from ai_news_aggregator_copy.db.connection import SessionLocal
from ai_news_aggregator_copy.db.repository import Repository

logger = logging.getLogger(__name__)

# These are a problem with one item only. Anything else, like a wrong API key, stops the run.
ITEM_ERRORS = (ContentFilterFinishReasonError, LengthFinishReasonError, ValueError)


def process_digest() -> None:
    """Each entry is saved right away, so if a run stops halfway, the next one carries on."""
    agent = DigestAgent()
    with SessionLocal() as session:
        items = Repository(session).get_items_without_digest()
    added = 0
    for item in items:
        # The agent sees every column of the row.
        record = {column.name: getattr(item, column.name) for column in item.__table__.columns}
        try:
            digest = agent.summarize(json.dumps(record, default=str, ensure_ascii=False))
        except RateLimitError as error:
            logger.warning("Stopping, the API limit is used up. Run again later. (%s)", error)
            break
        except ITEM_ERRORS as error:
            logger.warning("No digest for %s: %s", item.url, error)
            continue
        with SessionLocal.begin() as session:
            Repository(session).add_digest(item, digest)
        added += 1
        print(f"{digest.title}\n  {digest.summary}\n  {item.url}\n")
    print(f"digests: needed {len(items)}, got {added}")


if __name__ == "__main__":
    process_digest()

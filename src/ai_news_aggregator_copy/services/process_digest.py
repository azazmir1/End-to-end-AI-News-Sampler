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
    logger.info("%d item(s) need a digest", len(items))
    added = 0
    for number, item in enumerate(items, start=1):
        logger.info("[%d/%d] %s: %s", number, len(items), item.__tablename__, item.title)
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
        logger.info("Saved: %s\n%s\n", digest.title, digest.summary)
    logger.info("Finished: needed %d, got %d", len(items), added)


if __name__ == "__main__":
    logging.basicConfig(format="%(asctime)s %(levelname)s %(message)s", datefmt="%H:%M:%S")
    logger.setLevel(logging.INFO)
    process_digest()

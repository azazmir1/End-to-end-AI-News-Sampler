"""Ranks the newest digests by how much they matter to the reader in user_profile.md."""

import logging

from ai_news_aggregator_copy.agents.editor_agent import EditorAgent, RankedDigest
from ai_news_aggregator_copy.db.connection import SessionLocal
from ai_news_aggregator_copy.db.repository import Repository

logger = logging.getLogger(__name__)


def rank_digests(hours: int = 24) -> list[RankedDigest]:
    with SessionLocal() as session:
        digests = Repository(session).get_recent_digests(hours)
    logger.info("%d digest(s) from the last %d hours to rank", len(digests), hours)
    if not digests:
        return []
    ranked = EditorAgent().rank(digests)
    for digest in ranked:
        logger.info("#%d [%d/100] %s\n%s\n", digest.rank, digest.score, digest.title, digest.reason)
    return ranked


if __name__ == "__main__":
    logging.basicConfig(format="%(asctime)s %(levelname)s %(message)s", datefmt="%H:%M:%S")
    logger.setLevel(logging.INFO)
    rank_digests()

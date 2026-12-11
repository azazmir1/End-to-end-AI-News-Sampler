"""Ranks the newest digests for the reader, writes the email and sends it."""

import logging

from ai_news_aggregator_copy.agents.editor_agent import EditorAgent
from ai_news_aggregator_copy.agents.email_agent import EmailAgent
from ai_news_aggregator_copy.db.connection import SessionLocal
from ai_news_aggregator_copy.db.repository import Repository
from ai_news_aggregator_copy.services.gmail import Gmail

logger = logging.getLogger(__name__)


def process_email(hours: int = 24) -> None:
    gmail = Gmail()  # first, so missing settings show up before the slow AI steps
    with SessionLocal() as session:
        digests = Repository(session).get_recent_digests(hours)
    if not digests:
        logger.info("No digests from the last %d hours, so no email was sent", hours)
        return

    logger.info("Ranking %d digest(s)", len(digests))
    ranked = EditorAgent().rank(digests)
    for digest in ranked:
        logger.info("#%d [%d/100] %s", digest.rank, digest.score, digest.title)

    email = EmailAgent().write(ranked)
    gmail.send(email)
    logger.info("Sent an email with %d article(s)", email.top_n)

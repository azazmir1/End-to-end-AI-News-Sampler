"""Ranks the digests that haven't been emailed yet, writes the email and sends it."""

import logging

from ai_news_aggregator_copy.agents.editor_agent import EditorAgent
from ai_news_aggregator_copy.agents.email_agent import EmailAgent
from ai_news_aggregator_copy.db.connection import SessionLocal
from ai_news_aggregator_copy.db.repository import Repository
from ai_news_aggregator_copy.services.gmail import Gmail

logger = logging.getLogger(__name__)


def process_email() -> None:
    gmail = Gmail()  # first, so missing settings show up before the slow AI steps
    with SessionLocal() as session:
        digests = Repository(session).get_unsent_digests()
    if not digests:
        logger.info("No new digests, so no email was sent")
        return

    logger.info("Ranking %d digest(s)", len(digests))
    ranked = EditorAgent().rank(digests)
    for digest in ranked:
        logger.info("#%d [%d/100] %s", digest.rank, digest.score, digest.title)

    email = EmailAgent().write(ranked)
    gmail.send(email)
    # Includes the ones that didn't make the top 10, so they don't come back tomorrow.
    with SessionLocal.begin() as session:
        Repository(session).mark_emailed(digests)
    logger.info("Sent an email with %d article(s)", email.top_n)

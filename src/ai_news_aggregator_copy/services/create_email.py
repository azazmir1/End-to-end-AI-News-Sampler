"""Creates the content of the daily email from the best-ranked digests. Doesn't send anything."""

import logging

from ai_news_aggregator_copy.agents.email_agent import Email, EmailAgent
from ai_news_aggregator_copy.services.rank_digests import rank_digests


def create_email(hours: int = 24) -> Email | None:
    """None if there is no news, so no email is needed."""
    ranked = rank_digests(hours)
    return EmailAgent().write(ranked) if ranked else None


if __name__ == "__main__":
    logging.basicConfig(format="%(asctime)s %(levelname)s %(message)s", datefmt="%H:%M:%S")
    logging.getLogger("ai_news_aggregator_copy").setLevel(logging.INFO)
    if email := create_email():
        print(f"{email.greeting}\n\n{email.introduction}\n")
        for article in email.articles:
            print(f"{article.rank}. {article.title}\n{article.summary}\n{article.url}\n")

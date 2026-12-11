"""The whole pipeline, made to run once a day:

    uv run python -m ai_news_aggregator_copy.runner
"""

import logging

from ai_news_aggregator_copy.services.process_digest import process_digest
from ai_news_aggregator_copy.services.process_email import process_email
from ai_news_aggregator_copy.services.process_news import process_news


def run(hours: int = 72) -> None:  # three days, to catch up if a daily run was skipped
    process_news(hours)  # 1. collect articles and videos, and save them
    process_digest()  # 2. summarize the new ones
    process_email()  # 3. rank the summaries you haven't been sent yet and email the best


if __name__ == "__main__":
    logging.basicConfig(format="%(asctime)s %(levelname)s %(message)s", datefmt="%H:%M:%S")
    logging.getLogger("ai_news_aggregator_copy").setLevel(logging.INFO)
    run()

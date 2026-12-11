from unittest.mock import MagicMock

import httpx2
from anthropic import RateLimitError

from ai_news_aggregator_copy.agents.digest_agent import Digest
from ai_news_aggregator_copy.db.models import OpenAIArticleRow
from ai_news_aggregator_copy.services import process_digest as module


def test_bad_items_are_skipped_and_the_rate_limit_stops_the_run(monkeypatch, caplog):
    caplog.set_level("INFO")
    urls = ("bad", "good", "limit", "never-reached")
    items = [OpenAIArticleRow(url=url, title=f"title {url}", markdown="full text") for url in urls]
    sent, saved = [], []

    class FakeAgent:
        def summarize(self, record):
            sent.append(record)
            if '"bad"' in record:
                raise ValueError("refused")
            if '"limit"' in record:
                response = httpx2.Response(429, request=httpx2.Request("POST", "https://example.com"))
                raise RateLimitError("limit reached", response=response, body=None)
            return Digest(title="T", summary="S")

    repository = MagicMock()
    repository.get_items_without_digest.return_value = items
    repository.add_digest.side_effect = lambda item, digest: saved.append((item.url, digest.title))
    monkeypatch.setattr(module, "DigestAgent", FakeAgent)
    monkeypatch.setattr(module, "SessionLocal", MagicMock())
    monkeypatch.setattr(module, "Repository", lambda session: repository)

    module.process_digest()

    assert "title good" in sent[1] and "full text" in sent[1]
    assert len(sent) == 3
    assert saved == [("good", "T")]
    assert "[2/4] openai_articles: title good" in caplog.text
    assert "needed 4, got 1" in caplog.text

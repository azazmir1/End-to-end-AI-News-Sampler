"""Nothing is sent to Google: the connection is replaced by a fake one."""

import json
from datetime import date
from unittest.mock import MagicMock

import httpx
import pytest
from openai import OpenAI

from ai_news_aggregator_copy.agents import email_agent
from ai_news_aggregator_copy.agents.editor_agent import RankedDigest
from ai_news_aggregator_copy.agents.email_agent import EmailAgent, greeting
from ai_news_aggregator_copy.services import create_email as module


@pytest.fixture(autouse=True)
def profile(monkeypatch, tmp_path):
    file = tmp_path / "profile.md"
    file.write_text("Name: Dave\n\n# Background\n")
    monkeypatch.setattr(email_agent, "USER_PROFILE_FILE", file)
    return file


def test_email_has_the_top_10_and_the_introduction():
    requests = []

    def respond(request):
        requests.append(json.loads(request.content))
        message = {"role": "assistant", "content": '{"introduction": "Big day."}'}
        return httpx.Response(200, json={
            "id": "c", "object": "chat.completion", "created": 0, "model": "gemini",
            "choices": [{"index": 0, "finish_reason": "stop", "message": message}],
        })

    http = httpx.Client(transport=httpx.MockTransport(respond))
    ranked = [
        RankedDigest(rank=n, score=100 - n, reason=f"reason {n}", title=f"title {n}", summary="S", url=f"url {n}")
        for n in range(1, 13)
    ]
    email = EmailAgent(OpenAI(api_key="fake", base_url=EmailAgent.BASE_URL, http_client=http)).write(ranked)

    assert email.greeting.startswith("Hey Dave, ")
    assert email.introduction == "Big day."
    assert email.articles == ranked[:10]
    sent = requests[0]["messages"][1]["content"]
    assert "title 10" in sent and "title 11" not in sent


def test_greeting_has_the_name_and_date():
    expected = "Hey Dave, here is your daily digest of AI news for December 5, 2026."
    assert greeting(date(2026, 12, 5)) == expected


def test_profile_without_a_name_raises(profile):
    profile.write_text("Name:\n# Background\n")
    with pytest.raises(ValueError, match="Name: Dave"):
        greeting(date(2026, 12, 5))


def test_no_news_means_no_email(monkeypatch):
    agent = MagicMock()
    monkeypatch.setattr(module, "rank_digests", lambda hours: [])
    monkeypatch.setattr(module, "EmailAgent", agent)
    assert module.create_email() is None
    agent.assert_not_called()

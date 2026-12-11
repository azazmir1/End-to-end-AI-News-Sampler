"""Runs the real OpenAI library against a fake server, so nothing is sent to Google."""

import json

import httpx
import pytest
from openai import OpenAI

from ai_news_aggregator_copy.agents.digest_agent import INSTRUCTIONS, Digest, DigestAgent


def agent_that_gets(message, requests):
    def respond(request):
        requests.append(request)
        choice = {"index": 0, "finish_reason": "stop", "message": {"role": "assistant", **message}}
        return httpx.Response(200, json={
            "id": "c", "object": "chat.completion", "created": 0, "model": "gemini", "choices": [choice],
        })

    http = httpx.Client(transport=httpx.MockTransport(respond))
    return DigestAgent(OpenAI(api_key="fake", base_url=DigestAgent.BASE_URL, http_client=http))


def test_summarize_sends_the_record_and_returns_a_digest():
    requests = []
    agent = agent_that_gets({"content": '{"title": "T", "summary": "S"}'}, requests)

    assert agent.summarize("the record") == Digest(title="T", summary="S")

    body = json.loads(requests[0].content)
    assert str(requests[0].url) == "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
    assert body["model"] == "gemini-4-hydrogen"
    assert [message["content"] for message in body["messages"]] == [INSTRUCTIONS, "the record"]
    assert body["response_format"]["type"] == "json_schema"
    assert body["response_format"]["json_schema"]["schema"]["required"] == ["title", "summary"]


def test_refusal_raises():
    with pytest.raises(ValueError, match="refused"):
        agent_that_gets({"content": None, "refusal": "No"}, []).summarize("the record")

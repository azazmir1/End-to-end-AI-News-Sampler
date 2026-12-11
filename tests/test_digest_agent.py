import pytest
from anthropic import BadRequestError
from fake_claude import fake_claude

from ai_news_aggregator_copy.agents.digest_agent import INSTRUCTIONS, Digest, DigestAgent


def test_summarize_sends_the_record_and_returns_a_digest():
    requests = []
    agent = DigestAgent(fake_claude({"title": "T", "summary": "S"}, requests=requests))

    assert agent.summarize("the record") == Digest(title="T", summary="S")

    body = requests[0]
    assert body["model"] == DigestAgent.MODEL
    assert body["system"] == INSTRUCTIONS
    assert body["messages"] == [{"role": "user", "content": "the record"}]
    assert body["output_config"]["format"]["type"] == "json_schema"
    assert body["output_config"]["format"]["schema"]["required"] == ["title", "summary"]


@pytest.mark.parametrize("stop_reason", ["refusal", "max_tokens"])
def test_no_answer_raises(stop_reason):
    with pytest.raises(ValueError, match=stop_reason):
        DigestAgent(fake_claude(stop_reason=stop_reason)).summarize("the record")


def test_api_errors_are_not_hidden():
    with pytest.raises(BadRequestError):
        DigestAgent(fake_claude(status=400)).summarize("the record")

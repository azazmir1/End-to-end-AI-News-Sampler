"""Nothing is sent to Google: the connection is replaced by a fake one."""

import json
from unittest.mock import MagicMock

import httpx
import pytest
from openai import OpenAI
from pydantic import ValidationError

from ai_news_aggregator_copy.agents.editor_agent import EditorAgent
from ai_news_aggregator_copy.config import USER_PROFILE_FILE
from ai_news_aggregator_copy.db.models import DigestRow
from ai_news_aggregator_copy.services import rank_digests as module

DIGESTS = [DigestRow(id=id, title=f"title {id}", summary=f"summary {id}", url=f"url {id}") for id in (1, 2, 3)]


def rank(scores, requests=None):
    """Ranks DIGESTS with a model that answers with these (id, score) pairs."""
    answer = {"scores": [{"id": id, "reason": f"reason {id}", "score": score} for id, score in scores]}

    def respond(request):
        if requests is not None:
            requests.append(json.loads(request.content))
        message = {"role": "assistant", "content": json.dumps(answer)}
        return httpx.Response(200, json={
            "id": "c", "object": "chat.completion", "created": 0, "model": "gemini",
            "choices": [{"index": 0, "finish_reason": "stop", "message": message}],
        })

    http = httpx.Client(transport=httpx.MockTransport(respond))
    return EditorAgent(OpenAI(api_key="fake", base_url=EditorAgent.BASE_URL, http_client=http)).rank(DIGESTS)


def test_highest_score_comes_first_with_details_from_the_database():
    requests = []
    ranked = rank([(1, 20), (2, 90), (3, 55)], requests)

    assert [(d.rank, d.score, d.title) for d in ranked] == [(1, 90, "title 2"), (2, 55, "title 3"), (3, 20, "title 1")]
    assert (ranked[0].reason, ranked[0].summary, ranked[0].url) == ("reason 2", "summary 2", "url 2")

    system, user = [message["content"] for message in requests[0]["messages"]]
    assert USER_PROFILE_FILE.read_text() in system
    assert json.loads(user)[0] == {"id": 1, "title": "title 1", "summary": "summary 1"}


@pytest.mark.parametrize("ids", [(1, 2), (1, 2, 2), (1, 2, 3, 3), (1, 2, 99)])
def test_missing_repeated_or_made_up_ids_raise(ids):
    with pytest.raises(ValueError, match="exactly once"):
        rank([(id, 50) for id in ids])


def test_scores_outside_the_range_raise():
    with pytest.raises(ValidationError):
        rank([(1, 101), (2, 50), (3, 50)])


def test_no_digests_means_no_ai_call(monkeypatch):
    repository = MagicMock()
    repository.get_recent_digests.return_value = []
    agent = MagicMock()
    monkeypatch.setattr(module, "SessionLocal", MagicMock())
    monkeypatch.setattr(module, "Repository", lambda session: repository)
    monkeypatch.setattr(module, "EditorAgent", agent)

    assert module.rank_digests() == []
    repository.get_recent_digests.assert_called_once_with(24)
    agent.assert_not_called()

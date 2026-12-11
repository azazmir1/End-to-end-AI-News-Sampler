"""The real Anthropic library with a fake server behind it, so nothing is sent to Anthropic."""

import json

import httpx2
from anthropic import Anthropic


def fake_claude(answer=None, status=200, stop_reason="end_turn", requests=None) -> Anthropic:
    """A client that gets `answer` as its reply. Adds the body of each request to `requests`."""

    def respond(request):
        if requests is not None:
            requests.append(json.loads(request.content))
        if status != 200:
            return httpx2.Response(status, json={"type": "error", "error": {"type": "e", "message": "failed"}})
        # Claude can think before it answers, so the answer isn't always the first block.
        content = [{"type": "thinking", "thinking": "", "signature": "s"}]
        if answer is not None:
            content.append({"type": "text", "text": json.dumps(answer)})
        return httpx2.Response(200, json={
            "id": "m", "type": "message", "role": "assistant", "model": "claude", "content": content,
            "stop_reason": stop_reason, "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 1},
        })

    http = httpx2.Client(transport=httpx2.MockTransport(respond))
    return Anthropic(api_key="fake", http_client=http, max_retries=0)

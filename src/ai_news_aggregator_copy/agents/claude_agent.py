"""What every agent shares: the connection to Claude and how to ask it a question."""

from anthropic import Anthropic
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from ai_news_aggregator_copy.config import ENV_FILE


class ClaudeSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore")

    anthropic_api_key: str = Field(min_length=1)


class ClaudeAgent:
    MODEL = "claude-haiku-5-5"  # fast and cheap. For better writing, try claude-opus-5-5

    def __init__(self, client: Anthropic | None = None) -> None:
        self._client = client or Anthropic(
            api_key=ClaudeSettings().anthropic_api_key,
            timeout=120,  # seconds, then it tries again, so a stuck request can't hold up the run
            max_retries=5,
        )

    def _ask[Answer: BaseModel](self, instructions: str, message: str, answer: type[Answer]) -> Answer:
        """Sends one message. The reply always has the shape of the `answer` model."""
        response = self._client.messages.parse(
            model=self.MODEL,
            max_tokens=16000,  # includes the model's thinking
            system=instructions,
            messages=[{"role": "user", "content": message}],
            output_format=answer,
        )
        if response.stop_reason == "refusal" or response.parsed_output is None:
            raise ValueError(f"Claude didn't return an answer (stop reason: {response.stop_reason})")
        return response.parsed_output

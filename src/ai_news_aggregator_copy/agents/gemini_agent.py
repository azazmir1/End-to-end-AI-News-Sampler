"""What every agent shares: the connection to Gemini and how to ask it a question.

Google's API accepts calls from the OpenAI library, so that's what this uses.
"""

from openai import OpenAI
from pydantic import BaseModel
from pydantic_settings import BaseSettings, SettingsConfigDict

from ai_news_aggregator_copy.config import ENV_FILE


class GeminiSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore")

    gemini_api_key: str


class GeminiAgent:
    MODEL = "gemini-4-hydrogen"  # free of charge on Gemini's free tier
    BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"

    def __init__(self, client: OpenAI | None = None) -> None:
        self._client = client or OpenAI(
            api_key=GeminiSettings().gemini_api_key,
            base_url=self.BASE_URL,
            timeout=120,  # seconds, then it tries again, so a stuck request can't hold up the run
            max_retries=10,  # the free tier limits requests per minute, so wait and try again
        )

    def _ask[Answer: BaseModel](self, instructions: str, message: str, answer: type[Answer]) -> Answer:
        """Sends one message. The reply always has the shape of the `answer` model."""
        completion = self._client.chat.completions.parse(
            model=self.MODEL,
            messages=[
                {"role": "system", "content": instructions},
                {"role": "user", "content": message},
            ],
            response_format=answer,
        )
        parsed = completion.choices[0].message.parsed
        if parsed is None:
            raise ValueError("The model didn't return an answer (it may have refused)")
        return parsed

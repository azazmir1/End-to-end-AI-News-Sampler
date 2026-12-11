"""Settings you edit by hand."""

from pathlib import Path

# Passwords and API keys live in this file, which git ignores.
ENV_FILE = Path(__file__).resolve().parents[2] / ".env"

# Who the digest is for. Edit this file to change how the news is ranked.
USER_PROFILE_FILE = Path(__file__).resolve().parent / "user_profile.md"

# Each entry can be a handle ("@OpenAI"), a channel URL, or a channel ID ("UC...").
YOUTUBE_CHANNELS = [
    "@OpenAI",
    "@anthropic-ai",
]

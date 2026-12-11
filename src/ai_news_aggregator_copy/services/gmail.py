"""Sends the digest from your Gmail account to yourself. Knows nothing about where it came from."""

import smtplib
from datetime import date
from email.message import EmailMessage
from pathlib import Path

from jinja2 import Template
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from ai_news_aggregator_copy.agents.email_agent import Email
from ai_news_aggregator_copy.config import ENV_FILE

TEMPLATE_FILE = Path(__file__).parent / "email_template.html"


class GmailSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore")

    gmail_address: str = Field(min_length=1)
    gmail_app_password: str = Field(min_length=1)


class Gmail:
    def __init__(self) -> None:
        self._settings = GmailSettings()

    def send(self, email: Email) -> None:
        # Google shows the app password with spaces in it, which aren't part of the password.
        password = "".join(self._settings.gmail_app_password.split())
        with smtplib.SMTP_SSL("smtp.gmail.com", timeout=30) as smtp:
            smtp.login(self._settings.gmail_address, password)
            smtp.send_message(self._message(email))

    def _message(self, email: Email) -> EmailMessage:
        """Contains the email twice: formatted, and as plain text for apps that can't show that."""
        # autoescape shows any HTML inside a title or summary as plain text
        html = Template(TEMPLATE_FILE.read_text(), autoescape=True).render(email=email)
        message = EmailMessage()
        message["Subject"] = f"Your AI news digest, {date.today():%d %b %Y}"
        message["From"] = message["To"] = self._settings.gmail_address
        message.set_content(email.to_markdown())
        message.add_alternative(html, subtype="html")
        return message

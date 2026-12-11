"""Nothing is sent: the connection to Gmail is replaced by a fake."""

from unittest.mock import MagicMock

import pytest
from pydantic import ValidationError

from ai_news_aggregator_copy.agents.editor_agent import RankedDigest
from ai_news_aggregator_copy.agents.email_agent import Email
from ai_news_aggregator_copy.services import gmail as module


@pytest.fixture(autouse=True)
def settings(monkeypatch):
    monkeypatch.setenv("GMAIL_ADDRESS", "dave@example.com")
    monkeypatch.setenv("GMAIL_APP_PASSWORD", "abcd efgh\xa0ijkl mnop")


def test_sends_html_and_plain_text_to_yourself(monkeypatch):
    smtp = MagicMock()
    monkeypatch.setattr(module.smtplib, "SMTP_SSL", smtp)
    article = RankedDigest(
        rank=1, score=90, reason="R", title="New *model*", summary="<b>Cheap</b>.", url="https://www.example.com/a"
    )
    module.Gmail().send(Email(greeting="Hey Dave.", introduction="Big day.", articles=[article], total_ranked=1))

    connection = smtp.return_value.__enter__.return_value
    connection.login.assert_called_once_with("dave@example.com", "abcdefghijklmnop")
    message = connection.send_message.call_args.args[0]
    assert message["From"] == message["To"] == "dave@example.com"
    html = message.get_body(["html"]).get_content()
    assert "Hey Dave." in html and "Big day." in html
    assert ">New *model*</h2>" in html  # symbols in a title aren't read as formatting
    assert "<em>example.com</em>" in html
    assert 'href="https://www.example.com/a"' in html
    assert "Showing 1 of 1" in html
    assert "<b>" not in html  # HTML from an article is shown as text, not run
    assert "## New *model*" in message.get_body(["plain"]).get_content()


def test_missing_password_raises(monkeypatch):
    monkeypatch.setenv("GMAIL_APP_PASSWORD", "")
    with pytest.raises(ValidationError, match="gmail_app_password"):
        module.Gmail()

from unittest.mock import MagicMock

import pytest

from ai_news_aggregator_copy.services import process_email as module


@pytest.fixture
def fakes(monkeypatch):
    fakes = MagicMock()
    for name in ("SessionLocal", "Repository", "EditorAgent", "EmailAgent", "Gmail"):
        monkeypatch.setattr(module, name, getattr(fakes, name))
    return fakes


def test_ranks_writes_and_sends(fakes):
    fakes.EditorAgent().rank.return_value = [MagicMock(rank=1, score=90, title="T")]
    fakes.EmailAgent().write.return_value.top_n = 1

    module.process_email()

    get_digests = fakes.Repository().get_unsent_digests
    fakes.EditorAgent().rank.assert_called_once_with(get_digests.return_value)
    fakes.EmailAgent().write.assert_called_once_with(fakes.EditorAgent().rank.return_value)
    fakes.Gmail().send.assert_called_once_with(fakes.EmailAgent().write.return_value)
    fakes.Repository().mark_emailed.assert_called_once_with(get_digests.return_value)


def test_digests_stay_unsent_if_sending_fails(fakes):
    fakes.Gmail().send.side_effect = OSError("no internet")
    with pytest.raises(OSError):
        module.process_email()
    fakes.Repository().mark_emailed.assert_not_called()


def test_no_digests_means_no_ai_and_no_email(fakes):
    fakes.Repository().get_unsent_digests.return_value = []
    module.process_email()
    fakes.EditorAgent.assert_not_called()
    fakes.Gmail().send.assert_not_called()


def test_missing_gmail_settings_stop_it_before_the_ai_steps(fakes):
    fakes.Gmail.side_effect = ValueError("no password")
    with pytest.raises(ValueError):
        module.process_email()
    fakes.EditorAgent.assert_not_called()

from ai_news_aggregator_copy import runner


def test_runs_every_step_in_order(monkeypatch):
    calls = []
    monkeypatch.setattr(runner, "process_news", lambda hours: calls.append(("news", hours)))
    monkeypatch.setattr(runner, "process_digest", lambda: calls.append("digest"))
    monkeypatch.setattr(runner, "process_email", lambda hours: calls.append(("email", hours)))
    runner.run()
    assert calls == [("news", 24), "digest", ("email", 24)]

import json

import httpx
import pytest

from hermes_cinema import health


@pytest.fixture
def checks(monkeypatch):
    monkeypatch.setattr(health, "check_letterboxd_rss", lambda: "50 entrées")
    monkeypatch.setattr(health, "check_tmdb", lambda: "OK")
    monkeypatch.setattr(health, "check_allocine_showtimes", lambda client, today: "20 films")
    monkeypatch.setattr(health, "check_allocine_releases", lambda client, today: "15 sorties")

    def broken(client):
        raise health.CheckFailed("critiques presse illisibles")

    monkeypatch.setattr(health, "check_allocine_reviews", broken)


def test_smoke_records_failure_and_alerts(conn, checks, monkeypatch):
    sent = []
    monkeypatch.setattr(health, "send_telegram", sent.append)
    result = health.smoke(conn, notify=True, allocine=object())
    assert result["ok"] is False
    assert [c["ok"] for c in result["checks"]] == [True, True, True, True, False]
    assert sent == [result["alert"]]
    assert "AlloCiné critiques : critiques presse illisibles" in result["alert"]
    run = conn.execute("SELECT * FROM source_runs WHERE source = 'smoke'").fetchone()
    assert (run["status"], run["items"]) == ("error", 4)
    assert "illisibles" in run["error"]


def test_smoke_ok_sends_nothing(conn, monkeypatch, checks):
    monkeypatch.setattr(health, "check_allocine_reviews", lambda client: "OK")
    monkeypatch.setattr(health, "send_telegram", lambda text: pytest.fail("no alert expected"))
    result = health.smoke(conn, notify=True, allocine=object())
    assert result["ok"] is True and result["alert"] is None
    status = conn.execute("SELECT status FROM source_runs WHERE source = 'smoke'").fetchone()[0]
    assert status == "ok"


def test_unexpected_errors_are_reported(monkeypatch, checks):
    def boom():
        raise httpx.ConnectError("no network")

    monkeypatch.setattr(health, "check_tmdb", boom)
    tmdb = next(c for c in health.run_checks(allocine=object()) if c.name == "TMDB")
    assert (tmdb.ok, tmdb.detail) == (False, "ConnectError: no network")


def test_send_telegram(monkeypatch):
    monkeypatch.setattr(health.settings, "telegram_bot_token", "123:abc")
    monkeypatch.setattr(health.settings, "telegram_chat_id", "42")
    seen = []

    def handler(request):
        seen.append((request.url.path, json.loads(request.content)))
        return httpx.Response(200, json={"ok": True})

    health.send_telegram("hello", transport=httpx.MockTransport(handler))
    assert seen == [("/bot123:abc/sendMessage", {"chat_id": "42", "text": "hello"})]


def test_send_telegram_requires_settings(monkeypatch):
    monkeypatch.setattr(health.settings, "telegram_bot_token", "")
    with pytest.raises(ValueError):
        health.send_telegram("hello")

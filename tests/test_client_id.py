"""Tests for client identifier extraction."""

from unittest.mock import MagicMock

from app.deps import client_identifier


def test_uses_socket_ip_by_default(monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_USE_X_FORWARDED_FOR", "false")
    req = MagicMock()
    req.headers.get.return_value = None
    req.client.host = "192.0.2.1"
    assert client_identifier(req) == "192.0.2.1"


def test_x_forwarded_for_first_hop(monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_USE_X_FORWARDED_FOR", "true")
    req = MagicMock()
    req.headers.get.side_effect = lambda k, d=None: (
        "203.0.113.9, 10.0.0.1" if k.lower() == "x-forwarded-for" else d
    )
    req.client.host = "127.0.0.1"
    assert client_identifier(req) == "203.0.113.9"


def test_unknown_when_no_client(monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_USE_X_FORWARDED_FOR", "false")
    req = MagicMock()
    req.headers.get.return_value = None
    req.client = None
    assert client_identifier(req) == "unknown"

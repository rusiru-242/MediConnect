"""Forged proxy headers must not let a caller avoid the sign-in rate limit."""
import pathlib
import re
import types

import pytest
from fastapi.testclient import TestClient
from starlette.requests import Request

from app.config.runtime_safety import startup_errors
from app.config.settings import settings
from app.main import app
from app.utils.client_ip import client_ip_source_error, resolve_client_ip
from app.utils.rate_limiter import auth_login_limiter

PEER = "10.1.2.3"


def _ip(source, *headers, peer=PEER):
    scope = {"type": "http", "client": (peer, 1234) if peer else None,
             "headers": [(k.lower().encode(), v.encode()) for k, v in headers]}
    return resolve_client_ip(Request(scope), source)


FORGED = (("X-Forwarded-For", "1.1.1.1"), ("X-Real-IP", "2.2.2.2"), ("CF-Connecting-IP", "3.3.3.3"))


@pytest.mark.parametrize("source", [None, "", "peer", " PEER ", "not-supported"])
def test_headers_are_ignored_by_default_and_for_unsupported_settings(source):
    assert _ip(source, *FORGED) == PEER


def test_cloudflare_source_uses_only_one_valid_cloudflare_header():
    assert _ip("cf-connecting-ip", *FORGED) == "3.3.3.3"
    assert _ip("cf-connecting-ip", ("CF-Connecting-IP", "2001:DB8::1")) == "2001:db8::1"
    for headers in ([("X-Forwarded-For", "1.1.1.1")],
                    [("CF-Connecting-IP", "not-an-ip")],
                    [("CF-Connecting-IP", "3.3.3.3, 4.4.4.4")],
                    [("CF-Connecting-IP", "3.3.3.3"), ("CF-Connecting-IP", "4.4.4.4")]):
        assert _ip("cf-connecting-ip", *headers) == PEER, headers


def test_forwarded_source_counts_trusted_proxies_from_the_right():
    real = "203.0.113.7"
    for forged in ("1.1.1.1", "8.8.8.8, 9.9.9.9"):
        assert _ip("x-forwarded-for:1", ("X-Forwarded-For", f"{forged}, {real}")) == real
        assert _ip("x-forwarded-for:2", ("X-Forwarded-For", f"{forged}, {real}, 10.0.0.1")) == real
    # Repeated header lines are one list, so an extra forged line cannot move the trusted entry.
    assert _ip("x-forwarded-for:1", ("X-Forwarded-For", "1.1.1.1"), ("X-Forwarded-For", real)) == real
    assert _ip("x-forwarded-for:2", ("X-Forwarded-For", real)) == PEER  # fewer entries than trusted proxies
    assert _ip("x-forwarded-for:1", ("X-Forwarded-For", f"{real}, garbage")) == PEER
    assert _ip("x-forwarded-for:1") == PEER
    assert _ip("peer", peer=None) == "unknown"


def test_unsupported_settings_stop_the_application():
    for ok in (None, "", "peer", "cf-connecting-ip", "x-forwarded-for:1", "X-Forwarded-For:5"):
        assert client_ip_source_error(ok) is None, ok
    for bad in ("x-forwarded-for", "x-forwarded-for:0", "x-forwarded-for:6", "x-real-ip", "*", "true"):
        assert client_ip_source_error(bad), bad
    values = {name: getattr(settings, name) for name in type(settings).model_fields}
    values["CLIENT_IP_SOURCE"] = "x-forwarded-for"
    assert any("CLIENT_IP_SOURCE" in problem for problem in startup_errors(types.SimpleNamespace(**values)))


def _sign_in_statuses(header, value):
    client = TestClient(app)
    body = {"email": "nobody.rate.limit@example.com", "password": "Wrong-Password-1!"}
    return [client.post("/api/auth/login", json=body, headers={header: value(i)}).status_code
            for i in range(auth_login_limiter.max_requests + 5)]


@pytest.fixture
def login_limit(monkeypatch):
    # The in-process window makes the count independent of the clock minute in which the test runs.
    monkeypatch.setattr(auth_login_limiter, "shared", False)
    auth_login_limiter._buckets.clear()
    yield
    auth_login_limiter._buckets.clear()


@pytest.mark.parametrize("header", ["X-Forwarded-For", "X-Real-IP", "CF-Connecting-IP"])
def test_changing_a_forged_header_does_not_avoid_the_sign_in_limit(login_limit, monkeypatch, header):
    monkeypatch.setattr(settings, "CLIENT_IP_SOURCE", "peer")
    statuses = _sign_in_statuses(header, lambda i: f"198.51.100.{i + 1}")
    allowed = auth_login_limiter.max_requests
    assert 429 not in statuses[:allowed]
    assert set(statuses[allowed:]) == {429}


def test_forged_first_entry_does_not_avoid_the_limit_behind_one_proxy(login_limit, monkeypatch):
    monkeypatch.setattr(settings, "CLIENT_IP_SOURCE", "x-forwarded-for:1")
    statuses = _sign_in_statuses("X-Forwarded-For", lambda i: f"198.51.100.{i + 1}, 203.0.113.9")
    assert set(statuses[auth_login_limiter.max_requests:]) == {429}


def test_container_does_not_let_uvicorn_trust_proxy_headers():
    dockerfile = (pathlib.Path(__file__).resolve().parents[1] / "Dockerfile").read_text(encoding="utf-8")
    command = re.findall(r"^CMD \[\"uvicorn\".*$", dockerfile, re.M)
    assert len(command) == 1 and "--no-proxy-headers" in command[0] and "forwarded-allow-ips" not in command[0]

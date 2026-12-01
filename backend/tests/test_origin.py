"""Cross-origin guard regression tests.

The guard must accept the deployment's own host (which may only be known after
the first boot) while rejecting look-alike domains.
"""

from __future__ import annotations

import pytest


def _login(client, origin: str | None):
    headers = {"Content-Type": "application/json"}
    if origin is not None:
        headers["Origin"] = origin
    return client.post("/api/auth/login", json={"password": "not-the-password"}, headers=headers)


def test_same_host_origin_is_accepted(client):
    response = _login(client, "http://testserver")
    assert response.status_code != 403


def test_same_host_over_https_is_accepted_behind_proxy(client):
    # A TLS-terminating host presents https://<host> even though the app sees http.
    response = _login(client, "https://testserver")
    assert response.status_code != 403


def test_suffix_domain_is_rejected(client):
    # startswith("http://testserver") used to accept this.
    assert _login(client, "http://testserver.evil.com").status_code == 403


def test_foreign_origin_is_rejected(client):
    assert _login(client, "https://evil.example").status_code == 403


def test_browser_requests_without_origin_still_reach_csrf(client):
    response = _login(client, None)
    # No Origin: allowed through the origin check, then fails on credentials.
    assert response.status_code in {401, 409}


@pytest.mark.parametrize("origin", ["http://testserver/", "https://testserver"])
def test_trailing_slash_is_ignored(client, origin):
    assert _login(client, origin).status_code != 403

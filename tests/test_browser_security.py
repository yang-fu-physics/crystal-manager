from unittest.mock import Mock

import pytest

import app as routes
import todo_integration as todo
from conftest import test_config


def test_session_and_browser_writes(app, monkeypatch):
    browser = app.test_client()
    browser.environ_base.pop("HTTP_X_CRYSTAL_REQUEST")
    login = {"password": test_config.LOGIN_PASSWORD}
    assert browser.post("/api/login", json=login).status_code == 403
    browser.environ_base["HTTP_X_CRYSTAL_REQUEST"] = "1"
    monkeypatch.setitem(app.config, "SESSION_COOKIE_SECURE", True)
    response = browser.post("/api/login", json=login)
    assert response.status_code == 200
    for attr in ("Secure", "HttpOnly", "SameSite=Lax", "Expires="):
        assert attr in response.headers["Set-Cookie"]
    assert browser.post("/api/logout", headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
    browser.environ_base.pop("HTTP_X_CRYSTAL_REQUEST")
    assert browser.post("/api/logout").status_code == 403
    assert browser.get("/api/samples").status_code == 200


def test_lockout_resets(app, monkeypatch):
    monkeypatch.setattr(routes, "_login_attempts", {})
    browser = app.test_client()
    for status in (403, 403, 429, 429):
        assert browser.post("/api/login", json={"password": "wrong"}).status_code == status
    routes._login_attempts["127.0.0.1"]["locked_until"] = 1
    assert browser.post("/api/login", json={"password": "wrong"}).status_code == 403


def test_microsoft_disabled_or_signed_out(app, client):
    for url in ("/auth/microsoft", "/auth/callback"):
        assert app.test_client().get(url).location == "/login"
        assert client.get(url).status_code == 400


@pytest.mark.parametrize("scenario", ["cancel", "expired", "wrong", "valid"])
def test_callback_bound_to_session(client, monkeypatch, scenario):
    monkeypatch.setattr(todo, "is_configured", lambda: True)
    monkeypatch.setattr(todo, "get_auth_url", lambda state: "/provider")
    exchange = Mock(return_value=(True, None))
    monkeypatch.setattr(todo, "acquire_token_by_code", exchange)
    assert client.get("/auth/microsoft").location == "/provider"
    with client.session_transaction() as session:
        pending = session["ms_auth"]
        if scenario == "expired":
            session["ms_auth"] = dict(pending, expires=1)
    params = {"state": pending["state"], "code": "test"}
    if scenario == "cancel":
        params["error"] = "private-details"
    if scenario == "wrong":
        params["state"] = "wrong"
    response = client.get("/auth/callback", query_string=params)
    assert response.status_code == (302 if scenario == "valid" else 400)
    assert b"private-details" not in response.data
    assert client.get("/auth/callback", query_string=params).status_code == 400
    assert exchange.call_count == int(scenario == "valid")


def test_account_switch_requires_disconnect(monkeypatch):
    old, new = Mock(), Mock()
    old.get_accounts.return_value = [{"home_account_id": "old"}]
    new.get_accounts.return_value = [{"home_account_id": "new"}]
    new.acquire_token_by_authorization_code.return_value = {"access_token": "test"}
    monkeypatch.setattr(todo, "_get_msal_app", Mock(side_effect=[new, old]))
    save = Mock()
    monkeypatch.setattr(todo, "_save_cache", save)
    assert not todo.acquire_token_by_code("code")[0]
    save.assert_not_called()

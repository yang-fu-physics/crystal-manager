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
    assert client.get("/auth/microsoft").status_code == 405
    for url, method in (("/auth/microsoft", "POST"), ("/auth/callback", "GET")):
        assert app.test_client().open(url, method=method).location == "/login"
        assert client.open(url, method=method).status_code == 400


@pytest.mark.parametrize("scenario", ["cancel", "expired", "wrong", "valid"])
def test_callback_bound_to_session(client, monkeypatch, scenario):
    monkeypatch.setattr(todo, "is_configured", lambda: True)
    monkeypatch.setattr(todo, "get_auth_url", lambda state: "/provider")
    exchange = Mock(return_value=(True, None))
    monkeypatch.setattr(todo, "acquire_token_by_code", exchange)
    assert client.post("/auth/microsoft").json["auth_url"] == "/provider"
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


def test_bearer_submission_needs_no_browser_headers(app, monkeypatch):
    monkeypatch.setattr(test_config, "READ_WRITE_API_TOKEN", "writer", raising=False)
    external = app.test_client()
    external.environ_base.pop('HTTP_X_CRYSTAL_REQUEST')
    headers = {'Authorization': 'Bearer writer', 'Sec-Fetch-Site': 'cross-site'}
    operation = dict(operation='create', sample_id='S1', changes={'target_product': 'Test'})
    assert external.post('/api/proposals', headers=headers, json={'operations': [operation]}).status_code == 202


def test_write_boundary_and_logout(client, monkeypatch):
    monkeypatch.setattr(routes, '_login_attempts', {})
    for method, url in [('PUT', '/api/samples/S1'), ('DELETE', '/api/samples/S1'),
                        ('PUT', '/api/family-note'), ('POST', '/auth/microsoft'), ('POST', '/api/login')]:
        assert client.open(url, method=method, content_type='multipart/form-data',
                           headers={'Sec-Fetch-Site': 'same-site'}).status_code == 403
    assert not routes._login_attempts
    assert 'Set-Cookie' not in client.get('/api/samples').headers
    assert client.post('/api/logout').status_code == 200
    assert client.get('/api/samples').status_code == 401


def test_ms_cache_cleanup(client, monkeypatch, tmp_path):
    path = tmp_path / 'nested' / 'cache.json'
    monkeypatch.setattr(test_config, 'MS_TOKEN_CACHE_PATH', str(path))
    monkeypatch.setattr(todo, 'is_configured', lambda: True)
    provider = Mock()
    provider.get_accounts.return_value = [{'home_account_id': 'one'}, {'home_account_id': 'two'}]
    monkeypatch.setattr(todo.msal, 'ConfidentialClientApplication', Mock(return_value=provider))
    cache = Mock(has_state_changed=True)
    cache.serialize.return_value = '{}'
    todo._save_cache(cache)
    assert path.read_text() == '{}'
    assert client.get('/api/ms-status').json['needs_reset']
    for content in ('', '{', '[]', '{"Account":{"x":{}}}'):
        path.write_text(content)
        assert client.get('/api/ms-status').json == dict(configured=True, connected=False, needs_reset=True)
        assert not todo.is_connected()
        assert client.post('/api/ms-disconnect').status_code == 200
        assert not path.exists()
    assert not list(path.parent.iterdir())


def test_oauth_does_not_extend_absolute_session_lifetime(client, monkeypatch):
    monkeypatch.setattr(todo, "is_configured", lambda: True)
    monkeypatch.setattr(todo, "get_auth_url", lambda state: "/provider")
    assert client.post('/api/login', json={'password': test_config.LOGIN_PASSWORD}).status_code == 200
    assert client.post('/auth/microsoft').status_code == 200
    with client.session_transaction() as session:
        session['expires_at'] = 1
    assert client.get('/api/samples').status_code == 401


def test_ms_status_redacts_provider_errors(client, monkeypatch, caplog):
    monkeypatch.setattr(todo, 'connection_status', Mock(side_effect=OSError('private-provider-detail')))
    response = client.get('/api/ms-status')
    assert response.status_code == 502
    assert 'private-provider-detail' not in response.get_data(as_text=True) + caplog.text

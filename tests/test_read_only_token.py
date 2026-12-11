import re

import pytest

import models
from conftest import test_config


@pytest.fixture
def read_headers(monkeypatch):
    monkeypatch.setattr(test_config, 'READ_ONLY_API_TOKEN', 'sample-read-test-token', raising=False)
    return {'Authorization': 'Bearer sample-read-test-token'}


def test_token_searches_and_reads_saved_results_without_logging_in(app, read_headers):
    saved = models.create_sample({
        'id': 'READ-001', 'target_product': 'FeSe', 'actual_product': 'FeSe + Fe',
        'growth_method': 'CVT', 'growth_process': '900 度退火', 'growth_process_en': 'Anneal at 900 C',
        'results': '检测到少量杂相', 'results_en': 'Minor impurity phase detected',
        'element_ratios': [{'element': 'Fe', 'ratio': 1, 'is_reference': True},
                           {'element': 'Se', 'ratio': 1}],
    })
    models.create_sample({'id': 'OTHER', 'target_product': 'NbRhTe4'})
    with app.test_client() as reader:
        response = reader.get('/api/samples', query_string={'q': '杂相'}, headers=read_headers)
        assert response.status_code == 200
        assert [sample['id'] for sample in response.get_json()] == ['READ-001']
        assert 'Set-Cookie' not in response.headers
        detail = reader.get('/api/samples/READ-001', headers=read_headers)
        assert detail.status_code == 200
        assert detail.get_json() == saved
        assert 'no-store' in detail.headers['Cache-Control']
        assert 'Set-Cookie' not in detail.headers
        for path in ('/api/samples', '/api/samples/READ-001'):
            assert reader.head(path, headers=read_headers).status_code == 200
        assert reader.get('/api/samples').status_code == 401
        assert reader.get('/api/samples/READ-001', query_string={'token': 'sample-read-test-token'}).status_code == 401
        assert reader.get('/api/samples/MISSING', headers=read_headers).status_code == 404


@pytest.mark.parametrize('logged_in', [False, True])
def test_token_cannot_access_other_routes_or_methods(app, read_headers, logged_in):
    saved = models.create_sample({'id': '1', 'notes': 'keep sample'})
    with app.test_client() as reader:
        if logged_in:
            with reader.session_transaction() as login:
                login['logged_in'] = True
        for rule in app.url_map.iter_rules():
            path = re.sub(r'<[^>]+>', '1', rule.rule)
            methods = rule.methods
            if rule.endpoint in ('list_samples', 'get_sample'):
                methods = methods - {'GET', 'HEAD'}
            for method in methods:
                response = reader.open(path, method=method, headers=read_headers, json={})
                assert response.status_code == 403, (method, path, response.get_data(as_text=True))
        assert models.get_sample('1') == saved
        assert reader.get('/api/missing', headers=read_headers).status_code == 403


@pytest.mark.parametrize('header', ['', 'Bearer', 'Bearer wrong', 'Basic eDp4',
                                   'Bearer sample-read-test-token-extra', 'Bearer 令牌',
                                   'Bearer token=value'])
@pytest.mark.parametrize('logged_in', [False, True])
def test_invalid_authorization_is_rejected_even_with_a_login(app, read_headers, header, logged_in):
    with app.test_client() as reader:
        if logged_in:
            with reader.session_transaction() as login:
                login['logged_in'] = True
        response = reader.get('/api/samples', headers={'Authorization': header})
        assert response.status_code == 401
        assert response.headers['WWW-Authenticate'] == 'Bearer'
        assert 'sample-read-test-token' not in response.get_data(as_text=True)


@pytest.mark.parametrize('configured', [False, True])
def test_missing_or_empty_configuration_disables_tokens(app, monkeypatch, configured):
    if configured:
        monkeypatch.setattr(test_config, 'READ_ONLY_API_TOKEN', '', raising=False)
    else:
        monkeypatch.delattr(test_config, 'READ_ONLY_API_TOKEN', raising=False)
    with app.test_client() as reader:
        response = reader.get('/api/samples', headers={'Authorization': 'Bearer sample-read-test-token'})
        assert response.status_code == 401


def test_token_rotation_revokes_old_access(app, read_headers, monkeypatch):
    with app.test_client() as reader:
        assert reader.get('/api/samples', headers=read_headers).status_code == 200
        monkeypatch.setattr(test_config, 'READ_ONLY_API_TOKEN', 'replacement-read-token')
        assert reader.get('/api/samples', headers=read_headers).status_code == 401
        new_headers = {'Authorization': 'bearer replacement-read-token'}
        assert reader.get('/api/samples', headers=new_headers).status_code == 200
        monkeypatch.setattr(test_config, 'READ_ONLY_API_TOKEN', '')
        assert reader.get('/api/samples', headers=new_headers).status_code == 401


def test_password_login_keeps_existing_permissions(app, read_headers):
    with app.test_client() as operator:
        login = operator.post('/api/login', json={'password': test_config.LOGIN_PASSWORD})
        assert login.status_code == 200
        assert operator.get('/api/samples').status_code == 200
        assert operator.post('/api/samples', json={'id': 'LOGIN-SAMPLE'}).status_code == 201
        assert operator.put('/api/samples/LOGIN-SAMPLE', json={'id': 'LOGIN-SAMPLE', 'notes': 'edited'}).status_code == 200
        assert operator.delete('/api/samples/LOGIN-SAMPLE').status_code == 200

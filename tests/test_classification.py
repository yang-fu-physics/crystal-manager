from datetime import timedelta

import pytest

import models
from conftest import test_config


def test_classification_states_and_exact_filters(client, monkeypatch):
    models.create_sample({'id': 'old'})
    models.create_sample({'id': 'pure', 'family': 'NiBiTe', 'dopants': []})
    created = client.post('/api/samples', json={
        'id': 'both', 'family': ' NiBiTe ', 'dopants': ['fe', 'Co', 'co'],
        'tags': [' 论文数据 ', '论文数据', '单晶']})
    assert created.status_code == 201
    saved = client.put('/api/samples/both', json={'id': 'both'}).get_json()
    assert (saved['family'], saved['dopants'], saved['tags']) == ('NiBiTe', ['Co', 'Fe'], ['论文数据', '单晶'])
    monkeypatch.setattr(test_config, 'READ_ONLY_API_TOKEN', 'read', raising=False)

    def ids(**params):
        return {s['id'] for s in client.get('/api/samples', query_string=params,
                                           headers={'Authorization': 'Bearer read'}).get_json()}

    assert ids(dopant='unclassified') == ids(family='unclassified') == {'old'}
    assert ids(dopant='undoped') == {'pure'}
    assert ids(family='NiBiTe', dopant='multi', tag='单晶') == ids(dopant='Fe') == ids(dopant='Co') == {'both'}
    assert ids(q='论文') == ids(q='Co') == {'both'}
    assert ids(q='NiBiTe') == {'both', 'pure'}
    assert ids(dopant='C') == ids(tag='论文') == set()
    assert len(ids(family='', dopant='')) == 3
    assert client.put('/api/samples/both', json={'dopants': None}).get_json()['dopants'] is None
    assert ids(dopant='unclassified') == {'old', 'both'}


@pytest.mark.parametrize('data', [{'family': 2}, {'family': 'unclassified'}, {'dopants': ['铁']},
                                  {'dopants': 'Fe'}, {'tags': [None]}, {'tags': None}])
def test_invalid_classification(client, data):
    assert client.post('/api/samples', json={'id': 'A', **data}).status_code == 400


def test_rename_requires_current_counts_and_explicit_merge(client, monkeypatch):
    models.create_sample({'id': 'A', 'family': 'old', 'tags': ['x']})
    models.create_sample({'id': 'B', 'family': 'new'})
    headers = {'If-Match': client.get('/api/samples/A').headers['X-Sample-Version']}
    route = '/api/families/rename'
    payload = dict(source='old', target='new', source_count=1, target_count=1, sample_id='A')
    assert client.post(route, json=dict(payload, target=' ')).status_code == 400
    assert client.post(route, json=payload).status_code == 409
    assert client.post(route, json=dict(payload, merge=True, source_count=2)).status_code == 409
    assert models.get_sample('A')['family'] == 'old'
    later = test_config.get_local_now() + timedelta(minutes=1)
    monkeypatch.setattr(test_config, 'get_local_now', lambda: later)
    result = client.post(route, headers=headers, json=dict(payload, merge=True))
    assert result.get_json() == {'changed': 1, 'updated_at': later.isoformat()}
    assert models.get_sample('A')['updated_at'] == later.isoformat()
    assert models.get_sample('A')['tags'] == ['x']
    assert client.put('/api/samples/A', headers=headers, json={'family': 'old'}).status_code == 409
    assert client.put('/api/samples/A', headers={'If-Match': result.headers['X-Sample-Version']},
                      json={'notes': 'draft'}).get_json()['family'] == 'new'


def test_classification_limits_apply_to_creation_update_and_rename(client):
    tags = [str(i).zfill(60) for i in range(50)]
    family = '材' * 120
    assert client.post('/api/samples', json=dict(id='A', family=family, tags=tags)).status_code == 201
    for payload in [dict(family=family + '1'), dict(tags=tags + [' extra ']), dict(tags=['名' * 61])]:
        assert client.put('/api/samples/A', json=payload).status_code == 400
    rename = dict(source=family, target=family + '1', source_count=1, target_count=0)
    assert client.post('/api/families/rename', json=rename).status_code == 400
    assert models.get_sample('A')['tags'] == tags
    assert models.get_sample('A')['family'] == family

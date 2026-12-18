import models


def write(client, name, content, **options):
    url = '/api/family-note?name=' + name
    tag = client.get(url).headers['ETag']
    return client.put(url, headers={'If-Match': tag}, json={'content': content, **options})


def test_versions(client):
    models.create_sample(dict(id='1', family='A'))
    url = '/api/family-note?name=A'
    first = write(client, 'A', 'alpha').json
    assert write(client, 'A', 'alpha').json == first
    assert client.put(url, json={'content': 'no tag'}).status_code == 409
    assert write(client, 'A', 'a'*100001).status_code == 400
    second = write(client, 'A', 'beta').json
    for tag in ('*', '"' + first['version'] + '"'):
        assert client.put(url, headers={'If-Match': tag}, json={'content': 'old'}).status_code == 409
    restored = write(client, 'A', '', restore=first['id']).json
    assert restored['content'] == 'alpha' and restored['version'] != first['version']
    history = client.get('/api/family-note/history?name=A').json
    assert [v['source'] for v in history] == ['restore', 'manual', 'manual']
    assert history[1]['id'] == second['id']
    assert client.get('/api/family-note/history?name=B&id=' + str(first['id'])).status_code == 404


def test_merge_conflicts_and_archive(client):
    for k in 'AB':
        models.create_sample(dict(id=k, family=k))
        write(client, k, k)
    route = '/api/families/rename'
    a, b = client.get('/api/families').json
    data = dict(source='A', target='B', source_count=1, target_count=1, merge=True,
                source_version=a['version'], target_version=b['version'])
    for key in ('source_version', 'target_version'):
        assert client.post(route, json={**data, key: 'stale'}).status_code == 409
    data['source_version'] = write(client, 'A', '中'*100000).json['version']
    assert client.post(route, json=data).status_code == 400
    assert models.get_sample('A')['family'] == 'A'
    assert len(client.get('/api/family-note/history?name=A').json) == 2
    data['source_version'] = write(client, 'A', 'new').json['version']
    assert client.post(route, json=data).status_code == 200
    assert models.get_sample('A')['family'] == 'B'
    assert client.get('/api/family-note?name=B').json['content'] == 'B\n\n---\n\n## 合并自 A\n\nnew'
    versions = client.get('/api/family-note/history?name=B').json
    assert len(versions) == 5 and versions[0]['source'] == 'merge'
    assert client.get('/api/family-note?name=A').status_code == 404
    for k in 'AB':
        models.delete_sample(k)
    orphan, = client.get('/api/families').json
    assert orphan['count'] == 0
    assert client.post(route, json=dict(source='B', target='C', source_count=0, target_count=0,
                                        source_version=orphan['version'])).status_code == 200
    assert client.get('/api/family-note/history?name=C').json == versions
    url = '/api/family-note?name=C'
    headers = {'If-Match': client.get(url).headers['ETag']}
    models.create_sample(dict(id='3', family='C'))
    assert client.delete(url, headers=headers).status_code == 409
    models.delete_sample('3')
    assert client.delete(url, headers=headers).status_code == 204
    assert client.get('/api/families').json == []


def test_history_diff_is_bound_to_current_revision(client):
    models.create_sample({'id': '1', 'family': 'A'})
    past = write(client, 'A', 'first\nold').json
    current = write(client, 'A', 'first\nnew').json
    url = '/api/family-note/history?name=A&id=' + str(past['id'])
    headers = {'If-Match': '"' + current['version'] + '"'}
    assert client.get(url).status_code == 409
    assert client.get(url, headers={'If-Match': '*'}).status_code == 409
    detail = client.get(url, headers=headers).json
    assert detail['content'] == past['content']
    assert detail['diff'][-2:] == ['-old', '+new']
    write(client, 'A', 'third')
    assert client.get(url, headers=headers).status_code == 409


def test_merge_two_zero_sample_journals_requires_explicit_consent(client):
    for name in 'AB':
        models.create_sample(dict(id=name, family=name))
        write(client, name, 'text ' + name)
        models.delete_sample(name)
    a, b = client.get('/api/families').json
    data = dict(source='A', target='B', source_count=0, target_count=0,
                source_version=a['version'], target_version=b['version'])
    assert client.post('/api/families/rename', json=data).status_code == 409
    assert client.post('/api/families/rename', json=dict(data, merge=True)).status_code == 200
    assert client.get('/api/families/B').json['content'] == 'text B\n\n---\n\n## 合并自 A\n\ntext A'
    assert len(client.get('/api/family-note/history?name=B').json) == 3

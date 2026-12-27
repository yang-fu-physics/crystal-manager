import re

import pytest

import chat_history
import models
from conftest import test_config


@pytest.fixture
def writer(monkeypatch):
    monkeypatch.setattr(test_config, 'READ_ONLY_API_TOKEN', 'read', raising=False)
    monkeypatch.setattr(test_config, 'READ_WRITE_API_TOKEN', 'writer', raising=False)
    return {'Authorization': 'Bearer writer'}


CREATE = {'operation': 'create', 'sample_id': 'H041', 'changes': {'target_product': 'NiBiTe'}}


def test_write_key_only_queues_cards_for_logged_in_review(app, client, writer):
    models.create_sample({'id': 'H042', 'notes': 'original', 'parent_compound': 'Base'})
    operations = [dict(CREATE, changes=dict(CREATE['changes'], parent_compound='Base')),
                  dict(operation='update', sample_id='H042', changes=dict(sintering_duration=72, parent_compound=''))]
    external = app.test_client()
    response = external.post('/api/proposals', headers=writer, json={'operations': operations})
    assert response.status_code == 202
    assert response.cache_control.no_store and 'Set-Cookie' not in response.headers
    data = response.json
    assert data['state'] == 'pending' and not data['saved'] and data['count'] == 2
    assert data['review_url'] == f"/#review={data['conversation_id']}&batch={data['batch_id']}"
    assert 'token' not in response.get_data(as_text=True)
    assert models.get_sample('H041') is None
    assert models.get_sample('H042')['sintering_duration'] is None
    another = external.post('/api/proposals', headers=writer, json={'operations': [CREATE]})
    assert another.json['conversation_id'] == data['conversation_id']
    assert another.json['batch_id'] != data['batch_id']
    assert another.json['review_url'] != data['review_url']

    path = '/api/chat/conversations/' + data['conversation_id']
    assert external.get(path, headers=writer).status_code == 403
    conversation = client.get(path).json
    assert conversation['title'].startswith('External API')
    assert conversation['pending_count'] == 3
    assert conversation['messages'][0]['id'] == data['batch_id']
    assert conversation['messages'][3]['id'] == another.json['batch_id']
    first, second = conversation['messages'][1:3]
    assert first['can_confirm'] and second['can_confirm']
    token = {'token': first['proposal']['token']}
    assert client.post('/api/chat/confirm', json=token, headers=writer).status_code == 403
    saved = client.post('/api/chat/confirm', json=token)
    assert saved.status_code == 201
    assert models.get_sample('H041')['parent_compound'] == 'Base'
    assert models.get_sample('H042')['parent_compound'] == 'Base'
    assert models.get_sample('H041')['target_product'] == 'NiBiTe'
    assert client.post('/api/chat/confirm', json=token).status_code == 409
    edit = client.post('/api/chat/confirm', json={'token': second['proposal']['token']})
    assert edit.json['parent_compound'] == ''
    assert client.post('/api/chat/undo', json={'token': edit.json['undo_token']}).status_code == 200
    assert models.get_sample('H042')['parent_compound'] == 'Base'
    assert edit.json['sintering_duration'] == 72 and edit.json['notes'] == 'original'
    undo = {'token': saved.json['undo_token']}
    assert client.post('/api/chat/undo', json=undo, headers=writer).status_code == 403
    assert client.post('/api/chat/undo', json=undo).status_code == 200
    assert models.get_sample('H041') is None


def test_journal_version_required_on_submission_and_confirmation(app, client, writer):
    models.create_sample(dict(id='H1', family='NiBiTe'))
    url = '/api/families/NiBiTe'
    args = dict(family='NiBiTe', operation='create', new_text='[[H1]]')
    if 'families' not in app.blueprints:
        assert client.post('/api/proposals', headers=writer, json={'family_note': args}).status_code == 400
        assert not chat_history.list_conversations()
        return
    current = client.get(url, headers=writer).json
    assert client.post('/api/proposals', headers=writer, json={'family_note': args}).status_code == 409
    args['version'] = current['version']
    queued = client.post('/api/proposals', headers=writer, json={'family_note': args})
    assert queued.status_code == 202 and client.get(url).json == current
    card = chat_history.get_conversation(queued.json['conversation_id'])['messages'][-1]['proposal']
    assert card['kind'] == 'family_note'
    assert client.post('/api/chat/confirm', json={'token': card['token']}).status_code == 200
    assert client.get(url, headers=writer).json['content'] == '[[H1]]'
    args.update(operation='append', new_text='Next')
    assert client.post('/api/proposals', headers=writer, json={'family_note': args}).status_code == 409
    args['version'] = client.get(url).json['version']
    queued = client.post('/api/proposals', headers=writer, json={'family_note': args})
    card = chat_history.get_conversation(queued.json['conversation_id'])['messages'][-1]['proposal']
    client.put('/api/family-note?name=NiBiTe', headers={'If-Match': client.get(url).headers['ETag']},
               json={'content': 'manual'})
    assert client.post('/api/chat/confirm', json={'token': card['token']}).status_code == 409
    assert client.get(url).json['content'] == 'manual'


@pytest.mark.parametrize('key', ['', 123, None, 'read', 'new-key'])
def test_missing_invalid_same_or_rotated_key_never_upgrades_reader(client, writer, monkeypatch, key):
    monkeypatch.setattr(test_config, 'READ_WRITE_API_TOKEN', key)
    data = {'operations': [CREATE]}
    assert client.post('/api/proposals', json=data, headers=writer).status_code == 401
    assert client.post('/api/proposals', json=data).status_code == 401
    reader = {'Authorization': 'Bearer read'}
    denied = client.post('/api/proposals', json=data, headers=reader)
    assert denied.status_code == 403 and '只读令牌' in denied.json['error']
    assert client.get('/api/samples', headers=reader).status_code == 200
    assert not chat_history.list_conversations()


def test_writer_only_accesses_reader_routes_and_submission_even_with_cookie(client, app, writer):
    for path in ('/api/samples', '/api/chat/confirm'):
        denied = client.post(path, headers=writer, json={})
        assert denied.status_code == 403
        assert '读写令牌' in denied.json['error'] and 'POST /api/proposals' in denied.json['error']
    for rule in app.url_map.iter_rules():
        path = re.sub(r'<[^>]+>', '1', rule.rule)
        methods = rule.methods
        if rule.endpoint in ('list_samples', 'get_sample', 'download_sample_attachment',
                             'families.index', 'families.detail', 'families.image'):
            methods = methods - {'GET', 'HEAD'}
        if rule.endpoint == 'external_proposals':
            methods = methods - {'POST'}
        for method in methods:
            assert client.open(path, method=method, headers=writer, json={}).status_code == 403, (method, path)
    models.create_sample({'id': '1'})
    models.add_data_file('1', 'a.dat', '/private/a.dat')
    item = client.get('/api/samples/1', headers=writer).json['data_files'][0]
    assert 'filepath' not in item and 'download_url' in item


def test_invalid_batch_leaves_no_partial_conversations(app, writer, monkeypatch):
    monkeypatch.setattr(test_config, 'READ_ONLY_API_TOKEN', '')
    client = app.test_client()
    for value in (None, 'unclassified', 'P' * 121):
        invalid = dict(CREATE, sample_id='other', changes=dict(parent_compound=value))
        assert client.post('/api/proposals', headers=writer, json={'operations': [CREATE, invalid]}).status_code == 400
    for operations in ([], [CREATE, CREATE], [CREATE, dict(CREATE, operation='delete')],
                       [dict(CREATE, sample_id=str(i)) for i in range(11)]):
        assert client.post('/api/proposals', headers=writer, json={'operations': operations}).status_code == 400
    assert not chat_history.list_conversations()
    assert client.post('/api/proposals', headers=writer, json={'operations': [CREATE]}).status_code == 202
    assert client.get('/api/samples', headers=writer).json == []


def test_review_batch_links_paging_and_expiration(client, writer, monkeypatch):
    ordinary = client.post('/api/chat/conversations').json
    ids = []
    for index in range(12):
        ops = [dict(CREATE, sample_id=f'S{index}-{n}') for n in range(10 if index == 1 else 1)]
        batch = client.post('/api/proposals', json={'operations': ops}, headers=writer).json
        ids.append(batch['batch_id'])
    inbox = batch['conversation_id']
    path = '/api/chat/conversations/' + inbox
    models.init_db()
    summary, normal = client.get('/api/chat/conversations').json
    assert summary['id'] == inbox and summary['pending_count'] == 21
    assert normal['id'] == ordinary['id']
    assert client.get(path + '?batch=' + normal['id']).status_code == 404
    assert client.get(path + '?batch=missing').status_code == 404
    assert client.get('/api/chat/conversations/' + normal['id'] + '?batch=' + ids[0]).status_code == 400
    page = client.get(path).json
    assert page['batch_id'] == ids[-1] and page['newer'] is None
    seen = []
    while True:
        headers = [m['id'] for m in page['messages'] if m['role'] == 'user']
        seen.extend(reversed(headers))
        if not page['older']:
            break
        page = client.get(path + '?batch=' + page['older']).json
    assert seen == ids[::-1]
    assert len(page['messages']) == 13
    assert client.get(path + '?batch=' + page['newer']).json['batch_id'] == ids[6]
    assert client.get(path + '?batch=' + ids[1]).json['messages'][-1]['proposal']['sample_id'] == 'S1-9'
    token = page['messages'][1]['proposal']['token']
    cancelled = client.post('/api/chat/cancel', json={'token': token})
    assert cancelled.json['conversation_version']['pending_count'] == 20
    assert client.post('/api/chat/confirm', json={'token': token}).status_code == 409
    assert client.get(path + '?batch=' + ids[1]).json['messages'][-1]['can_confirm']
    expiry = max(m['proposal_expires'] or 0 for m in client.get(path).json['messages'])
    monkeypatch.setattr(chat_history.time, 'time', lambda: expiry + 1)
    assert client.get('/api/chat/conversations').json[0]['pending_count'] == 0
    assert not client.get(path).json['messages'][-1]['can_confirm']


def test_review_queue_is_not_a_chat_and_cannot_be_deleted(client, writer):
    queued = client.post('/api/proposals', headers=writer, json={'operations': [CREATE]}).json
    path = '/api/chat/conversations/' + queued['conversation_id']
    inbox = client.get(path).json
    with pytest.raises(chat_history.Conflict):
        chat_history.append_turn(inbox, 'normal', {'reply': 'answer', 'proposals': []})
    assert client.post('/api/chat', json={'conversation_id': inbox['id'], 'revision': inbox['revision'],
                                         'message': 'ordinary chat'}).status_code == 409
    assert client.delete(path, json={'revision': inbox['revision']}).status_code == 409
    saved = client.post('/api/chat/confirm', json={'token': inbox['messages'][1]['proposal']['token']})
    assert saved.json['conversation_version']['pending_count'] == 0
    client.post('/api/proposals', headers=writer, json={'operations': [dict(CREATE, sample_id='S2')]})
    undone = client.post('/api/chat/undo', json={'token': saved.json['undo_token']})
    assert undone.json['conversation_version']['pending_count'] == 1
    assert client.get(path).json['messages'][-1]['can_confirm']


def test_concurrent_external_submissions_keep_both_batches(app, client, writer):
    from concurrent.futures import ThreadPoolExecutor

    def submit(key):
        with app.test_client() as external:
            result = external.post('/api/proposals', headers=writer,
                                   json={'operations': [dict(CREATE, sample_id=key)]})
            assert result.status_code == 202
            return result.json

    with ThreadPoolExecutor(max_workers=2) as pool:
        a, b = pool.map(submit, ['A', 'B'])
    assert a['conversation_id'] == b['conversation_id'] and a['batch_id'] != b['batch_id']
    inbox, = client.get('/api/chat/conversations').json
    assert inbox['pending_count'] == 2
    messages = client.get('/api/chat/conversations/' + inbox['id']).json['messages']
    assert {m['proposal']['sample_id'] for m in messages if m['can_confirm']} == {'A', 'B'}


def test_token_list_keeps_old_and_new_read_write_keys_simultaneously(client, monkeypatch):
    monkeypatch.setattr(test_config, 'READ_ONLY_API_TOKEN', ['read-old', 'read-new'], raising=False)
    monkeypatch.setattr(test_config, 'READ_WRITE_API_TOKEN', ['write-old', 'write-new'], raising=False)
    for index, token in enumerate(('write-old', 'write-new')):
        headers = {'Authorization': f'Bearer {token}'}
        assert client.get('/api/samples', headers=headers).status_code == 200
        queued = client.post('/api/proposals', headers=headers,
                             json={'operations': [dict(CREATE, sample_id=f'L{index}')]})
        assert queued.status_code == 202
    for token in ('read-old', 'read-new'):
        headers = {'Authorization': f'Bearer {token}'}
        assert client.get('/api/samples', headers=headers).status_code == 200
        denied = client.post('/api/proposals', json={'operations': [CREATE]}, headers=headers)
        assert denied.status_code == 403 and '只读令牌' in denied.json['error']
    assert client.post('/api/proposals', json={'operations': [CREATE]},
                       headers={'Authorization': 'Bearer missing'}).status_code == 401


def test_token_shared_between_roles_stays_read_only_inside_lists(client, monkeypatch):
    monkeypatch.setattr(test_config, 'READ_ONLY_API_TOKEN', ['shared-key', 'read-only-key'], raising=False)
    monkeypatch.setattr(test_config, 'READ_WRITE_API_TOKEN', ['shared-key', 'write-only-key'], raising=False)
    shared = {'Authorization': 'Bearer shared-key'}
    assert client.get('/api/samples', headers=shared).status_code == 200
    denied = client.post('/api/proposals', json={'operations': [CREATE]}, headers=shared)
    assert denied.status_code == 403 and '只读令牌' in denied.json['error']
    assert client.post('/api/proposals', json={'operations': [CREATE]},
                       headers={'Authorization': 'Bearer write-only-key'}).status_code == 202


@pytest.mark.parametrize('value', [42, True, None, {'key': 'value'}, ['', '   ', 7]])
def test_invalid_token_configuration_never_authorizes(client, monkeypatch, value):
    monkeypatch.setattr(test_config, 'READ_ONLY_API_TOKEN', value, raising=False)
    monkeypatch.setattr(test_config, 'READ_WRITE_API_TOKEN', value, raising=False)
    for method in ('GET', 'POST'):
        response = client.open('/api/samples', method=method,
                               headers={'Authorization': 'Bearer isolated-test-key'}, json={'id': 'DENIED'})
        assert response.status_code == 401


def test_valid_list_entries_survive_invalid_ones(client, monkeypatch):
    monkeypatch.setattr(test_config, 'READ_ONLY_API_TOKEN', ['read-list-key', 5, None], raising=False)
    monkeypatch.setattr(test_config, 'READ_WRITE_API_TOKEN', ('write-list-key', ['nested']), raising=False)
    assert client.get('/api/samples', headers={'Authorization': 'Bearer read-list-key'}).status_code == 200
    queued = client.post('/api/proposals', headers={'Authorization': 'Bearer write-list-key'},
                         json={'operations': [CREATE]})
    assert queued.status_code == 202
    assert client.get('/api/samples', headers={'Authorization': 'Bearer 5'}).status_code == 401

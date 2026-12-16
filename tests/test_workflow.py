from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image

import ai_chat
import chat_history
import models
import todo_integration
from conftest import test_config
from test_ai_chat import install_ai, propose


def test_stale_edit_after_ai_confirmation_cannot_overwrite_or_rename(client, install_ai):
    url = '/api/samples/TEST-001'
    models.create_sample({'id': 'TEST-001', 'growth_process': 'old'})
    draft = client.get(url)
    proposal, _ = propose(client, install_ai, {'growth_process': 'new'})
    assert client.post('/api/chat/confirm', json={'token': proposal['token']}).status_code == 200
    for key in ('TEST-001', 'NEW'):
        response = client.put(url, json={**draft.json, 'id': key, 'notes': 'my draft'},
                              headers={'If-Match': draft.headers['ETag']})
        assert response.status_code == 409
    current = client.get(url)
    assert current.json['growth_process'] == 'new'
    saved = client.put(url, json={**current.json, 'notes': 'merged'}, headers={'If-Match': current.headers['ETag']})
    assert saved.status_code == 200
    assert saved.headers['ETag'] == client.get(url).headers['ETag'] != current.headers['ETag']


@pytest.mark.parametrize('route,filename,flag', [
    ('xrd', 'file.png', 'has_xrd'), ('edx', 'file.png', 'has_edx'), ('otherfiles', 'report.PDF', 'has_pdf'),
])
def test_attachment_changes_only_its_flag(client, route, filename, flag):
    models.create_sample({'id': 'A', 'notes': 'saved', 'family': 'Old'})
    original = client.get('/api/samples/A')
    rename = client.post('/api/families/rename', headers={'If-Match': original.headers['X-Sample-Version']},
                         json=dict(source='Old', target='New', source_count=1, target_count=0, sample_id='A'))
    assert rename.status_code == 200
    image = BytesIO()
    Image.new('RGB', (10, 10)).save(image, format='PNG')
    image.seek(0)
    assert client.post('/api/samples/A/' + route, data={'file': (image, filename)}).status_code == 201
    record = models.get_sample('A')
    assert record[flag] == 1
    assert record['notes'] == 'saved'
    assert record['updated_at'] == rename.get_json()['updated_at']
    version = client.get('/api/samples/A').headers['X-Sample-Version']
    assert version != rename.headers['X-Sample-Version']
    saved = client.put('/api/samples/A', headers={'If-Match': version}, json={'notes': 'draft', flag: 1})
    assert saved.status_code == 200
    assert saved.get_json()['family'] == 'New'
    assert saved.get_json()[flag] == 1


def test_legacy_shared_directory_survives_rename_and_deletion(client):
    root = Path(test_config.UPLOAD_FOLDER, 'H041_A', 'data')
    root.mkdir(parents=True)
    for key in ('H041 A', 'H041_A'):
        models.create_sample({'id': key})
        file = root / (key + '.dat')
        file.write_bytes(key.encode())
        models.add_data_file(key, file.name, str(file))
    assert models.get_sample_subfolder('H041 A', 'data') != models.get_sample_subfolder('H041_A', 'data')
    assert client.put('/api/samples/H041 A', json={'id': 'B'}).status_code == 200
    assert Path(models.get_sample('B')['data_files'][0]['filepath']).is_file()
    assert client.delete('/api/samples/B').status_code == 200
    assert not (root / 'H041 A.dat').exists()
    assert file.read_bytes() == b'H041_A'


def test_confirmation_failure_rolls_back_sample_and_card(client, install_ai, monkeypatch):
    proposal, _ = propose(client, install_ai, {'notes': 'created'}, operation='create')

    def fail(*args):
        raise OSError('interrupted before receipt')

    with monkeypatch.context() as m:
        m.setattr(ai_chat, 'undo_token', fail)
        assert client.post('/api/chat/confirm', json={'token': proposal['token']}).status_code == 500
    assert models.get_sample('TEST-001') is None
    assert chat_history.get_action(proposal['token'])['state'] == 'pending'
    assert client.post('/api/chat/confirm', json={'token': proposal['token']}).status_code == 201


def test_undo_failure_rolls_back_delete_and_card(client, install_ai, monkeypatch):
    proposal, _ = propose(client, install_ai, {'notes': 'created'}, operation='create')
    saved = client.post('/api/chat/confirm', json={'token': proposal['token']}).json
    transition = chat_history.transition

    def interrupt(message, expected, state, **kwargs):
        if state == 'undone':
            raise OSError('interrupted after deletion')
        return transition(message, expected, state, **kwargs)

    with monkeypatch.context() as m:
        m.setattr(chat_history, 'transition', interrupt)
        assert client.post('/api/chat/undo', json={'token': saved['undo_token']}).status_code == 500
    assert models.get_sample('TEST-001')['notes'] == 'created'
    assert chat_history.get_action(proposal['token'])['state'] == 'saved'
    assert client.post('/api/chat/undo', json={'token': saved['undo_token']}).status_code == 200


@pytest.mark.parametrize('state', ['confirming', 'undoing'])
def test_recover_interrupted_legacy_conversation_without_replaying(client, install_ai, state):
    proposal, _ = propose(client, install_ai, {'notes': 'created'}, operation='create')
    message = chat_history.get_action(proposal['token'])
    chat_history.transition(message, 'pending', state)
    models.init_db()
    assert models.get_sample('TEST-001') is None
    conversation = chat_history.get_conversation(message['conversation_id'])
    assert conversation['messages'][-1]['state'] == 'failed'
    assert client.delete('/api/chat/conversations/' + conversation['id'],
                         json={'revision': conversation['revision']}).status_code == 200


def test_reusing_sample_id_does_not_inherit_task_even_during_sync(client, monkeypatch):
    from unittest.mock import Mock

    models.create_sample({'id': 'A', 'status': 3})
    models.upsert_todo_task('A', 'old-task', '2026-01-01')
    monkeypatch.setattr(todo_integration, 'is_connected', lambda: True)
    monkeypatch.setattr(todo_integration, 'get_access_token', lambda: 'token')
    monkeypatch.setattr(todo_integration, '_get_default_task_list_id', lambda token: 'list')

    def complete_old_task(*args, **kwargs):
        assert client.delete('/api/samples/A').status_code == 200
        assert models.get_todo_task('A') is None
        models.create_sample({'id': 'A', 'status': 3})
        response = Mock(status_code=200)
        response.json.return_value = {'status': 'completed'}
        return response

    monkeypatch.setattr(todo_integration.http_requests, 'get', complete_old_task)
    assert todo_integration.sync_growing_tasks(models) == []
    assert models.get_sample('A')['is_successful'] == 3
    assert models.get_todo_task('A') is None


def test_weak_etag_and_version_header_preserve_conflict_checks(client):
    url = '/api/samples/A'
    created = client.post('/api/samples', json={'id': 'A'})
    version = created.headers['X-Sample-Version']
    assert client.get(url).headers['X-Sample-Version'] == version == created.headers['ETag']
    headers = {'If-Match': 'W/' + version}
    saved = client.put(url, json={'notes': 'new'}, headers=headers)
    assert saved.status_code == 200
    assert saved.headers['X-Sample-Version'] == saved.headers['ETag'] != version
    assert client.put(url, json={'notes': 'stale'}, headers=headers).status_code == 409
    assert models.get_sample('A')['notes'] == 'new'


@pytest.mark.parametrize('key', ['CON', 'PRN', 'AUX', 'NUL', 'COM1', 'COM9', 'LPT1', 'LPT9', 'con'])
def test_reserved_device_names_use_independent_storage(client, key):
    folder = Path(models.get_sample_subfolder(key, 'data'))
    assert folder.is_dir() and folder.parent.name.startswith('~')
    assert Path(models.get_sample_subfolder('H041', 'data')).parent.name == 'H041'


def test_schedule_works_without_optional_todo_config(client, monkeypatch):
    monkeypatch.delattr(test_config, 'MS_CLIENT_ID')
    monkeypatch.delattr(test_config, 'MS_CLIENT_SECRET')
    assert not todo_integration.is_configured()
    response = client.post('/api/samples', json={'id': 'A', 'sintering_end': '2026-12-12 18:00'})
    assert response.status_code == 201 and not response.json['todo_synced']
    assert models.get_sample('A')['sintering_end'] == '2026-12-12 18:00'


@pytest.mark.parametrize('error', [KeyError('id'), todo_integration.MsalError('MSAL unavailable')])
def test_todo_errors_do_not_fail_committed_changes(client, install_ai, monkeypatch, error):
    def fail(token):
        raise error

    monkeypatch.setattr(todo_integration, 'is_connected', lambda: True)
    monkeypatch.setattr(todo_integration, 'get_access_token', lambda: 'token')
    monkeypatch.setattr(todo_integration, '_get_default_task_list_id', fail)
    models.create_sample({'id': 'A'})
    update = client.put('/api/samples/A', json={'sintering_end': '2026-12-12 18:00'})
    assert update.status_code == 200 and not update.json['todo_synced']
    assert '同步失败' in update.json['todo_msg']
    proposal, _ = propose(client, install_ai, {
        'sintering_start': '2026-10-18T08:30', 'sintering_duration': 24,
    }, operation='create')
    saved = client.post('/api/chat/confirm', json={'token': proposal['token']})
    assert saved.status_code == 201 and not saved.json['todo_synced']
    assert '同步失败' in saved.json['todo_msg']
    models.upsert_todo_task('TEST-001', 'task-1', saved.json['sintering_end'])
    undo = client.post('/api/chat/undo', json={'token': saved.json['undo_token']})
    assert undo.status_code == 200 and '取消 To Do 提醒失败' in undo.json['todo_msg']
    assert models.get_sample('TEST-001') is None


def test_no_write_lock_during_next_todo_request(client, monkeypatch):
    from unittest.mock import Mock

    for key in ('A', 'B'):
        models.create_sample({'id': key, 'status': 3})
        models.upsert_todo_task(key, 'task-' + key, '2026-01-01')
    monkeypatch.setattr(todo_integration, 'is_connected', lambda: True)
    monkeypatch.setattr(todo_integration, 'get_access_token', lambda: 'token')
    monkeypatch.setattr(todo_integration, '_get_default_task_list_id', lambda token: 'list')

    def check_database(*args, **kwargs):
        with models.transaction() as conn:
            conn.execute("SELECT 1")
        response = Mock(status_code=200)
        response.json.return_value = {'status': 'completed'}
        return response

    monkeypatch.setattr(todo_integration.http_requests, 'get', check_database)
    assert sorted(todo_integration.sync_growing_tasks(models)) == ['A', 'B']


def test_chat_reads_and_writes_in_one_transaction(client, install_ai, monkeypatch):
    proposal, _ = propose(client, install_ai, {'notes': 'new'}, operation='create')
    get_sample = models.get_sample
    reads = []

    def observe(key, *, conn=None):
        assert conn is not None and conn.in_transaction
        reads.append(conn)
        return get_sample(key, conn=conn)

    monkeypatch.setattr(models, 'get_sample', observe)
    saved = client.post('/api/chat/confirm', json={'token': proposal['token']})
    assert saved.status_code == 201
    assert reads[0] is reads[1]
    reads.clear()
    assert client.post('/api/chat/undo', json={'token': saved.json['undo_token']}).status_code == 200
    assert len(reads) == 1

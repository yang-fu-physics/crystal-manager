from datetime import datetime, timedelta
from unittest.mock import Mock

import pytest

import models
import todo_integration
from conftest import test_config
from test_ai_chat import install_ai, propose


START = datetime(2024, 1, 2, 3, 0)
DATA = {'sintering_start': START.isoformat(timespec='minutes'), 'sintering_duration': 1.5}


def test_time_boundaries_without_writing_or_invalidating_drafts(client, monkeypatch):
    monkeypatch.setattr(test_config, 'get_local_now', lambda: START - timedelta(seconds=1))
    created = client.post('/api/samples', json={'id': 'A', **DATA})
    assert created.json['is_successful'] == 2
    for seconds, phase in ((0, 3), (5399, 3), (5400, 4)):
        now = START + timedelta(seconds=seconds)
        monkeypatch.setattr(test_config, 'get_local_now', lambda: now)
        detail = client.get('/api/samples/A')
        assert detail.json['is_successful'] == phase
        assert client.get('/api/samples').json[0]['is_successful'] == phase
        assert detail.json['updated_at'] == created.json['updated_at']
        assert detail.headers['X-Sample-Version'] == created.headers['X-Sample-Version']
    saved = client.put('/api/samples/A', json={**DATA, 'notes': 'draft', 'status': 2},
                       headers={'If-Match': created.headers['X-Sample-Version']})
    assert saved.status_code == 200 and saved.json['is_successful'] == 4
    moved = client.put('/api/samples/A', json={**DATA, 'sintering_duration': 2, 'status': 2})
    assert moved.json['is_successful'] == 3
    assert client.put('/api/samples/A', json={'status': 2}).json['is_successful'] == 2


@pytest.mark.parametrize('status', [0, 1, 4])
def test_manual_decision_preserved(app, status):
    sample = models.create_sample({'id': 'A', **DATA, 'status': status})
    assert sample['is_successful'] == status and not sample.get('status_auto')


def test_incomplete_and_zero_duration(app):
    assert models.create_sample({'id': 'A', 'sintering_start': DATA['sintering_start']})['is_successful'] == 2
    assert models.create_sample({'id': 'B', 'sintering_duration': 24})['is_successful'] == 2
    assert models.create_sample({'id': 'C', **DATA, 'sintering_duration': 0})['is_successful'] == 4


def test_ai_preview_confirmation_and_undo_across_end(client, install_ai, monkeypatch):
    card, _ = propose(client, install_ai, DATA, operation='create')
    assert next(d['after'] for d in card['diff'] if d['field'] == 'status') == 3
    assert models.get_sample('TEST-001') is None
    saved = client.post('/api/chat/confirm', json={'token': card['token']})
    assert saved.json['is_successful'] == 3
    monkeypatch.setattr(test_config, 'get_local_now', lambda: START + timedelta(hours=2))
    assert models.get_sample('TEST-001')['is_successful'] == 4
    assert client.post('/api/chat/undo', json={'token': saved.json['undo_token']}).status_code == 200


def test_external_schedule_reopens_automatically_finished_sample(client, monkeypatch):
    monkeypatch.setattr(test_config, 'READ_WRITE_API_TOKEN', 'test-only', raising=False)
    models.create_sample({'id': 'A', **DATA, 'sintering_duration': 0})
    result = client.post('/api/proposals', headers={'Authorization': 'Bearer test-only'},
                         json={'operations': [{'operation': 'update', 'sample_id': 'A',
                                              'changes': {'sintering_duration': 3}}]})
    assert result.status_code == 202
    card = client.get('/api/chat/conversations/' + result.json['conversation_id']).json['messages'][1]['proposal']
    assert {'field': 'status', 'before': 4, 'after': 3} in card['diff']
    saved = client.post('/api/chat/confirm', json={'token': card['token']})
    assert saved.json['is_successful'] == 3


def test_todo_can_complete_an_automatically_growing_sample_early(app, monkeypatch):
    models.create_sample({'id': 'A', **DATA})
    models.upsert_todo_task('A', 'task', '2024-01-02 04:30')
    monkeypatch.setattr(todo_integration, 'is_connected', lambda: True)
    monkeypatch.setattr(todo_integration, 'get_access_token', lambda: 'token')
    monkeypatch.setattr(todo_integration, '_get_default_task_list_id', lambda token: 'list')
    response = Mock(status_code=200)
    response.json.return_value = {'status': 'completed'}
    monkeypatch.setattr(todo_integration.http_requests, 'get', Mock(return_value=response))
    assert todo_integration.sync_growing_tasks(models) == ['A']
    assert models.get_sample('A')['is_successful'] == 4

import json

from openai.types.chat import ChatCompletionMessage

import models
from test_ai_chat import ask, install_ai, propose, tool


def test_classification_diff_requires_confirmation_and_undo_restores_unknown(client, install_ai):
    models.create_sample({'id': 'A'})
    proposal, _ = propose(client, install_ai, {'family': 'NiBiTe', 'parent_compound': 'Base', 'dopants': ['fe', 'Co', 'co'],
                                               'tags': ['单晶']}, sample_id='A')
    assert models.get_sample('A')['dopants'] is None
    assert {item['field']: item['after'] for item in proposal['diff']} == {
        'family': 'NiBiTe', 'parent_compound': 'Base', 'dopants': ['Co', 'Fe'], 'tags': ['单晶']}
    saved = client.post('/api/chat/confirm', json={'token': proposal['token']}).get_json()
    assert saved['parent_compound'] == 'Base'
    assert saved['dopants'] == ['Co', 'Fe']
    assert client.post('/api/chat/undo', json={'token': saved['undo_token']}).status_code == 200
    restored = models.get_sample('A')
    assert restored['parent_compound'] == ''
    assert (restored['family'], restored['dopants'], restored['tags']) == ('', None, [])


def test_classification_search_counts_all_matches_before_paging(client, install_ai):
    for i, status in enumerate([1] * 18 + [0] * 2 + [2, 3, 4]):
        models.create_sample(dict(id=str(i), status=status, family='NiBiTe', parent_compound='Base', dopants=['Co', 'Fe'], tags=['单晶']))
    models.create_sample(dict(id='other', family='NiBiTe', dopants=[], status=4))
    calls = install_ai([
        tool('search_samples', dict(query='', offset=20, parent_compound='Base', dopant='Fe', tag='单晶')),
        tool('search_samples', dict(query='', offset=0, dopant='undoped')),
        ChatCompletionMessage(role='assistant', content='统计完成'),
    ])
    assert ask(client, {'message': '统计成功率'}).status_code == 200
    page, pending = [json.loads(calls[i]['messages'][-1]['content']) for i in (2, 3)]
    assert page['total'] == 23 and len(page['samples']) == 3
    assert page['samples'][0]['parent_compound'] == 'Base'
    assert page['samples'][0]['dopants'] == ['Co', 'Fe']
    assert page['status_counts'] == {'0': 2, '1': 18, '2': 1, '3': 1, '4': 1}
    assert page['success_rate'] == 0.9 and page['undecided'] == 3
    assert pending['total'] == pending['undecided'] == 1
    assert pending['success_rate'] is None


def test_parent_changes_invalidate_pending_cards_and_undo(client, install_ai, monkeypatch):
    from conftest import test_config
    now = test_config.get_local_now()
    monkeypatch.setattr(test_config, 'get_local_now', lambda: now)
    models.create_sample(dict(id='A', family='M', parent_compound='P'))
    proposal, _ = propose(client, install_ai, {'notes': 'edit'}, sample_id='A')
    models.update_sample('A', {'parent_compound': 'Q'})
    assert client.post('/api/chat/confirm', json={'token': proposal['token']}).status_code == 409
    proposal, _ = propose(client, install_ai, {'notes': 'edit'}, sample_id='A')
    saved = client.post('/api/chat/confirm', json={'token': proposal['token']}).json
    models.update_sample('A', {**models.get_sample('A'), 'parent_compound': 'R'})
    assert client.post('/api/chat/undo', json={'token': saved['undo_token']}).status_code == 409
    assert models.get_sample('A')['parent_compound'] == 'R'

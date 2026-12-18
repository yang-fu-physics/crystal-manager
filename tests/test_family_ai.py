import json

from openai.types.chat import ChatCompletionMessage
import pytest

import chat_history
import models
from test_ai_chat import ask, install_ai, tool
from test_family_notes import write


def propose_note(client, install_ai, operation, **args):
    calls = install_ai([
        tool('read_family_note', {'family': 'A'}),
        tool('propose_family_note', dict(family='A', operation=operation, **args)),
    ])
    result = ask(client, dict(message='更新记录', selected_family='A')).json
    assert '"selected_family": "A"' in calls[1]['messages'][1]['content']
    assert 'content' in json.loads(calls[2]['messages'][-1]['content'])
    card = result['proposal']
    assert card['kind'] == 'family_note' and card['diff']
    assert 'family_note' in chat_history.model_messages(result['conversation'], '继续')[-2]['content']
    return {'token': card['token']}


@pytest.mark.parametrize('op,before,after', [
    ('create', '', 'new'), ('replace', 'a old b', 'a new b'),
    ('rewrite', 'a old b', 'new'), ('append', 'a old b', 'a old b\n\nnew'),
])
def test_note_confirm_undo(client, install_ai, op, before, after):
    models.create_sample(dict(id='s', family='A'))
    write(client, 'A', before)
    args = {'old_text': 'old'} if op == 'replace' else {}
    data = propose_note(client, install_ai, op, new_text='new', **args)
    assert client.get('/api/family-note?name=A').json['content'] == before
    assert client.post('/api/chat/confirm', json={'token': data['token']+'x'}).status_code == 400
    saved = client.post('/api/chat/confirm', json=data).json
    assert saved['note']['content'] == after and saved['note']['source'] == 'ai'
    assert client.post('/api/chat/confirm', json=data).status_code == 409
    undo = {'token': saved['undo_token']}
    assert client.post('/api/chat/undo', json=undo).json['note']['content'] == before
    assert client.post('/api/chat/undo', json=undo).status_code == 409
    assert models.get_sample('s')['family'] == 'A'


def test_note_conflicts(client, install_ai):
    models.create_sample(dict(id='s', family='A'))
    data = propose_note(client, install_ai, 'create', new_text='abc')
    write(client, 'A', 'initial')
    assert client.post('/api/chat/confirm', json=data).status_code == 409
    data = propose_note(client, install_ai, 'append', new_text='xyz')
    saved = client.post('/api/chat/confirm', json=data).json
    write(client, 'A', 'newer')
    assert client.post('/api/chat/undo', json={'token': saved['undo_token']}).status_code == 409
    assert client.get('/api/family-note?name=A').json['content'] == 'newer'


def test_ambiguous_replacement_does_not_create_a_card(client, install_ai):
    models.create_sample(dict(id='s', family='A'))
    write(client, 'A', 'aaaa')
    calls = install_ai([tool('read_family_note', {'family': 'A'}),
                        tool('propose_family_note', dict(family='A', operation='replace', old_text='aaa', new_text='x')),
                        ChatCompletionMessage(role='assistant', content='请提供更多上下文')])
    assert ask(client, dict(message='修改')).json['proposals'] == []
    assert '唯一' in json.loads(calls[3]['messages'][-1]['content'])['error']

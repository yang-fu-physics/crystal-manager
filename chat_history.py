"""Shared, authenticated chat history and persistent operation-card states."""

import json
from pathlib import Path
import time
import uuid

from werkzeug.exceptions import BadRequest, Conflict, NotFound

import config
import models


def list_conversations():
    conn = models.get_db()
    try:
        return [dict(row) for row in conn.execute(
            'SELECT * FROM chat_conversations ORDER BY updated_at DESC, rowid DESC')]
    finally:
        conn.close()


def get_conversation(conversation_id):
    conn = models.get_db()
    try:
        conn.execute('BEGIN')
        row = conn.execute('SELECT * FROM chat_conversations WHERE id = ?', (conversation_id,)).fetchone()
        if row is None:
            raise NotFound('会话不存在')
        conversation = dict(row)
        messages = [dict(row) for row in conn.execute(
            'SELECT * FROM chat_messages WHERE conversation_id = ? ORDER BY rowid', (conversation_id,))]
        by_id = {message['id']: message for message in messages}
        for message in messages:
            message['images'] = []
        for image in conn.execute(
                'SELECT i.* FROM chat_images i JOIN chat_messages m ON m.id = i.message_id '
                'WHERE m.conversation_id = ? ORDER BY i.rowid', (conversation_id,)):
            by_id[image['message_id']]['images'].append({
                'id': image['id'], 'filename': image['filename'], 'url': '/api/chat/images/' + image['id'],
            })
    finally:
        conn.close()
    now = time.time()
    for message in messages:
        message['proposal'] = json.loads(message['proposal']) if message['proposal'] is not None else None
        message['can_confirm'] = message['state'] == 'pending' and message['proposal_expires'] > now
        message['can_undo'] = message['state'] == 'saved' and message['undo_expires'] > now
    conversation['messages'] = messages
    return conversation


def create_conversation():
    conversation_id = uuid.uuid4().hex
    now = config.get_local_now().isoformat()
    conn = models.get_db()
    try:
        conn.execute('INSERT INTO chat_conversations (id, created_at, updated_at) VALUES (?, ?, ?)',
                     (conversation_id, now, now))
        conn.commit()
    finally:
        conn.close()
    return get_conversation(conversation_id)


def delete_conversation(conversation_id, revision):
    conn = models.get_db()
    try:
        conn.execute('BEGIN IMMEDIATE')
        conversation = conn.execute('SELECT revision FROM chat_conversations WHERE id = ?',
                                    (conversation_id,)).fetchone()
        if conversation is None:
            raise NotFound('会话不存在')
        if conversation['revision'] != revision:
            raise Conflict('会话已在其他页面更新，请刷新会话后再删除')
        if conn.execute("SELECT 1 FROM chat_messages WHERE conversation_id = ? AND state IN ('confirming', 'undoing')",
                        (conversation_id,)).fetchone() is not None:
            raise Conflict('此会话有保存或撤销操作正在处理，请完成后再删除')
        images = conn.execute(
            'SELECT i.id FROM chat_images i JOIN chat_messages m ON m.id = i.message_id '
            'WHERE m.conversation_id = ?', (conversation_id,)).fetchall()
        for image in images:
            image_path(image['id']).unlink(missing_ok=True)
        conn.execute('DELETE FROM chat_conversations WHERE id = ?', (conversation_id,))
        conn.commit()
    finally:
        conn.close()


def get_image(image_id):
    conn = models.get_db()
    try:
        row = conn.execute(
            'SELECT i.id, i.filename, m.conversation_id FROM chat_images i '
            'JOIN chat_messages m ON m.id = i.message_id WHERE i.id = ?', (image_id,)).fetchone()
        if row is None:
            raise NotFound('会话图片不存在')
        return dict(row)
    finally:
        conn.close()


def image_path(image_id):
    return Path(config.UPLOAD_FOLDER) / '_chat_images' / (image_id + '.jpg')


def model_messages(conversation, content):
    """Keep full UI history, but send only the recent context within the API budget."""
    history = [{'role': 'user', 'content': content}]
    size = len(content)
    for message in reversed(conversation['messages']):
        text = message['content']
        if message['images']:
            text += '\nChat images (use read_chat_image to inspect pixels): ' + json.dumps([
                {'image_id': image['id'], 'filename': image['filename']} for image in message['images']
            ], ensure_ascii=False)
        if message['proposal'] is not None:
            proposal = message['proposal']
            text += '\nOperation card state: ' + message['state'] + '\n' + json.dumps({
                'operation': proposal['operation'], 'sample_id': proposal['sample_id'], 'diff': proposal['diff'],
            }, ensure_ascii=False)
        if len(text) > 12000:
            text = text[:11980] + '\n[truncated]'
        if len(history) == 30 or size + len(text) > 60000:
            break
        history.append({'role': message['role'], 'content': text})
        size += len(text)
    return list(reversed(history))


def append_turn(conversation, content, result, images=(), *, new_conversation=False):
    conn = models.get_db()
    now = config.get_local_now().isoformat()
    try:
        conn.execute('BEGIN IMMEDIATE')
        if new_conversation:
            conn.execute('INSERT INTO chat_conversations (id, created_at, updated_at) VALUES (?, ?, ?)',
                         (conversation['id'], now, now))
        updated = conn.execute(
            "UPDATE chat_conversations SET revision = revision + 1, updated_at = ?, "
            "title = CASE WHEN title = '' THEN ? ELSE title END WHERE id = ? AND revision = ?",
            (now, ' '.join(content.split())[:60], conversation['id'], conversation['revision']))
        if updated.rowcount != 1:
            raise Conflict('会话已在其他页面更新，请重新加载后继续')
        conn.execute("UPDATE chat_messages SET state = 'superseded' WHERE conversation_id = ? AND state = 'pending'",
                     (conversation['id'],))
        message_id = uuid.uuid4().hex
        conn.execute('INSERT INTO chat_messages (id, conversation_id, role, content, created_at) VALUES (?, ?, ?, ?, ?)',
                     (message_id, conversation['id'], 'user', content, now))
        conn.executemany('INSERT INTO chat_images (id, message_id, filename) VALUES (?, ?, ?)',
                         [(image['id'], message_id, image['filename']) for image in images])
        for index, proposal in enumerate(result['proposals'] or [None]):
            conn.execute(
                'INSERT INTO chat_messages (id, conversation_id, role, content, proposal, proposal_token, proposal_expires, state, created_at) '
                'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)',
                (uuid.uuid4().hex, conversation['id'], 'assistant', result['reply'] if index == 0 else '',
                 json.dumps(proposal, ensure_ascii=False) if proposal is not None else None,
                 proposal['token'] if proposal is not None else None,
                 time.time() + 1800 if proposal is not None else None,
                 'pending' if proposal is not None else 'complete', now))
        conn.commit()
    finally:
        conn.close()
    return get_conversation(conversation['id'])


def get_action(token, undo=False):
    if not isinstance(token, str):
        raise BadRequest('缺少操作凭据')
    column = 'undo_token' if undo else 'proposal_token'
    conn = models.get_db()
    try:
        row = conn.execute(f'SELECT * FROM chat_messages WHERE {column} = ?', (token,)).fetchone()
        if row is None:
            raise BadRequest('操作凭据无效或记录不存在')
        return dict(row)
    finally:
        conn.close()


def transition(message, expected, state, *, undo_token=None, outcome='', conn=None):
    """Atomically claim/finalize a card so two devices cannot apply it twice."""
    with models.transaction(conn) as conn:
        updated = conn.execute(
            'UPDATE chat_messages SET state = ?, undo_token = COALESCE(?, undo_token), '
            'undo_expires = CASE WHEN ? IS NOT NULL THEN ? ELSE undo_expires END, outcome = ? '
            'WHERE id = ? AND state = ?',
            (state, undo_token, undo_token, time.time() + 1800, outcome, message['id'], expected))
        if updated.rowcount != 1:
            raise Conflict('此操作已处理或被后续消息替代，请重新加载会话')
        updated_at = config.get_local_now().isoformat()
        conn.execute('UPDATE chat_conversations SET revision = revision + 1, updated_at = ? WHERE id = ?',
                     (updated_at, message['conversation_id']))
        revision = conn.execute('SELECT revision FROM chat_conversations WHERE id = ?',
                                (message['conversation_id'],)).fetchone()['revision']
        return {'revision': revision, 'updated_at': updated_at}


def record_outcome(message, state, outcome):
    # 同步在提交后执行，较晚返回的提醒结果不能覆盖撤销后的卡片。
    if outcome:
        with models.transaction() as conn:
            conn.execute('UPDATE chat_messages SET outcome=? WHERE id=? AND state=?',
                         (outcome, message['id'], state))

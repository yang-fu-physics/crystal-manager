"""Shared, authenticated chat history and persistent operation-card states."""

import json
from contextlib import closing
from pathlib import Path
import time
import uuid

from werkzeug.exceptions import BadRequest, Conflict, NotFound

import config
import models


# Ordinary conversation IDs are UUID4. Reserve the nil UUID for the shared review queue.
REVIEW_ID = '0' * 32
PAGE_BATCHES = 5
ORPHAN_STAGING_GRACE_SECONDS = 300


def review_summary(conn, now):
    count = conn.execute(
        "SELECT count(*) FROM chat_messages WHERE conversation_id=? AND state='pending' AND proposal_expires>?",
        (REVIEW_ID, now)).fetchone()[0]
    return {'external_review': True, 'pending_count': count, 'pending_count_at': now}


def list_conversations():
    with closing(models.get_db()) as conn:
        rows = [dict(row) for row in conn.execute(
            'SELECT * FROM chat_conversations ORDER BY id=? DESC, updated_at DESC, rowid DESC', (REVIEW_ID,))]
        if rows and rows[0]['id'] == REVIEW_ID:
            rows[0].update(review_summary(conn, time.time()))
        return rows


def review_page(conn, conversation, batch, now):
    # Each atomic submission inserts a user heading followed by its cards.
    # Use heading IDs as stable cursors, keeping even ten-card batches intact.
    headers = "SELECT rowid, id FROM chat_messages WHERE conversation_id=? AND role='user'"
    args = [REVIEW_ID]
    if batch is not None:
        anchor = conn.execute(headers + ' AND id=?', (REVIEW_ID, batch)).fetchone()
        if not anchor:
            raise NotFound('审核批次不存在')
        headers += ' AND rowid<=?'
        args.append(anchor['rowid'])
    rows = conn.execute(headers + ' ORDER BY rowid DESC LIMIT ?', (*args, PAGE_BATCHES + 1)).fetchall()
    if not rows:
        raise NotFound('审核批次不存在')
    newer = conn.execute(
        "SELECT rowid, id FROM chat_messages WHERE conversation_id=? AND role='user' AND rowid>? "
        "ORDER BY rowid LIMIT ?", (REVIEW_ID, rows[0]['rowid'], PAGE_BATCHES)).fetchall()
    conversation.update(review_summary(conn, now), older=rows[-1]['id'] if len(rows) > PAGE_BATCHES else None,
                        newer=newer[-1]['id'] if newer else None, batch_id=rows[0]['id'])
    query = 'SELECT * FROM chat_messages WHERE conversation_id=? AND rowid>=?'
    bounds = [REVIEW_ID, rows[:PAGE_BATCHES][-1]['rowid']]
    if newer:
        query += ' AND rowid<?'
        bounds.append(newer[0]['rowid'])
    return [dict(row) for row in conn.execute(query + ' ORDER BY rowid', bounds)]


def get_conversation(conversation_id, *, batch=None):
    conn = models.get_db()
    try:
        conn.execute('BEGIN')
        row = conn.execute('SELECT * FROM chat_conversations WHERE id = ?', (conversation_id,)).fetchone()
        if row is None:
            raise NotFound('会话不存在')
        conversation = dict(row)
        now = time.time()
        if conversation_id == REVIEW_ID:
            messages = review_page(conn, conversation, batch, now)
        else:
            if batch is not None:
                raise BadRequest('普通会话没有审核批次')
            messages = [dict(row) for row in conn.execute(
                'SELECT * FROM chat_messages WHERE conversation_id = ? ORDER BY rowid', (conversation_id,))]
        for message in messages:
            message['images'] = []
        if conversation_id != REVIEW_ID:
            by_id = {message['id']: message for message in messages}
            for image in conn.execute(
                    'SELECT i.* FROM chat_images i JOIN chat_messages m ON m.id = i.message_id '
                    'WHERE m.conversation_id = ? ORDER BY i.rowid', (conversation_id,)):
                by_id[image['message_id']]['images'].append({
                    'id': image['id'], 'filename': image['filename'], 'url': '/api/chat/images/' + image['id'],
                })
    finally:
        conn.close()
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
    if conversation_id == REVIEW_ID:
        raise Conflict('外部审核会话不可删除')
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


def proposal_attachment_path(attachment_id):
    return Path(config.UPLOAD_FOLDER) / '_proposal_attachments' / (attachment_id + '.bin')


def unlink_proposal_attachments(attachment_ids):
    for attachment_id in attachment_ids:
        try:
            proposal_attachment_path(attachment_id).unlink(missing_ok=True)
        except OSError:
            pass


def sweep_orphan_proposal_attachments(live_ids, *, now=None, grace_seconds=ORPHAN_STAGING_GRACE_SECONDS):
    staging_dir = Path(config.UPLOAD_FOLDER) / '_proposal_attachments'
    if not staging_dir.is_dir():
        return
    cutoff = time.time() if now is None else now
    for entry in staging_dir.iterdir():
        if entry.is_file() and not entry.is_symlink() and (entry.suffix != '.bin' or entry.stem not in live_ids):
            try:
                if grace_seconds > 0 and (cutoff - entry.stat().st_mtime) < grace_seconds:
                    continue
                entry.unlink(missing_ok=True)
            except OSError:
                pass


def queue_file_deletions(relpaths):
    if not relpaths:
        return
    now = config.get_local_now().isoformat()
    with models.transaction() as conn:
        conn.executemany(
            'INSERT OR IGNORE INTO pending_file_deletions (relpath, created_at) VALUES (?, ?)',
            [(rel, now) for rel in relpaths],
        )


def flush_pending_file_deletions():
    upload_root = Path(config.UPLOAD_FOLDER).resolve()
    with closing(models.get_db()) as conn:
        rows = conn.execute('SELECT relpath FROM pending_file_deletions').fetchall()
        if not rows:
            return 0
        referenced = set()
        for table in ('photos', 'edx_images', 'xrd_images', 'data_files', 'other_files'):
            for (fp,) in conn.execute(f'SELECT filepath FROM {table}').fetchall():
                try:
                    resolved = Path(fp).resolve()
                    if resolved.is_relative_to(upload_root):
                        rel = resolved.relative_to(upload_root).as_posix()
                        referenced.add(rel)
                        referenced.add(resolved.with_name('thumb_' + resolved.name).relative_to(upload_root).as_posix())
                except (OSError, ValueError):
                    pass
    removed = []
    for (rel,) in rows:
        if rel in referenced:
            removed.append(rel)
            continue
        try:
            target = (upload_root / rel).resolve()
            if target == upload_root or not target.is_relative_to(upload_root) or target.is_symlink():
                removed.append(rel)
                continue
            target.unlink(missing_ok=True)
            removed.append(rel)
        except OSError:
            pass
    if removed:
        with models.transaction() as conn:
            conn.executemany('DELETE FROM pending_file_deletions WHERE relpath = ?', [(r,) for r in removed])
    return len(removed)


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
                k: proposal[k] for k in ('kind', 'operation', 'family', 'sample_id', 'diff') if k in proposal
            }, ensure_ascii=False)
        if len(text) > 12000:
            text = text[:11980] + '\n[truncated]'
        if len(history) == 30 or size + len(text) > 60000:
            break
        history.append({'role': message['role'], 'content': text})
        size += len(text)
    return list(reversed(history))


def append_turn(conversation, content, result, images=()):
    if conversation['id'] == REVIEW_ID:
        raise Conflict('外部审核会话仅供审核')
    conn = models.get_db()
    now = config.get_local_now().isoformat()
    try:
        conn.execute('BEGIN IMMEDIATE')
        updated = conn.execute(
            "UPDATE chat_conversations SET revision = revision + 1, updated_at = ?, "
            "title = CASE WHEN title = '' THEN ? ELSE title END WHERE id = ? AND revision = ?",
            (now, ' '.join(content.split())[:60], conversation['id'], conversation['revision']))
        if updated.rowcount != 1:
            raise Conflict('会话已在其他页面更新，请重新加载后继续')
        conn.execute("UPDATE chat_messages SET state = 'superseded' WHERE conversation_id = ? AND state = 'pending'",
                     (conversation['id'],))
        _insert_turn(conn, conversation['id'], content, result, images, now)
        conn.commit()
    finally:
        conn.close()
    return get_conversation(conversation['id'])


def cleanup_proposal_images(conn, now=None):
    cutoff = time.time() if now is None else now
    if conn.execute('SELECT 1 FROM proposal_images LIMIT 1').fetchone() is None:
        return 0
    deleted = conn.execute(
        "DELETE FROM proposal_images WHERE EXISTS ("
        "SELECT 1 FROM chat_messages m WHERE m.id = proposal_images.message_id "
        "AND (m.state <> 'pending' OR m.proposal_expires IS NULL OR m.proposal_expires <= ?))",
        (cutoff,),
    ).rowcount
    if deleted and conn.execute('PRAGMA auto_vacuum').fetchone()[0] == 2:
        conn.execute('PRAGMA incremental_vacuum').fetchall()
    return deleted


def cleanup_proposal_attachments(conn, now=None):
    cutoff = time.time() if now is None else now
    if conn.execute('SELECT 1 FROM proposal_attachments LIMIT 1').fetchone() is None:
        return []
    rows = conn.execute(
        "SELECT id FROM proposal_attachments WHERE EXISTS ("
        "SELECT 1 FROM chat_messages m WHERE m.id = proposal_attachments.message_id "
        "AND (m.state <> 'pending' OR m.proposal_expires IS NULL OR m.proposal_expires <= ?))",
        (cutoff,),
    ).fetchall()
    if not rows:
        return []
    ids = [row['id'] for row in rows]
    conn.executemany('DELETE FROM proposal_attachments WHERE id = ?', [(item,) for item in ids])
    return ids


def purge_expired_proposal_images(now=None):
    with models.transaction() as conn:
        removed_images = cleanup_proposal_images(conn, now=now)
        removed_attachments = cleanup_proposal_attachments(conn, now=now)
        live_ids = {row[0] for row in conn.execute('SELECT id FROM proposal_attachments').fetchall()}
    unlink_proposal_attachments(removed_attachments)
    sweep_orphan_proposal_attachments(live_ids, now=now)
    flush_pending_file_deletions()
    return removed_images + len(removed_attachments)


def get_proposal_image(image_id):
    now = time.time()
    with closing(models.get_db()) as conn:
        row = conn.execute(
            "SELECT p.id, p.family, p.filename, p.mime, p.data, m.state, m.proposal_expires "
            "FROM proposal_images p JOIN chat_messages m ON m.id = p.message_id WHERE p.id = ?",
            (image_id,),
        ).fetchone()
    if row is None:
        raise NotFound('图片不存在或已失效')
    if row['state'] != 'pending' or row['proposal_expires'] is None or row['proposal_expires'] <= now:
        purge_expired_proposal_images(now=now)
        raise NotFound('图片不存在或已失效')
    return dict(row)


def get_proposal_attachment(attachment_id):
    if not isinstance(attachment_id, str) or len(attachment_id) != 32 or any(c not in '0123456789abcdef' for c in attachment_id):
        raise NotFound('附件不存在或已失效')
    now = time.time()
    with closing(models.get_db()) as conn:
        row = conn.execute(
            "SELECT p.id, p.sample_id, p.collection, p.filename, p.mime, p.size, p.is_image, "
            "m.state, m.proposal_expires "
            "FROM proposal_attachments p JOIN chat_messages m ON m.id = p.message_id WHERE p.id = ?",
            (attachment_id,),
        ).fetchone()
    if row is None:
        raise NotFound('附件不存在或已失效')
    if row['state'] != 'pending' or row['proposal_expires'] is None or row['proposal_expires'] <= now:
        purge_expired_proposal_images(now=now)
        raise NotFound('附件不存在或已失效')
    return dict(row)


def append_review(title, proposals, proposal_images=(), proposal_attachments=()):
    now = config.get_local_now().isoformat()
    with models.transaction() as conn:
        cleanup_proposal_images(conn)
        removed_attachments = cleanup_proposal_attachments(conn)
        conn.execute(
            "INSERT INTO chat_conversations (id, title, created_at, updated_at, revision) VALUES (?, ?, ?, ?, 1) "
            "ON CONFLICT(id) DO UPDATE SET revision=revision+1, updated_at=excluded.updated_at",
            (REVIEW_ID, 'External API · 修改审核', now, now))
        message_id = _insert_turn(
            conn, REVIEW_ID, title, {'reply': '', 'proposals': proposals}, (), now,
            proposal_images=proposal_images, proposal_attachments=proposal_attachments,
        )
    unlink_proposal_attachments(removed_attachments)
    return message_id


def _insert_turn(conn, conversation_id, content, result, images, now, *, proposal_images=(), proposal_attachments=()):
    message_id = uuid.uuid4().hex
    conn.execute('INSERT INTO chat_messages (id, conversation_id, role, content, created_at) VALUES (?, ?, ?, ?, ?)',
                 (message_id, conversation_id, 'user', content, now))
    conn.executemany('INSERT INTO chat_images (id, message_id, filename) VALUES (?, ?, ?)',
                     [(image['id'], message_id, image['filename']) for image in images])
    for index, proposal in enumerate(result['proposals'] or [None]):
        card_id = uuid.uuid4().hex
        conn.execute(
            'INSERT INTO chat_messages (id, conversation_id, role, content, proposal, proposal_token, proposal_expires, state, created_at) '
            'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)',
            (card_id, conversation_id, 'assistant', result['reply'] if index == 0 else '',
             json.dumps(proposal, ensure_ascii=False) if proposal is not None else None,
             proposal['token'] if proposal is not None else None,
             time.time() + 1800 if proposal is not None else None,
             'pending' if proposal is not None else 'complete', now))
        if index == 0 and proposal_images:
            conn.executemany(
                'INSERT INTO proposal_images (id, message_id, family, filename, mime, data) VALUES (?, ?, ?, ?, ?, ?)',
                [(img['id'], card_id, img['family'], img['filename'], img['mime'], img['data'])
                 for img in proposal_images],
            )
        if index == 0 and proposal_attachments:
            conn.executemany(
                'INSERT INTO proposal_attachments (id, message_id, sample_id, collection, filename, mime, size, is_image) '
                'VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
                [(att['id'], card_id, att['sample_id'], att['collection'], att['filename'],
                  att['mime'], att['size'], int(bool(att['is_image'])))
                 for att in proposal_attachments],
            )
    return message_id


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
    owns_conn = conn is None
    removed_attachments = []
    with models.transaction(conn) as tx:
        updated = tx.execute(
            'UPDATE chat_messages SET state = ?, undo_token = COALESCE(?, undo_token), '
            'undo_expires = CASE WHEN ? IS NOT NULL THEN ? ELSE undo_expires END, outcome = ? '
            'WHERE id = ? AND state = ?',
            (state, undo_token, undo_token, time.time() + 1800, outcome, message['id'], expected))
        if updated.rowcount != 1:
            raise Conflict('此操作已处理或被后续消息替代，请重新加载会话')
        if state in ('cancelled', 'superseded', 'failed'):
            cleanup_proposal_images(tx)
            removed_attachments = cleanup_proposal_attachments(tx)
        updated_at = config.get_local_now().isoformat()
        tx.execute('UPDATE chat_conversations SET revision = revision + 1, updated_at = ? WHERE id = ?',
                   (updated_at, message['conversation_id']))
        revision = tx.execute('SELECT revision FROM chat_conversations WHERE id = ?',
                              (message['conversation_id'],)).fetchone()['revision']
        version = {'revision': revision, 'updated_at': updated_at}
        if message['conversation_id'] == REVIEW_ID:
            version.update(review_summary(tx, time.time()))
    if owns_conn and removed_attachments:
        unlink_proposal_attachments(removed_attachments)
    return version


def record_outcome(message, state, outcome):
    # 同步在提交后执行，较晚返回的提醒结果不能覆盖撤销后的卡片。
    if outcome:
        with models.transaction() as conn:
            conn.execute('UPDATE chat_messages SET outcome=? WHERE id=? AND state=?',
                         (outcome, message['id'], state))

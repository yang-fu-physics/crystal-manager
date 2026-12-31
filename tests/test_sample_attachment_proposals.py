from io import BytesIO
import json
from pathlib import Path

from PIL import Image
import pytest

import chat_history
import models
from conftest import test_config


def _png_bytes(size=(24, 16), color='steelblue'):
    buf = BytesIO()
    Image.new('RGB', size, color).save(buf, 'PNG')
    return buf.getvalue()


def _tiff_bytes(size=(20, 14), color='darkgreen'):
    buf = BytesIO()
    Image.new('RGB', size, color).save(buf, 'TIFF')
    return buf.getvalue()


def _staged_db_count():
    conn = models.get_db()
    try:
        return conn.execute('SELECT count(*) FROM proposal_attachments').fetchone()[0]
    finally:
        conn.close()


def _staged_disk_files():
    root = Path(test_config.UPLOAD_FOLDER) / '_proposal_attachments'
    if not root.is_dir():
        return []
    return sorted(p.name for p in root.iterdir() if p.is_file())


def test_sample_attachments_full_lifecycle_all_five_collections(app, client, monkeypatch):
    monkeypatch.setattr(test_config, 'READ_ONLY_API_TOKEN', 'reader', raising=False)
    monkeypatch.setattr(test_config, 'READ_WRITE_API_TOKEN', 'writer', raising=False)
    reader = {'Authorization': 'Bearer reader'}
    writer = {'Authorization': 'Bearer writer'}

    models.create_sample({'id': 'S-ATT-1', 'family': 'FeSe', 'target_product': 'FeSe'})
    photo_bytes = _png_bytes((28, 18), 'navy')
    xrd_bytes = b'# 2theta intensity\n10.0 123\n'
    edx_bytes = _tiff_bytes((20, 14), 'teal')
    dat_bytes = b'T(K),R(Ohm)\n300,1.25\n'
    pdf_bytes = b'%PDF-1.4\n%fake-pdf\n'

    payload = json.dumps({
        'sample_attachments': {
            'sample_id': 'S-ATT-1',
            'items': [
                {'key': 'p1', 'collection': 'photos'},
                {'key': 'x1', 'collection': 'xrd_images'},
                {'key': 'e1', 'collection': 'edx_images'},
                {'key': 'd1', 'collection': 'data_files'},
                {'key': 'o1', 'collection': 'other_files'},
            ],
        }
    })
    # Read-only token cannot submit.
    assert app.test_client().post(
        '/api/proposals', headers=reader,
        data={'payload': payload, 'p1': (BytesIO(photo_bytes), 'crystal.png')},
    ).status_code == 403

    queued = app.test_client().post('/api/proposals', headers=writer, data={
        'payload': payload,
        'p1': (BytesIO(photo_bytes), '晶体照片.png'),
        'x1': (BytesIO(xrd_bytes), 'xrd_scan.dat'),
        'e1': (BytesIO(edx_bytes), 'edx_map.tiff'),
        'd1': (BytesIO(dat_bytes), '../../ppms_rt.dat'),
        'o1': (BytesIO(pdf_bytes), '表征报告.pdf'),
    })
    assert queued.status_code == 202
    assert queued.cache_control.no_store and 'Set-Cookie' not in queued.headers
    body = queued.json
    assert body['state'] == 'pending' and not body['saved'] and body['count'] == 1
    assert 'token' not in queued.get_data(as_text=True)
    atts = body['attachments']
    assert [a['key'] for a in atts] == ['p1', 'x1', 'e1', 'd1', 'o1']
    assert [a['collection'] for a in atts] == ['photos', 'xrd_images', 'edx_images', 'data_files', 'other_files']
    assert [a['filename'] for a in atts] == ['晶体照片.png', 'xrd_scan.dat', 'edx_map.tiff', 'ppms_rt.dat', '表征报告.pdf']
    assert [a['is_image'] for a in atts] == [True, False, True, False, False]
    assert _staged_db_count() == 5 and len(_staged_disk_files()) == 5

    # Nothing written to the sample before operator confirmation.
    before_sample = models.get_sample('S-ATT-1')
    assert all(not before_sample[c] for c in ('photos', 'xrd_images', 'edx_images', 'data_files', 'other_files'))
    assert before_sample['has_xrd'] == 0 and before_sample['has_edx'] == 0 and before_sample['has_pdf'] == 0

    # Staged preview route is strictly web-login only, never accessible via Bearer tokens or /uploads/.
    p1_url = '/api/chat/proposal-attachments/' + atts[0]['id']
    e1_url = '/api/chat/proposal-attachments/' + atts[2]['id']
    d1_url = '/api/chat/proposal-attachments/' + atts[3]['id']
    assert app.test_client().get(p1_url).status_code == 401
    assert app.test_client().get(p1_url, headers=reader).status_code == 403
    assert client.get(p1_url, headers=writer).status_code == 403
    assert client.get(f'/uploads/_proposal_attachments/{atts[0]["id"]}.bin').status_code == 404

    # Inline browser image preview (PNG) vs forced download for TIFF & non-image files.
    with client.get(p1_url) as p1_resp:
        assert p1_resp.status_code == 200 and p1_resp.mimetype == 'image/png' and p1_resp.data == photo_bytes
        assert p1_resp.cache_control.no_store and 'sandbox' in p1_resp.headers['Content-Security-Policy']
        assert p1_resp.headers['X-Content-Type-Options'] == 'nosniff'
        assert 'attachment' not in p1_resp.headers.get('Content-Disposition', '').lower()

    with client.get(e1_url) as e1_resp:
        assert e1_resp.status_code == 200 and e1_resp.data == edx_bytes
        assert 'attachment' in e1_resp.headers.get('Content-Disposition', '').lower()

    with client.get(d1_url + '?download=1') as d1_resp:
        assert d1_resp.status_code == 200 and d1_resp.data == dat_bytes
        assert 'attachment' in d1_resp.headers.get('Content-Disposition', '').lower()

    # Confirm commits all 5 attachments, creates thumbnails for photos/edx, updates flags, and cleans staging.
    inbox = client.get('/api/chat/conversations/' + body['conversation_id']).json
    card_msg = inbox['messages'][-1]
    assert card_msg['can_confirm'] and card_msg['proposal']['kind'] == 'sample_attachments'
    confirmed = client.post('/api/chat/confirm', json={'token': card_msg['proposal']['token']})
    assert confirmed.status_code == 200
    assert set(confirmed.json['flags_set']) == {'has_xrd', 'has_edx', 'has_pdf'}
    assert _staged_db_count() == 0 and _staged_disk_files() == []
    assert client.get(p1_url).status_code == 404

    saved_sample = models.get_sample('S-ATT-1')
    assert saved_sample['has_xrd'] == 1 and saved_sample['has_edx'] == 1 and saved_sample['has_pdf'] == 1
    assert len(saved_sample['photos']) == 1 and len(saved_sample['xrd_images']) == 1
    assert len(saved_sample['edx_images']) == 1 and len(saved_sample['data_files']) == 1
    assert len(saved_sample['other_files']) == 1
    photo_path = Path(saved_sample['photos'][0]['filepath'])
    edx_path = Path(saved_sample['edx_images'][0]['filepath'])
    assert photo_path.is_file() and photo_path.with_name('thumb_' + photo_path.name).is_file()
    assert edx_path.is_file() and edx_path.with_name('thumb_' + edx_path.name).is_file()

    # Reloaded review card retains committed attachment_id for download links.
    reloaded_card = client.get('/api/chat/conversations/' + body['conversation_id']).json['messages'][-1]
    assert all(isinstance(a.get('attachment_id'), int) for a in reloaded_card['proposal']['attachments'])

    # External tokens can now read committed attachments via existing read endpoints.
    for item, expected_bytes in zip(confirmed.json['attachments'], (photo_bytes, xrd_bytes, edx_bytes, dat_bytes, pdf_bytes)):
        dl = app.test_client().get(item['download_url'], headers=reader)
        assert dl.status_code == 200 and dl.data == expected_bytes

    # Undo removes all 5 committed attachments + thumbnails and clears flags_set.
    undone = client.post('/api/chat/undo', json={'token': confirmed.json['undo_token']})
    assert undone.status_code == 200
    assert set(undone.json['flags_cleared']) == {'has_xrd', 'has_edx', 'has_pdf'}
    after_undo = models.get_sample('S-ATT-1')
    assert all(not after_undo[c] for c in ('photos', 'xrd_images', 'edx_images', 'data_files', 'other_files'))
    assert after_undo['has_xrd'] == 0 and after_undo['has_edx'] == 0 and after_undo['has_pdf'] == 0
    assert not photo_path.exists() and not photo_path.with_name('thumb_' + photo_path.name).exists()
    assert not edx_path.exists() and not edx_path.with_name('thumb_' + edx_path.name).exists()


def test_sample_attachments_undo_preserves_preexisting_flags_and_blocks_modified_state(app, client, monkeypatch):
    monkeypatch.setattr(test_config, 'READ_WRITE_API_TOKEN', 'writer', raising=False)
    writer = {'Authorization': 'Bearer writer'}
    models.create_sample({'id': 'S-FLAG', 'has_xrd': 1, 'has_edx': 0, 'has_pdf': 0})

    # Batch 1: upload XRD + EDX; has_xrd was ALREADY 1, only has_edx was set by this batch.
    payload = json.dumps({'sample_attachments': {
        'sample_id': 'S-FLAG',
        'items': [
            {'key': 'x1', 'collection': 'xrd_images'},
            {'key': 'e1', 'collection': 'edx_images'},
        ],
    }})
    q1 = app.test_client().post('/api/proposals', headers=writer, data={
        'payload': payload,
        'x1': (BytesIO(_png_bytes()), 'xrd.png'),
        'e1': (BytesIO(_png_bytes()), 'edx.png'),
    })
    assert q1.status_code == 202
    tok1 = client.get('/api/chat/conversations/' + q1.json['conversation_id']).json['messages'][-1]['proposal']['token']
    conf1 = client.post('/api/chat/confirm', json={'token': tok1})
    assert conf1.status_code == 200 and conf1.json['flags_set'] == ['has_edx']
    edx_att_id = next(a['attachment_id'] for a in conf1.json['attachments'] if a['collection'] == 'edx_images')

    # If EDX recognition already ran on the uploaded EDX image, undo is rejected (409).
    models.update_edx_recognized_data(edx_att_id, {'elements': ['Fe', 'Se'], 'spectra': []})
    assert client.post('/api/chat/undo', json={'token': conf1.json['undo_token']}).status_code == 409

    # Clear recognition data so undo succeeds, and verify pre-existing has_xrd=1 is preserved while has_edx reverts to 0.
    models.update_edx_recognized_data(edx_att_id, [])
    undone = client.post('/api/chat/undo', json={'token': conf1.json['undo_token']})
    assert undone.status_code == 200 and undone.json['flags_cleared'] == ['has_edx']
    sample = models.get_sample('S-FLAG')
    assert sample['has_xrd'] == 1 and sample['has_edx'] == 0


def test_sample_attachments_cancel_expiry_and_sample_delete_conflict(app, client, monkeypatch):
    monkeypatch.setattr(test_config, 'READ_WRITE_API_TOKEN', 'writer', raising=False)
    writer = {'Authorization': 'Bearer writer'}
    models.create_sample({'id': 'S-LIFE'})
    payload = json.dumps({'sample_attachments': {
        'sample_id': 'S-LIFE',
        'items': [{'key': 'f1', 'collection': 'data_files'}],
    }})

    # Cancel cleans up DB + disk immediately.
    q1 = app.test_client().post('/api/proposals', headers=writer, data={
        'payload': payload, 'f1': (BytesIO(b'abc'), 'a.dat'),
    })
    assert q1.status_code == 202 and _staged_db_count() == 1 and len(_staged_disk_files()) == 1
    att1 = q1.json['attachments'][0]['id']
    tok1 = client.get('/api/chat/conversations/' + q1.json['conversation_id']).json['messages'][-1]['proposal']['token']
    assert client.post('/api/chat/cancel', json={'token': tok1}).status_code == 200
    assert _staged_db_count() == 0 and _staged_disk_files() == []
    assert client.get('/api/chat/proposal-attachments/' + att1).status_code == 404

    # Expiry preview returns 404 and purges DB + disk; init_db also removes orphan .bin files.
    q2 = app.test_client().post('/api/proposals', headers=writer, data={
        'payload': payload, 'f1': (BytesIO(b'def'), 'b.dat'),
    })
    assert q2.status_code == 202
    att2 = q2.json['attachments'][0]['id']
    inbox = client.get('/api/chat/conversations/' + q2.json['conversation_id']).json
    expiry = inbox['messages'][-1]['proposal_expires']
    monkeypatch.setattr(chat_history.time, 'time', lambda: expiry + 1)
    assert client.get('/api/chat/proposal-attachments/' + att2).status_code == 404
    assert _staged_db_count() == 0 and _staged_disk_files() == []

    # Orphan .bin file on disk is cleaned up on init_db().
    orphan = Path(test_config.UPLOAD_FOLDER) / '_proposal_attachments' / ('f' * 32 + '.bin')
    orphan.parent.mkdir(parents=True, exist_ok=True)
    orphan.write_bytes(b'orphan')
    models.init_db()
    assert not orphan.exists()

    # If target sample is deleted before confirm, confirm fails with 409 and does not write files.
    monkeypatch.undo()
    monkeypatch.setattr(test_config, 'READ_WRITE_API_TOKEN', 'writer', raising=False)
    q3 = app.test_client().post('/api/proposals', headers=writer, data={
        'payload': payload, 'f1': (BytesIO(b'ghi'), 'c.dat'),
    })
    assert q3.status_code == 202
    tok3 = client.get('/api/chat/conversations/' + q3.json['conversation_id']).json['messages'][-1]['proposal']['token']
    models.delete_sample('S-LIFE')
    assert client.post('/api/chat/confirm', json={'token': tok3}).status_code == 409


def test_sample_attachments_validation_errors_and_direct_upload_still_forbidden(app, client, monkeypatch):
    monkeypatch.setattr(test_config, 'READ_ONLY_API_TOKEN', 'reader', raising=False)
    monkeypatch.setattr(test_config, 'READ_WRITE_API_TOKEN', 'writer', raising=False)
    writer = {'Authorization': 'Bearer writer'}
    models.create_sample({'id': 'S-VAL'})

    # Direct upload routes & EDX recognize remain strictly forbidden (403) for Bearer tokens.
    for path in (
        '/api/samples/S-VAL/photos',
        '/api/samples/S-VAL/xrd',
        '/api/samples/S-VAL/edx',
        '/api/samples/S-VAL/datafiles',
        '/api/samples/S-VAL/otherfiles',
        '/api/edx/1/recognize',
    ):
        assert app.test_client().post(path, headers=writer).status_code == 403
        assert client.post(path, headers=writer).status_code == 403

    # Non-existent sample -> 404, no staged files left.
    missing_payload = json.dumps({'sample_attachments': {
        'sample_id': 'NO-SUCH-SAMPLE', 'items': [{'key': 'f1', 'collection': 'data_files'}],
    }})
    assert app.test_client().post('/api/proposals', headers=writer, data={
        'payload': missing_payload, 'f1': (BytesIO(b'123'), 'a.dat'),
    }).status_code == 404
    assert _staged_db_count() == 0 and _staged_disk_files() == []

    # JSON-only sample_attachments rejected -> 400.
    assert app.test_client().post('/api/proposals', headers=writer, json={
        'sample_attachments': {'sample_id': 'S-VAL', 'items': [{'key': 'f1', 'collection': 'data_files'}]},
    }).status_code == 400

    # Invalid cases -> all 400 and leave zero staged rows/files.
    png = _png_bytes()
    bad_cases = [
        # Non-image into photos / edx_images
        ({'sample_id': 'S-VAL', 'items': [{'key': 'f1', 'collection': 'photos'}]}, {'f1': (BytesIO(b'not-an-image'), 'fake.png')}),
        ({'sample_id': 'S-VAL', 'items': [{'key': 'f1', 'collection': 'edx_images'}]}, {'f1': (BytesIO(b'text'), 'note.txt')}),
        # Empty file
        ({'sample_id': 'S-VAL', 'items': [{'key': 'f1', 'collection': 'data_files'}]}, {'f1': (BytesIO(b''), 'empty.dat')}),
        # Invalid collection
        ({'sample_id': 'S-VAL', 'items': [{'key': 'f1', 'collection': 'unknown_box'}]}, {'f1': (BytesIO(b'x'), 'a.dat')}),
        # Key mismatch (extra or missing file)
        ({'sample_id': 'S-VAL', 'items': [{'key': 'f1', 'collection': 'data_files'}]}, {'f2': (BytesIO(b'x'), 'a.dat')}),
        # Duplicate keys in items
        ({'sample_id': 'S-VAL', 'items': [{'key': 'f1', 'collection': 'data_files'}, {'key': 'f1', 'collection': 'other_files'}]},
         {'f1': (BytesIO(b'x'), 'a.dat')}),
        # > 10 files
        ({'sample_id': 'S-VAL', 'items': [{'key': f'f{i}', 'collection': 'data_files'} for i in range(11)]},
         {f'f{i}': (BytesIO(b'x'), f'{i}.dat') for i in range(11)}),
        # Partial failure cleans up earlier staged file in same batch
        ({'sample_id': 'S-VAL', 'items': [{'key': 'ok', 'collection': 'photos'}, {'key': 'bad', 'collection': 'edx_images'}]},
         {'ok': (BytesIO(png), 'ok.png'), 'bad': (BytesIO(b'corrupt'), 'bad.png')}),
    ]
    for spec, files in bad_cases:
        res = app.test_client().post('/api/proposals', headers=writer, data={
            'payload': json.dumps({'sample_attachments': spec}),
            **files,
        })
        assert res.status_code == 400, (spec, res.get_data(as_text=True))
    assert _staged_db_count() == 0 and _staged_disk_files() == []

    # Oversize single file (> 25 MB) rejected cleanly.
    import app as app_module
    monkeypatch.setattr(app_module, 'MAX_PROPOSAL_ATTACHMENT_BYTES', 16)
    big_res = app.test_client().post('/api/proposals', headers=writer, data={
        'payload': json.dumps({'sample_attachments': {'sample_id': 'S-VAL', 'items': [{'key': 'f1', 'collection': 'data_files'}]}}),
        'f1': (BytesIO(b'0' * 17), 'big.dat'),
    })
    assert big_res.status_code == 400
    assert _staged_db_count() == 0 and _staged_disk_files() == []


def test_round1_f1_interleaved_cleanup_does_not_delete_inflight_staging_files(app, client, monkeypatch):
    import os
    import time
    import backup

    monkeypatch.setattr(test_config, 'READ_WRITE_API_TOKEN', 'writer', raising=False)
    writer = {'Authorization': 'Bearer writer'}
    models.create_sample({'id': 'S-RACE'})

    # Interleave both backup and chat_history sweeps right after disk staging and BEFORE append_review DB insert.
    real_append_review = chat_history.append_review

    def interleaved_append_review(*args, **kwargs):
        backup.purge_expired_proposal_images()
        chat_history.purge_expired_proposal_images()
        return real_append_review(*args, **kwargs)

    monkeypatch.setattr(chat_history, 'append_review', interleaved_append_review)
    payload = json.dumps({'sample_attachments': {
        'sample_id': 'S-RACE',
        'items': [{'key': 'p1', 'collection': 'photos'}, {'key': 'd1', 'collection': 'data_files'}],
    }})
    queued = app.test_client().post('/api/proposals', headers=writer, data={
        'payload': payload,
        'p1': (BytesIO(_png_bytes()), 'race.png'),
        'd1': (BytesIO(b'1,2\n'), 'race.dat'),
    })
    assert queued.status_code == 202
    atts = queued.json['attachments']
    # Freshly staged files survived the interleaved sweeps: preview 200 and confirm 200.
    with client.get('/api/chat/proposal-attachments/' + atts[0]['id']) as preview:
        assert preview.status_code == 200
    tok = client.get('/api/chat/conversations/' + queued.json['conversation_id']).json['messages'][-1]['proposal']['token']
    assert client.post('/api/chat/confirm', json={'token': tok}).status_code == 200

    # Stale orphan file older than grace period IS swept during runtime cleanup.
    stale_orphan = Path(test_config.UPLOAD_FOLDER) / '_proposal_attachments' / ('e' * 32 + '.bin')
    stale_orphan.parent.mkdir(parents=True, exist_ok=True)
    stale_orphan.write_bytes(b'old-orphan')
    old_mtime = time.time() - (backup.ORPHAN_STAGING_GRACE_SECONDS + 30)
    os.utime(stale_orphan, (old_mtime, old_mtime))
    backup.purge_expired_proposal_images()
    assert not stale_orphan.exists()


def test_round1_f2_confirm_copy_and_commit_failures_leave_no_orphan_files(app, client, monkeypatch):
    import sqlite3
    from contextlib import contextmanager
    import app as app_module

    monkeypatch.setattr(test_config, 'READ_WRITE_API_TOKEN', 'writer', raising=False)
    writer = {'Authorization': 'Bearer writer'}
    models.create_sample({'id': 'S-FAIL'})
    payload = json.dumps({'sample_attachments': {
        'sample_id': 'S-FAIL',
        'items': [{'key': 'p1', 'collection': 'photos'}, {'key': 'd1', 'collection': 'data_files'}],
    }})

    def sample_disk_files():
        root = Path(test_config.UPLOAD_FOLDER) / 'S-FAIL'
        if not root.exists():
            return []
        return [p for p in root.rglob('*') if p.is_file()]

    # Case A: copyfile partially writes target file then raises OSError (e.g. ENOSPC).
    q1 = app.test_client().post('/api/proposals', headers=writer, data={
        'payload': payload,
        'p1': (BytesIO(_png_bytes()), 'ok.png'),
        'd1': (BytesIO(b'abcdef'), 'fail.dat'),
    })
    assert q1.status_code == 202
    tok1 = client.get('/api/chat/conversations/' + q1.json['conversation_id']).json['messages'][-1]['proposal']['token']
    real_copyfile = app_module.shutil.copyfile
    calls = [0]

    def failing_copyfile(src, dst):
        calls[0] += 1
        if calls[0] == 2:
            Path(dst).write_bytes(b'partial')
            raise OSError('disk full')
        return real_copyfile(src, dst)

    monkeypatch.setattr(app_module.shutil, 'copyfile', failing_copyfile)
    assert client.post('/api/chat/confirm', json={'token': tok1}).status_code == 500
    assert sample_disk_files() == []
    assert _staged_db_count() == 2

    # Case B: transaction commit itself fails after all files & thumbnails were copied.
    monkeypatch.setattr(app_module.shutil, 'copyfile', real_copyfile)
    real_tx = models.transaction

    @contextmanager
    def failing_commit_tx(conn=None):
        with real_tx(conn) as tx:
            yield tx
            if conn is None:
                raise sqlite3.OperationalError('database commit failed')

    monkeypatch.setattr(models, 'transaction', failing_commit_tx)
    assert client.post('/api/chat/confirm', json={'token': tok1}).status_code == 500
    assert sample_disk_files() == []
    monkeypatch.setattr(models, 'transaction', real_tx)
    assert _staged_db_count() == 2


def test_round1_f5_deferred_unlink_on_undo_logs_excludes_from_backup_and_retries(app, client, monkeypatch, caplog):
    import logging
    import backup

    monkeypatch.setattr(test_config, 'READ_WRITE_API_TOKEN', 'writer', raising=False)
    writer = {'Authorization': 'Bearer writer'}
    models.create_sample({'id': 'S-LOCK'})
    payload = json.dumps({'sample_attachments': {
        'sample_id': 'S-LOCK',
        'items': [{'key': 'p1', 'collection': 'photos'}],
    }})
    queued = app.test_client().post('/api/proposals', headers=writer, data={
        'payload': payload,
        'p1': (BytesIO(_png_bytes()), 'locked.png'),
    })
    assert queued.status_code == 202
    tok = client.get('/api/chat/conversations/' + queued.json['conversation_id']).json['messages'][-1]['proposal']['token']
    conf = client.post('/api/chat/confirm', json={'token': tok})
    assert conf.status_code == 200
    saved_photo = Path(models.get_sample('S-LOCK')['photos'][0]['filepath'])
    saved_thumb = saved_photo.with_name('thumb_' + saved_photo.name)
    assert saved_photo.is_file() and saved_thumb.is_file()

    # Simulate Windows file lock during undo unlink.
    real_unlink = Path.unlink

    def locked_unlink(self, missing_ok=False):
        if self in (saved_photo, saved_thumb):
            raise PermissionError('file in use')
        return real_unlink(self, missing_ok=missing_ok)

    monkeypatch.setattr(Path, 'unlink', locked_unlink)
    with caplog.at_level(logging.WARNING, logger='app'):
        undone = client.post('/api/chat/undo', json={'token': conf.json['undo_token']})
    assert undone.status_code == 200
    assert any('Deferred attachment unlink after undo' in rec.message for rec in caplog.records)

    # DB row removed, file still locked on disk, and queued in pending_file_deletions.
    assert models.get_sample('S-LOCK')['photos'] == []
    assert saved_photo.exists()
    conn = models.get_db()
    try:
        queued_rows = [row[0] for row in conn.execute('SELECT relpath FROM pending_file_deletions').fetchall()]
    finally:
        conn.close()
    assert len(queued_rows) == 2

    # Release lock: periodic cleanup retries and removes both locked files and clears queue rows.
    monkeypatch.setattr(Path, 'unlink', real_unlink)
    backup.purge_expired_proposal_images()
    assert not saved_photo.exists() and not saved_thumb.exists()
    conn = models.get_db()
    try:
        assert conn.execute('SELECT count(*) FROM pending_file_deletions').fetchone()[0] == 0
    finally:
        conn.close()

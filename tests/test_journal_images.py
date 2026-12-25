from io import BytesIO

import pytest
from PIL import Image

import models
from conftest import test_config
from test_family_notes import write


KEY = 'a' * 32
PATH = '/api/family-note/images/' + KEY
CONTENT = f'![显微照片]({PATH})'


def upload(client, name='A', content=CONTENT, tag=None, fmt='PNG', key=KEY):
    image = BytesIO()
    Image.new('RGB', (32, 19), 'red').save(image, fmt)
    image.seek(0)
    path = '/api/family-note?name=' + name
    tag = tag or client.get(path).headers['ETag']
    return client.put(path, headers={'If-Match': tag},
                      data={'content': content, key: (image, 'scan.png')})


@pytest.mark.parametrize('fmt', ['PNG', 'JPEG', 'WEBP'])
def test_journal_image_is_independent_and_respects_auth(app, client, monkeypatch, fmt):
    models.create_sample({'id': 'sample', 'family': 'A'})
    saved = upload(client, fmt=fmt)
    assert saved.status_code == 200 and saved.json['content'] == CONTENT
    assert models.get_sample('sample')['photos'] == []
    models.delete_sample('sample')
    result = client.get(PATH)
    assert result.mimetype == 'image/' + fmt.lower()
    assert Image.open(BytesIO(result.data)).size == (32, 19)
    assert result.cache_control.no_store
    assert 'sandbox' in result.headers['Content-Security-Policy']
    assert result.headers['X-Content-Type-Options'] == 'nosniff'
    assert app.test_client().get(PATH).status_code == 401
    monkeypatch.setattr(test_config, 'READ_ONLY_API_TOKEN', 'test', raising=False)
    monkeypatch.setattr(test_config, 'READ_WRITE_API_TOKEN', 'writer', raising=False)
    for token in ('test', 'writer'):
        tok_res = app.test_client().get(PATH, headers={'Authorization': f'Bearer {token}'})
        assert tok_res.status_code == 200 and tok_res.data == result.data
        assert tok_res.cache_control.no_store and 'Set-Cookie' not in tok_res.headers
    assert client.delete('/api/family-note?name=A', headers={'If-Match': saved.headers['ETag']}).status_code == 204
    assert client.get(PATH).status_code == 404
    assert app.test_client().get(PATH, headers={'Authorization': 'Bearer test'}).status_code == 404


def test_draft_errors_roll_back_and_old_versions_keep_images(client):
    models.create_sample({'id': 'sample', 'family': 'A'})
    assert upload(client, content='unused').status_code == 400
    assert upload(client, tag='"stale"').status_code == 409
    assert upload(client, content=CONTENT + CONTENT.replace(KEY, 'b' * 32)).status_code == 400
    assert client.get(PATH).status_code == 404
    path = '/api/family-note?name=A'
    assert client.put(path, data={'content': CONTENT, KEY: (BytesIO(b'not a photo'), 'scan.png')},
                      headers={'If-Match': client.get(path).headers['ETag']}).status_code == 400
    assert client.get('/api/family-note/history?name=A').json == []
    saved = upload(client)
    assert upload(client).status_code == 409
    edited = write(client, 'A', 'removed')
    assert client.get(PATH).status_code == 200
    restored = client.put(path, json={'restore': saved.json['id']}, headers={'If-Match': edited.headers['ETag']})
    assert restored.json['content'] == CONTENT and client.get(PATH).status_code == 200


def test_merge_and_rename_preserve_images(client):
    for name in 'AB':
        models.create_sample({'id': name, 'family': name})
    a = upload(client).json
    second = 'b' * 32
    b = upload(client, 'B', CONTENT.replace(KEY, second), key=second).json
    assert write(client, 'B', CONTENT).status_code == 400
    route = '/api/families/rename'
    assert client.post(route, json=dict(source='A', target='B', source_count=1, target_count=1, merge=True,
                                        source_version=a['version'], target_version=b['version'])).status_code == 200
    combined = client.get('/api/family-note?name=B').json
    assert CONTENT in combined['content'] and second in combined['content']
    assert client.get(PATH.replace(KEY, second)).status_code == 200
    assert client.post(route, json=dict(source='B', target='C', source_count=2, target_count=0,
                                        source_version=combined['version'])).status_code == 200
    assert write(client, 'C', 'new\n' + CONTENT).status_code == 200
    assert client.get(PATH).status_code == 200


def test_external_proposal_checks_ownership_before_queueing(client, monkeypatch):
    import chat_history

    monkeypatch.setattr(test_config, 'READ_WRITE_API_TOKEN', 'writer', raising=False)
    for name in 'AB':
        models.create_sample({'id': name, 'family': name})
    upload(client)
    version = client.get('/api/families/B').json['version']
    for key in (KEY, 'c' * 32):
        note = dict(family='B', version=version, operation='create', new_text=CONTENT.replace(KEY, key))
        assert client.post('/api/proposals', json={'family_note': note},
                           headers={'Authorization': 'Bearer writer'}).status_code == 400
    assert not chat_history.list_conversations()


@pytest.mark.parametrize('fmt', ['PNG', 'WEBP', 'GIF'])
def test_reject_animation(client, fmt):
    models.create_sample({'id': 'A', 'family': 'A'})
    out = BytesIO()
    Image.new('RGB', (4, 4), 'red').save(out, fmt, save_all=True,
        append_images=[Image.new('RGB', (4, 4), 'blue')], duration=100)
    out.seek(0)
    url = '/api/family-note?name=A'
    assert client.put(url, headers={'If-Match': client.get(url).headers['ETag']},
                      data={'content': CONTENT, KEY: (out, 'x.png')}).status_code == 400


def test_upload_limits_before_save(client):
    models.create_sample({'id': 'A', 'family': 'A'})
    url = '/api/family-note?name=A'
    tag = client.get(url).headers['ETag']
    for headers in ({}, {'If-Match': '*'}):
        assert client.put(url, headers=headers, data={KEY: (BytesIO(b'bad'), 'x')}).status_code == 409
    for payload in (b'<svg/>', b'bad', b'x' * (12 * 1024 * 1024 + 1)):
        assert client.put(url, headers={'If-Match': tag},
                          data={'content': CONTENT, KEY: (BytesIO(payload), 'x.png')}).status_code == 400
    for n in (2, 9):
        parts = []
        for _ in range(n):
            photo = BytesIO()
            Image.new('L', (2, 2)).save(photo, 'PNG')
            parts.append((BytesIO(photo.getvalue()), 'x.png'))
        assert client.put(url, headers={'If-Match': tag}, data={'content': CONTENT, KEY: parts}).status_code == 400
    assert client.get(PATH).status_code == 404


@pytest.mark.parametrize('fmt,mode,size', [('JPEG', 'RGB', (32, 19)), ('PNG', 'L', (1024, 1024)),
                                           ('WEBP', 'RGB', (2500, 2000)), ('PNG', 'L', (4001, 3000))])
def test_image_format_size_and_orientation(client, fmt, mode, size):
    models.create_sample({'id': 'A', 'family': 'A'})
    photo = Image.new(mode, size)
    exif = Image.Exif()
    exif[274] = 6
    exif[315] = 'private'
    buf = BytesIO()
    photo.save(buf, fmt, exif=exif)
    buf.seek(0)
    url = '/api/family-note?name=A'
    result = client.put(url, headers={'If-Match': client.get(url).headers['ETag']},
                        data={'content': CONTENT, KEY: (buf, 'x.png')})
    if size[0] * size[1] > 12_000_000:
        assert result.status_code == 400
        return
    assert result.status_code == 200
    data = client.get(PATH).data
    with Image.open(BytesIO(data)) as saved:
        assert saved.format == fmt and saved.mode == mode
        assert saved.size == size[::-1]
        assert not saved.getexif()


def _make_image_bytes(fmt='PNG', size=(24, 16), color='green', exif_orientation=None):
    photo = Image.new('RGB', size, color)
    buf = BytesIO()
    kwargs = {}
    if exif_orientation is not None:
        exif = Image.Exif()
        exif[274] = exif_orientation
        exif[315] = 'private-exif'
        kwargs['exif'] = exif
    photo.save(buf, fmt, **kwargs)
    return buf.getvalue()


def _proposal_image_count():
    conn = models.get_db()
    try:
        return conn.execute('SELECT count(*) FROM proposal_images').fetchone()[0]
    finally:
        conn.close()


def test_external_proposal_image_upload_preview_confirm_undo_and_token_read(app, client, monkeypatch):
    import json
    import chat_history

    monkeypatch.setattr(test_config, 'READ_ONLY_API_TOKEN', 'reader', raising=False)
    monkeypatch.setattr(test_config, 'READ_WRITE_API_TOKEN', 'writer', raising=False)
    writer = {'Authorization': 'Bearer writer'}
    reader = {'Authorization': 'Bearer reader'}
    models.create_sample({'id': 'S1', 'family': 'NiBiTe'})
    version = app.test_client().get('/api/families/NiBiTe', headers=writer).json['version']

    payload = json.dumps({
        'family_note': {
            'family': 'NiBiTe',
            'version': version,
            'operation': 'create',
            'new_text': '## 相图\n\n![相图](upload://fig1)\n\n![谱图](upload://fig2)\n\n复用：![再引用](upload://fig1)',
        }
    })
    png_bytes = _make_image_bytes('PNG', (30, 20), 'red')
    jpg_bytes = _make_image_bytes('JPEG', (32, 18), 'blue', exif_orientation=6)
    queued = app.test_client().post(
        '/api/proposals',
        headers=writer,
        data={
            'payload': payload,
            'fig1': (BytesIO(png_bytes), '../nested/相图.png'),
            'fig2': (BytesIO(jpg_bytes), 'scan.jpg'),
        },
    )
    assert queued.status_code == 202
    assert queued.cache_control.no_store and 'Set-Cookie' not in queued.headers
    assert 'token' not in queued.get_data(as_text=True)
    body = queued.json
    assert body['state'] == 'pending' and not body['saved'] and body['count'] == 1
    assert len(body['images']) == 2
    img1, img2 = body['images']
    assert img1['key'] == 'fig1' and img1['filename'] == '相图.png' and img1['mime'] == 'image/png'
    assert img2['key'] == 'fig2' and img2['filename'] == 'scan.jpg' and img2['mime'] == 'image/jpeg'
    assert img1['url'] == '/api/family-note/images/' + img1['id']
    assert _proposal_image_count() == 2

    # Unconfirmed images are NOT in family_images yet, and preview is web-login only.
    for img in (img1, img2):
        assert client.get(img['url']).status_code == 404
        assert app.test_client().get(img['url'], headers=reader).status_code == 404
        preview_url = '/api/chat/proposal-images/' + img['id']
        assert app.test_client().get(preview_url).status_code == 401
        assert app.test_client().get(preview_url, headers=reader).status_code == 403
        assert client.get(preview_url, headers=writer).status_code == 403
        preview = client.get(preview_url)
        assert preview.status_code == 200
        assert preview.mimetype == img['mime']
        assert preview.cache_control.no_store
        assert preview.headers['X-Content-Type-Options'] == 'nosniff'
        assert 'sandbox' in preview.headers['Content-Security-Policy']
    with Image.open(BytesIO(client.get('/api/chat/proposal-images/' + img2['id']).data)) as preview2:
        assert preview2.size == (18, 32)
        assert not preview2.getexif()

    # Confirm atomically moves images to family_images and clears proposal_images.
    inbox = client.get('/api/chat/conversations/' + body['conversation_id']).json
    card_msg = inbox['messages'][-1]
    assert card_msg['can_confirm']
    assert [i['id'] for i in card_msg['proposal']['images']] == [img1['id'], img2['id']]
    confirmed = client.post('/api/chat/confirm', json={'token': card_msg['proposal']['token']})
    assert confirmed.status_code == 200
    assert _proposal_image_count() == 0
    saved_content = confirmed.json['note']['content']
    assert saved_content.count(img1['url']) == 2
    assert saved_content.count(img2['url']) == 1
    assert 'upload://' not in saved_content

    for img in (img1, img2):
        assert client.get('/api/chat/proposal-images/' + img['id']).status_code == 404
        assert client.get(img['url']).status_code == 200
        for hdr in (reader, writer):
            got = app.test_client().get(img['url'], headers=hdr)
            assert got.status_code == 200 and got.mimetype == img['mime']

    # Undo restores empty text; historical images stay visible to web login, hidden from Bearer tokens.
    undone = client.post('/api/chat/undo', json={'token': confirmed.json['undo_token']})
    assert undone.status_code == 200
    assert client.get('/api/family-note?name=NiBiTe').json['content'] == ''
    for img in (img1, img2):
        assert client.get(img['url']).status_code == 200
        assert app.test_client().get(img['url'], headers=reader).status_code == 404
        assert app.test_client().get(img['url'], headers=writer).status_code == 404
    assert chat_history.get_conversation(body['conversation_id'])['pending_count'] == 0


def test_external_proposal_image_cancel_and_expiry_cleanup(app, client, monkeypatch):
    import json
    import chat_history

    monkeypatch.setattr(test_config, 'READ_WRITE_API_TOKEN', 'writer', raising=False)
    writer = {'Authorization': 'Bearer writer'}
    models.create_sample({'id': 'S1', 'family': 'FeSe'})
    version = app.test_client().get('/api/families/FeSe', headers=writer).json['version']
    payload = json.dumps({'family_note': {
        'family': 'FeSe', 'version': version, 'operation': 'create', 'new_text': '![a](upload://a)',
    }})

    # Cancel cleans up proposal_images immediately.
    q1 = app.test_client().post('/api/proposals', headers=writer,
                                data={'payload': payload, 'a': (BytesIO(_make_image_bytes()), 'a.png')})
    assert q1.status_code == 202 and _proposal_image_count() == 1
    id1 = q1.json['images'][0]['id']
    token1 = client.get('/api/chat/conversations/' + q1.json['conversation_id']).json['messages'][-1]['proposal']['token']
    assert client.post('/api/chat/cancel', json={'token': token1}).status_code == 200
    assert _proposal_image_count() == 0
    assert client.get('/api/chat/proposal-images/' + id1).status_code == 404
    assert client.get('/api/family-note/images/' + id1).status_code == 404

    # Expired proposal preview returns 404 and cleanup removes expired rows.
    q2 = app.test_client().post('/api/proposals', headers=writer,
                                data={'payload': payload, 'a': (BytesIO(_make_image_bytes()), 'b.png')})
    assert q2.status_code == 202 and _proposal_image_count() == 1
    id2 = q2.json['images'][0]['id']
    inbox = client.get('/api/chat/conversations/' + q2.json['conversation_id']).json
    expiry = inbox['messages'][-1]['proposal_expires']
    monkeypatch.setattr(chat_history.time, 'time', lambda: expiry + 1)
    assert client.get('/api/chat/proposal-images/' + id2).status_code == 404
    monkeypatch.setattr(models.time, 'time', lambda: expiry + 1)
    models.init_db()
    assert _proposal_image_count() == 0


def test_external_proposal_image_validation_merge_and_conflict(app, client, monkeypatch):
    import json
    import chat_history

    monkeypatch.setattr(test_config, 'READ_WRITE_API_TOKEN', 'writer', raising=False)
    writer = {'Authorization': 'Bearer writer'}
    for fam in ('A', 'B'):
        models.create_sample({'id': fam, 'family': fam})
    existing_a = upload(client, 'A').json
    second = 'b' * 32
    upload(client, 'B', CONTENT.replace(KEY, second), key=second)
    ver_a = existing_a['version']
    png = _make_image_bytes('PNG')

    def submit(data, **kwargs):
        return app.test_client().post('/api/proposals', headers=writer, data=data, **kwargs)

    # Operations in multipart rejected.
    assert submit({
        'payload': json.dumps({'operations': [{'operation': 'create', 'sample_id': 'X', 'changes': {}}]}),
        'f1': (BytesIO(png), 'a.png'),
    }).status_code == 400
    # Missing payload / extra form field / invalid JSON / huge int / deep nesting / unpaired surrogate / 0 or 9 files.
    assert submit({'f1': (BytesIO(png), 'a.png')}).status_code == 400
    assert submit({'payload': '{}', 'extra': '1', 'f1': (BytesIO(png), 'a.png')}).status_code == 400
    assert submit({'payload': '{bad', 'f1': (BytesIO(png), 'a.png')}).status_code == 400
    assert submit({
        'payload': '{"family_note": {"family": "A", "version": ' + ('9' * 4500) + '}}',
        'f1': (BytesIO(png), 'a.png'),
    }).status_code == 400
    assert submit({
        'payload': '{"family_note": ' + ('[' * 6000) + (']' * 6000) + '}',
        'f1': (BytesIO(png), 'a.png'),
    }).status_code == 400
    assert app.test_client().post(
        '/api/proposals', headers=writer,
        data=('{"family_note": ' + ('[' * 6000) + (']' * 6000) + '}').encode('utf-8'),
        content_type='application/json',
    ).status_code == 400
    # Round 7 F4: unpaired Unicode surrogate rejected with 400 before image decoding or signing.
    assert submit({
        'payload': '{"family_note": {"family": "A", "version": "' + ver_a + '", "operation": "append", "new_text": "![ok](upload://f1)\\ud800"}}',
        'f1': (BytesIO(png), 'a.png'),
    }).status_code == 400
    # Round 8 F3: raw invalid UTF-8 byte 0xFF or non-UTF-8 charset in multipart payload is rejected with 400.
    boundary = b'test-strict-utf8'
    for header_line, raw_json_bytes in (
        (
            b'Content-Type: application/json; charset=utf-8\r\n',
            (f'{{"family_note": {{"family": "A", "version": "{ver_a}", "operation": "append", "new_text": "![ok](upload://f1) '
             .encode('utf-8') + b'\xff' + b'"}}'),
        ),
        (
            b'Content-Type: application/json; charset=latin-1\r\n',
            f'{{"family_note": {{"family": "A", "version": "{ver_a}", "operation": "append", "new_text": "![ok](upload://f1)"}}}}'
            .encode('utf-8'),
        ),
    ):
        raw_multipart = (
            b'--' + boundary + b'\r\n'
            b'Content-Disposition: form-data; name="payload"\r\n'
            + header_line + b'\r\n' + raw_json_bytes + b'\r\n'
            b'--' + boundary + b'\r\n'
            b'Content-Disposition: form-data; name="f1"; filename="a.png"\r\n'
            b'Content-Type: image/png\r\n\r\n' + png + b'\r\n'
            b'--' + boundary + b'--\r\n'
        )
        raw_res = app.test_client().post(
            '/api/proposals', headers=writer, data=raw_multipart,
            content_type='multipart/form-data; boundary=' + boundary.decode('ascii'),
        )
        assert raw_res.status_code == 400
    # Round 9 F2 & F4: truncated multipart (missing closing boundary / truncated trailing file) and nameless file part return 400.
    valid_payload_bytes = json.dumps({'family_note': {
        'family': 'A', 'version': ver_a, 'operation': 'append', 'new_text': '![ok](upload://f1)',
    }}).encode('utf-8')
    for malformed_multipart in (
        # Missing closing `--boundary--` (ends with normal boundary).
        (
            b'--' + boundary + b'\r\n'
            b'Content-Disposition: form-data; name="payload"\r\n'
            b'Content-Type: application/json; charset=utf-8\r\n\r\n' + valid_payload_bytes + b'\r\n'
            b'--' + boundary + b'\r\n'
            b'Content-Disposition: form-data; name="f1"; filename="a.png"\r\n'
            b'Content-Type: image/png\r\n\r\n' + png + b'\r\n'
            b'--' + boundary + b'\r\n'
        ),
        # Truncated trailing duplicate file part after valid payload + f1.
        (
            b'--' + boundary + b'\r\n'
            b'Content-Disposition: form-data; name="payload"\r\n'
            b'Content-Type: application/json; charset=utf-8\r\n\r\n' + valid_payload_bytes + b'\r\n'
            b'--' + boundary + b'\r\n'
            b'Content-Disposition: form-data; name="f1"; filename="a.png"\r\n'
            b'Content-Type: image/png\r\n\r\n' + png + b'\r\n'
            b'--' + boundary + b'\r\n'
            b'Content-Disposition: form-data; name="f1"; filename="dup.png"\r\n'
            b'Content-Type: image/png\r\n\r\n' + png[:8]
        ),
        # File part with filename but missing name parameter (Werkzeug emits name=None).
        (
            b'--' + boundary + b'\r\n'
            b'Content-Disposition: form-data; name="payload"\r\n'
            b'Content-Type: application/json; charset=utf-8\r\n\r\n' + valid_payload_bytes + b'\r\n'
            b'--' + boundary + b'\r\n'
            b'Content-Disposition: form-data; filename="nameless.png"\r\n'
            b'Content-Type: image/png\r\n\r\n' + png + b'\r\n'
            b'--' + boundary + b'--\r\n'
        ),
    ):
        bad_mp_res = app.test_client().post(
            '/api/proposals', headers=writer, data=malformed_multipart,
            content_type='multipart/form-data; boundary=' + boundary.decode('ascii'),
        )
        assert bad_mp_res.status_code == 400
    assert _proposal_image_count() == 0 and not chat_history.list_conversations()
    assert app.test_client().post(
        '/api/proposals', headers=writer,
        data=('{"family_note": {"family": "A", "version": "' + ver_a + '", "operation": "append", "new_text": "bad\\ud800"}}').encode('utf-8'),
        content_type='application/json',
    ).status_code == 400
    assert write(client, 'A', 'bad\ud800').status_code == 400
    assert submit({'payload': json.dumps({'family_note': {
        'family': 'A', 'version': ver_a, 'operation': 'append', 'new_text': 'text',
    }})}, content_type='multipart/form-data').status_code == 400
    nine_refs = '\n'.join(f'![f{i}](upload://f{i})' for i in range(9))
    nine_data = {'payload': json.dumps({'family_note': {
        'family': 'A', 'version': ver_a, 'operation': 'append', 'new_text': nine_refs,
    }})}
    for i in range(9):
        nine_data[f'f{i}'] = (BytesIO(png), f'{i}.png')
    assert submit(nine_data).status_code == 400

    # Placeholder/file mismatches, bad keys, duplicate file keys, animated/corrupt/oversized/over-pixel images, length limit.
    anim_webp = BytesIO()
    Image.new('RGB', (4, 4), 'red').save(anim_webp, 'WEBP', save_all=True,
                                         append_images=[Image.new('RGB', (4, 4), 'blue')], duration=100)
    over_mp = BytesIO()
    Image.new('L', (4001, 3000)).save(over_mp, 'PNG')
    for new_text, files in [
        ('![x](upload://missing)', {'f1': (BytesIO(png), 'a.png')}),
        ('![x](upload://f1) ![y](upload://f2)', {'f1': (BytesIO(png), 'a.png')}),
        ('![x](upload://../evil)', {'f1': (BytesIO(png), 'a.png')}),
        ('![x](upload://payload)', {'payload': (BytesIO(png), 'a.png')}),
        ('![x](upload://f1)', {'f1': [(BytesIO(png), 'a.png'), (BytesIO(png), 'b.png')]}),
        ('![x](upload://f1)', {'f1': (BytesIO(b'<svg/>'), 'a.svg')}),
        ('![x](upload://f1)', {'f1': (BytesIO(anim_webp.getvalue()), 'anim.webp')}),
        ('![x](upload://f1)', {'f1': (BytesIO(over_mp.getvalue()), 'huge.png')}),
        ('![x](upload://f1)', {'f1': (BytesIO(b'x' * (12 * 1024 * 1024 + 1)), 'big.png')}),
        # Expanding upload://a (10 chars) -> /api/family-note/images/<32hex> (56 chars) exceeds 100,000 limit.
        ('x' * 99970 + '![a](upload://a)', {'a': (BytesIO(png), 'a.png')}),
        # Cross-family existing image ID mixed with valid upload must be rejected.
        (f'![bad](/api/family-note/images/{second})\n![ok](upload://f1)', {'f1': (BytesIO(png), 'a.png')}),
    ]:
        data = {'payload': json.dumps({'family_note': {
            'family': 'A', 'version': ver_a, 'operation': 'append', 'new_text': new_text,
        }}), **files}
        assert submit(data).status_code == 400

    # Stale version fails fast with 409 and stores no staged images or conversations.
    assert submit({
        'payload': json.dumps({'family_note': {
            'family': 'A', 'version': 'stale', 'operation': 'append', 'new_text': '![ok](upload://f1)',
        }}),
        'f1': (BytesIO(png), 'a.png'),
    }).status_code == 409
    assert _proposal_image_count() == 0 and not chat_history.list_conversations()

    # Valid replace keeping existing same-family image + adding a new image succeeds.
    queued = submit({
        'payload': json.dumps({'family_note': {
            'family': 'A', 'version': ver_a, 'operation': 'replace',
            'old_text': CONTENT, 'new_text': CONTENT + '\n\n![新图](upload://f2)',
        }}),
        'f2': (BytesIO(png), 'new.png'),
    })
    assert queued.status_code == 202 and _proposal_image_count() == 1
    new_url = queued.json['images'][0]['url']
    tok = client.get('/api/chat/conversations/' + queued.json['conversation_id']).json['messages'][-1]['proposal']['token']

    # Also test conflict if journal changed before confirmation.
    stale_q = submit({
        'payload': json.dumps({'family_note': {
            'family': 'A', 'version': ver_a, 'operation': 'append', 'new_text': '![race](upload://race)',
        }}),
        'race': (BytesIO(png), 'race.png'),
    })
    assert stale_q.status_code == 202 and _proposal_image_count() == 2
    race_url = stale_q.json['images'][0]['url']
    race_tok = client.get('/api/chat/conversations/' + stale_q.json['conversation_id']).json['messages'][-1]['proposal']['token']

    assert client.post('/api/chat/confirm', json={'token': tok}).status_code == 200
    assert client.get(PATH).status_code == 200 and client.get(new_url).status_code == 200
    assert client.post('/api/chat/confirm', json={'token': race_tok}).status_code == 409
    assert client.get(race_url).status_code == 404


def test_json_unbound_upload_placeholder_replace_concat_and_cleanup_query_plan(app, client, monkeypatch):
    import json
    import chat_history

    monkeypatch.setattr(test_config, 'READ_WRITE_API_TOKEN', 'writer', raising=False)
    writer = {'Authorization': 'Bearer writer'}
    models.create_sample({'id': 'S1', 'family': 'F'})
    note_url = '/api/family-note?name=F'
    base = client.put(note_url, headers={'If-Match': client.get(note_url).headers['ETag']},
                      json={'content': '![Fig](TEMPabc)\n\n```\nSLOT\n```'})
    assert base.status_code == 200
    ver = base.json['version']
    png = _make_image_bytes('PNG')

    # F3: pure JSON proposal introducing unbound upload:// image placeholder is rejected.
    for payload in (
        {'family_note': {'family': 'F', 'version': ver, 'operation': 'append', 'new_text': '![Fig](upload://a)'}},
        {'family_note': {'family': 'F', 'version': ver, 'operation': 'replace',
                         'old_text': 'TEMPabc', 'new_text': 'upload://a'}},
        {'family_note': {'family': 'F', 'version': ver, 'operation': 'append',
                         'new_text': '![Fig][r]\n\n[r]: upload://a'}},
        # Round 2 F2: blockquote reference placeholder without attached file must be rejected.
        {'family_note': {'family': 'F', 'version': ver, 'operation': 'append',
                         'new_text': '> ![Fig][r]\n>\n> [r]: upload://a'}},
        {'family_note': {'family': 'F', 'version': ver, 'operation': 'append',
                         'new_text': '> ![Fig][r]\n>\n> [r]:\n>   upload://a'}},
    ):
        assert app.test_client().post('/api/proposals', headers=writer, json=payload).status_code == 400
    assert not chat_history.list_conversations()

    # F3: inline/fenced code mentioning upload:// in JSON mode remains allowed.
    code_ok = app.test_client().post('/api/proposals', headers=writer, json={
        'family_note': {'family': 'F', 'version': ver, 'operation': 'append', 'new_text': '示例：`![Fig](upload://a)`'},
    })
    assert code_ok.status_code == 202

    # F4 & Round 2 F1: multipart uploads in inactive contexts (concat, list-fenced code, link title, math) rejected.
    for op_args in (
        {'operation': 'replace', 'old_text': 'TEMP', 'new_text': 'upload://a'},
        {'operation': 'replace', 'old_text': '![Fig](TEMP', 'new_text': '![Fig](upload://a'},
        {'operation': 'replace', 'old_text': 'SLOT', 'new_text': '![Fig](upload://a)'},
        {'operation': 'append', 'new_text': 'bare upload://a text'},
        {'operation': 'append', 'new_text': '- ~~~\n  ![x](upload://a)\n  ~~~'},
        {'operation': 'append', 'new_text': '[link](https://example.test "![x](upload://a)")'},
        {'operation': 'append', 'new_text': '$$\n![x](upload://a)\n$$'},
        {'operation': 'append', 'new_text': '$![x](upload://a)$'},
    ):
        res = app.test_client().post('/api/proposals', headers=writer, data={
            'payload': json.dumps({'family_note': {'family': 'F', 'version': ver, **op_args}}),
            'a': (BytesIO(png), 'a.png'),
        })
        assert res.status_code == 400, op_args
    assert _proposal_image_count() == 0

    # Round 2 F2: valid blockquote reference-style upload works end-to-end (202 -> confirm -> token read 200).
    bq_up = app.test_client().post('/api/proposals', headers=writer, data={
        'payload': json.dumps({'family_note': {
            'family': 'F', 'version': ver, 'operation': 'append',
            'new_text': '> ![Fig][bqref]\n>\n> [bqref]:\n>   upload://a',
        }}),
        'a': (BytesIO(png), 'bq.png'),
    })
    assert bq_up.status_code == 202
    bq_img = bq_up.json['images'][0]
    inbox = client.get('/api/chat/conversations/' + bq_up.json['conversation_id']).json
    bq_tok = inbox['messages'][-1]['proposal']['token']
    confirmed = client.post('/api/chat/confirm', json={'token': bq_tok})
    assert confirmed.status_code == 200
    assert '> [bqref]:\n>   ' + bq_img['url'] in confirmed.json['note']['content']
    assert app.test_client().get(bq_img['url'], headers=writer).status_code == 200
    assert app.test_client().head(bq_img['url'], headers=writer).status_code == 200

    # Round 2 F3 & Round 3 F7: near-limit pathological inputs scan well under 1s on both parsers.
    import time
    import family_notes
    for pathological in (
        '![' * 45000,
        '![' * 44999 + ']',
        '![' * 22000 + ']' * 22000,
        '[a](x' * 20000,
        '$x$\n' * 25000,
        '`' * 90000,
        '$a' * 45000,
        '[a](u "' * 12000 + '\n\n',
        '$$\n' * 30000,
        '$$a\n' * 25000,
        '$$$' * 30000,
    ):
        for fn, expected in ((family_notes.active_image_refs, set()), (family_notes.upload_image_spans, [])):
            t0 = time.perf_counter()
            assert fn(pathological) == expected
            elapsed = time.perf_counter() - t0
            assert elapsed < 2.0, (fn.__name__, len(pathological), elapsed)

    # F6: cleanup query drives from proposal_images and probes chat_messages via index (no full chat_messages scan).
    conn = models.get_db()
    try:
        plan = [row['detail'] for row in conn.execute(
            "EXPLAIN QUERY PLAN DELETE FROM proposal_images WHERE EXISTS ("
            "SELECT 1 FROM chat_messages m WHERE m.id = proposal_images.message_id "
            "AND (m.state <> 'pending' OR m.proposal_expires IS NULL OR m.proposal_expires <= ?))",
            (0.0,),
        ).fetchall()]
    finally:
        conn.close()
    assert not any('SCAN chat_messages' in step or 'SCAN m' in step for step in plan), plan
    assert any('SEARCH m' in step for step in plan), plan


def test_round3_decoded_ownership_and_commonmark_upload_edge_cases(app, client, monkeypatch):
    import json
    import chat_history

    monkeypatch.setattr(test_config, 'READ_WRITE_API_TOKEN', 'writer', raising=False)
    writer = {'Authorization': 'Bearer writer'}
    for fam in ('A', 'B'):
        models.create_sample({'id': fam, 'family': fam})
    upload(client, 'A')
    ver_b = client.get('/api/families/B').json['version']
    png = _make_image_bytes('PNG')

    # Round 3 F5, Round 4-7: disguised cross-family paths (including >8-digit padded numeric entities) rejected everywhere.
    enc_key = f'&#47;api&#47;family-note&#47;images&#47;{KEY}'
    for disguised in (
        f'![x](\\/api\\/family-note\\/images\\/{KEY})',
        f'![x]({enc_key})',
        f'![x][r]\n\n[r]: {enc_key}',
        f'H\u2082$x$![x]({enc_key})$y$',
        f'![x][fig]\n\n[fig\uFEFF]: {enc_key}',
        f'[\uFEFF]: https://example.org/a.png "x\n![x]({enc_key})\ny"',
        f'![x](&#xFEFF;{enc_key})',
        f'| a | b |\n| --- | --- |\n\ufeff| data | ![x]({enc_key}) |',
        f'![x](&#000000047;api/family-note/images/{KEY})',
        f'![x](<&#x00000002f;api/family-note/images/{KEY}>)',
    ):
        assert write(client, 'B', disguised).status_code == 400, disguised
        assert app.test_client().post('/api/proposals', headers=writer, json={
            'family_note': {'family': 'B', 'version': ver_b, 'operation': 'create', 'new_text': disguised},
        }).status_code == 400, disguised
        assert app.test_client().post('/api/proposals', headers=writer, data={
            'payload': json.dumps({'family_note': {
                'family': 'B', 'version': ver_b, 'operation': 'create', 'new_text': disguised + '\n![ok](upload://a)',
            }}),
            'a': (BytesIO(png), 'a.png'),
        }).status_code == 400, disguised

    # Round 3 F1-F4, Round 4 F1-F2 & escaped upload:// rejected in multipart mode.
    for bad_md in (
        '-     ![Fig](upload://a)',
        '[r]: https://example.com "intro\n![Fig](upload://a)\nend"\n\n[text][r]',
        '![fig][missing]\n\n[fig]: upload://a',
        '- ![foo\n- bar](upload://a)',
        '![Fig\n\ncaption](upload://a)',
        '$$x$$ (1)\n![Fig](upload://a)\n$$y$$',
        'H\u2082$![Fig](upload://a)$',
        '![Fig][fig]\n\n[fig\uFEFF]: https://example.org/a.png\n[fig]: upload://a',
        '[\uFEFF]: upload://a\n\n![Fig][\uFEFF]',
        '\ufeff| a |\n| --- |\n| data | ![Fig](upload://a) |',
        '![Fig](\x85upload://a)',
        '![Fig](&#xFEFF;upload://a)',
        '[a](https://example.test\\ "![Fig](upload://a)")',
        '[r]: https://example.test\\ "![Fig](upload://a)"\n\n[a][r]',
        '[a](https&#000000058;//example.org "![Fig](upload://a)")',
        '[a](<https&#x00000003a;//example.org> "![Fig](upload://a)")',
        '![Fig](upload:&#47;&#47;a)',
        '![Fig](upload:\\/\\/a)',
        '![Fig](upload://a&#49;)',
        '![Fig](upload://a\\.png)',
        f'[x](upload://nope "![y](/api/family-note/images/{KEY})") ![z](upload://a)',
    ):
        res = app.test_client().post('/api/proposals', headers=writer, data={
            'payload': json.dumps({'family_note': {
                'family': 'B', 'version': ver_b, 'operation': 'create', 'new_text': bad_md,
            }}),
            'a': (BytesIO(png), 'a.png'),
        })
        assert res.status_code == 400, bad_md
    assert _proposal_image_count() == 0 and not chat_history.list_conversations()

    # Round 3 F2, F4, F6 & Round 4 F2-F3 & nested/query upload edge cases succeed end-to-end.
    for idx, good_md in enumerate((
        '# Results\n[a]: upload://a\n\n![Fig][a]',
        '[r]: upload://a "intro\nmore\nend"\n\n![Fig][r]',
        '`open\n\n![Fig](upload://a)\n\nclose`',
        '![![inner](upload://a)](upload://a)',
        '![ok](upload://a) ![ext](https://example.test/?u=upload://a)',
        # Round 4 F3: external URL query containing numeric HTML entity right after upload://a must not trigger IndexError.
        '![ok](upload://a) ![ext](https://example.test/?ref=upload://a&#49;)',
        # Round 4 F1-F2: reverse DollarMath and U+FEFF ref label active uploads succeed.
        'H\u2082$x$![ok](upload://a)$y$',
        '![ok][fig]\n\n[fig\uFEFF]: upload://a',
        # Round 5 F2-F4: U+FEFF table data row, ref label containing upload://, and 4500-digit numeric entity.
        '| a | b |\n| --- | --- |\n\ufeff| data | ![ok](upload://a) |',
        '![fig][upload://a]\n\n[upload://a]: upload://a',
        '![upload://a]\n\n[upload://a]: upload://a',
        '![fig][foo: upload://a]\n\n[foo: upload://a]: upload://a',
        f'![ok](upload://a)\n\n&#{"9" * 4500};',
        # Round 6 F4: angle-bracket upload destination with leading/trailing spaces or tabs.
        '![fig](< upload://a >)',
        '![fig][r]\n\n[r]: <\tupload://a\t>',
    )):
        ver_cur = client.get('/api/families/B').json['version']
        res = app.test_client().post('/api/proposals', headers=writer, data={
            'payload': json.dumps({'family_note': {
                'family': 'B', 'version': ver_cur, 'operation': 'create' if idx == 0 else 'rewrite', 'new_text': good_md,
            }}),
            'a': (BytesIO(png), f'ok_{idx}.png'),
        })
        assert res.status_code == 202, (good_md, res.get_data(as_text=True))
        img_url = res.json['images'][0]['url']
        inbox = client.get('/api/chat/conversations/' + res.json['conversation_id']).json
        tok = inbox['messages'][-1]['proposal']['token']
        confirmed = client.post('/api/chat/confirm', json={'token': tok})
        assert confirmed.status_code == 200, good_md
        if idx == 3:
            assert confirmed.json['note']['content'] == f'![![inner](upload://a)]({img_url})'
        elif idx == 4:
            assert 'https://example.test/?u=upload://a' in confirmed.json['note']['content']
        elif idx == 5:
            assert 'https://example.test/?ref=upload://a&#49;' in confirmed.json['note']['content']
        assert app.test_client().get(img_url, headers=writer).status_code == 200
        assert app.test_client().head(img_url, headers=writer).status_code == 200

    # Round 7 F2: shadowed reference label in append or replace must be rejected even if another copy succeeds.
    ver_a = client.get('/api/families/A').json['version']
    assert write(client, 'A', f'[ref]: {PATH}\n\n![old][ref]\n\nMARKER').status_code == 200
    ver_a = client.get('/api/families/A').json['version']
    for op_body in (
        {
            'family': 'A', 'version': ver_a, 'operation': 'append',
            'new_text': '![overview](upload://a)\n\n![new][ref]\n\n[ref]: upload://a',
        },
        {
            'family': 'A', 'version': ver_a, 'operation': 'replace',
            'old_text': 'MARKER',
            'new_text': '![overview](upload://a)\n\n![new][ref]\n\n[ref]: upload://a',
        },
    ):
        shadowed = app.test_client().post('/api/proposals', headers=writer, data={
            'payload': json.dumps({'family_note': op_body}),
            'a': (BytesIO(png), 'shadow.png'),
        })
        assert shadowed.status_code == 400, op_body

    # Round 8 F1: reference hijacking where total count stays equal (indented code replace, cancelling labels, same-line backtick).
    for base_text, op_body in (
        (
            f'![old][ref]\n\n    SLOT\n\n[ref]: {PATH}',
            {'family': 'A', 'operation': 'replace', 'old_text': 'SLOT', 'new_text': '![new][ref]\n\n[ref]: upload://a'},
        ),
        (
            f'[r1]: {PATH}\n\n![dangling][r2]',
            {'family': 'A', 'operation': 'append', 'new_text': '![n1][r1]\n![n2][r2]\n\n[r1]: upload://a\n[r2]: upload://a'},
        ),
        (
            f'![old][ref] `SLOT`\n\n[ref]: {PATH}',
            {'family': 'A', 'operation': 'replace', 'old_text': 'SLOT', 'new_text': '![old][ref]`\n\n[ref]: upload://a\n\n`'},
        ),
        # Round 9 F1: list indentation swaps active image with indented code example inside new_text (same count=1).
        (
            '-     SLOT',
            {'family': 'A', 'operation': 'replace', 'old_text': 'SLOT',
             'new_text': '![new][r]\n\n  text\n\n    ![example][r]\n\n[r]: upload://a'},
        ),
        # Same-line backtick flip swaps two identically named references inside new_text.
        (
            '`SLOT',
            {'family': 'A', 'operation': 'replace', 'old_text': 'SLOT',
             'new_text': '![same][r]` ![same][r]`\n\n[r]: upload://a'},
        ),
    ):
        assert write(client, 'A', base_text).status_code == 200
        op_body['version'] = client.get('/api/families/A').json['version']
        hijacked = app.test_client().post('/api/proposals', headers=writer, data={
            'payload': json.dumps({'family_note': op_body}),
            'a': (BytesIO(png), 'hijack.png'),
        })
        assert hijacked.status_code == 400, (base_text, op_body)

    # Round 8 F2 & Round 9 F3/F5: unbound upload:// transfer/duplication rejected, fenced-code replace & unrelated edits allowed.
    assert write(client, 'A', '![old](upload://a)\n\n![new](TEMP)').status_code == 200
    ver_dup = client.get('/api/families/A').json['version']
    assert app.test_client().post('/api/proposals', headers=writer, json={
        'family_note': {'family': 'A', 'version': ver_dup, 'operation': 'replace', 'old_text': 'TEMP', 'new_text': 'upload://a'},
    }).status_code == 400
    assert app.test_client().post('/api/proposals', headers=writer, json={
        'family_note': {'family': 'A', 'version': ver_dup, 'operation': 'append', 'new_text': 'unrelated note'},
    }).status_code == 202

    # Round 9 F3: renaming existing ref def moves unbound placeholder to a new image position (total count still 1) -> 400.
    assert write(client, 'A', '![old][r]\n\n![new][s]\n\n[r]: upload://a').status_code == 200
    ver_move = client.get('/api/families/A').json['version']
    assert app.test_client().post('/api/proposals', headers=writer, json={
        'family_note': {'family': 'A', 'version': ver_move, 'operation': 'replace',
                        'old_text': '[r]: upload://a', 'new_text': '[s]: upload://a'},
    }).status_code == 400

    # Round 9 F5: replacing text inside an existing fenced code block with literal upload:// example is allowed -> 202.
    assert write(client, 'A', '~~~md\nSLOT\n~~~').status_code == 200
    ver_fence = client.get('/api/families/A').json['version']
    assert app.test_client().post('/api/proposals', headers=writer, json={
        'family_note': {'family': 'A', 'version': ver_fence, 'operation': 'replace',
                        'old_text': 'SLOT', 'new_text': '![new](upload://a)'},
    }).status_code == 202

    # Table cell with preceding code-span example + real upload image in next cell succeeds at exact offset.
    assert write(client, 'A', '| example | actual |\n| --- | --- |\n| `![fig](upload://a)` | SLOT |').status_code == 200
    ver_tbl = client.get('/api/families/A').json['version']
    tbl_res = app.test_client().post('/api/proposals', headers=writer, data={
        'payload': json.dumps({'family_note': {
            'family': 'A', 'version': ver_tbl, 'operation': 'replace',
            'old_text': 'SLOT', 'new_text': '![fig](upload://a)',
        }}),
        'a': (BytesIO(png), 'tbl.png'),
    })
    assert tbl_res.status_code == 202

    # Round 10 F1: escaped pipe `\|` in table cell preserves exact offsets for duplicate images, swaps, and JSON activation.
    assert write(client, 'A', '| col |\n| --- |\n| x\\|y SLOT |').status_code == 200
    ver_ep = client.get('/api/families/A').json['version']
    ep_dup = app.test_client().post('/api/proposals', headers=writer, data={
        'payload': json.dumps({'family_note': {
            'family': 'A', 'version': ver_ep, 'operation': 'replace',
            'old_text': 'SLOT', 'new_text': '![x](upload://a) ![x](upload://a)',
        }}),
        'a': (BytesIO(png), 'ep_dup.png'),
    })
    assert ep_dup.status_code == 202

    # Backtick swap inside table cell with escaped pipe `\|` must still be rejected.
    assert write(client, 'A', '| col |\n| --- |\n| x\\|y `SLOT |').status_code == 200
    ver_ep_swap = client.get('/api/families/A').json['version']
    ep_swap = app.test_client().post('/api/proposals', headers=writer, data={
        'payload': json.dumps({'family_note': {
            'family': 'A', 'version': ver_ep_swap, 'operation': 'replace',
            'old_text': 'SLOT', 'new_text': '![same][r]` ![same][r]`\n\n[r]: upload://a',
        }}),
        'a': (BytesIO(png), 'ep_swap.png'),
    })
    assert ep_swap.status_code == 400

    # Activating a second duplicate upload:// in a table cell with escaped pipe `\|` in JSON mode must be rejected.
    assert write(client, 'A', '| col |\n| --- |\n| x\\|y ![x](upload://a) `![x](upload://a)` |').status_code == 200
    ver_ep_json = client.get('/api/families/A').json['version']
    assert app.test_client().post('/api/proposals', headers=writer, json={
        'family_note': {'family': 'A', 'version': ver_ep_json, 'operation': 'replace',
                        'old_text': '`![x](upload://a)`', 'new_text': '![x](upload://a)'},
    }).status_code == 400

    # Round 8 F4: multipart image list is ordered by first appearance in new_text regardless of upload part order.
    assert write(client, 'A', 'base').status_code == 200
    ver_ord = client.get('/api/families/A').json['version']
    ord_res = app.test_client().post('/api/proposals', headers=writer, data={
        'payload': json.dumps({'family_note': {
            'family': 'A', 'version': ver_ord, 'operation': 'append',
            'new_text': '![first](upload://first_fig)\n\n![second](upload://second_fig)',
        }}),
        'second_fig': (BytesIO(png), 'b.png'),
        'first_fig': (BytesIO(png), 'a.png'),
    })
    assert ord_res.status_code == 202
    assert [img['key'] for img in ord_res.json['images']] == ['first_fig', 'second_fig']
    assert _proposal_image_count() == 4


def test_round11_blockquote_table_offsets_and_pending_count_at(app, client, monkeypatch):
    import json
    import time as _time
    import app as app_module
    import chat_history

    monkeypatch.setattr(test_config, 'READ_WRITE_API_TOKEN', 'writer', raising=False)
    writer = {'Authorization': 'Bearer writer'}
    models.create_sample({'id': 'A', 'family': 'A'})
    png = _make_image_bytes('PNG')

    # Round 11 F1: tables inside blockquotes, nested blockquotes, list items, and CRLF keep exact column offsets.
    for bq_doc in (
        '> | col |\n> | --- |\n> | SLOT |',
        '> | SLOT |\n> | --- |\n> | row |',
        '> > | col |\n> > | --- |\n> > | SLOT |',
        '- | col |\n  | --- |\n  | SLOT |',
        '> | col |\r\n> | --- |\r\n> | SLOT |',
        '> | col |\n> | --- |\n> | x\\|y SLOT |',
    ):
        assert write(client, 'A', bq_doc).status_code == 200
        ver_bq = client.get('/api/families/A').json['version']
        bq_ok = app.test_client().post('/api/proposals', headers=writer, data={
            'payload': json.dumps({'family_note': {
                'family': 'A', 'version': ver_bq, 'operation': 'replace',
                'old_text': 'SLOT', 'new_text': '![x](upload://a)',
            }}),
            'a': (BytesIO(png), 'bq.png'),
        })
        assert bq_ok.status_code == 202, bq_doc

    # Backtick swap inside an indented blockquote table (LF and CRLF) must still be rejected (400).
    for bq_swap_doc in (
        '   > | col |\n   > | --- |\n   > | `SLOT`',
        '   > | col |\r\n   > | --- |\r\n   > | `SLOT`',
    ):
        assert write(client, 'A', bq_swap_doc).status_code == 200
        ver_bq_swap = client.get('/api/families/A').json['version']
        bq_swap = app.test_client().post('/api/proposals', headers=writer, data={
            'payload': json.dumps({'family_note': {
                'family': 'A', 'version': ver_bq_swap, 'operation': 'replace',
                'old_text': 'SLOT', 'new_text': '![r]`![r]`\n\n[r]: upload://a',
            }}),
            'a': (BytesIO(png), 'bq_swap.png'),
        })
        assert bq_swap.status_code == 400, bq_swap_doc

    # Round 11 F2: review_summary exposes exact SQL pending_count_at timestamp even when _sync_todo runs afterward.
    now_holder = [_time.time() + 10.0]
    monkeypatch.setattr(chat_history.time, 'time', lambda: now_holder[0])
    monkeypatch.setattr(app_module.time, 'time', lambda: now_holder[0])
    for sid in ('R11-1', 'R11-2', 'R11-3'):
        res = app.test_client().post('/api/proposals', headers=writer, json={
            'operations': [{'operation': 'create', 'sample_id': sid, 'changes': {'family': 'A'}}],
        })
        assert res.status_code == 202
    review_id = chat_history.REVIEW_ID
    conv_r11 = client.get('/api/chat/conversations/' + review_id).json
    assert conv_r11['pending_count_at'] == now_holder[0]
    cards_r11 = [m for m in conv_r11['messages'] if m.get('proposal') and m['proposal'].get('sample_id', '').startswith('R11-')]
    assert len(cards_r11) == 3
    card1_exp = now_holder[0] + 10.0
    with models.transaction() as conn:
        conn.execute('UPDATE chat_messages SET proposal_expires = ? WHERE id = ?',
                     (card1_exp, cards_r11[0]['id']))
    now_holder[0] += 9.0

    def slow_sync(result, current):
        now_holder[0] += 3.0
        result['todo_msg'] = ''

    monkeypatch.setattr(app_module, '_sync_todo', slow_sync)
    conf_r11 = client.post('/api/chat/confirm', json={'token': cards_r11[1]['proposal']['token']})
    assert conf_r11.status_code == 201
    cv = conf_r11.json['conversation_version']
    assert cv['pending_count_at'] < float(conf_r11.headers['X-Server-Epoch'])
    assert card1_exp > cv['pending_count_at']
    assert card1_exp < float(conf_r11.headers['X-Server-Epoch'])


def test_round12_exact_src_coords_for_tab_list_continuations_and_headings(app, client, monkeypatch):
    import json
    import family_notes

    monkeypatch.setattr(test_config, 'READ_WRITE_API_TOKEN', 'writer', raising=False)
    writer = {'Authorization': 'Bearer writer'}
    models.create_sample({'id': 'A', 'family': 'A'})
    png = _make_image_bytes('PNG')

    # Round 12 F1: tab-indented list continuation duplicate uploads succeed (202).
    for base_doc in (
        '- start\n\tSLOT',
        '- start\r\n\tSLOT',
        '1. start\n\tSLOT',
        '> - start\n> \tSLOT',
        '## # SLOT ##',
        'start\n\tSLOT\n===',
    ):
        assert write(client, 'A', base_doc).status_code == 200
        ver = client.get('/api/families/A').json['version']
        res = app.test_client().post('/api/proposals', headers=writer, data={
            'payload': json.dumps({'family_note': {
                'family': 'A', 'version': ver, 'operation': 'replace',
                'old_text': 'SLOT', 'new_text': '![x](upload://a) ![x](upload://a)',
            }}),
            'a': (BytesIO(png), 'tab.png'),
        })
        assert res.status_code == 202, base_doc
        # Verify exact '!' offsets across every occurrence in the merged document.
        merged = base_doc.replace('SLOT', '![x](upload://a) ![x](upload://a)')
        occs = family_notes.active_upload_occurrences(merged)
        assert len(occs) == 2 and occs[0][0] < occs[1][0], (merged, occs)
        for offset, key in occs:
            assert merged[offset:offset + len('![x](upload://a)')] == '![x](upload://a)'
            assert key == 'a'

    # Backtick swap inside tab-indented list continuation (LF & CRLF) must be rejected (400).
    for swap_doc in (
        '- start\n\t`SLOT',
        '- start\r\n\t`SLOT',
        'start\n\t`SLOT\n---',
    ):
        assert write(client, 'A', swap_doc).status_code == 200
        ver = client.get('/api/families/A').json['version']
        res = app.test_client().post('/api/proposals', headers=writer, data={
            'payload': json.dumps({'family_note': {
                'family': 'A', 'version': ver, 'operation': 'replace',
                'old_text': 'SLOT', 'new_text': '![same][r]` ![same][r]`\n\n[r]: upload://a',
            }}),
            'a': (BytesIO(png), 'tab_swap.png'),
        })
        assert res.status_code == 400, swap_doc

    # Pure JSON activating a second duplicate upload:// in a tab-indented list continuation must be rejected (400).
    assert write(client, 'A', '- start\n\t![x](upload://a) `![x](upload://a)`').status_code == 200
    ver_json = client.get('/api/families/A').json['version']
    assert app.test_client().post('/api/proposals', headers=writer, json={
        'family_note': {'family': 'A', 'version': ver_json, 'operation': 'replace',
                        'old_text': '`![x](upload://a)`', 'new_text': '![x](upload://a)'},
    }).status_code == 400


def test_markdown_image_parser_matches_browser_bundle():
    """Differential parity test: Python family_notes.active_image_refs == bundled browser markdown-it + dollarmath."""
    import json
    import shutil
    import subprocess
    from pathlib import Path
    import family_notes

    node = shutil.which('node')
    if not node:
        pytest.skip('node not available for JS/Python parity test')

    root = Path(__file__).resolve().parent.parent
    id1 = '1' * 32
    id2 = '2' * 32
    p1 = '/api/family-note/images/' + id1
    p2 = '/api/family-note/images/' + id2

    corpus = [
        f'![a]({p1})',
        f'![a]({p1} "title")',
        f'![a](<{p1}>)',
        f'![[S-01]]({p1})',
        f'[![a]({p1})](https://example.test)',
        f'![![inner]({p1})]({p2})',
        f'![![inner]({p1})](https://example.test/x.png)',
        f'[link]({p1})',
        f'![a]({p1}.png)',
        f'![a]({p1}?x=1)',
        f'![a](https://example.test{p1})',
        f'`![a]({p1})`',
        f'```\n![a]({p1})\n```',
        f'~~~\n![a]({p1})\n~~~',
        f'    ![a]({p1})',
        f'-     ![a]({p1})',
        f'- ~~~\n  ![a]({p1})\n  ~~~',
        f'1. ```\n   ![a]({p1})\n   ```',
        f'- > ~~~\n  > ![a]({p1})\n  > ~~~',
        f'>     ![a]({p1})',
        f'> ![a][r]\n>\n> [r]: {p1}',
        f'> ![a][r]\n>\n> [r]:\n>   {p1}',
        f'[r]: https://example.com "intro\n![a]({p1})\nend"\n\n[text][r]',
        f'[r]: {p1} "intro\nmore\nend"\n\n![a][r]',
        f'![fig][missing]\n\n[fig]: {p1}',
        f'![fig][]\n\n[fig]: {p1}',
        f'![fig]\n\n[fig]: {p1}',
        f'- ![foo\n- bar]({p1})',
        f'![Fig\n\ncaption]({p1})',
        f'`open\n\n![Fig]({p1})\n\nclose`',
        f'$$\n![a]({p1})\n$$',
        f'$$![a]({p1})$$',
        f'$![a]({p1})$',
        f'$ ![a]({p1}) $',
        f'$$\nx\n\n![a]({p1})\n$$',
        f'> $$\n> ![a]({p1})\n> $$',
        f'- $$\n  ![a]({p1})\n  $$',
        f'# Results\n[a]: {p1}\n\n![Fig][a]',
        f'---\n[a]: {p1}\n\n![Fig][a]',
        f'[a](javascript:x "![Fig]({p1})")',
        f'[a](https://example.test "![Fig]({p1})")',
        f'![a](&#47;api&#47;family-note&#47;images&#47;{id1})',
        f'![a](\\/api\\/family-note\\/images\\/{id1})',
        f'\\![a]({p1})',
        f'<https://example.test/?x=![a]({p1})>',
        f'| col |\n| --- |\n| ![a]({p1}) |',
        # Round 4 F1-F2 parity cases (DollarMath mid-line close, Unicode digits, spaces in $$, U+FEFF ref labels).
        f'$$x$$ (1)\n![a]({p1})\n$$y$$',
        f'$$x$$ ![a]({p1}) $$y$$',
        f'$$ ![a]({p1}) $$',
        f'a $$ ![a]({p1}) $$ b',
        f'H\u2082$![a]({p1})$',
        f'H\u2082$x$![a](&#47;api&#47;family-note&#47;images&#47;{id1})$y$',
        f'2$![a]({p1})$',
        f'$![a]({p1})$2',
        f'$![a]({p1})$\u2082',
        f'[a $b ![x]({p1})](https://example.test) c$',
        f'[a $b](https://example.test "![x]({p1})") c$',
        f'![a][fig]\n\n[fig\uFEFF]: https://example.org/a.png\n[fig]: {p1}',
        f'![a][fig]\n\n[fig\uFEFF]: &#47;api&#47;family-note&#47;images&#47;{id1}',
        f'![a][\uFEFFfig\uFEFF]\n\n[fig]: {p1}',
        f'![a][a b]\n\n[a\uFEFFb]: {p1}',
        f'[\uFEFF]: {p1}\n\n![a][\uFEFF]',
        f'[\uFEFF]: https://example.org/a.png "x\n![a]({p1})\ny"',
        f'| a\uFEFF | b |\n| --- | --- |\n| ![x]({p1}) | c |',
        f'| a | b |\uFEFF\n| --- | --- |\uFEFF\n| ![x]({p1}) | c |\uFEFF',
        # Round 5 F1-F2 parity cases (URL U+0085/U+001F/U+FEFF trimming and table leading U+FEFF).
        f'![fig](\x85{p1})',
        f'![fig]({p1}\x85)',
        f'![fig](\x1f{p1})',
        f'![fig](&#x85;{p1})',
        f'![fig](&#xFEFF;&#47;api&#47;family-note&#47;images&#47;{id1})',
        f'![fig](\ufeff{p1}\ufeff)',
        f'\ufeff| a |\n| --- |\n| data | ![fig]({p1}) |',
        f'| a | b |\n| --- | --- |\n\ufeff| data | ![fig]({p1}) |',
        f'| a | b |\n| --- | --- |\n\ufeff| data | ![fig](&#47;api&#47;family-note&#47;images&#47;{id1}) |',
        # Round 6 F1 & F4 parity cases (backslash before space in destination, spaces inside angle brackets).
        f'[a](https://example.test\\ "![fig]({p1})")',
        f'[r]: https://example.test\\ "![fig]({p1})"\n\n[a][r]',
        f'![fig](< {p1} >)',
        # Round 7 F1 parity cases (>8-digit padded decimal/hex numeric entities, control char entities).
        f'[a](https&#000000058;//example.org "![fig]({p1})")',
        f'[a](<https&#x00000003a;//example.org> "![fig]({p1})")',
        f'![fig](&#000000047;api/family-note/images/{id1})',
        f'![fig](<&#x00000002f;api/family-note/images/{id1}>)',
        f'![fig](&#000000001;{p1})',
    ]

    js_script = r"""
const fs = require('fs');
const vm = require('vm');
const path = require('path');

const root = process.argv[1];
const corpus = JSON.parse(fs.readFileSync(0, 'utf8'));
const sandbox = {
  katex: { renderToString: s => s },
  console,
};
sandbox.window = sandbox;
sandbox.globalThis = sandbox;
sandbox.self = sandbox;
vm.createContext(sandbox);
for (const rel of [
  'static/js/vendor/markdown-it.umd.min.js',
  'static/js/vendor/markdown-it-dollarmath.umd.min.js',
  'static/js/markdown.js',
]) {
  vm.runInContext(fs.readFileSync(path.join(root, rel), 'utf8'), sandbox, { filename: rel });
}
const out = vm.runInContext(`
  (() => {
    const jm = Object.create(safeMarkdown);
    jm.validateLink = url => journalImagePath.test(url) || safeMarkdown.validateLink(url);
    return (docs) => docs.map(doc => {
      const ids = new Set();
      const html = jm.render(doc, { journalImages: new Map() });
      const re = /<img class="journal-image"[^>]* src="\\/api\\/family-note\\/images\\/([a-f0-9]{32})"/g;
      let m;
      while ((m = re.exec(html)) !== null) ids.add(m[1]);
      return Array.from(ids).sort();
    });
  })()
`, sandbox)(corpus);
process.stdout.write(JSON.stringify(out));
"""
    proc = subprocess.run(
        [node, '-e', js_script, str(root)],
        input=json.dumps(corpus),
        text=True,
        capture_output=True,
        check=True,
    )
    js_results = json.loads(proc.stdout)
    assert len(js_results) == len(corpus)
    for md, js_ids in zip(corpus, js_results):
        py_ids = sorted(family_notes.active_image_refs(md))
        assert py_ids == js_ids, f'Parity mismatch for {md!r}: python={py_ids}, js={js_ids}'
        for offset, img_id in family_notes.active_image_occurrences(md):
            assert 0 <= offset < len(md) and md[offset] == '!', f'Bad offset {offset} for {img_id} in {md!r}'

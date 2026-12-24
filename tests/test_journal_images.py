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
    # Missing payload / extra form field / invalid JSON / 0 files (multipart) / 9 files.
    assert submit({'f1': (BytesIO(png), 'a.png')}).status_code == 400
    assert submit({'payload': '{}', 'extra': '1', 'f1': (BytesIO(png), 'a.png')}).status_code == 400
    assert submit({'payload': '{bad', 'f1': (BytesIO(png), 'a.png')}).status_code == 400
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

    # Round 2 F3: near-limit unclosed image/code/math/title markers scan in linear time (< 1s).
    import time
    import family_notes
    for pathological in (
        '![' * 45000,
        '`' * 90000,
        '$a' * 45000,
        '[a](u "' * 12000 + '\n\n',
        '$$\n' * 30000,
    ):
        t0 = time.perf_counter()
        active, uploads = family_notes.inspect_markdown_images(pathological)
        elapsed = time.perf_counter() - t0
        assert active == set() and uploads == []
        assert elapsed < 1.0, (len(pathological), elapsed)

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

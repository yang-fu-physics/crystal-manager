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
def test_journal_image_is_independent_and_login_only(app, client, monkeypatch, fmt):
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
    monkeypatch.setattr(test_config, 'READ_WRITE_API_TOKEN', 'writer', raising=False)
    assert client.get(PATH, headers={'Authorization': 'Bearer writer'}).status_code == 403
    assert result.headers['X-Content-Type-Options'] == 'nosniff'
    assert app.test_client().get(PATH).status_code == 401
    monkeypatch.setattr(test_config, 'READ_ONLY_API_TOKEN', 'test', raising=False)
    assert client.get(PATH, headers={'Authorization': 'Bearer test'}).status_code == 403
    assert client.delete('/api/family-note?name=A', headers={'If-Match': saved.headers['ETag']}).status_code == 204
    assert client.get(PATH).status_code == 404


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

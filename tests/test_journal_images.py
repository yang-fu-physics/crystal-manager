from io import BytesIO

import pytest
from PIL import Image

import models
from conftest import test_config
from test_family_notes import write


KEY = 'a' * 32
PATH = '/api/family-note/images/' + KEY
CONTENT = f'![显微照片]({PATH})'


def upload(client, name='A', content=CONTENT, tag=None, fmt='PNG'):
    image = BytesIO()
    Image.new('RGB', (32, 19), 'red').save(image, fmt)
    image.seek(0)
    path = '/api/family-note?name=' + name
    tag = tag or client.get(path).headers['ETag']
    return client.put(path, headers={'If-Match': tag},
                      data={'content': content, KEY: (image, 'scan.png')})


@pytest.mark.parametrize('fmt', ['PNG', 'JPEG', 'WEBP'])
def test_journal_image_is_independent_and_login_only(app, client, monkeypatch, fmt):
    models.create_sample({'id': 'sample', 'family': 'A'})
    saved = upload(client, fmt=fmt)
    assert saved.status_code == 200 and saved.json['content'] == CONTENT
    assert models.get_sample('sample')['photos'] == []
    models.delete_sample('sample')
    result = client.get(PATH)
    assert result.mimetype == ('image/jpeg' if fmt == 'JPEG' else 'image/png')
    assert Image.open(BytesIO(result.data)).size == (32, 19)
    assert result.cache_control.no_store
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
    b = write(client, 'B', 'other').json
    assert write(client, 'B', CONTENT).status_code == 400
    route = '/api/families/rename'
    assert client.post(route, json=dict(source='A', target='B', source_count=1, target_count=1, merge=True,
                                        source_version=a['version'], target_version=b['version'])).status_code == 200
    combined = client.get('/api/family-note?name=B').json
    assert CONTENT in combined['content']
    assert client.post(route, json=dict(source='B', target='C', source_count=2, target_count=0,
                                        source_version=combined['version'])).status_code == 200
    assert write(client, 'C', 'new\n' + CONTENT).status_code == 200
    assert client.get(PATH).status_code == 200

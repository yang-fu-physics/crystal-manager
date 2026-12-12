from io import BytesIO
from pathlib import Path

import pytest

import models
from conftest import test_config
from test_ai_chat import install_ai, propose


def test_stale_edit_after_ai_confirmation_cannot_overwrite_or_rename(client, install_ai):
    url = '/api/samples/TEST-001'
    models.create_sample({'id': 'TEST-001', 'growth_process': 'old'})
    draft = client.get(url)
    proposal, _ = propose(client, install_ai, {'growth_process': 'new'})
    assert client.post('/api/chat/confirm', json={'token': proposal['token']}).status_code == 200
    for key in ('TEST-001', 'NEW'):
        response = client.put(url, json={**draft.json, 'id': key, 'notes': 'my draft'},
                              headers={'If-Match': draft.headers['ETag']})
        assert response.status_code == 409
    current = client.get(url)
    assert current.json['growth_process'] == 'new'
    saved = client.put(url, json={**current.json, 'notes': 'merged'}, headers={'If-Match': current.headers['ETag']})
    assert saved.status_code == 200
    assert saved.headers['ETag'] == client.get(url).headers['ETag'] != current.headers['ETag']


@pytest.mark.parametrize('route,filename,flag', [
    ('xrd', 'file.png', 'has_xrd'), ('edx', 'file.png', 'has_edx'), ('otherfiles', 'report.PDF', 'has_pdf'),
])
def test_attachment_changes_only_its_flag(client, route, filename, flag):
    models.create_sample({'id': 'A', 'notes': 'saved'})
    image = BytesIO()
    from PIL import Image
    Image.new('RGB', (10, 10)).save(image, format='PNG')
    image.seek(0)
    assert client.post('/api/samples/A/' + route, data={'file': (image, filename)}).status_code == 201
    record = models.get_sample('A')
    assert record[flag] == 1
    assert record['notes'] == 'saved'


def test_legacy_shared_directory_survives_rename_and_deletion(client):
    root = Path(test_config.UPLOAD_FOLDER, 'H041_A', 'data')
    root.mkdir(parents=True)
    for key in ('H041 A', 'H041_A'):
        models.create_sample({'id': key})
        file = root / (key + '.dat')
        file.write_bytes(key.encode())
        models.add_data_file(key, file.name, str(file))
    assert models.get_sample_subfolder('H041 A', 'data') != models.get_sample_subfolder('H041_A', 'data')
    assert client.put('/api/samples/H041 A', json={'id': 'B'}).status_code == 200
    assert Path(models.get_sample('B')['data_files'][0]['filepath']).is_file()
    assert client.delete('/api/samples/B').status_code == 200
    assert not (root / 'H041 A.dat').exists()
    assert file.read_bytes() == b'H041_A'

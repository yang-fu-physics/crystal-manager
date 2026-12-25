import importlib.util
import json
from pathlib import Path

from PIL import Image
import pytest

import models
from conftest import test_config


def _load_cli():
    script = Path(__file__).resolve().parent.parent / 'skills' / 'crystal-manager' / 'scripts' / 'crystal_api.py'
    spec = importlib.util.spec_from_file_location('crystal_api_cli', script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_cli_multipart_proposal_roundtrip_and_journal_image_download(app, client, tmp_path, monkeypatch):
    cli = _load_cli()
    monkeypatch.setattr(test_config, 'READ_ONLY_API_TOKEN', 'reader', raising=False)
    monkeypatch.setattr(test_config, 'READ_WRITE_API_TOKEN', 'writer', raising=False)
    writer = {'Authorization': 'Bearer writer'}
    models.create_sample({'id': 'DEMO-001', 'family': 'FeSe'})
    version = app.test_client().get('/api/families/FeSe', headers=writer).json['version']

    img1 = tmp_path / '相图_1.png'
    img2 = tmp_path / 'xrd.webp'
    Image.new('RGB', (20, 12), 'navy').save(img1, 'PNG')
    Image.new('RGB', (16, 16), 'teal').save(img2, 'WEBP')

    raw_json = json.dumps({
        'family_note': {
            'family': 'FeSe',
            'version': version,
            'operation': 'create',
            'new_text': '## 相图\n\n![相图](upload://fig1)\n\n![XRD](upload://fig2)',
        }
    }, ensure_ascii=False)
    body, content_type = cli.encode_multipart_proposal(raw_json, [f'fig1={img1}', f'fig2={img2}'])
    assert content_type.startswith('multipart/form-data; boundary=crystal-')

    res = app.test_client().post('/api/proposals', headers=writer, data=body, content_type=content_type)
    assert res.status_code == 202
    images = res.json['images']
    assert [i['key'] for i in images] == ['fig1', 'fig2']
    assert images[0]['filename'] == '相图_1.png'
    assert images[1]['filename'] == 'xrd.webp'

    inbox = client.get('/api/chat/conversations/' + res.json['conversation_id']).json
    token = inbox['messages'][-1]['proposal']['token']
    assert client.post('/api/chat/confirm', json={'token': token}).status_code == 200
    assert cli.JOURNAL_IMAGE_ID_RE.fullmatch(images[0]['id'])
    downloaded = app.test_client().get(images[0]['url'], headers={'Authorization': 'Bearer reader'})
    assert downloaded.status_code == 200 and downloaded.mimetype == 'image/png'


def test_cli_multipart_and_server_delegated_validation(app, tmp_path, monkeypatch):
    cli = _load_cli()
    monkeypatch.setattr(test_config, 'READ_WRITE_API_TOKEN', 'writer', raising=False)
    writer = {'Authorization': 'Bearer writer'}
    models.create_sample({'id': 'DEMO-001', 'family': 'FeSe'})
    version = app.test_client().get('/api/families/FeSe', headers=writer).json['version']

    img = tmp_path / 'ok.png'
    Image.new('RGB', (8, 8), 'red').save(img, 'PNG')
    valid_note = json.dumps({
        'family_note': {'family': 'FeSe', 'version': version, 'operation': 'create', 'new_text': '![a](upload://a)'}
    })

    # Local zero-dependency CLI validation: JSON shape, --image format/key/duplicate/count/existence.
    for raw, specs in [
        ('{bad-json', [f'a={img}']),
        (json.dumps({'operations': []}), [f'a={img}']),
        (json.dumps({'family_note': {'family': 'FeSe', 'version': version, 'operation': 'create', 'new_text': 123}}),
         [f'a={img}']),
        (valid_note, ['missing_equals']),
        (valid_note, [f'bad/key={img}']),
        (valid_note, [f'payload={img}']),
        (valid_note, [f'a={tmp_path / "missing.png"}']),
        (valid_note, [f'a={img}', f'a={img}']),
        (valid_note, [f'k{i}={img}' for i in range(9)]),
    ]:
        with pytest.raises(SystemExit):
            cli.encode_multipart_proposal(raw, specs)

    # Markdown placeholder matching is delegated to the server: CLI encodes valid multipart
    # and server returns clear 400 errors for mismatched/missing/inactive/invalid placeholders.
    for md, specs, expected_substr in [
        ('![a](upload://a)', [f'other={img}'], 'other'),
        ('![a](upload://a) ![b](upload://b)', [f'a={img}'], 'upload://b'),
        ('![a](upload://../bad)', [f'a={img}'], '占位符'),
        ('bare upload://a text', [f'a={img}'], 'a'),
        ('- ~~~\n  ![x](upload://a)\n  ~~~', [f'a={img}'], 'a'),
        ('[link](https://example.test "![x](upload://a)")', [f'a={img}'], 'a'),
        ('$$\n![x](upload://a)\n$$', [f'a={img}'], 'a'),
    ]:
        raw = json.dumps({'family_note': {'family': 'FeSe', 'version': version, 'operation': 'create', 'new_text': md}})
        body, ctype = cli.encode_multipart_proposal(raw, specs)
        res = app.test_client().post('/api/proposals', headers=writer, data=body, content_type=ctype)
        assert res.status_code == 400, (md, res.get_data(as_text=True))
        assert expected_substr in res.json['error'], (md, res.json)

    # Pure JSON with unbound upload:// placeholder is rejected cleanly by the server with key detail.
    json_res = app.test_client().post('/api/proposals', headers=writer, data=valid_note.encode('utf-8'),
                                      content_type='application/json; charset=utf-8')
    assert json_res.status_code == 400
    assert 'upload://a' in json_res.json['error']

    # Valid CommonMark reference-style, multiline, blockquote, and post-ATX-heading uploads roundtrip via CLI -> server.
    for ref_md in (
        '![[DEMO-001]](upload://a)',
        '![x][a]\n\n[other]: https://example.com\n[a]: upload://a',
        '![x][a]\n\n[a]:\n  upload://a',
        '> ![x][a]\n>\n> [a]: upload://a',
        '# Results\n[a]: upload://a\n\n![x][a]',
    ):
        raw = json.dumps({'family_note': {'family': 'FeSe', 'version': version, 'operation': 'create', 'new_text': ref_md}})
        body, ctype = cli.encode_multipart_proposal(raw, [f'a={img}'])
        res = app.test_client().post('/api/proposals', headers=writer, data=body, content_type=ctype)
        assert res.status_code == 202, (ref_md, res.get_data(as_text=True))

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


def test_cli_download_journal_image_command_and_mutual_exclusion(tmp_path, monkeypatch):
    import sys

    cli = _load_cli()
    calls = []
    monkeypatch.setattr(cli, 'http_call', lambda *args, **kwargs: calls.append((args, kwargs)))
    monkeypatch.setenv('CRYSTAL_MANAGER_URL', 'https://example.test')
    monkeypatch.setenv('CRYSTAL_READ_TOKEN', 'reader-secret')
    monkeypatch.delenv('CRYSTAL_WRITE_TOKEN', raising=False)

    image_id = '0123456789abcdef0123456789abcdef'
    out_path = str(tmp_path / 'fig.png')
    monkeypatch.setattr(sys, 'argv', ['crystal_api.py', 'download', '--journal-image', image_id, '--out', out_path])
    cli.main()
    assert len(calls) == 1
    args, kwargs = calls[0]
    assert args == (f'https://example.test/api/family-note/images/{image_id}', 'reader-secret')
    assert kwargs == {'timeout': 30, 'out_file': out_path, 'force': False}

    calls.clear()
    monkeypatch.setattr(sys, 'argv', [
        'crystal_api.py', 'download', '--journal-image', f' {image_id} ', '--out', out_path, '--force',
    ])
    cli.main()
    assert calls[0][0] == (f'https://example.test/api/family-note/images/{image_id}', 'reader-secret')
    assert calls[0][1]['force'] is True

    for bad_argv in (
        ['crystal_api.py', 'download', '--journal-image', 'NOT-A-VALID-HEX-ID', '--out', out_path],
        ['crystal_api.py', 'download', '--journal-image', 'A' * 32, '--out', out_path],
        ['crystal_api.py', 'download', '--journal-image', '../' + 'a' * 29, '--out', out_path],
        ['crystal_api.py', 'download', '--out', out_path],
        ['crystal_api.py', 'download', '--journal-image', image_id, '--url', '/api/family-note/images/' + image_id, '--out', out_path],
        ['crystal_api.py', 'download', '--journal-image', image_id, '--sample', 'S1', '--collection', 'photos', '--attachment', '1', '--out', out_path],
    ):
        calls.clear()
        monkeypatch.setattr(sys, 'argv', bad_argv)
        with pytest.raises(SystemExit):
            cli.main()
        assert not calls


def test_cli_propose_attachments_roundtrip_and_validation(app, client, tmp_path, monkeypatch):
    cli = _load_cli()
    monkeypatch.setattr(test_config, 'READ_ONLY_API_TOKEN', 'reader', raising=False)
    monkeypatch.setattr(test_config, 'READ_WRITE_API_TOKEN', 'writer', raising=False)
    writer = {'Authorization': 'Bearer writer'}
    models.create_sample({'id': 'DEMO-ATT', 'family': 'FeSe'})

    photo = tmp_path / '晶体.png'
    dat = tmp_path / 'ppms.dat'
    empty = tmp_path / 'empty.dat'
    Image.new('RGB', (16, 12), 'navy').save(photo, 'PNG')
    dat.write_bytes(b'T,R\n300,1.0\n')
    empty.write_bytes(b'')

    # High-level propose-attachments encoder -> server 202 -> confirm -> reader downloads exact bytes.
    body, ctype = cli.encode_sample_attachment_command('DEMO-ATT', [f'photos={photo}', f'data_files={dat}'])
    res = app.test_client().post('/api/proposals', headers=writer, data=body, content_type=ctype)
    assert res.status_code == 202
    assert [a['collection'] for a in res.json['attachments']] == ['photos', 'data_files']
    assert [a['filename'] for a in res.json['attachments']] == ['晶体.png', 'ppms.dat']

    # Low-level propose --file ... --attach KEY=PATH encoder -> server 202.
    raw = json.dumps({'sample_attachments': {'sample_id': 'DEMO-ATT', 'items': [{'key': 'd1', 'collection': 'data_files'}]}})
    body2, ctype2 = cli.encode_multipart_attachments(raw, [f'd1={dat}'])
    res2 = app.test_client().post('/api/proposals', headers=writer, data=body2, content_type=ctype2)
    assert res2.status_code == 202

    # Confirm first batch and verify reader download.
    inbox = client.get('/api/chat/conversations/' + res.json['conversation_id']).json
    first_card = next(m for m in inbox['messages'] if m.get('proposal') and len(m['proposal'].get('attachments') or []) == 2)
    conf = client.post('/api/chat/confirm', json={'token': first_card['proposal']['token']})
    assert conf.status_code == 200
    dl = app.test_client().get(conf.json['attachments'][1]['download_url'], headers={'Authorization': 'Bearer reader'})
    assert dl.status_code == 200 and dl.data == b'T,R\n300,1.0\n'

    # Validation rejections.
    for bad_specs in (
        [],
        ['missing_equals'],
        [f'unknown_col={dat}'],
        [f'data_files={empty}'],
        [f'data_files={tmp_path / "nope.dat"}'],
        [f'data_files={dat}'] * 11,
    ):
        with pytest.raises(SystemExit):
            cli.encode_sample_attachment_command('DEMO-ATT', bad_specs)
    with pytest.raises(SystemExit):
        cli.encode_multipart_attachments(json.dumps({'operations': []}), [f'd1={dat}'])

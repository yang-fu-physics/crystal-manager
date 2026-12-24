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


def test_cli_multipart_and_journal_image_validation(tmp_path):
    cli = _load_cli()
    img = tmp_path / 'ok.png'
    Image.new('RGB', (8, 8), 'red').save(img, 'PNG')
    valid_note = json.dumps({
        'family_note': {'family': 'FeSe', 'version': 'v', 'operation': 'create', 'new_text': '![a](upload://a)'}
    })
    for raw, specs in [
        (json.dumps({'operations': []}), [f'a={img}']),
        (valid_note, ['missing_equals']),
        (valid_note, [f'bad/key={img}']),
        (valid_note, [f'other={img}']),
        (valid_note, [f'a={tmp_path / "missing.png"}']),
        (valid_note, [f'a={img}', f'a={img}']),
        (json.dumps({'family_note': {'family': 'FeSe', 'version': 'v', 'operation': 'create',
                                     'new_text': '![a](upload://a) ![b](upload://b)'}}), [f'a={img}']),
        (json.dumps({'family_note': {'family': 'FeSe', 'version': 'v', 'operation': 'create',
                                     'new_text': '![a](upload://../bad)'}}), [f'a={img}']),
        (json.dumps({'family_note': {'family': 'FeSe', 'version': 'v', 'operation': 'create',
                                     'new_text': 'bare upload://a text'}}), [f'a={img}']),
    ]:
        with pytest.raises(SystemExit):
            cli.encode_multipart_proposal(raw, specs)

    # F3 & Round 2 F4: CLI and server agree across reference-style, multiline, blockquote, and inactive Markdown.
    import family_notes
    shared_cases = [
        ('![[DEMO-001]](upload://fig1)', ['fig1']),
        ('![x][a]\n\n[other]: https://example.com\n[a]: upload://a', ['a']),
        ('![x][a]\n\n[a]:\n  upload://a', ['a']),
        ('> ![x][a]\n>\n> [a]: upload://a', ['a']),
        ('> ![x][a]\n>\n> [other]: https://example.com\n> [a]:\n>   upload://a', ['a']),
        ('- ~~~\n  ![x](upload://a)\n  ~~~', []),
        ('[link](https://example.test "![x](upload://a)")', []),
        ('$$\n![x](upload://a)\n$$', []),
        ('`![a](upload://fig1)`', []),
        ('```\n![a](upload://fig1)\n```', []),
    ]
    for md, expected in shared_cases:
        srv = [ref for _, _, ref in family_notes.upload_image_spans(md)]
        got = cli.extract_upload_image_refs(md)
        assert srv == expected, (md, srv)
        assert got == expected, (md, got)

    # Round 2 F4: CLI accepts reference-style upload after another ref def and multiline ref def.
    for ref_md in (
        '![x][a]\n\n[other]: https://example.com\n[a]: upload://a',
        '![x][a]\n\n[a]:\n  upload://a',
        '> ![x][a]\n>\n> [a]: upload://a',
    ):
        raw = json.dumps({'family_note': {'family': 'FeSe', 'version': 'v', 'operation': 'create', 'new_text': ref_md}})
        body, ctype = cli.encode_multipart_proposal(raw, [f'a={img}'])
        assert ctype.startswith('multipart/form-data; boundary=crystal-') and body

    prop_file = tmp_path / 'unbound.json'
    prop_file.write_text(valid_note, encoding='utf-8')
    with pytest.raises(SystemExit, match='no --image flags were provided'):
        import sys
        old_argv = sys.argv
        try:
            sys.argv = ['crystal_api.py', '--base-url', 'https://example.test', 'propose', '--file', str(prop_file)]
            import os
            old_tok = os.environ.get('CRYSTAL_WRITE_TOKEN')
            os.environ['CRYSTAL_WRITE_TOKEN'] = 'test-write-token'
            try:
                cli.main()
            finally:
                if old_tok is None:
                    os.environ.pop('CRYSTAL_WRITE_TOKEN', None)
                else:
                    os.environ['CRYSTAL_WRITE_TOKEN'] = old_tok
        finally:
            sys.argv = old_argv

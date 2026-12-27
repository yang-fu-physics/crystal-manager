import re
from io import BytesIO
from pathlib import Path

import pytest

import models
from conftest import test_config


@pytest.fixture
def read_headers(monkeypatch):
    monkeypatch.setattr(test_config, 'READ_ONLY_API_TOKEN', 'sample-read-test-token', raising=False)
    return {'Authorization': 'Bearer sample-read-test-token'}


def test_token_searches_and_reads_saved_results_without_logging_in(app, read_headers):
    saved = models.create_sample({
        'id': 'READ-001', 'target_product': 'FeSe', 'actual_product': 'FeSe + Fe',
        'growth_method': 'CVT', 'growth_process': '900 度退火', 'growth_process_en': 'Anneal at 900 C',
        'results': '检测到少量杂相', 'results_en': 'Minor impurity phase detected',
        'element_ratios': [{'element': 'Fe', 'ratio': 1, 'is_reference': True},
                           {'element': 'Se', 'ratio': 1}],
    })
    models.create_sample({'id': 'OTHER', 'target_product': 'NbRhTe4'})
    with app.test_client() as reader:
        response = reader.get('/api/samples', query_string={'q': '杂相'}, headers=read_headers)
        assert response.status_code == 200
        assert [sample['id'] for sample in response.get_json()] == ['READ-001']
        assert 'Set-Cookie' not in response.headers
        detail = reader.get('/api/samples/READ-001', headers=read_headers)
        assert detail.status_code == 200
        assert detail.get_json() == saved
        assert 'no-store' in detail.headers['Cache-Control']
        assert 'Set-Cookie' not in detail.headers
        for path in ('/api/samples', '/api/samples/READ-001'):
            assert reader.head(path, headers=read_headers).status_code == 200
        assert reader.get('/api/samples').status_code == 401
        assert reader.get('/api/samples/READ-001', query_string={'token': 'sample-read-test-token'}).status_code == 401
        assert reader.get('/api/samples/MISSING', headers=read_headers).status_code == 404


@pytest.mark.parametrize('logged_in', [False, True])
def test_token_cannot_access_other_routes_or_methods(app, read_headers, logged_in):
    saved = models.create_sample({'id': '1', 'notes': 'keep sample'})
    with app.test_client() as reader:
        if logged_in:
            with reader.session_transaction() as login:
                login['logged_in'] = True
        for rule in app.url_map.iter_rules():
            path = re.sub(r'<[^>]+>', '1', rule.rule)
            methods = rule.methods
            if rule.endpoint in ('list_samples', 'get_sample', 'download_sample_attachment',
                                 'families.index', 'families.detail', 'families.image'):
                methods = methods - {'GET', 'HEAD'}
            for method in methods:
                response = reader.open(path, method=method, headers=read_headers, json={})
                assert response.status_code == 403, (method, path, response.get_data(as_text=True))
        assert models.get_sample('1') == saved
        assert reader.get('/api/missing', headers=read_headers).status_code == 403


@pytest.mark.parametrize('logged_in', [False, True])
def test_token_attachment_metadata_excludes_paths(app, read_headers, logged_in):
    models.create_sample({'id': 'ATTACHED', 'results': 'saved results'})
    attachments = (
        ('photos', models.add_photo), ('edx_images', models.add_edx_image),
        ('xrd_images', models.add_xrd_image), ('data_files', models.add_data_file),
        ('other_files', models.add_other_file),
    )
    for collection, add_attachment in attachments:
        filename = collection + '.dat'
        filepath = Path(test_config.UPLOAD_FOLDER, 'ATTACHED', collection, filename)
        filepath.parent.mkdir(parents=True)
        filepath.write_bytes(collection.encode() + b'\x00\xff')
        attachment_id = add_attachment('ATTACHED', filename, str(filepath))
        if collection == 'edx_images':
            models.update_edx_recognized_data(attachment_id, {'Fe': 50, 'Se': 50})
    saved = models.get_sample('ATTACHED')
    with app.test_client() as reader:
        if logged_in:
            with reader.session_transaction() as login:
                login['logged_in'] = True
        detail = reader.get('/api/samples/ATTACHED', headers=read_headers)
        assert detail.status_code == 200
        external = detail.get_json()
        for collection, _ in attachments:
            record, = external[collection]
            url = record.pop('download_url')
            assert record == {key: value for key, value in saved[collection][0].items() if key != 'filepath'}
            assert url == f"/api/samples/ATTACHED/attachments/{collection}/{record['id']}"
            with reader.get(url, headers=read_headers) as download:
                assert download.status_code == 200
                assert download.data == collection.encode() + b'\x00\xff'
                assert download.headers['Content-Disposition'] == 'attachment; filename=' + record['filename']
                assert download.cache_control.no_store
                assert download.headers['X-Content-Type-Options'] == 'nosniff'
            with reader.head(url, headers=read_headers) as head:
                assert head.status_code == 200 and head.data == b''
                assert head.content_length == len(collection) + 2
                assert head.headers['X-Content-Type-Options'] == 'nosniff'
        assert external['results'] == saved['results']
        if logged_in:
            assert reader.get('/api/samples/ATTACHED').get_json() == saved
            with reader.get('/uploads/ATTACHED/photos/photos.dat') as photo:
                assert photo.data == b'photos\x00\xff'
        assert reader.get('/uploads/ATTACHED/photos/photos.dat', headers=read_headers).status_code == 403
    assert models.get_sample('ATTACHED') == saved


def test_uploaded_dat_download_uses_sample_collection_and_id(app, client, read_headers):
    models.create_sample({'id': 'H041'})
    models.create_sample({'id': 'H042'})
    original = b'Field\tVoltage\r\n1.0\t2.5\r\n'
    uploaded = client.post('/api/samples/H041/datafiles', data={'file': (BytesIO(original), '测量.dat')})
    assert uploaded.status_code == 201
    record = uploaded.get_json()[0]
    with app.test_client() as reader:
        url = reader.get('/api/samples/H041', headers=read_headers).get_json()['data_files'][0]['download_url']
        assert reader.get(url).status_code == 401
        assert reader.get(url, headers={'Authorization': 'Bearer wrong'}).status_code == 401
        with reader.get(url, headers=read_headers) as download:
            assert download.data == original
            assert "filename*=UTF-8''" in download.headers['Content-Disposition']
        for invalid in (url.replace('H041', 'H042'), url.replace('data_files', 'photos'),
                        url.replace('data_files', 'chat_images'), url + '1'):
            assert reader.get(invalid, headers=read_headers).status_code == 404
        Path(record['filepath']).unlink()
        assert reader.get(url, headers=read_headers).status_code == 404


def test_download_rejects_paths_outside_sample_storage(app, tmp_path, read_headers):
    models.create_sample({'id': 'H041'})
    for path in (tmp_path / 'private.dat', Path(test_config.UPLOAD_FOLDER, '_chat_images', 'private.jpg')):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b'private contents')
        attachment_id = models.add_other_file('H041', path.name, str(path))
        url = f'/api/samples/H041/attachments/other_files/{attachment_id}'
        with app.test_client() as reader:
            response = reader.get(url, headers=read_headers)
            assert response.status_code == 404
            assert str(path) not in response.get_data(as_text=True)


@pytest.mark.parametrize('header', ['Bearer', 'Bearer wrong', 'Bearer\twrong', ' bearer wrong',
                                   'Bearer sample-read-test-token-extra', 'Bearer 令牌',
                                   'Bearer token=value'])
@pytest.mark.parametrize('logged_in', [False, True])
def test_invalid_authorization_is_rejected_even_with_a_login(app, read_headers, header, logged_in):
    with app.test_client() as reader:
        if logged_in:
            with reader.session_transaction() as login:
                login['logged_in'] = True
        for method in ('GET', 'POST'):
            response = reader.open('/api/samples', method=method, headers={'Authorization': header},
                                   json={'id': 'DENIED'})
            assert response.status_code == 401
            assert response.headers['WWW-Authenticate'] == 'Bearer'
            assert 'sample-read-test-token' not in response.get_data(as_text=True)
        assert models.get_sample('DENIED') is None


@pytest.mark.parametrize('configured', [False, True])
@pytest.mark.parametrize('logged_in', [False, True])
def test_missing_or_empty_configuration_disables_tokens(app, monkeypatch, configured, logged_in):
    if configured:
        monkeypatch.setattr(test_config, 'READ_ONLY_API_TOKEN', '', raising=False)
    else:
        monkeypatch.delattr(test_config, 'READ_ONLY_API_TOKEN', raising=False)
    with app.test_client() as reader:
        if logged_in:
            with reader.session_transaction() as login:
                login['logged_in'] = True
        for method in ('GET', 'POST'):
            response = reader.open('/api/samples', method=method,
                                   headers={'Authorization': 'Bearer sample-read-test-token'}, json={'id': 'DENIED'})
            assert response.status_code == 401
        assert models.get_sample('DENIED') is None


@pytest.mark.parametrize('token', [
    42, True, b'sample-read-test-token', {'sample-read-test-token'},
    {'token': 'sample-read-test-token'}, ['', '   ', 7],
])
def test_invalid_configuration_rejects_bearer_with_a_login(client, monkeypatch, token):
    monkeypatch.setattr(test_config, 'READ_ONLY_API_TOKEN', token, raising=False)
    for method in ('GET', 'POST'):
        response = client.open('/api/samples', method=method,
                               headers={'Authorization': 'Bearer sample-read-test-token'}, json={'id': 'DENIED'})
        assert response.status_code == 401
    assert models.get_sample('DENIED') is None


@pytest.mark.parametrize('token', ['', 'configured-read-token'])
@pytest.mark.parametrize('header', ['Basic eDp4', 'Basic malformed', 'Digest realm=test', ''])
def test_non_bearer_authorization_preserves_proxy_login(app, monkeypatch, token, header):
    monkeypatch.setattr(test_config, 'READ_ONLY_API_TOKEN', token, raising=False)
    headers = {'Authorization': header}
    with app.test_client() as operator:
        assert operator.get('/login', headers=headers).status_code == 200
        assert operator.get('/static/css/chat.css', headers=headers).status_code == 200
        assert operator.get('/api/samples', headers=headers).status_code == 401
        assert operator.post('/api/login', headers=headers,
                             json={'password': test_config.LOGIN_PASSWORD}).status_code == 200
        assert operator.get('/api/samples', headers=headers).status_code == 200
        assert operator.post('/api/samples', headers=headers, json={'id': 'PROXY-SAMPLE'}).status_code == 201


def test_token_rotation_revokes_old_access(app, read_headers, monkeypatch):
    with app.test_client() as reader:
        assert reader.get('/api/samples', headers=read_headers).status_code == 200
        monkeypatch.setattr(test_config, 'READ_ONLY_API_TOKEN', 'replacement-read-token')
        assert reader.get('/api/samples', headers=read_headers).status_code == 401
        new_headers = {'Authorization': 'bearer replacement-read-token'}
        assert reader.get('/api/samples', headers=new_headers).status_code == 200
        monkeypatch.setattr(test_config, 'READ_ONLY_API_TOKEN', '')
        assert reader.get('/api/samples', headers=new_headers).status_code == 401


def test_password_login_keeps_existing_permissions(app, read_headers):
    with app.test_client() as operator:
        login = operator.post('/api/login', json={'password': test_config.LOGIN_PASSWORD})
        assert login.status_code == 200
        assert operator.get('/api/samples').status_code == 200
        assert operator.post('/api/samples', json={'id': 'LOGIN-SAMPLE'}).status_code == 201
        assert operator.put('/api/samples/LOGIN-SAMPLE', json={'id': 'LOGIN-SAMPLE', 'notes': 'edited'}).status_code == 200
        assert operator.delete('/api/samples/LOGIN-SAMPLE').status_code == 200


def test_token_reads_current_journal_only(client, app, read_headers):
    models.create_sample({'id': 'A', 'family': '中文/A'})
    path = '/api/family-note?name=中文/A'
    for content in ('previous', '## Latest'):
        version = client.get(path).headers['ETag']
        assert client.put(path, json={'content': content}, headers={'If-Match': version}).status_code == 200
    with app.test_client() as reader:
        index = reader.get('/api/families', headers=read_headers)
        assert index.json[0]['name'] == '中文/A' and index.json[0]['count'] == 1
        url = '/api/families/中文/A'
        result = reader.get(url, headers=read_headers)
        assert result.json['content'] == '## Latest'
        assert result.json['version'] == index.json[0]['version']
        assert 'no-store' in result.headers['Cache-Control']
        assert 'Set-Cookie' not in result.headers
        assert reader.head(url, headers=read_headers).status_code == 200
        assert reader.get('/api/family-note/history?name=中文/A', headers=read_headers).status_code == 403
        assert reader.get('/api/families/missing', headers=read_headers).status_code == 404
        assert reader.post('/api/families/rename', headers=read_headers, json={}).status_code == 403


def test_token_reads_current_journal_images_only(client, app, read_headers):
    from PIL import Image

    key = 'a' * 32
    img_path = '/api/family-note/images/' + key
    content = f'![相图]({img_path})'
    models.create_sample({'id': 'A', 'family': 'NiBiTe'})
    note_url = '/api/family-note?name=NiBiTe'
    buf = BytesIO()
    Image.new('RGB', (16, 12), 'blue').save(buf, 'PNG')
    buf.seek(0)
    saved = client.put(note_url, headers={'If-Match': client.get(note_url).headers['ETag']},
                       data={'content': content, key: (buf, 'phase.png')})
    assert saved.status_code == 200
    expected_bytes = client.get(img_path).data

    reader = app.test_client()
    res = reader.get(img_path, headers=read_headers)
    assert res.status_code == 200
    assert res.data == expected_bytes
    assert res.mimetype == 'image/png'
    assert res.cache_control.no_store
    assert res.headers['X-Content-Type-Options'] == 'nosniff'
    assert 'sandbox' in res.headers['Content-Security-Policy']
    assert 'Set-Cookie' not in res.headers
    head = reader.head(img_path, headers=read_headers)
    assert head.status_code == 200 and head.data == b'' and head.content_length == len(expected_bytes)
    assert reader.get(img_path).status_code == 401
    assert reader.get('/api/chat/proposal-images/' + key, headers=read_headers).status_code == 403

    edited = client.put(note_url, headers={'If-Match': saved.headers['ETag']}, json={'content': 'removed image'})
    assert edited.status_code == 200
    assert client.get(img_path).status_code == 200
    assert reader.get(img_path, headers=read_headers).status_code == 404

    restored = client.put(note_url, headers={'If-Match': edited.headers['ETag']}, json={'restore': saved.json['id']})
    assert restored.status_code == 200
    assert reader.get(img_path, headers=read_headers).status_code == 200


def test_token_rejects_non_image_external_suffixed_and_code_references(client, app, monkeypatch, read_headers):
    from PIL import Image

    monkeypatch.setattr(test_config, 'READ_WRITE_API_TOKEN', 'writer-token', raising=False)
    writer_headers = {'Authorization': 'Bearer writer-token'}
    key = 'b' * 32
    img_path = '/api/family-note/images/' + key
    models.create_sample({'id': 'A', 'family': 'NiBiTe'})
    note_url = '/api/family-note?name=NiBiTe'
    buf = BytesIO()
    Image.new('RGB', (16, 12), 'green').save(buf, 'PNG')
    buf.seek(0)
    saved = client.put(note_url, headers={'If-Match': client.get(note_url).headers['ETag']},
                       data={'content': f'![ok]({img_path})', key: (buf, 'ok.png')})
    assert saved.status_code == 200
    etag = saved.headers['ETag']

    reader = app.test_client()
    # Non-active / non-site-local references must NOT grant token access (GET or HEAD).
    for inactive_md in (
        f'![Fig](https://example.test{img_path}.png)',
        f'![Fig](https://example.test{img_path})',
        f'![Fig]({img_path}.png)',
        f'![Fig]({img_path}/extra)',
        f'![Fig]({img_path}?v=1)',
        f'[Link]({img_path})',
        f'`![Fig]({img_path})`',
        f'`{img_path}`',
        f'```md\n![Fig]({img_path})\n```',
        f'~~~\n![Fig]({img_path})\n~~~',
        f'Paragraph\n\n    ![Fig]({img_path})',
        f'\\![Fig]({img_path})',
        # Round 2 F1: list-nested fenced code, link titles, math blocks/inline math, ref-def titles.
        f'- ~~~\n  ![Fig]({img_path})\n  ~~~',
        f'1. ```\n   ![Fig]({img_path})\n   ```',
        f'- > ~~~\n  > ![Fig]({img_path})\n  > ~~~',
        f'[link](https://example.test "![Fig]({img_path})")',
        f"[link](https://example.test '![Fig]({img_path})')",
        f'[x][r]\n\n[r]: https://example.test "![Fig]({img_path})"',
        f'$$\n![Fig]({img_path})\n$$',
        f'$$![Fig]({img_path})$$',
        f'$![Fig]({img_path})$',
        f'> $$\n> ![Fig]({img_path})\n> $$',
        f'- $$\n  ![Fig]({img_path})\n  $$',
        f'>     ![Fig]({img_path})',
        f'![![Fig]({img_path})](https://example.test/outer.png)',
        # Round 3 F1-F4: list-item indented code, multiline ref-def title, explicit missing ref, cross-block images.
        f'-     ![Fig]({img_path})',
        f'[r]: https://example.com "intro\n![Fig]({img_path})\nend"\n\n[text][r]',
        f'![fig][missing]\n\n[fig]: {img_path}',
        f'- ![foo\n- bar]({img_path})',
        f'![Fig\n\ncaption]({img_path})',
        # Round 4 F1-F2: browser DollarMath parity (mid-line $$ close, Unicode subscript digits) and U+FEFF ref labels.
        f'$$x$$ (1)\n![Fig]({img_path})\n$$y$$',
        f'H\u2082$![Fig]({img_path})$',
        f'![Fig][fig]\n\n[fig\uFEFF]: https://example.org/a.png\n[fig]: {img_path}',
        f'[\uFEFF]: {img_path}\n\n![Fig][\uFEFF]',
        f'a $$ ![Fig]({img_path}) $$ b',
        f'[a $b ![Fig]({img_path})](https://example.test) c$',
        # Round 5 F1-F2: URL whitespace (U+0085/U+001F not trimmed in JS) & table U+FEFF column pruning.
        f'![Fig](\x85{img_path})',
        f'![Fig]({img_path}\x85)',
        f'![Fig](\x1f{img_path})',
        f'![Fig](&#x85;{img_path})',
        f'\ufeff| a |\n| --- |\n| data | ![Fig]({img_path}) |',
        # Round 6 F1: backslash before space in link/reference destination ends destination cleanly before title in JS.
        f'[a](https://example.test\\ "![Fig]({img_path})")',
        f'[r]: https://example.test\\ "![Fig]({img_path})"\n\n[a][r]',
        # Round 7 F1: >8-digit zero-padded decimal/hex numeric entities decoded by browser markdown-it fallback.
        f'[a](https&#000000058;//example.org "![Fig]({img_path})")',
        f'[a](<https&#x00000003a;//example.org> "![Fig]({img_path})")',
        f'![Fig](&#000000001;{img_path})',
    ):
        updated = client.put(note_url, headers={'If-Match': etag}, json={'content': inactive_md})
        assert updated.status_code == 200, inactive_md
        etag = updated.headers['ETag']
        assert client.get(img_path).status_code == 200
        for hdr in (read_headers, writer_headers):
            assert reader.get(img_path, headers=hdr).status_code == 404, inactive_md
            assert reader.head(img_path, headers=hdr).status_code == 404, inactive_md

    # Valid site-local Markdown image forms MUST grant token access (GET and HEAD).
    for active_md in (
        f'![Fig]({img_path} "caption")',
        f'![[A]]({img_path})',
        f'![Fig](<{img_path}>)',
        f'![Fig](< {img_path} >)',
        f'![Fig](&#000000047;api/family-note/images/{key})',
        f'![Fig](<&#x00000002f;api/family-note/images/{key}>)',
        f'[![Fig]({img_path})](https://example.test)',
        f'![Fig][ref]\n\n[ref]: {img_path}',
        # Round 2 F2: blockquote reference definitions (single and multi-line) and after other defs.
        f'> ![Fig][a]\n>\n> [a]: {img_path}',
        f'> ![Fig][a]\n>\n> [a]:\n>   {img_path}',
        f'![Fig][a]\n\n[other]: https://example.com\n[a]: {img_path}',
        f'![Fig][a]\n\n[a]:\n  {img_path}',
        # Round 3 F2, F4, F6: multiline ref-def title, cross-paragraph backtick, blank-line math, rejected scheme, ATX heading.
        f'[r]: {img_path} "intro\nmore\nend"\n\n![Fig][r]',
        f'`open\n\n![Fig]({img_path})\n\nclose`',
        f'$$\nx\n\n![Fig]({img_path})\n$$',
        f'[a](javascript:x "![Fig]({img_path})")',
        f'# Results\n[a]: {img_path}\n\n![Fig][a]',
        f'---\n[a]: {img_path}\n\n![Fig][a]',
        f'![Fig](&#47;api&#47;family-note&#47;images&#47;{key})',
        f'![Fig](\\/api\\/family-note\\/images\\/{key})',
        # Round 4 F1-F2: reverse cases (Unicode digit before $ does NOT block math, U+FEFF normalizes as ref space).
        f'H\u2082$x$![Fig](&#47;api&#47;family-note&#47;images&#47;{key})$y$',
        f'2$![Fig]({img_path})$',
        f'![Fig][fig]\n\n[fig\uFEFF]: {img_path}',
        f'![Fig][a b]\n\n[a\uFEFFb]: {img_path}',
        f'[\uFEFF]: https://example.org/a.png "x\n![Fig]({img_path})\ny"',
        # Round 5 F1-F2: U+FEFF trimmed from URLs (literal & entity) and U+FEFF before leading table pipe.
        f'![Fig](&#xFEFF;&#47;api&#47;family-note&#47;images&#47;{key})',
        f'![Fig](\ufeff{img_path}\ufeff)',
        f'| a | b |\n| --- | --- |\n\ufeff| data | ![Fig]({img_path}) |',
    ):
        updated = client.put(note_url, headers={'If-Match': etag}, json={'content': active_md})
        assert updated.status_code == 200, active_md
        etag = updated.headers['ETag']
        for hdr in (read_headers, writer_headers):
            assert reader.get(img_path, headers=hdr).status_code == 200, active_md
            assert reader.head(img_path, headers=hdr).status_code == 200, active_md

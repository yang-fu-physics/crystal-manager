import csv
import logging
from io import BytesIO, StringIO
from pathlib import Path
from unittest.mock import Mock

import openai
from PIL import Image
import pytest

import models
from app import _create_thumbnail
from conftest import test_config


@pytest.mark.parametrize("suffix", [".dat", ".pdf", ".png", ".svg", ".html", ".js"])
def test_non_image_downloads_unchanged(client, suffix):
    models.create_sample({"id": "DEMO"})
    path = Path(test_config.UPLOAD_FOLDER, "scan" + suffix)
    path.write_bytes(b"raw data")
    assert client.get("/uploads/" + path.name).status_code == 404
    models.add_data_file("DEMO", '中文 "scan"' + suffix, str(path))
    with client.get("/uploads/" + path.name) as response:
        assert response.data == b"raw data"
        assert response.mimetype == "application/octet-stream"
        assert response.headers["Content-Disposition"].startswith("attachment;")
        assert response.headers["X-Content-Type-Options"] == "nosniff"
        assert response.cache_control.no_store


def test_raster_and_thumbnail_preview(client):
    models.create_sample({"id": "DEMO"})
    path = Path(test_config.UPLOAD_FOLDER, "image.png")
    Image.new("RGB", (320, 320)).save(path)
    models.add_photo("DEMO", path.name, str(path))
    _create_thumbnail(path)
    for url, width in [("image.png", 320), ("image.png?thumb=1", 300)]:
        with client.get("/uploads/" + url) as result:
            assert result.mimetype == "image/png"
            assert result.headers["Content-Disposition"].startswith("inline;")
            assert "sandbox" in result.headers["Content-Security-Policy"]
            assert Image.open(BytesIO(result.data)).width == width


def test_csv_text_and_negative_scientific_values(client):
    models.create_sample({"id": "DEMO", "results": "=1+2", "actual_product": "-1.2e-4",
                          "growth_method": "  @note", "parent_compound": "=base"})
    response = client.get("/api/samples/export")
    _, row = csv.reader(StringIO(response.data.decode("utf-8-sig")))
    assert row[3] == "'=1+2"
    assert row[5:] == ["'  @note", "-1.2e-4", "", "", "", "'=base"]
    assert models.get_sample("DEMO")["results"] == "=1+2"


@pytest.mark.parametrize("logger_name", ["httpx", "httpx2"])
def test_upstream_request_urls_are_not_logged(logger_name, caplog):
    caplog.set_level(logging.INFO)
    logging.getLogger(logger_name).info("HTTP Request: POST https://upstream.invalid/v1")
    assert "upstream.invalid" not in caplog.text


def test_edx_failure_preserves_results_and_redacts(client, monkeypatch, caplog):
    models.create_sample({"id": "DEMO"})
    path = Path(test_config.UPLOAD_FOLDER, "private-name.png")
    Image.new("RGB", (2, 2)).save(path)
    eid = models.add_edx_image("DEMO", path.name, str(path))
    models.update_edx_recognized_data(eid, [{"element": "Fe"}])
    upstream = Mock()
    upstream.return_value.chat.completions.create.return_value.choices = [
        Mock(message=Mock(content="private-response"))]
    monkeypatch.setattr(openai, "OpenAI", upstream)
    caplog.set_level("INFO")
    response = client.post(f"/api/edx/{eid}/recognize")
    assert response.status_code == 422
    for choices in ([], [Mock(message=Mock(content=None))]):
        upstream.return_value.chat.completions.create.return_value.choices = choices
        assert client.post(f"/api/edx/{eid}/recognize").status_code == 502
    import httpx
    upstream.return_value.chat.completions.create.side_effect = httpx.TransportError("private-info")
    assert client.post(f"/api/edx/{eid}/recognize").status_code == 502
    assert "private-" not in caplog.text + response.get_data(as_text=True)
    assert models.get_sample("DEMO")["edx_images"][0]["recognized_data"] == [{"element": "Fe"}]


def test_unhandled_exceptions_are_redacted(client, monkeypatch, caplog):
    monkeypatch.setattr(models, "get_sample", Mock(side_effect=RuntimeError("private-path")))
    response = client.get("/api/samples/DEMO")
    assert response.status_code == 500
    assert "private-path" not in caplog.text + response.get_data(as_text=True)
    assert 'id=' in caplog.text and 'at=' in caplog.text


def test_migrated_attachment_download_and_names(client, monkeypatch):
    import chat_history
    from app import _download_name, _csv_text

    for name in ('dir/', '.', '..', '\x00'):
        assert _download_name(name) == 'download'
    for text in ('\t+1', '\r-1.2e-4', '\ufeff=1'):
        assert _csv_text(text) == "'" + text
    models.create_sample({'id': 'D'})
    path = Path(test_config.UPLOAD_FOLDER, 'scan.dat')
    path.write_bytes(b'data')
    key = models.add_data_file('D', 'bad\r\nname.dat', '/old/uploads/project/uploads/scan.dat')
    for url in ('/uploads/scan.dat', f'/api/samples/D/attachments/data_files/{key}'):
        with client.get(url) as response:
            assert response.data == b'data'
            assert response.mimetype == 'application/octet-stream'
            assert 'badname.dat' in response.headers['Content-Disposition']
            assert 'sandbox' in response.headers['Content-Security-Policy']
            assert response.headers['X-Content-Type-Options'] == 'nosniff'
            assert response.cache_control.no_store
    monkeypatch.setattr(chat_history, 'get_image', lambda key: {'id': key})
    image = chat_history.image_path('a')
    image.parent.mkdir(exist_ok=True)
    image.write_bytes(b'jpeg')
    with client.get('/api/chat/images/a') as response:
        assert response.status_code == 200 and response.cache_control.no_store
        assert 'sandbox' in response.headers['Content-Security-Policy']
        assert response.headers['X-Content-Type-Options'] == 'nosniff'
    assert client.get('/uploads/_chat_images/a.jpg').status_code == 404
    assert client.get('/uploads/../a.jpg').status_code == 404
    monkeypatch.setattr(chat_history, 'image_path', lambda key: path)
    assert client.get('/api/chat/images/a').status_code == 404


def test_upload_root_alias_and_linked_thumbnail(client, tmp_path, monkeypatch):
    models.create_sample({'id': 'D'})
    folder = Path(test_config.UPLOAD_FOLDER)
    alias = tmp_path / 'alias'
    try:
        alias.symlink_to(folder, target_is_directory=True)
    except OSError as exc:
        pytest.skip(f'No symlink privileges: {exc.errno}')
    monkeypatch.setattr(test_config, 'UPLOAD_FOLDER', str(alias))
    path = alias / 'photo.png'
    path.write_bytes(b'original')
    (alias / 'thumb_photo.png').symlink_to(tmp_path / 'outside')
    (tmp_path / 'outside').write_bytes(b'not public')
    models.add_photo('D', 'image', str(path))
    with client.get('/uploads/photo.png?thumb=1') as response:
        assert response.data == b'original'


@pytest.mark.parametrize('failure', [OSError, ValueError])
def test_unavailable_attachment_paths_do_not_break_reports(client, monkeypatch, caplog, failure):
    models.create_sample({'id': 'D'})
    root = Path(test_config.UPLOAD_FOLDER)
    old = root.parent / 'old' / 'uploads' / 'offline.png'
    (root / old.name).write_bytes(b'local')
    key = models.add_edx_image('D', old.name, str(old))
    models.add_photo('D', old.name, str(old))
    resolve = Path.resolve

    def unavailable(path, *args, **kwargs):
        if path in (old, root / 'invalid.png'):
            raise failure('private-storage-path')
        return resolve(path, *args, **kwargs)

    monkeypatch.setattr(Path, 'resolve', unavailable)
    for url in ['/uploads/invalid.png', '/uploads/offline.png', f'/api/samples/D/attachments/edx_images/{key}']:
        assert client.get(url).status_code == 404
    assert client.post(f'/api/edx/{key}/recognize').status_code == 404
    assert client.get('/api/samples/D/export_word').status_code == 200
    assert 'private-storage-path' not in caplog.text


def test_truncated_image_does_not_abort_word(client, monkeypatch, caplog):
    import struct
    from docx.document import Document
    from app import _log_failure

    models.create_sample({'id': 'D'})
    path = Path(test_config.UPLOAD_FOLDER, 'broken.png')
    path.write_bytes(b'incomplete')
    models.add_photo('D', path.name, str(path))
    monkeypatch.setattr(Document, 'add_picture', Mock(side_effect=struct.error('private-details')))
    response = client.get('/api/samples/D/export_word')
    assert response.status_code == 200 and response.data.startswith(b'PK')
    _log_failure(ValueError('private-details'))
    assert 'unknown:unknown:0' in caplog.text
    assert 'private-details' not in caplog.text

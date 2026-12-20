import csv
from io import BytesIO, StringIO
from pathlib import Path
from unittest.mock import Mock

import openai
from PIL import Image
import pytest

import models
from app import _create_thumbnail
from conftest import test_config


@pytest.mark.parametrize("suffix", [".dat", ".pdf", ".png"])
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
                          "growth_method": "  @note"})
    response = client.get("/api/samples/export")
    _, row = csv.reader(StringIO(response.data.decode("utf-8-sig")))
    assert row[3] == "'=1+2"
    assert row[5:] == ["'  @note", "-1.2e-4", "", "", ""]
    assert models.get_sample("DEMO")["results"] == "=1+2"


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
    assert "private-" not in caplog.text + response.get_data(as_text=True)
    assert models.get_sample("DEMO")["edx_images"][0]["recognized_data"] == [{"element": "Fe"}]


def test_unhandled_exceptions_are_redacted(client, monkeypatch, caplog):
    monkeypatch.setattr(models, "get_sample", Mock(side_effect=RuntimeError("private-path")))
    response = client.get("/api/samples/DEMO")
    assert response.status_code == 500
    assert "private-path" not in caplog.text + response.get_data(as_text=True)

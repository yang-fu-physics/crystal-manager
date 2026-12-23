from pathlib import Path
import os
import subprocess
import sys
from unittest.mock import Mock

import pytest

import app as routes
import backup
from conftest import test_config


def test_old_python_exits_before_importing_dependencies():
    result = subprocess.run(
        [sys.executable, "-E", "-S", "-c", "import sys; sys.version_info = (3, 10); import app"],
        cwd=Path(routes.__file__).parent, capture_output=True, text=True,
    )
    assert result.returncode == 1
    assert "Python 3.11 or newer" in result.stderr
    assert "Traceback" not in result.stderr


@pytest.mark.parametrize("production", [True, False])
def test_single_process_entrypoint(monkeypatch, production):
    events = []
    monkeypatch.setattr(routes.models, "init_db", lambda: events.append("db"))
    monkeypatch.setattr(backup, "start_scheduler", lambda: events.append("backup"))
    server = Mock()
    server.create_server.return_value.close.side_effect = lambda: events.append("close")
    monkeypatch.setitem(sys.modules, "waitress", server)
    monkeypatch.setattr(routes.app, "run", server.dev)
    monkeypatch.setattr(backup, "stop_scheduler", lambda: events.append("stop"))
    routes.start_server(production=production)
    assert events == (["db", "backup", "close", "stop"] if production else ["db", "backup", "stop"])
    if production:
        server.create_server.assert_called_once_with(routes.app, host="127.0.0.1", port=5000,
                                            threads=16, clear_untrusted_proxy_headers=True,
                                            max_request_body_size=100 * 1024 * 1024)
        server.create_server.return_value.run.assert_called_once()
        server.create_server.return_value.close.assert_called_once()
        server.dev.assert_not_called()
    else:
        server.dev.assert_called_once_with(debug=False, use_reloader=False, host="127.0.0.1", port=5000)
        server.create_server.assert_not_called()


@pytest.mark.skipif(os.name != "posix", reason="POSIX file modes")
def test_private_backup_files(app):
    archive = Path(backup.run_full_backup())
    for path in (archive, Path(test_config.BACKUP_FOLDER, "manifest.json")):
        assert path.stat().st_mode & 0o777 == 0o600


def test_proxy_settings_and_bind_failure(monkeypatch):
    import waitress
    from waitress.adjustments import Adjustments

    monkeypatch.setattr(routes.models, "init_db", Mock())
    monkeypatch.setattr(backup, "start_scheduler", Mock())
    monkeypatch.setattr(test_config, "APP_HOST", "127.0.0.2", raising=False)
    monkeypatch.setattr(test_config, "APP_PORT", 5001)
    monkeypatch.setattr(test_config, "APP_THREADS", 8, raising=False)
    monkeypatch.setattr(test_config, "TRUSTED_PROXY", "127.0.0.1", raising=False)

    def bind(app, **options):
        settings = Adjustments(**options)
        assert settings.host == "127.0.0.2" and settings.port == 5001 and settings.threads == 8
        assert settings.trusted_proxy == '127.0.0.1' and settings.trusted_proxy_headers == {'x-forwarded-for'}
        raise OSError('bind failed')

    monkeypatch.setattr(waitress, 'create_server', bind)
    with pytest.raises(OSError, match='bind failed'):
        routes.start_server(production=True)
    backup.start_scheduler.assert_not_called()


def test_new_backup_and_restore_permissions(app, tmp_path, monkeypatch):
    monkeypatch.setattr(test_config, 'BACKUP_FOLDER', str(tmp_path / 'new'))
    monkeypatch.setattr(test_config, 'FULL_BACKUP_FOLDER', str(tmp_path / 'full'))
    monkeypatch.setattr(backup, 'MANIFEST_PATH', str(tmp_path / 'new' / 'manifest.json'))
    path = Path(test_config.UPLOAD_FOLDER, 'photos', 'photo.dat')
    path.write_bytes(b'photo')
    archive = Path(backup.run_full_backup())
    path.write_bytes(b'updated photo')
    delta = Path(backup.run_backup())
    uploads, db = tmp_path / 'restored', tmp_path / 'restored.db'
    backup.restore_backup(delta.name, uploads, db)
    assert (uploads / 'photos' / path.name).read_bytes() == b'updated photo'
    if os.name == 'posix':
        for root in (archive.parent, delta.parent, uploads, db):
            for item in [root, *root.rglob('*')]:
                assert item.stat().st_mode & 0o777 == (0o700 if item.is_dir() else 0o600)


@pytest.mark.parametrize('args', [[], ['--production']])
def test_cli_mode(monkeypatch, args):
    start = Mock()
    monkeypatch.setattr(routes, 'start_server', start)
    monkeypatch.setattr(sys, 'argv', ['app.py', *args])
    routes.main()
    start.assert_called_once_with(production=bool(args))


@pytest.mark.parametrize('proxy', [True, False, 1, 2130706433])
def test_trusted_proxy_requires_an_address_string(monkeypatch, proxy):
    monkeypatch.setattr(routes.models, 'init_db', Mock())
    monkeypatch.setattr(test_config, 'TRUSTED_PROXY', proxy, raising=False)
    with pytest.raises(ValueError, match='TRUSTED_PROXY'):
        routes.start_server(production=True)

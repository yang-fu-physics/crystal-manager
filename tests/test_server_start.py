from pathlib import Path
import os
import sys
from unittest.mock import Mock

import pytest

import app as routes
import backup
from conftest import test_config


@pytest.mark.parametrize("production", [True, False])
def test_single_process_entrypoint(monkeypatch, production):
    events = []
    monkeypatch.setattr(routes.models, "init_db", lambda: events.append("db"))
    monkeypatch.setattr(backup, "start_scheduler", lambda: events.append("backup"))
    server = Mock()
    monkeypatch.setitem(sys.modules, "waitress", server)
    monkeypatch.setattr(routes.app, "run", server.dev)
    routes.start_server(production=production)
    assert events == ["db", "backup"]
    if production:
        server.serve.assert_called_once_with(routes.app, host="127.0.0.1", port=5000,
                                            max_request_body_size=100 * 1024 * 1024)
        server.dev.assert_not_called()
    else:
        server.dev.assert_called_once_with(debug=False, use_reloader=False, host="127.0.0.1", port=5000)
        server.serve.assert_not_called()


@pytest.mark.skipif(os.name != "posix", reason="POSIX file modes")
def test_private_backup_files(app):
    archive = Path(backup.run_full_backup())
    for path in (archive, Path(test_config.BACKUP_FOLDER, "manifest.json")):
        assert path.stat().st_mode & 0o777 == 0o600

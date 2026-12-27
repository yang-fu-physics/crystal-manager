import importlib.util
from pathlib import Path

import pytest

import app as app_module
from app import validate_credentials
from conftest import test_config


@pytest.mark.parametrize("password,key", [
    (" ", "s" * 44), ("your-password-here", "s" * 44),
    ("your-password", "s" * 44), ("local", ""), ("local", None),
    ("local", "change-me-to-a-random-string"), ("local", "s" * 31),
    (None, "s" * 44), (123, "s" * 44), ("", "s" * 44),
    ("local", 123), ("local", b"s" * 44), ("local", " " + "s" * 31 + " "),
    ("shared" * 8, "shared" * 8),
])
def test_unsafe_startup_credentials(password, key):
    with pytest.raises(RuntimeError):
        validate_credentials(password, key)


def test_reused_credentials_are_rejected_without_logging_secrets():
    key = "private-token" * 4
    with pytest.raises(RuntimeError, match="SECRET_KEY") as error:
        validate_credentials("private password", key, (None, "", " " + key + " "))
    assert key not in str(error.value)
    assert "private password" not in str(error.value)


def test_independent_credentials():
    validate_credentials("private password", "s" * 32)


def test_listed_token_values_are_validated_as_secrets(monkeypatch):
    monkeypatch.setattr(test_config, 'READ_ONLY_API_TOKEN', ['read-token-value', 7], raising=False)
    monkeypatch.setattr(test_config, 'READ_WRITE_API_TOKEN', ('s' * 40,), raising=False)
    listed = [*app_module.api_token_values('READ_ONLY_API_TOKEN'),
              *app_module.api_token_values('READ_WRITE_API_TOKEN')]
    assert listed == ['read-token-value', 's' * 40]
    with pytest.raises(RuntimeError):
        validate_credentials('private password', 's' * 40, listed)
    validate_credentials('private password', 'k' * 40, listed)


@pytest.mark.parametrize("key", ["READ_ONLY_API_TOKEN", "READ_WRITE_API_TOKEN"])
@pytest.mark.parametrize("container", [list, tuple])
def test_app_startup_rejects_secret_key_reused_in_token_list(monkeypatch, key, container):
    reused_secret = "s" * 40
    monkeypatch.setattr(test_config, "SECRET_KEY", reused_secret, raising=False)
    monkeypatch.setattr(test_config, "READ_ONLY_API_TOKEN", "", raising=False)
    monkeypatch.setattr(test_config, "READ_WRITE_API_TOKEN", "", raising=False)
    monkeypatch.setattr(test_config, key, container(["other-valid-token", reused_secret]), raising=False)

    spec = importlib.util.spec_from_file_location("_app_startup_security_check", Path(app_module.__file__))
    isolated = importlib.util.module_from_spec(spec)
    with pytest.raises(RuntimeError, match="SECRET_KEY") as error:
        spec.loader.exec_module(isolated)
    assert reused_secret not in str(error.value)

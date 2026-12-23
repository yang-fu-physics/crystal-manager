import pytest

from app import validate_credentials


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

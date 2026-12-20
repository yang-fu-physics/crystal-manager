import pytest

from app import validate_credentials


@pytest.mark.parametrize("password,key", [
    (" ", "s" * 44), ("your-password-here", "s" * 44),
    ("your-password", "s" * 44), ("local", ""), ("local", None),
    ("local", "change-me-to-a-random-string"), ("local", "s" * 31),
    ("shared" * 8, "shared" * 8),
])
def test_unsafe_startup_credentials(password, key):
    with pytest.raises(RuntimeError):
        validate_credentials(password, key)


def test_independent_credentials():
    validate_credentials("private password", "s" * 32)

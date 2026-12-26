import pytest
from pydantic import ValidationError

from app.config import AuthSettings, DatabaseSettings


def test_settings_require_explicit_secrets(monkeypatch):
    monkeypatch.delenv("SECRET_KEY")
    monkeypatch.delenv("DATABASE_URL")
    with pytest.raises(ValidationError):
        DatabaseSettings(_env_file=None)
    with pytest.raises(ValidationError):
        AuthSettings(_env_file=None)
    monkeypatch.setenv("SECRET_KEY", "short")
    with pytest.raises(ValidationError):
        AuthSettings(_env_file=None)

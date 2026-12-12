import importlib

import dotenv
import pytest

import config

GOOD_KEY = "k" * 40
SETTINGS = (
    "SECRET_KEY", "DATABASE_URL", "APP_URL", "EMAIL_FROM",
    "SMTP_HOST", "SMTP_PORT", "SMTP_USER", "SMTP_PASSWORD",
)


@pytest.fixture
def reload_config(monkeypatch):
    """Reload `config` with a controlled environment and no real .env."""
    real_load_dotenv = dotenv.load_dotenv

    def reload(env=None, dotenv_file=None):
        for name in SETTINGS:
            # setenv first, so that monkeypatch restores the original state.
            monkeypatch.setenv(name, "")
            monkeypatch.delenv(name)
        for name, value in (env or {}).items():
            monkeypatch.setenv(name, value)
        if dotenv_file is None:
            monkeypatch.setattr("dotenv.load_dotenv", lambda *a, **k: False)
        else:
            monkeypatch.setattr(
                "dotenv.load_dotenv",
                lambda *a, **k: real_load_dotenv(dotenv_file),
            )
        return importlib.reload(config)

    yield reload
    monkeypatch.undo()
    importlib.reload(config)


def test_missing_secret_key_stops_the_application(reload_config):
    with pytest.raises(RuntimeError, match="SECRET_KEY is not set"):
        reload_config()


def test_blank_secret_key_stops_the_application(reload_config):
    with pytest.raises(RuntimeError, match="SECRET_KEY is not set"):
        reload_config({"SECRET_KEY": "   "})


def test_placeholder_secret_key_is_rejected(reload_config):
    with pytest.raises(RuntimeError, match="placeholder"):
        reload_config({"SECRET_KEY": "replace-with-a-long-random-string"})


def test_short_secret_key_is_rejected(reload_config):
    with pytest.raises(RuntimeError, match="at least 32"):
        reload_config({"SECRET_KEY": "short"})


def test_valid_secret_key_is_used(reload_config):
    settings = reload_config({"SECRET_KEY": GOOD_KEY})

    assert settings.SECRET_KEY == GOOD_KEY


def test_defaults(reload_config):
    settings = reload_config({"SECRET_KEY": GOOD_KEY})

    assert settings.DATABASE_URL == "sqlite+aiosqlite:///./online_cinema.db"
    assert settings.APP_URL == "http://127.0.0.1:8000"
    assert settings.EMAIL_FROM == "noreply@example.com"
    assert settings.SMTP_HOST is None
    assert settings.SMTP_PORT == 587
    assert settings.SMTP_USER is None
    assert settings.SMTP_PASSWORD is None


def test_environment_overrides_defaults(reload_config):
    settings = reload_config(
        {
            "SECRET_KEY": GOOD_KEY,
            "DATABASE_URL": "sqlite+aiosqlite:///./other.db",
            "APP_URL": "https://cinema.example.com",
            "EMAIL_FROM": "team@example.com",
            "SMTP_HOST": "smtp.example.com",
            "SMTP_PORT": "2525",
            "SMTP_USER": "user",
            "SMTP_PASSWORD": "secret",
        }
    )

    assert settings.DATABASE_URL == "sqlite+aiosqlite:///./other.db"
    assert settings.APP_URL == "https://cinema.example.com"
    assert settings.EMAIL_FROM == "team@example.com"
    assert settings.SMTP_HOST == "smtp.example.com"
    assert settings.SMTP_PORT == 2525
    assert settings.SMTP_USER == "user"
    assert settings.SMTP_PASSWORD == "secret"


def test_values_are_loaded_from_the_env_file(reload_config, tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text(
        f"SECRET_KEY={GOOD_KEY}\nAPP_URL=http://from-file.test\n",
        encoding="utf-8",
    )

    settings = reload_config(dotenv_file=env_file)

    assert settings.SECRET_KEY == GOOD_KEY
    assert settings.APP_URL == "http://from-file.test"


def test_environment_wins_over_the_env_file(reload_config, tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text(
        f"SECRET_KEY={GOOD_KEY}\nAPP_URL=http://from-file.test\n",
        encoding="utf-8",
    )

    settings = reload_config(
        {"APP_URL": "http://from-environment.test"}, dotenv_file=env_file
    )

    assert settings.APP_URL == "http://from-environment.test"

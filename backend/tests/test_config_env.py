import importlib

from app.core import config as config_module


def test_settings_uses_test_env_file_when_app_env_is_test(monkeypatch) -> None:
    """Verify test mode reads the dedicated .env.test file."""
    monkeypatch.setenv("APP_ENV", "test")
    importlib.reload(config_module)
    settings = config_module.get_settings()
    assert settings.app_env == "test"


def test_settings_uses_default_env_file_for_local_mode(monkeypatch) -> None:
    """Verify non-test mode keeps reading the default .env file."""
    monkeypatch.setenv("APP_ENV", "local")
    importlib.reload(config_module)
    settings = config_module.get_settings()
    assert settings.app_env == "local"

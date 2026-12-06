from pathlib import Path

from circuitgen.tui.services.config import CONFIG_DIR_ENV_VAR, ConfigService


def test_whitespace_override_uses_environment_directory(monkeypatch):
    configured = Path.cwd() / "configured-circuitgen-settings"
    monkeypatch.setenv(CONFIG_DIR_ENV_VAR, str(configured))

    assert ConfigService.get_config_dir("   ") == configured.resolve()


def test_empty_override_still_uses_environment_directory(monkeypatch):
    configured = Path.cwd() / "configured-circuitgen-settings"
    monkeypatch.setenv(CONFIG_DIR_ENV_VAR, str(configured))

    assert ConfigService.get_config_dir("") == configured.resolve()

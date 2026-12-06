from types import SimpleNamespace
from unittest.mock import patch

from circuitgen.tui.screens.home import get_ai_status


def test_home_status_falls_back_to_unknown_provider_id():
    config = SimpleNamespace(default_provider="future-provider", explicit_model="model-x")
    with patch("circuitgen.tui.services.config.ConfigService.load", return_value=config), \
         patch(
             "circuitgen.tui.services.credentials.CredentialService.resolve_key",
             return_value=("test-only-key", "environment"),
         ):
        assert get_ai_status() == ("Provider: future-provider", "Model: model-x")

"""Configuration parity (.env.example) and SEC-9 production startup refusal tests."""

from pathlib import Path

import pytest
from pydantic import SecretStr

from app.core.config import ConfigurationError, Settings


def test_env_example_matches_settings_fields() -> None:
    """Every key in .env.example must correspond to a field on Settings (10 §7)."""
    repo_root = Path(__file__).resolve().parents[3]
    env_example = repo_root / ".env.example"
    keys: set[str] = set()
    for line in env_example.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key = stripped.split("=", 1)[0].strip().lower()
        keys.add(key)

    settings_fields = set(Settings.model_fields.keys())
    assert keys == settings_fields


def _valid_prod_settings() -> Settings:
    from cryptography.fernet import Fernet

    return Settings(
        environment="production",
        auth_mode="jwt",
        llm_provider="gemini",
        llm_model="gemini-2.5-flash",
        llm_api_key=SecretStr("real-provider-key-placeholder"),
        llm_key_encryption_secret=SecretStr(Fernet.generate_key().decode("utf-8")),
        jwt_secret_key=SecretStr("a" * 40),
        cors_origins="https://app.intellilearn.local",
        cookie_secure=True,
        api_host="127.0.0.1",
    )


def test_sec9_valid_production_config_passes() -> None:
    """A compliant production configuration passes validate_runtime()."""
    _valid_prod_settings().validate_runtime()


@pytest.mark.parametrize(
    "overrides",
    [
        {"auth_mode": "single_user"},
        {"llm_provider": "fake"},
        {"jwt_secret_key": SecretStr("short")},
        {"jwt_secret_key": SecretStr("CHANGE_ME_ONLY_WHEN_AUTH_MODE_IS_JWT")},
        {"cors_origins": "*"},
        {"cors_origins": "https://app.example.com, *"},
        {"allowed_hosts": "*"},
        {"allowed_hosts": "laptop.tailnet.ts.net, *"},
        {"cookie_secure": False},
        {"api_host": "0.0.0.0"},  # noqa: S104
        {"llm_key_encryption_secret": SecretStr("")},
        {"llm_key_encryption_secret": SecretStr("CHANGE_ME_GENERATE_FERNET_KEY")},
        {"llm_key_encryption_secret": SecretStr("not-a-valid-fernet-key")},
        {"llm_key_encryption_secret": SecretStr("a" * 40)},  # equals jwt_secret_key
    ],
)
def test_sec9_unsafe_production_config_refused(overrides: dict[str, object]) -> None:
    """SEC-9: unsafe production settings must fail closed at startup."""
    cfg = _valid_prod_settings().model_copy(update=overrides)
    with pytest.raises(ConfigurationError):
        cfg.validate_runtime()

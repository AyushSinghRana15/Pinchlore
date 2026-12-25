from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

SECRETS = Path("/run/secrets")


class Settings(BaseSettings):
    """Read from the environment, or from Docker secrets for passwords."""

    model_config = SettingsConfigDict(secrets_dir=SECRETS if SECRETS.is_dir() else None)

    db_host: str = "localhost"
    db_port: int = 5432
    db_name: str = "pinchlore"
    db_owner: str = "postgres"
    db_owner_password: SecretStr = SecretStr("")
    db_app_password: SecretStr = SecretStr("")
    db_relay_password: SecretStr = SecretStr("")
    db_temporal_password: SecretStr = SecretStr("")  # empty where Temporal runs somewhere else, as in tests
    temporal_address: str = "localhost:7233"
    # "scripted" replies are free and offline. "live" uses the AI model.
    ai_mode: Literal["scripted", "live"] = "scripted"
    ai_model: str = "anthropic/claude-haiku-5.5"
    speech_model: str = "openai/whisper-large-v3-turbo"
    # One key per job shows what each costs. An empty one falls back to the main key.
    openrouter_api_key: SecretStr = SecretStr("")
    openrouter_api_key_video: SecretStr = SecretStr("")
    openrouter_api_key_speech: SecretStr = SecretStr("")
    otel_exporter_otlp_endpoint: str = ""  # where measurements go; empty keeps them off
    daily_budget_usd: float = 0.50  # for each family
    # "Continue with Google" appears only when both are set. See docs/deploy.md.
    google_client_id: str = ""
    google_client_secret: SecretStr = SecretStr("")
    google_authorize_url: str = "https://accounts.google.com/o/oauth2/v2/auth"
    google_token_url: str = "https://oauth2.googleapis.com/token"  # noqa: S105
    media_root: str = "/media"
    # Signs notifications. Empty turns them off.
    vapid_private_key: SecretStr = SecretStr("")
    # The address people type. Used to block requests from other sites and to decide on secure cookies.
    public_url: str = "http://localhost:4310"
    agent_name: str = "Pip"

    @property
    def secure(self) -> bool:
        return self.public_url.startswith("https://")


@lru_cache
def settings() -> Settings:
    return Settings()

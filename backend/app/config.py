from functools import lru_cache
from pathlib import Path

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
    # The address people type. Used to block requests from other sites and to decide on secure cookies.
    public_url: str = "http://localhost:4310"
    agent_name: str = "Pip"

    @property
    def secure(self) -> bool:
        return self.public_url.startswith("https://")


@lru_cache
def settings() -> Settings:
    return Settings()

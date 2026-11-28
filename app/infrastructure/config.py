from functools import lru_cache

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    database_url: SecretStr
    jwt_secret: SecretStr = Field(min_length=32)
    environment: str = "development"
    token_minutes: int = Field(default=30, ge=1, le=1440)
    pool_size: int = Field(default=5, ge=1)
    pool_overflow: int = Field(default=5, ge=0)
    pool_timeout: float = Field(default=5, gt=0)
    mock_latency_ms: int = Field(default=50, ge=0, le=10000)
    payment_timeout_ms: int = Field(default=2000, ge=1, le=10000)
    reservation_minutes: int = Field(default=15, ge=1)

    @model_validator(mode="after")
    def validate_database(self):
        if not self.database_url.get_secret_value().startswith("postgresql+psycopg://"):
            raise ValueError("Este projeto exige PostgreSQL com psycopg.")
        return self


@lru_cache
def settings():
    return Settings()

from functools import lru_cache

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = "postgresql+psycopg://attendance:change-me@localhost:5432/attendance"
    jwt_secret: SecretStr
    jwt_expire_minutes: int = Field(default=60, gt=0)
    cors_origins: str = "http://localhost:5173,https://broadband-backwater-twice.ngrok-free.dev"
    face_encryption_key: SecretStr | None = None
    face_match_threshold: float = Field(default=0.48, ge=0, le=1)
    face_model_name: str = "buffalo_l"
    face_model_root: str = "~/.insightface"
    bootstrap_manager_email: str | None = None
    bootstrap_manager_password: SecretStr | None = None
    bootstrap_manager_name: str = "HR Manager"

    @field_validator("database_url")
    @classmethod
    def normalize_database_url(cls, value: str) -> str:
        if value.startswith("postgres://"):
            return "postgresql+psycopg://" + value[len("postgres://"):]
        if value.startswith("postgresql://"):
            return "postgresql+psycopg://" + value[len("postgresql://"):]
        return value

    @field_validator("jwt_secret")
    @classmethod
    def validate_jwt_secret(cls, value: SecretStr) -> SecretStr:
        if len(value.get_secret_value()) < 32:
            raise ValueError("JWT_SECRET must be at least 32 characters")
        return value

    @property
    def allowed_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()

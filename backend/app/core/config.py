from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url


class Settings(BaseSettings):
    database_url: str = "postgresql+psycopg://jobshield:change-this-local-password@localhost:5432/jobshield"
    jwt_secret_key: str = Field(min_length=32)
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 60
    cors_origins: str = "http://localhost:5173"
    upload_dir: str = "../uploads"
    max_upload_mb: int = 10
    tesseract_cmd: str | None = None
    llm_provider: str = "none"
    llm_model: str = "gpt-4o-mini"
    gemini_model: str = "gemini-3.1-flash-lite"
    openai_api_key: str | None = None
    gemini_api_key: str | None = None
    tavily_api_key: str | None = None
    investigation_timeout_seconds: int = 90
    investigation_requests_per_minute: int = 5
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @field_validator("database_url", mode="before")
    @classmethod
    def normalize_postgres_driver(cls, value: str) -> str:
        url = make_url(value)
        backend = url.drivername.split("+", 1)[0]
        if backend not in {"postgres", "postgresql"}:
            return value
        query = dict(url.query)
        if (url.host or "").lower().endswith(".neon.tech"):
            query.setdefault("sslmode", "require")
        return url.set(drivername="postgresql+psycopg", query=query).render_as_string(hide_password=False)

    @field_validator("cors_origins")
    @classmethod
    def reject_wildcard_origins(cls, value: str) -> str:
        origins = [origin.strip() for origin in value.split(",") if origin.strip()]
        if not origins or "*" in origins:
            raise ValueError("CORS_ORIGINS must contain explicit trusted origins; wildcard CORS is not allowed")
        return value

    @property
    def origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


settings = Settings()

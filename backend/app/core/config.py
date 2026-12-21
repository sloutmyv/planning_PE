"""Configuration de l'application Planning PE."""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    APP_ENV: str = "development"
    DEBUG: bool = False
    DATABASE_URL: str = "postgresql+asyncpg://planning:planning@db:5432/planning_pe"
    REDIS_URL: str = "redis://redis:6379/0"
    DB_POOL_SIZE: int = 5
    DB_MAX_OVERFLOW: int = 45
    DB_POOL_TIMEOUT: int = 30
    DB_POOL_RECYCLE: int = 3600
    CORS_ORIGINS: list[str] = ["http://localhost:5173", "http://localhost:8080"]

    @property
    def async_database_url(self) -> str:
        """Normalise l'URL PostgreSQL vers le driver asyncpg."""
        url = self.DATABASE_URL
        if url.startswith("postgres://"):
            return url.replace("postgres://", "postgresql+asyncpg://", 1)
        if url.startswith("postgresql://"):
            return url.replace("postgresql://", "postgresql+asyncpg://", 1)
        return url


def get_settings() -> Settings:
    return Settings()


settings = get_settings()

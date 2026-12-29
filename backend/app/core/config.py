"""Configuration de l'application Planning PE."""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    APP_ENV: str = "development"
    DEBUG: bool = False
    SEUIL_HEBDO_HS_HEURES: float = 39.0
    DATABASE_URL: str = "postgresql+asyncpg://planning:planning@db:5432/planning_pe"
    REDIS_URL: str = "redis://redis:6379/0"
    DB_POOL_SIZE: int = 5
    DB_MAX_OVERFLOW: int = 45
    DB_POOL_TIMEOUT: int = 30
    DB_POOL_RECYCLE: int = 3600
    CORS_ORIGINS: list[str] = ["http://localhost:5173", "http://localhost:8080"]

    SECRET_KEY: str = "dev-secret-key-change-in-production-min-32-chars"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    REFRESH_TOKEN_REMEMBER_ME_DAYS: int = 30
    COOKIE_SECURE: bool | None = None

    LDAP_SERVER: str = ""
    LDAP_BASE_DN: str = ""
    LDAP_BIND_DN: str = ""
    LDAP_BIND_PASSWORD: str = ""
    LDAP_USER_ATTR: str = "sAMAccountName"
    LDAP_USE_SSL: bool = True
    LDAP_VERIFY_TLS: bool = True
    LDAP_TIMEOUT: int = 10

    TRANSPORT_SCHEDULER_ENABLED: bool = True
    TRANSPORT_SCHEDULER_POLL_SECONDS: int = 60

    @property
    def cookie_secure(self) -> bool:
        """Retourne True si les cookies doivent être marqués Secure."""
        if self.COOKIE_SECURE is not None:
            return self.COOKIE_SECURE
        return self.APP_ENV == "production"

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

"""Configuration Planning PE."""
from functools import lru_cache
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # App
    APP_NAME: str = "PlanningPE"
    APP_ENV: str = "development"
    APP_SECRET_KEY: str = "change-me"
    APP_URL: str = "http://localhost"
    APP_TIMEZONE: str = "Pacific/Noumea"
    APP_LOCALE: str = "fr"

    # Database
    DATABASE_URL: str = "postgresql+asyncpg://planning:change-me@localhost:5432/planning_pe"

    # Redis
    REDIS_URL: str = "redis://localhost:6379/0"

    # LDAP
    LDAP_ENABLED: bool = False
    LDAP_SERVER: str = ""
    LDAP_PORT: int = 636
    LDAP_USE_SSL: bool = True
    LDAP_BIND_DN: str = ""
    LDAP_BIND_PASSWORD: str = ""
    LDAP_BASE_DN: str = ""
    LDAP_USER_FILTER: str = "(sAMAccountName={matricule})"
    LDAP_ATTR_MATRICULE: str = "sAMAccountName"
    LDAP_ATTR_NOM: str = "sn"
    LDAP_ATTR_PRENOM: str = "givenName"
    LDAP_ATTR_EMAIL: str = "mail"
    LDAP_ATTR_DEPARTEMENT: str = "department"

    # SMTP
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USE_TLS: bool = True
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM: str = ""

    # Security
    JWT_ACCESS_EXPIRE_MINUTES: int = 15
    JWT_REFRESH_EXPIRE_DAYS: int = 7
    CORS_ORIGINS: List[str] = ["http://localhost:5173"]
    RATE_LIMIT_PER_MINUTE: int = 100

    # Business rules
    PLANNING_MODIFY_DEADLINE_HOURS: int = 24
    REST_MIN_HOURS: int = 11
    MAX_HOURS_PER_WEEK: int = 48
    NIGHT_START: str = "21:00"
    NIGHT_END: str = "06:00"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()

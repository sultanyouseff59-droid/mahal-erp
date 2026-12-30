import re

from pydantic import AliasChoices, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_SECRET = "dev-only-change-me"
DEFAULT_ADMIN_PASSWORD = "ChangeMe123!"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "MAM ERP"
    # نشاط البرنامج على مستوى البناء (بيجي من activity.txt جنب البرنامج). بيُستخدم بس لما
    # قاعدة البيانات مايكونش فيها نشاط متسجل — يعني تنصيب جديد. قاعدة فيها نشاط بتفضل زي ما هي.
    activity: str = Field(default="", validation_alias=AliasChoices("MAHAL_ACTIVITY", "ACTIVITY"))
    environment: str = "development"  # development | test | production
    database_url: str = "postgresql+psycopg://mam:mam@localhost:5432/mam_erp"
    secret_key: str = DEFAULT_SECRET
    access_token_minutes: int = 480
    remember_token_days: int = 30      # opt-in "remember me" sessions: bounded, never unlimited
    max_failed_logins: int = 5
    lockout_minutes: int = 15
    default_currency: str = "EGP"
    seed_default_brands: bool = False  # True only for the original Baron/Otto install and the test-suite
    cors_origins: str = "http://localhost:5173"  # comma-separated

    first_admin_username: str = "admin"
    first_admin_email: str = "admin@example.com"
    first_admin_password: str = DEFAULT_ADMIN_PASSWORD

    @field_validator("default_currency")
    @classmethod
    def _currency(cls, v: str) -> str:
        v = v.strip().upper()
        if not re.fullmatch(r"[A-Z]{3}", v):
            raise ValueError("DEFAULT_CURRENCY must be a 3-letter ISO 4217 code, e.g. EGP")
        return v

    @property
    def is_production(self) -> bool:
        return self.environment.lower() == "production"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    def validate_for_production(self) -> None:
        if self.is_production and (self.secret_key == DEFAULT_SECRET or len(self.secret_key) < 32):
            raise RuntimeError("In production SECRET_KEY must be set to a random value of 32+ characters")


settings = Settings()

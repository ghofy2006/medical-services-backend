from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Medical Services API"
    environment: str = "development"
    api_v1_prefix: str = "/api/v1"
    database_url: str
    jwt_secret: str = "CHANGE_ME_IN_ENV"
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 30
    cors_origins: str = "http://localhost:3000,http://localhost:5173"
    mfa_encryption_key: str = ""
    sendgrid_api_key: str = ""
    sendgrid_from_email: str = ""
    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_from_number: str = ""
    appointment_reminder_hours: int = 24
    privacy_policy_version: str = "1.0"

    @model_validator(mode="after")
    def validate_production_settings(self):
        if self.environment.strip().lower() in {"production", "prod"}:
            if self.jwt_secret == "CHANGE_ME_IN_ENV" or "REPLACE_WITH" in self.jwt_secret or len(self.jwt_secret) < 32:
                raise ValueError("JWT_SECRET must be a unique secret of at least 32 characters in production")
            if "localhost" in self.database_url or "127.0.0.1" in self.database_url:
                raise ValueError("DATABASE_URL must use production database credentials and host")
            if not self.mfa_encryption_key or len(self.mfa_encryption_key) < 32 or "REPLACE_WITH" in self.mfa_encryption_key:
                raise ValueError("MFA_ENCRYPTION_KEY must be a dedicated secret of at least 32 characters in production")
            if "*" in self.cors_origin_list:
                raise ValueError("CORS_ORIGINS cannot contain '*' in production")
        if self.access_token_minutes < 1:
            raise ValueError("ACCESS_TOKEN_MINUTES must be at least 1")
        if self.appointment_reminder_hours < 1:
            raise ValueError("APPOINTMENT_REMINDER_HOURS must be at least 1")
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [x.strip() for x in self.cors_origins.split(",") if x.strip()]


settings = Settings()

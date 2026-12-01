"""Environment-backed application settings. Secrets are never embedded in source files."""
from pathlib import Path
import hashlib
import hmac
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]

class Settings(BaseSettings):
    DATABASE_URL: str = "postgresql+asyncpg://optifreight:change_me@localhost:5432/optifreight"
    MIGRATION_DATABASE_URL: str = ""
    JWT_SECRET_KEY: str = Field(default="", min_length=0)
    JWT_SECRET: str = ""
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    MFA_ENCRYPTION_KEY: str = ""
    OTP_TTL_SECONDS: int = Field(default=300, ge=300, le=300)
    OTP_RESEND_COOLDOWN_SECONDS: int = Field(default=60, ge=1)
    OTP_MAX_ATTEMPTS: int = Field(default=5, ge=1)
    OTP_MAX_SENDS_PER_WINDOW: int = Field(default=3, ge=1)
    OTP_RATE_WINDOW_SECONDS: int = Field(default=900, ge=1)
    OTP_HMAC_SECRET: str = ""
    OSRM_URL: str = "http://localhost:5000"
    OSRM_FALLBACK_URL: str = ""
    OSRM_ALLOW_EXTERNAL_FALLBACK: bool = False
    OSRM_TIMEOUT_SECONDS: float = 8.0
    OSRM_MAX_SNAP_DISTANCE_KM: float = 1.0
    # Set true only when OSRM_URL serves a reviewed heavy-goods-vehicle profile.
    # Public/demo car routers must never be treated as truck-route verification.
    OSRM_TRUCK_PROFILE_CONFIRMED: bool = False
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"
    APP_ENV: str = "development"
    REGULATORY_TRUSTED_SOURCES: str = ""
    # Optional commercial integrations. Keys alone are not sufficient unless the
    # provider implements the documented adapter contract in services/integrations.
    EWAYBILL_API_BASE_URL: str = ""
    EWAYBILL_API_KEY: str = ""
    EWAYBILL_CLIENT_ID: str = ""
    EWAYBILL_CLIENT_SECRET: str = ""
    EWAYBILL_GSTIN: str = ""
    IDENTITY_VERIFICATION_API_BASE_URL: str = ""
    IDENTITY_VERIFICATION_API_KEY: str = ""
    IDENTITY_VERIFICATION_PROVIDER: str = ""
    GOOGLE_MAPS_EMBED_KEY: str = ""
    GEOCODING_PROVIDER: str = ""
    GEOCODING_API_URL: str = ""
    GEOCODING_API_KEY: str = ""
    DOCUMENT_STORAGE_DIR: str = "backend/uploads"
    MAX_DOCUMENT_UPLOAD_MB: int = 12
    DRIVER_REST_MISSED_AFTER_HOURS: int = 24
    DRIVER_AUTO_BLACKLIST: bool = True
    PLATFORM_OWNER_EMAIL: str = ""
    PLATFORM_OWNER_PASSWORD: str = ""
    SMS_PROVIDER: str = ""
    SMS_API_BASE_URL: str = ""
    SMS_API_KEY: str = ""
    SMS_SENDER_ID: str = ""
    SMS_TWILIO_ACCOUNT_SID: str = ""
    SMS_TWILIO_AUTH_TOKEN: str = ""
    SMS_TWILIO_MESSAGING_SERVICE_SID: str = ""
    TEXTBEE_API_KEY: str = ""
    TEXTBEE_BASE_URL: str = "https://api.textbee.dev/api/v1"
    TEXTBEE_DEVICE_ID: str = ""
    BAN_SMS_ENABLED: bool = False
    IDENTITY_FINGERPRINT_SECRET: str = ""

    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=True,
    )

    @property
    def platform_owner_email_list(self) -> list[str]:
        email = self.PLATFORM_OWNER_EMAIL.strip().lower()
        return [email] if email else []

    @property
    def effective_jwt_secret(self) -> str:
        return self.JWT_SECRET_KEY or self.JWT_SECRET

    @property
    def effective_sms_provider(self) -> str:
        """Active SMS provider.

        An explicit SMS_PROVIDER always wins. When it is blank, a TextBee API key is enough
        to select TextBee, so the only value a developer has to add to .env is TEXTBEE_API_KEY.
        """
        explicit = self.SMS_PROVIDER.strip().lower()
        if explicit:
            return explicit
        if self.TEXTBEE_API_KEY.strip():
            return "textbee"
        return ""

    @property
    def effective_otp_hmac_secret(self) -> str:
        """Secret used to bind OTP verifiers.

        Uses OTP_HMAC_SECRET when set. Otherwise a dedicated 64-character key is derived from the
        server JWT secret with a fixed domain-separation label, so it is never equal to the JWT
        secret itself and OTP verification works without any extra configuration. Returns an empty
        string when nothing is available to derive from.
        """
        explicit = self.OTP_HMAC_SECRET.strip()
        if explicit:
            return explicit
        base = self.effective_jwt_secret
        if len(base) < 32:
            return ""
        return hmac.new(
            base.encode("utf-8"), b"optifreight/otp-hmac/v1", hashlib.sha256
        ).hexdigest()

    @property
    def cors_origin_list(self) -> list[str]:
        return [x.strip() for x in self.CORS_ORIGINS.split(",") if x.strip()]

settings = Settings()

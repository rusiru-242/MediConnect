from pathlib import Path
from typing import Optional
import os
from dotenv import load_dotenv
from pydantic import BaseModel, Field

BASE_DIR = Path(__file__).resolve().parent.parent.parent
ENV_FILE = BASE_DIR / ".env"

load_dotenv(dotenv_path=ENV_FILE)


class Settings(BaseModel):
    """Application configuration loaded from environment variables."""

    APP_NAME: str = "MediConnect"
    MONGODB_URI: Optional[str] = Field(
        default_factory=lambda: (os.getenv("MONGODB_URI") or "").strip() or None
    )
    DATABASE_NAME: str = Field(
        default_factory=lambda: (os.getenv("DATABASE_NAME") or "mediconnect").strip() or "mediconnect"
    )
    JWT_SECRET: Optional[str] = Field(
        default_factory=lambda: (os.getenv("JWT_SECRET") or os.getenv("JWT_SECRET_KEY") or "").strip() or None
    )
    JWT_ALGORITHM: str = Field(
        default_factory=lambda: (os.getenv("JWT_ALGORITHM") or "HS256").strip() or "HS256"
    )
    # Phase 05: 15-minute default (was 60). Suspension, logout and doctor revocation are also enforced per request.
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(
        default_factory=lambda: int((os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES") or "15").strip())
    )
    JWT_ISSUER: str = Field(
        default_factory=lambda: (os.getenv("JWT_ISSUER") or "mediconnect-api").strip() or "mediconnect-api"
    )
    JWT_AUDIENCE: str = Field(
        default_factory=lambda: (os.getenv("JWT_AUDIENCE") or "mediconnect-clients").strip() or "mediconnect-clients"
    )
    # Development may only use a remote database when this is set deliberately (P4-B5).
    ALLOW_REMOTE_DATABASE: bool = Field(
        default_factory=lambda: (os.getenv("ALLOW_REMOTE_DATABASE") or "").strip().lower() in {"1", "true", "yes", "on"}
    )
    # Application-level encryption of uploaded documents (B8): comma-separated "keyId:base64-32-byte-key" entries,
    # newest first. Never committed; see docs/uat/phase-05/PHASE_05_SECURITY_AND_PRIVACY_REPORT.md.
    DOCUMENT_ENCRYPTION_KEYS: Optional[str] = Field(
        default_factory=lambda: (os.getenv("DOCUMENT_ENCRYPTION_KEYS") or "").strip() or None
    )
    # Days a saved AI conversation is kept after its last message; 0 keeps it until the patient deletes it.
    CONVERSATION_RETENTION_DAYS: int = Field(
        default_factory=lambda: int((os.getenv("CONVERSATION_RETENTION_DAYS") or "0").strip())
    )
    # Daily cap on external AI provider calls per process-wide counter in MongoDB (0 = provider calls disabled).
    AI_DAILY_REQUEST_LIMIT: int = Field(
        default_factory=lambda: int((os.getenv("AI_DAILY_REQUEST_LIMIT") or "2000").strip())
    )
    REFRESH_TOKEN_EXPIRE_DAYS: int = Field(
        default_factory=lambda: int((os.getenv("REFRESH_TOKEN_EXPIRE_DAYS") or "7").strip())
    )
    SMTP_HOST: Optional[str] = Field(
        default_factory=lambda: (os.getenv("SMTP_HOST") or "").strip() or None
    )
    SMTP_PORT: int = Field(
        default_factory=lambda: int((os.getenv("SMTP_PORT") or "587").strip())
    )
    SMTP_USERNAME: Optional[str] = Field(
        default_factory=lambda: (os.getenv("SMTP_USERNAME") or "").strip() or None
    )
    SMTP_PASSWORD: Optional[str] = Field(
        default_factory=lambda: (os.getenv("SMTP_PASSWORD") or "").strip() or None
    )
    SMTP_FROM_EMAIL: Optional[str] = Field(
        default_factory=lambda: (os.getenv("SMTP_FROM_EMAIL") or "").strip() or None
    )
    SMTP_FROM_NAME: str = Field(
        default_factory=lambda: (os.getenv("SMTP_FROM_NAME") or "MediConnect").strip() or "MediConnect"
    )
    GOOGLE_CLIENT_ID: Optional[str] = Field(
        default_factory=lambda: (os.getenv("GOOGLE_CLIENT_ID") or "").strip() or None
    )
    STRIPE_SECRET_KEY: Optional[str] = Field(
        default_factory=lambda: (os.getenv("STRIPE_SECRET_KEY") or "").strip() or None
    )
    STRIPE_WEBHOOK_SECRET: Optional[str] = Field(
        default_factory=lambda: (os.getenv("STRIPE_WEBHOOK_SECRET") or "").strip() or None
    )
    STRIPE_CURRENCY: str = Field(
        default_factory=lambda: (os.getenv("STRIPE_CURRENCY") or "lkr").strip().lower() or "lkr"
    )
    STRIPE_PUBLISHABLE_KEY: Optional[str] = Field(
        default_factory=lambda: (os.getenv("STRIPE_PUBLISHABLE_KEY") or "").strip() or None
    )
    FIREBASE_CREDENTIALS_PATH: Optional[str] = Field(
        default_factory=lambda: (os.getenv("FIREBASE_CREDENTIALS_PATH") or "").strip() or None
    )
    FIREBASE_SERVICE_ACCOUNT_JSON: Optional[str] = Field(
        default_factory=lambda: (os.getenv("FIREBASE_SERVICE_ACCOUNT_JSON") or "").strip() or None
    )
    REMINDER_CHECK_INTERVAL_SECONDS: int = Field(
        default_factory=lambda: int((os.getenv("REMINDER_CHECK_INTERVAL_SECONDS") or "60").strip())
    )
    # A05 (Agent 25): slot-hoarding review signal. Provisional engineering defaults, not calibrated on real
    # fraud data: an account that occupied at least FRAUD_SLOT_HOARDING_MIN_SLOTS distinct appointment slots with
    # unpaid reservations that expired, were released, or are still held, within the window, is flagged for review.
    FRAUD_SLOT_HOARDING_WINDOW_HOURS: int = Field(
        default_factory=lambda: int((os.getenv("FRAUD_SLOT_HOARDING_WINDOW_HOURS") or "24").strip())
    )
    FRAUD_SLOT_HOARDING_MIN_SLOTS: int = Field(
        default_factory=lambda: int((os.getenv("FRAUD_SLOT_HOARDING_MIN_SLOTS") or "4").strip())
    )
    # How often the background worker re-evaluates recently active accounts (0 turns the sweep off).
    FRAUD_SWEEP_INTERVAL_SECONDS: int = Field(
        default_factory=lambda: int((os.getenv("FRAUD_SWEEP_INTERVAL_SECONDS") or "300").strip())
    )
    # R02: profile pictures. Incoming uploads are capped in bytes and in decoded pixels (decompression-bomb guard);
    # stored avatars are re-encoded squares of PROFILE_IMAGE_OUTPUT_SIZE pixels.
    PROFILE_IMAGE_MAX_BYTES: int = Field(
        default_factory=lambda: int((os.getenv("PROFILE_IMAGE_MAX_BYTES") or str(5 * 1024 * 1024)).strip())
    )
    PROFILE_IMAGE_MAX_PIXELS: int = Field(
        default_factory=lambda: int((os.getenv("PROFILE_IMAGE_MAX_PIXELS") or "40000000").strip())
    )
    PROFILE_IMAGE_MAX_DIMENSION: int = Field(
        default_factory=lambda: int((os.getenv("PROFILE_IMAGE_MAX_DIMENSION") or "8000").strip())
    )
    PROFILE_IMAGE_OUTPUT_SIZE: int = Field(
        default_factory=lambda: int((os.getenv("PROFILE_IMAGE_OUTPUT_SIZE") or "512").strip())
    )
    PROFILE_IMAGE_UPLOADS_PER_HOUR: int = Field(
        default_factory=lambda: int((os.getenv("PROFILE_IMAGE_UPLOADS_PER_HOUR") or "20").strip())
    )
    GEMINI_API_KEY: Optional[str] = Field(
        default_factory=lambda: (os.getenv("GEMINI_API_KEY") or "").strip() or None
    )
    # A01: pinned current stable ids (checked 2026-11-26; see provider_gateway MODEL lifecycle notes). Retired Gemini
    # ids in an old .env are remapped and reported; OpenAI ids with a shutdown date are reported in provider status.
    GEMINI_MODEL: str = Field(
        default_factory=lambda: (os.getenv("GEMINI_MODEL") or "gemini-3.8-flash").strip() or "gemini-3.8-flash"
    )
    OPENAI_API_KEY: Optional[str] = Field(
        default_factory=lambda: (os.getenv("OPENAI_API_KEY") or "").strip() or None
    )
    OPENAI_MODEL: str = Field(
        default_factory=lambda: (os.getenv("OPENAI_MODEL") or "gpt-6-luna").strip() or "gpt-6-luna"
    )
    # Optional separate model for image input; empty means "use the text model" (both defaults accept images).
    GEMINI_VISION_MODEL: str = Field(default_factory=lambda: (os.getenv("GEMINI_VISION_MODEL") or "").strip())
    OPENAI_VISION_MODEL: str = Field(default_factory=lambda: (os.getenv("OPENAI_VISION_MODEL") or "").strip())
    # Provider order (A01): the primary is tried first and the secondary only after the primary failed or is not
    # usable. "none" disables a slot. Providers without a key are skipped.
    AI_PRIMARY_PROVIDER: str = Field(
        default_factory=lambda: (os.getenv("AI_PRIMARY_PROVIDER") or "gemini").strip().lower()
    )
    AI_SECONDARY_PROVIDER: str = Field(
        default_factory=lambda: (os.getenv("AI_SECONDARY_PROVIDER") or "openai").strip().lower()
    )
    AI_TIMEOUT_SECONDS: int = Field(
        default_factory=lambda: int((os.getenv("AI_TIMEOUT_SECONDS") or "5").strip())
    )
    AI_VISION_TIMEOUT_SECONDS: int = Field(
        default_factory=lambda: int((os.getenv("AI_VISION_TIMEOUT_SECONDS") or "25").strip())
    )
    AI_MAX_RECOMMENDATIONS: int = Field(
        default_factory=lambda: int((os.getenv("AI_MAX_RECOMMENDATIONS") or "10").strip())
    )
    # Medicine label photos are sent to the configured external Vision provider only when enabled.
    # Production deployments must confirm a privacy-compliant data processing agreement first.
    AI_EXTERNAL_IMAGE_ANALYSIS_ENABLED: bool = Field(
        default_factory=lambda: (os.getenv("AI_EXTERNAL_IMAGE_ANALYSIS_ENABLED") or "true").strip().lower()
        in {"1", "true", "yes", "on"}
    )
    ENVIRONMENT: str = Field(
        default_factory=lambda: (os.getenv("ENVIRONMENT") or "development").strip().lower()
    )
    ALLOWED_ORIGINS: str = Field(
        default_factory=lambda: (os.getenv("ALLOWED_ORIGINS") or "*").strip()
    )
    # Which address identifies callers for rate limits; no proxy header is trusted by default (app/utils/client_ip.py).
    CLIENT_IP_SOURCE: str = Field(
        default_factory=lambda: (os.getenv("CLIENT_IP_SOURCE") or "peer").strip().lower()
    )
    SECURE_HEADERS_ENABLED: bool = Field(
        default_factory=lambda: (os.getenv("SECURE_HEADERS_ENABLED") or "true").strip().lower() in ("true", "1", "yes")
    )
    # Empty by default: approval e-mails contain no web link unless the owner configures a real address.
    DOCTOR_PORTAL_URL: str = Field(
        default_factory=lambda: (os.getenv("DOCTOR_PORTAL_URL") or "").strip()
    )


settings = Settings()

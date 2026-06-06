"""
Configuration management using Pydantic Settings
"""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        case_sensitive=True,
        extra="ignore",
    )

    # MongoDB — sole persistence for patients, calls, workflows, doctors, notifications, embeddings.
    MONGODB_URI: str = "mongodb://localhost:27017"
    MONGODB_DB_NAME: str = "tether"

    # Vapi
    VAPI_API_KEY: str = ""
    # Vapi dashboard Phone Number id (UUID) used as `phoneNumberId` on POST /call.
    # Vapi-provisioned numbers have a low daily outbound cap; import a Twilio number in
    # Vapi (Dashboard → Phone Numbers) and put that number's id here for production volume.
    VAPI_PHONE_NUMBER_ID: str = ""
    # When set, outbound calls use this dashboard assistant (voice, model, etc.) and
    # only patient-specific fields are sent as assistantOverrides. When empty, the API
    # sends a full transient assistant (built-in voice / model — ignores dashboard edits).
    VAPI_ASSISTANT_ID: str = ""

    # Speech/STT language for outbound calls: ISO-ish code for Deepgram (e.g. en, es).
    # Default "en" avoids Spanish/other from patient.chart language surprising callers.
    # Set to "auto" to use each patient's `language` field instead.
    VAPI_CALL_LANGUAGE: str = "en"

    # Fireworks.ai
    FIREWORKS_API_KEY: str = ""
    FIREWORKS_MODEL: str = "accounts/fireworks/models/llama-v3p1-70b-instruct"

    # Voyage AI
    VOYAGE_API_KEY: str = ""

    # Webhook
    WEBHOOK_SECRET: str = ""

    # Public https origin for this API (no trailing slash), e.g. https://abc.ngrok-free.app
    # Required for Vapi to POST call events to /api/webhooks/vapi. Localhost is never reachable
    # from Vapi's servers — use ngrok, Cloudflare Tunnel, or a deployed URL.
    PUBLIC_BASE_URL: str = ""

    # Server
    BACKEND_HOST: str = "0.0.0.0"
    BACKEND_PORT: int = 8000
    CORS_ORIGINS: str = "http://localhost:3000"

    # When set, all list/dashboard APIs use this doctor_id; otherwise the first
    # doctor (or first patient's doctor_id) in MongoDB is used.
    DEFAULT_DOCTOR_ID: str = ""

    # Calendar boundaries (today, week stats) and seed script slot times use this
    # IANA zone. Instants in Mongo remain naive UTC.
    APP_TIMEZONE: str = "America/New_York"

    # When True, POST /api/schedules does not create a workflow (no persistence, no future call).
    MOCK_SCHEDULE_CREATE: bool = True


settings = Settings()


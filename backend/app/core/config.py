from functools import lru_cache
from typing import Annotated, Literal

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings, read from environment variables (and `.env` when present)."""

    model_config = SettingsConfigDict(env_file=(".env", "../.env"), extra="ignore")

    app_name: str = "SportMate API"
    app_env: str = "local"
    log_level: str = "INFO"
    api_v1_prefix: str = "/api/v1"

    database_url: str = "postgresql+asyncpg://sportmate:sportmate@localhost:5432/sportmate"
    redis_url: str = "redis://localhost:6379/0"

    # Comma-separated in the environment: "http://a,http://b"
    cors_origins: Annotated[list[str], NoDecode] = ["http://localhost:5173"]
    jwt_secret: str = "change-me"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60 * 24

    # How seats are reserved; see app/domain/capacity.py and docs/concurrency.md.
    # "naive" overbooks on purpose and is only accepted on a developer machine or CI.
    capacity_guard: Literal["naive", "pessimistic_lock", "conditional_update", "redis_counter"] = (
        "conditional_update"
    )

    # Applications a user may send per hour, and to one game per day (docs/abuse.md).
    # 0 turns a limit off, for load tests that apply from a few accounts many times.
    join_limit_per_hour: int = 10
    join_limit_per_game_per_day: int = 4
    # Reports (docs/reports.md). Unrelated players whose open reports within the window
    # put an account on hold until an admin looks at it; 0 turns the hold off.
    report_hold_reporters: int = 5
    report_hold_window_days: int = 30
    # Reports one player may send in 24 hours, to anyone. 0 turns the limit off.
    report_limit_per_day: int = 10

    # Connections each API process may open to PostgreSQL (pool + overflow).
    db_pool_size: int = 5
    db_max_overflow: int = 10

    # How often the background worker looks for due jobs (app/worker.py).
    worker_interval_seconds: float = 60
    # How often the worker pushes queued notifications out. Short, because a seat
    # offer close to the start is only open for a few minutes.
    notification_interval_seconds: float = 2

    # Web Push (docs/notifications.md). Without all three, notifications reach open
    # connections and the inbox only. Generate keys with `python -m scripts.vapid_keys`.
    vapid_public_key: str | None = None
    vapid_private_key: str | None = None
    # How a push service can reach the operator: "mailto:..." or an https URL.
    vapid_subject: str | None = None

    # Sign up / log in with LINE and Google (docs/auth.md). A provider is offered only
    # when both of its values are set. The provider sends the browser back to
    # `{web_base_url}/auth/callback/{provider}`, which must be registered in its console.
    web_base_url: str = "http://localhost:5173"
    google_client_id: str | None = None
    google_client_secret: str | None = None
    line_channel_id: str | None = None
    line_channel_secret: str | None = None

    # Profile pictures (docs/media.md). "local" writes files under media_dir and the API
    # serves them at /media, for a developer machine and tests. "s3" puts them in the
    # media bucket, which CloudFront serves at /media/* on the app's own origin.
    media_storage: Literal["local", "s3"] = "local"
    media_dir: str = "var/media"
    media_bucket: str | None = None
    aws_region: str | None = None  # AWS_REGION, written to .env by the app server
    # Prefix of the URLs saved in the database. Relative, so it works behind the Vite
    # proxy and CloudFront alike.
    media_base_url: str = "/media"
    # Uploads a user may make per hour (avatar and photos together). 0 turns it off.
    upload_limit_per_hour: int = 20

    # Password logins (docs/auth.md): attempts per client IP and per email in a
    # 15-minute window, successful ones included. 0 turns a limit off.
    login_limit_per_ip: int = 30
    login_limit_per_email: int = 10
    login_limit_window_seconds: int = 15 * 60
    # Proxies in front of the API that each append the address they saw to
    # X-Forwarded-For: 1 behind CloudFront. The client IP (for rate limits) is the entry
    # that many places from the right; entries further left are what the client sent
    # and can be anything. 0: the address of the TCP connection, as on a developer machine.
    forwarded_proxy_hops: int = 0
    # Shared secret CloudFront sends in X-Origin-Verify on every request to the API
    # (infra/terraform/frontend.tf). Set: requests without it are refused with 403, so
    # the server cannot be reached around CloudFront, even from another CloudFront
    # distribution (the security group admits all of them). Empty: not checked.
    origin_verify_secret: str = ""

    # Phone verification by SMS through Firebase Authentication
    # (docs/phone-verification.md). Unset: nobody is asked to verify, as on a developer
    # machine without a Firebase project.
    firebase_project_id: str | None = None
    # Key for the HMAC of phone numbers and LINE ids that outlive deleted accounts.
    # Changing it makes every kept key unrecognisable, so set it once and keep it.
    account_key_secret: str = "change-me-account-keys"

    @property
    def phone_verification_enabled(self) -> bool:
        return bool(self.firebase_project_id)

    def oauth_redirect_uri(self, provider: str) -> str:
        return f"{self.web_base_url.rstrip('/')}/auth/callback/{provider}"

    @property
    def web_push_enabled(self) -> bool:
        return bool(self.vapid_public_key and self.vapid_private_key and self.vapid_subject)

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @model_validator(mode="after")
    def _require_real_secret_outside_local(self) -> "Settings":
        # The placeholder secret would let anyone forge tokens; refuse to start with it
        # anywhere except a developer machine or CI.
        if self.app_env not in {"local", "test"} and (
            self.jwt_secret == "change-me" or len(self.jwt_secret) < 32
        ):
            raise ValueError(
                "JWT_SECRET must be set to at least 32 characters when APP_ENV is not local or test"
            )
        if self.capacity_guard == "naive" and self.app_env not in {"local", "test"}:
            raise ValueError("CAPACITY_GUARD=naive overbooks games; use it only for local tests")
        if self.media_storage == "s3" and not self.media_bucket:
            raise ValueError("MEDIA_BUCKET must be set when MEDIA_STORAGE is s3")
        if self.app_env not in {"local", "test"} and (
            self.account_key_secret == "change-me-account-keys" or len(self.account_key_secret) < 32
        ):
            raise ValueError(
                "ACCOUNT_KEY_SECRET must be set to at least 32 characters"
                " when APP_ENV is not local or test"
            )
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()

"""All configuration from environment variables, read once."""

import os
from dataclasses import dataclass, field


def _env(name: str, default: str) -> str:
    return os.environ.get(name, default)


@dataclass(frozen=True)
class Settings:
    database_url: str = field(default_factory=lambda: _env("DATABASE_URL", "postgresql://propdata:propdata@localhost:5432/propdata"))
    redis_url: str = field(default_factory=lambda: _env("REDIS_URL", "redis://localhost:6379/0"))
    s3_endpoint: str = field(default_factory=lambda: _env("S3_ENDPOINT", "http://localhost:9000"))
    s3_public_endpoint: str = field(default_factory=lambda: _env("S3_PUBLIC_ENDPOINT", _env("S3_ENDPOINT", "http://localhost:9000")))
    s3_bucket: str = field(default_factory=lambda: _env("S3_BUCKET", "propdata"))
    s3_key: str = field(default_factory=lambda: _env("AWS_ACCESS_KEY_ID", "propdata"))
    s3_secret: str = field(default_factory=lambda: _env("AWS_SECRET_ACCESS_KEY", "propdata-local-only"))
    # Sources (overridable so CI can serve recorded copies)
    ppd_url: str = field(default_factory=lambda: _env(
        "PPD_URL", "http://prod1.publicdata.landregistry.gov.uk.s3-website-eu-west-1.amazonaws.com/pp-monthly-update-new-version.csv"))
    govuk_api: str = field(default_factory=lambda: _env("GOVUK_API", "https://www.gov.uk/api"))
    admin_token: str = field(default_factory=lambda: _env("ADMIN_TOKEN", "admin-local-only"))
    webhook_base_delay: float = field(default_factory=lambda: float(_env("WEBHOOK_BASE_DELAY_S", "10")))
    webhook_max_attempts: int = field(default_factory=lambda: int(_env("WEBHOOK_MAX_ATTEMPTS", "6")))


settings = Settings()

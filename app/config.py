"""Runtime settings, read from environment variables (12-factor)."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="EVAL_", extra="ignore")

    database_url: str | None = None      # None: in-memory store (tests, local demo)
    model_provider: str = "offline"      # the judge is a deterministic rubric; "bedrock" is reserved for a judge model
    sample_rate: float = 0.02            # PRD: sample 2% of daily conversations
    aws_region: str = "us-east-1"
    evaluation_bucket: str = "eval-sampled-conversations"   # S3 bucket for sampled conversations (adapter only)


@lru_cache
def get_settings() -> Settings:
    return Settings()

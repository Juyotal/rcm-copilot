from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    cors_origins: list[str] = ["http://localhost:3000"]

    # --- LLM ---
    anthropic_api_key: str = "placeholder-anthropic-key"
    openai_api_key: str = "placeholder-openai-key"
    llm_primary_provider: str = "anthropic"
    llm_default_model: str = "claude-sonnet-4-6"
    llm_default_embedding_model: str = "text-embedding-3-small"
    llm_request_timeout_seconds: float = 30.0
    llm_cache_default_ttl_seconds: int = 60 * 60 * 24 * 7  # 7 days

    # --- Redis ---
    redis_url: str = "redis://localhost:6379/0"

    # --- Postgres ---
    database_url: str = "postgresql+asyncpg://rcm:rcm@localhost:5432/rcm"

    # --- Clerk (auth) ---
    # Issuer is the Clerk Frontend API URL, e.g. https://clean-walrus-12.clerk.accounts.dev.
    # JWKS is fetched from `${issuer}/.well-known/jwks.json` and cached in-process.
    clerk_jwt_issuer: str = ""
    clerk_jwks_url: str = ""  # optional override; derived from issuer when blank
    # Audience is optional on Clerk (free tier doesn't require it). When set,
    # the verifier enforces it; when blank, the `aud` claim is not checked.
    clerk_jwt_audience: str = ""
    clerk_jwks_cache_seconds: int = 60 * 60  # 1 hour


settings = Settings()

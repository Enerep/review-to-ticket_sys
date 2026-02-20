from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str
    jwt_secret_key: str = "dev-change-me"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60 * 24
    apify_api_token: str = ""
    apify_actor_id: str = "Xb8osYTtOjlsgI6k9"
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    rate_limit_max_requests: int = 120
    rate_limit_window_seconds: int = 60
    sync_reviews_cooldown_seconds: int = 20

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def sqlalchemy_database_url(self) -> str:
        url = self.database_url

        # Convert common Postgres URL formats to asyncpg driver URLs.
        if url.startswith("postgresql://"):
            url = url.replace("postgresql://", "postgresql+asyncpg://", 1)
        elif url.startswith("postgres://"):
            url = url.replace("postgres://", "postgresql+asyncpg://", 1)

        # asyncpg doesn't accept "sslmode", so map it to "ssl".
        parts = urlsplit(url)
        params = dict(parse_qsl(parts.query, keep_blank_values=True))
        sslmode = params.pop("sslmode", None)
        if sslmode and "ssl" not in params:
            params["ssl"] = "require" if sslmode == "require" else sslmode
        params.pop("channel_binding", None)

        query = urlencode(params)
        return urlunsplit((parts.scheme, parts.netloc, parts.path, query, parts.fragment))

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


settings = Settings()

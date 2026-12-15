"""Application settings loaded from environment variables or `.env`."""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    db_path: Path = Path("data/hermes_cinema.db")
    letterboxd_username: str = ""
    tmdb_api_key: str = ""
    allocine_cinema_id: str = ""
    # Comma-separated TMDB provider names you subscribe to (e.g. "Netflix,Canal+"). Empty: all.
    streaming_platforms: str = ""
    admin_user: str = "admin"
    admin_password: str = ""


settings = Settings()

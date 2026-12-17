from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    redis_url: str = "redis://localhost:6379/0"

    # Built frontend (vite build output). Served if the directory exists.
    frontend_dist: Path = Path(__file__).resolve().parents[2] / "frontend" / "dist"

    # "fake" serves generated restaurants so you can develop without an API key.
    places_provider: Literal["google", "fake"] = "fake"
    google_places_api_key: str = ""

    room_ttl_seconds: int = 24 * 60 * 60
    max_room_size: int = 10
    # Results are only calculated once at least this many people have voted.
    min_votes: int = 2
    # Total across all users, not per IP.
    room_create_limit_per_day: int = 10

    restaurants_per_room: int = 10
    places_cache_ttl_seconds: int = 60 * 60
    nearby_radius_m: int = 3000

    # Bayesian average: a place needs ~prior_weight reviews before its own
    # rating outweighs the prior mean.
    rating_prior_mean: float = 4.2
    rating_prior_weight: int = 200


@lru_cache
def get_settings() -> Settings:
    return Settings()

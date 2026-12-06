"""Settings for the test run, read from environment variables or a .env file in the repo root.

One typed object instead of scattered os.getenv calls. Every field can be overridden with an env
var of the same name in upper case, e.g. CONDUIT_URL.
"""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    conduit_url: str = "http://localhost:8000/api"   # RealWorld API root
    http_timeout: float = 10.0
    debug_mode: bool = False  # load tests log every request and journey decision (perf/common/debug.py)

    @property
    def conduit_spec_url(self) -> str:
        """The OpenAPI spec of the running API. FastAPI serves it at the app root, beside /api."""
        return self.conduit_url.removesuffix("/").removesuffix("/api") + "/openapi.json"


@lru_cache
def get_settings() -> Settings:
    """Read once per process."""
    return Settings()

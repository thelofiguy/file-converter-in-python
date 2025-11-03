from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from typing import Optional

from dotenv import load_dotenv


load_dotenv()


@dataclass(frozen=True)
class Settings:
    convert_api_secret: str
    convert_api_timeout_seconds: int = 120
    convert_api_base_url: Optional[str] = None
    default_concurrency: int = 4

    @staticmethod
    def from_env() -> "Settings":
        secret = os.getenv("CONVERT_API_SECRET")
        if not secret:
            raise RuntimeError(
                "CONVERT_API_SECRET is not set. Set it in environment or .env file."
            )

        timeout = int(os.getenv("CONVERT_API_TIMEOUT", "120"))
        base_url = os.getenv("CONVERT_API_BASE_URL")
        concurrency = int(os.getenv("CONVERT_API_CONCURRENCY", "4"))

        return Settings(
            convert_api_secret=secret,
            convert_api_timeout_seconds=timeout,
            convert_api_base_url=base_url,
            default_concurrency=concurrency,
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings.from_env()




import os

from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from supabase import create_client, Client


BASE_DIR = Path(__file__).resolve().parent

load_dotenv(BASE_DIR / ".env")


@lru_cache(maxsize=1)
def get_database() -> Client:
    """Initialize and reuse the Supabase client."""

    url = os.getenv("SUPABASE_URL")

    key = os.getenv("SUPABASE_SECRET_KEY")

    if not url or not key:

        raise RuntimeError(
            "Supabase configuration is missing."
        )

    return create_client(url, key)

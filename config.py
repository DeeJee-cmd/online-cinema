"""Application settings.

Importing this module loads the variables from the `.env` file (if it
exists) into the process environment. Every module that reads
`os.getenv` must import `config` first.
"""
import os

from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv(
    "DATABASE_URL", "sqlite+aiosqlite:///./online_cinema.db"
)

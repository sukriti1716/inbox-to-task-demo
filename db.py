import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from psycopg.rows import dict_row

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")


def database_url() -> str:
    return os.environ["DATABASE_URL"]


def connect():
    return psycopg.connect(
        database_url(),
        row_factory=dict_row,
        connect_timeout=10,
    )
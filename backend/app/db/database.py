import os
from collections.abc import Iterator

import psycopg
from sqlalchemy import URL, create_engine
from sqlalchemy.orm import Session


def database_url() -> URL:
    return URL.create(
        "postgresql+psycopg",
        host=os.getenv("POSTGRES_HOST", "localhost"),
        database=os.getenv("POSTGRES_DB", "solvigo"),
        username=os.getenv("POSTGRES_USER", "solvigo"),
        password=os.getenv("POSTGRES_PASSWORD", "solvigo_dev_only"),
    )


engine = create_engine(database_url(), pool_pre_ping=True)


def get_db() -> Iterator[Session]:
    with Session(engine) as session:
        yield session


def database_is_available() -> bool:
    try:
        with psycopg.connect(
            host=os.getenv("POSTGRES_HOST", "localhost"),
            dbname=os.getenv("POSTGRES_DB", "solvigo"),
            user=os.getenv("POSTGRES_USER", "solvigo"),
            password=os.getenv("POSTGRES_PASSWORD", "solvigo_dev_only"),
            connect_timeout=3,
        ) as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
                return cursor.fetchone() == (1,)
    except psycopg.Error:
        return False

import os
from collections.abc import Iterator

import psycopg
from sqlalchemy import URL, create_engine
from sqlalchemy.orm import Session


def database_url() -> URL:
    return URL.create(
        "postgresql+psycopg",
        host=os.getenv("POSTGRES_HOST", "localhost"),
        database=os.getenv("POSTGRES_DB", "sales_insights"),
        username=os.getenv("POSTGRES_USER", "sales_insights"),
        password=os.getenv("POSTGRES_PASSWORD", "sales_insights_dev_only"),
    )


engine = create_engine(database_url(), pool_pre_ping=True)


def get_db() -> Iterator[Session]:
    with Session(engine) as session:
        yield session


def database_is_available() -> bool:
    try:
        with psycopg.connect(
            host=os.getenv("POSTGRES_HOST", "localhost"),
            dbname=os.getenv("POSTGRES_DB", "sales_insights"),
            user=os.getenv("POSTGRES_USER", "sales_insights"),
            password=os.getenv("POSTGRES_PASSWORD", "sales_insights_dev_only"),
            connect_timeout=3,
        ) as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
                return cursor.fetchone() == (1,)
    except psycopg.Error:
        return False

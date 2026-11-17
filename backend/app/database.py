import os

import psycopg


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

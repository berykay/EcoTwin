import psycopg

from app.config import DATABASE_URL, HEALTHCHECK_TIMEOUT


def check_database() -> bool:
    """Return whether PostgreSQL accepts a connection and executes SELECT 1."""
    try:
        with psycopg.connect(DATABASE_URL, connect_timeout=max(1, int(HEALTHCHECK_TIMEOUT))) as conn:
            with conn.cursor() as cursor:
                cursor.execute("SELECT 1")
                return cursor.fetchone() == (1,)
    except Exception:
        return False

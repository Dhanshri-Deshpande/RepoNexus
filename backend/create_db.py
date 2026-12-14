import os
from urllib.parse import unquote, urlparse

import psycopg2
from psycopg2 import sql
from psycopg2.extensions import ISOLATION_LEVEL_AUTOCOMMIT

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass


def _resolve_pg_settings():
    database_url = os.getenv("DATABASE_URL")
    if database_url:
        parsed = urlparse(database_url)
        return {
            "dbname": parsed.path.lstrip("/") or "digital_twin",
            "user": unquote(parsed.username) if parsed.username else "postgres",
            "password": unquote(parsed.password) if parsed.password else "DhanuD@123",
            "host": parsed.hostname or "localhost",
            "port": str(parsed.port or 5432),
        }

    return {
        "dbname": os.getenv("PGDATABASE", "digital_twin"),
        "user": os.getenv("PGUSER", "postgres"),
        "password": os.getenv("PGPASSWORD", "DhanuD@123"),
        "host": os.getenv("PGHOST", "localhost"),
        "port": os.getenv("PGPORT", "5432"),
    }


def main():
    cfg = _resolve_pg_settings()
    try:
        conn = psycopg2.connect(
            dbname="postgres",
            user=cfg["user"],
            password=cfg["password"],
            host=cfg["host"],
            port=cfg["port"],
        )
        conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
        cursor = conn.cursor()
        cursor.execute(
            "SELECT 1 FROM pg_catalog.pg_database WHERE datname = %s",
            (cfg["dbname"],),
        )
        if not cursor.fetchone():
            cursor.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(cfg["dbname"])))
            print(f"Database '{cfg['dbname']}' created successfully!")
        else:
            print(f"Database '{cfg['dbname']}' already exists.")
        cursor.close()
        conn.close()
    except Exception as e:
        print("Error:", e)
        raise SystemExit(1)


if __name__ == "__main__":
    main()

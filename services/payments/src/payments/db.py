import os
from functools import cache

from sqlalchemy import URL, Engine, create_engine


@cache
def engine() -> Engine:
    return create_engine(
        URL.create(
            "postgresql+psycopg",
            username=os.getenv("DB_USER", "payments_app"),
            password=os.environ["DB_PASSWORD"],
            host=os.getenv("DB_HOST", "postgres"),
            port=int(os.getenv("DB_PORT", "5432")),
            database="payments",
        ),
        pool_pre_ping=True,
        connect_args={"options": "-c lock_timeout=3000 -c statement_timeout=10000"},
    )


if __name__ == "__main__":
    from pathlib import Path

    from alembic import command
    from alembic.config import Config

    cfg = Config()
    cfg.set_main_option("script_location", str(Path(__file__).parent / "migrations"))
    command.upgrade(cfg, "head")

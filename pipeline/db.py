"""Database engine helpers."""

from sqlalchemy import Engine, create_engine, text

from pipeline.config import get_settings


def get_engine(direct: bool = True) -> Engine:
    """Return an engine. Pipeline work uses the direct (non-pooled) Neon connection."""
    settings = get_settings()
    url = settings.database_url_direct if direct else settings.database_url
    if not url:
        name = "DATABASE_URL_DIRECT" if direct else "DATABASE_URL"
        raise RuntimeError(f"{name} is not set. Copy .env.example to .env and fill it in.")
    # pool_pre_ping handles Neon suspending idle compute
    return create_engine(url, pool_pre_ping=True)


def check_connection(direct: bool = True) -> str:
    with get_engine(direct).connect() as conn:
        return conn.execute(text("select version()")).scalar_one()